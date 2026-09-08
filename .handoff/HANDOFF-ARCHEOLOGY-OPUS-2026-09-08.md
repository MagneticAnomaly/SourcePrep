# HANDOFF (Opus): Archeology build path, MCP surface, pipeline improvements

> **Start point:** `main` at e0da28ed or later. Plumbing (profile, keep set, build type, cancel, status block, provenance, clustering wrapper) and the Fable modules (`models.py`, `reflexion_verifier.py`, `estimator.py`, `prompts.py`) are all on `main`. Begin at O1.

**Read first:** `.handoff/PLAN-ARCHEOLOGY-IMPLEMENTATION-2026-09-08.md` §0 (coordination ledger) and §2 (contracts). Branch from `main` after `feat/archeology-core` is merged. Run tests with `.venv/bin/pytest`. TDD: write the test, see it fail, implement, see it pass, commit. Never name vendor models in code or UI (A1).

Existing APIs you will call (verified 2026-09-08):
- `prep.server._get_llm_client_for_task(task_id)` → `LLMClient | None` (`None` = unconfigured or blocked by admin policy; treat as a refusal, D1).
- `LLMClient.generate(prompt, system=None, num_predict=2048, json_mode=True, temperature=0.1, response_schema=None, think=None, max_chars=0, num_ctx=None) -> Tuple[str, int]` (`src/prep/core/llm_client.py:602`). Verify what the `int` is (token count or elapsed) before recording it as `tokens_out`.
- `prep.core.archeology.clustering.cluster_for_archeology(idx_dir, resolution=...) -> List[Cluster]`, `cluster_map(clusters) -> Dict[str, Cluster]`; `Cluster.member_node_ids` are `file:<path>` ids.
- `prep.core.trace.loaders.load_all_build_edges(idx_dir)` → edge dicts `{source, target, kind, _edge_source_file}`.
- `prep.services.build_orchestrator.BuildOrchestrator.start(...)` (`:191`) and `.cancel(project_id, BuildType)` (`:290`); `BuildType.ARCHEOLOGY` exists. Read `start()`'s signature for how a build function receives its cancel signal and mirror it.
- `prep.services.pipeline_provenance._resolve_idx_dir(project_id) -> Path | None`.
- `prep.server._load_ui_config() / _save_ui_config(cfg)`; `llm_config["assignment_blocks"]` is a list of `{tasks: [...], endpoint_id, model}`; `llm_config["saved_endpoints"]` is a list of `{id, url, ...}`.

---

## O1. `bundle.py` + `subsystem_worker.py` (pass 1)

**Files:** create `src/prep/core/archeology/bundle.py`, `src/prep/core/archeology/subsystem_worker.py`, `tests/test_archeology_worker.py`.

### bundle.py

```python
"""Source bundle and boundary surface for one cluster (plan O1)."""
from __future__ import annotations
import hashlib, re
from pathlib import Path
from typing import Dict, Iterable, List
from prep.core.archeology.reflexion_verifier import node_file

_SIG = re.compile(r"^\s*(export\s+)?(async\s+)?(def|class|fn|pub fn|func|function|interface|type|struct|enum|impl)\b.*$")

def member_paths(member_node_ids: Iterable[str]) -> List[str]:
    return sorted({node_file(n) for n in member_node_ids if n.startswith("file:")})

def read_files(repo_root: Path, paths: List[str], max_chars_per_file: int = 400_000) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for p in paths:
        fp = repo_root / p
        try:
            out[p] = fp.read_text(encoding="utf-8", errors="replace")[:max_chars_per_file]
        except OSError:
            continue
    return out

def input_hash(files: Dict[str, str]) -> str:
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.encode()); h.update(b"\0"); h.update(files[p].encode()); h.update(b"\0")
    return h.hexdigest()

def boundary_surface(neighbour_files: Dict[str, str], max_lines_per_file: int = 60) -> str:
    """Signature-only view of neighbouring clusters (addendum G2)."""
    parts: List[str] = []
    for p in sorted(neighbour_files):
        sigs = [ln.rstrip() for ln in neighbour_files[p].splitlines() if _SIG.match(ln)][:max_lines_per_file]
        if sigs:
            parts.append(f"--- {p} ---\n" + "\n".join(sigs))
    return "\n".join(parts) if parts else "(none)"

def neighbour_ids(cluster_id: str, clusters: Dict[str, List[str]], edges: Iterable[dict]) -> List[str]:
    """Cluster ids sharing at least one edge with *cluster_id*."""
    owner = {p: cid for cid, paths in clusters.items() for p in paths}
    mine = set(clusters[cluster_id]); hits = set()
    for e in edges:
        s, t = node_file(str(e.get("source", ""))), node_file(str(e.get("target", "")))
        if s in mine and t in owner and owner[t] != cluster_id: hits.add(owner[t])
        if t in mine and s in owner and owner[s] != cluster_id: hits.add(owner[s])
    return sorted(hits)
```

### subsystem_worker.py

```python
"""Pass 1: one frontier call per cluster, checkpointed (plan O1; addenda A6, C5, G5)."""
from __future__ import annotations
import json, logging, threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from prep.core.archeology import BLUEPRINTS_FILE, TASK_SUBSYSTEM
from prep.core.archeology.bundle import boundary_surface, input_hash, member_paths, neighbour_ids, read_files
from prep.core.archeology.models import ClusterDossier, dossier_from_dict, to_dict
from prep.core.archeology.prompts import REQUIRED_WORKER_KEYS, WORKER_SYSTEM, missing_keys, render_worker_prompt

logger = logging.getLogger(__name__)

class TokenCeilingExceeded(RuntimeError): ...

class SubsystemWorker:
    def __init__(self, idx_dir: Path, repo_root: Path, client_factory: Callable[[], Any],
                 token_ceiling: int, cancel: threading.Event,
                 on_progress: Optional[Callable[[str, str, int, int], None]] = None) -> None:
        self.idx_dir, self.repo_root = idx_dir, repo_root
        self.client_factory, self.token_ceiling, self.cancel = client_factory, token_ceiling, cancel
        self.on_progress = on_progress or (lambda *_: None)
        self.tokens_in = self.tokens_out = 0

    # ── checkpoint (A6): one line per completed cluster, keyed by cluster_id + input_hash ──
    def load_checkpoint(self) -> Dict[str, ClusterDossier]:
        path = self.idx_dir / BLUEPRINTS_FILE
        if not path.is_file(): return {}
        out: Dict[str, ClusterDossier] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = dossier_from_dict(json.loads(line)); out[d.cluster_id] = d
        return out

    def _append(self, d: ClusterDossier) -> None:
        with open(self.idx_dir / BLUEPRINTS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(to_dict(d), ensure_ascii=False) + "\n")

    def run(self, clusters: Dict[str, List[str]], edges: List[dict],
            names: Dict[str, str]) -> Dict[str, ClusterDossier]:
        done = self.load_checkpoint()
        for cid in sorted(clusters):
            if self.cancel.is_set():
                logger.info("[Archeology] cancelled before %s", cid); break
            files = read_files(self.repo_root, clusters[cid])
            h = input_hash(files)
            prev = done.get(cid)
            if prev and prev.state == "complete" and prev.input_hash == h:
                continue  # resume without re-spending
            self.on_progress(cid, "running", self.tokens_in, self.tokens_out)
            nbrs = neighbour_ids(cid, clusters, edges)
            nbr_files = read_files(self.repo_root, [p for n in nbrs for p in clusters[n]])
            prompt = render_worker_prompt(
                cluster_id=cid, cluster_name=names.get(cid, cid), files=files,
                edges=[e for e in edges if any(str(e.get("source","")).endswith(p) or str(e.get("target","")).endswith(p) for p in clusters[cid])],
                boundary_surface=boundary_surface(nbr_files))
            est_in = len(prompt) // 4
            if self.tokens_in + est_in > self.token_ceiling:
                raise TokenCeilingExceeded(f"{cid}: {self.tokens_in + est_in} > {self.token_ceiling}")
            client = self.client_factory()
            if client is None:
                raise RuntimeError("no client for archeology.subsystem (unconfigured or blocked by policy)")
            text, n = client.generate(prompt, system=WORKER_SYSTEM, num_predict=16_000, json_mode=True, think=True)
            self.tokens_in += est_in; self.tokens_out += int(n or 0)
            d = self._parse(cid, names.get(cid, cid), text, clusters[cid], h)
            done[cid] = d; self._append(d)
            self.on_progress(cid, d.state, self.tokens_in, self.tokens_out)
        return done

    def _parse(self, cid: str, name: str, text: str, members: List[str], h: str) -> ClusterDossier:
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            logger.warning("[Archeology] %s: non-JSON response", cid)
            return ClusterDossier(cid, name, state="failed", input_hash=h, member_files=members)
        gaps = missing_keys(payload, REQUIRED_WORKER_KEYS)
        if gaps:
            logger.warning("[Archeology] %s: missing keys %s", cid, gaps)
        payload.update({"cluster_id": cid, "name": payload.get("name") or name,
                        "state": "complete" if not gaps else "failed",
                        "input_hash": h, "member_files": members})
        return dossier_from_dict(payload)
```

### tests/test_archeology_worker.py (write these first)

```python
import json, threading
from pathlib import Path
from prep.core.archeology import BLUEPRINTS_FILE
from prep.core.archeology.prompts import REQUIRED_WORKER_KEYS
from prep.core.archeology.subsystem_worker import SubsystemWorker, TokenCeilingExceeded

def _ok_payload():
    p = {k: [] for k in REQUIRED_WORKER_KEYS}
    p.update({"name": "net", "summary": "s", "component_status": "complete", "data_flow": "d",
              "tech_debt_summary": None, "glossary": {}, "narrative": "n"})
    return json.dumps(p)

class FakeClient:
    def __init__(self, text): self.text, self.calls = text, 0
    def generate(self, prompt, **kw): self.calls += 1; return self.text, 7

def _repo(tmp_path):
    (tmp_path / "a.py").write_text("import b\n"); (tmp_path / "b.py").write_text("x=1\n"); return tmp_path

def test_worker_writes_one_line_per_cluster_and_resumes(tmp_path):
    repo = _repo(tmp_path / "repo"); idx = tmp_path / "idx"; idx.mkdir()
    fc = FakeClient(_ok_payload())
    w = SubsystemWorker(idx, repo, lambda: fc, token_ceiling=10**7, cancel=threading.Event())
    w.run({"c1": ["a.py"], "c2": ["b.py"]}, edges=[], names={"c1": "net", "c2": "store"})
    assert len((idx / BLUEPRINTS_FILE).read_text().splitlines()) == 2 and fc.calls == 2
    w2 = SubsystemWorker(idx, repo, lambda: fc, token_ceiling=10**7, cancel=threading.Event())
    w2.run({"c1": ["a.py"], "c2": ["b.py"]}, edges=[], names={})
    assert fc.calls == 2  # resumed from checkpoint, no new calls

def test_worker_stops_at_token_ceiling(tmp_path):
    repo = _repo(tmp_path / "repo"); idx = tmp_path / "idx"; idx.mkdir()
    w = SubsystemWorker(idx, repo, lambda: FakeClient(_ok_payload()), token_ceiling=10, cancel=threading.Event())
    try:
        w.run({"c1": ["a.py"]}, edges=[], names={}); assert False
    except TokenCeilingExceeded: pass

def test_worker_honours_cancel(tmp_path):
    repo = _repo(tmp_path / "repo"); idx = tmp_path / "idx"; idx.mkdir()
    ev = threading.Event(); ev.set(); fc = FakeClient(_ok_payload())
    SubsystemWorker(idx, repo, lambda: fc, 10**7, ev).run({"c1": ["a.py"]}, [], {})
    assert fc.calls == 0

def test_missing_keys_mark_cluster_failed(tmp_path):
    repo = _repo(tmp_path / "repo"); idx = tmp_path / "idx"; idx.mkdir()
    w = SubsystemWorker(idx, repo, lambda: FakeClient('{"name": "x"}'), 10**7, threading.Event())
    done = w.run({"c1": ["a.py"]}, [], {})
    assert done["c1"].state == "failed"
```

- [ ] Write tests → `.venv/bin/pytest tests/test_archeology_worker.py -q` fails on import → write both modules → passes → `git commit -m "feat(archeology): pass-1 subsystem worker with checkpoint, ceiling, cancel"`.

---

## O2. `coordinator.py` (pass 3, plus one bounded red-team round)

**Files:** create `src/prep/core/archeology/coordinator.py`; extend `tests/test_archeology_worker.py`.

```python
"""Pass 3 coordinator and the single red-team round (plan O2; addendum G5)."""
from __future__ import annotations
import json, logging
from typing import Any, Callable, Dict, List
from prep.core.archeology.models import ClusterDossier, ProtocolEnvelope, Verdict, to_dict, _build
from prep.core.archeology.prompts import (COORDINATOR_SYSTEM, REQUIRED_COORDINATOR_KEYS, missing_keys,
                                          render_coordinator_prompt, render_redteam_prompt)
logger = logging.getLogger(__name__)

def l1(d: ClusterDossier) -> Dict[str, Any]:
    x = to_dict(d); x.pop("claims", None); x.pop("narrative", None); return x

def coordinate(dossiers: Dict[str, ClusterDossier], boundary_edges: List[dict],
               client_factory: Callable[[], Any]) -> Dict[str, Any]:
    absences = [to_dict(c) for d in dossiers.values() for c in d.claims if c.verdict == Verdict.ABSENT.value]
    prompt = render_coordinator_prompt(dossiers=[l1(d) for d in dossiers.values()],
                                       boundary_edges=boundary_edges, absences=absences)
    client = client_factory()
    if client is None: raise RuntimeError("no client for archeology.protocol")
    text, _ = client.generate(prompt, system=COORDINATOR_SYSTEM, num_predict=32_000, json_mode=True, think=True)
    payload = json.loads(text)
    gaps = missing_keys(payload, REQUIRED_COORDINATOR_KEYS)
    if gaps: raise ValueError(f"coordinator response missing {gaps}")
    # apply: naming, adjudications (withdraw removes the claim; reword replaces statement)
    for cid, name in (payload.get("naming") or {}).items():
        if cid in dossiers: dossiers[cid].name = name
    decisions = {a["claim_id"]: a for a in payload.get("adjudications") or []}
    for d in dossiers.values():
        kept = []
        for c in d.claims:
            a = decisions.get(c.claim_id)
            if a and a.get("decision") == "withdraw": continue
            if a and a.get("decision") == "reword" and a.get("reworded"): c.statement = a["reworded"]
            kept.append(c)
        d.claims = kept
    payload["protocol_objects"] = [_build(ProtocolEnvelope, p) for p in payload.get("protocols") or []]
    return payload

def redteam_questions(dossiers: Dict[str, ClusterDossier], client_factory: Callable[[], Any]) -> List[Dict[str, Any]]:
    client = client_factory()
    if client is None: return []
    text, _ = client.generate(render_redteam_prompt(dossiers=[l1(d) for d in dossiers.values()]),
                              system=COORDINATOR_SYSTEM, num_predict=4_000, json_mode=True)
    try: return list(json.loads(text).get("questions") or [])[:12]
    except (json.JSONDecodeError, AttributeError): return []
```

Tests to add: (1) `coordinate` renames clusters and withdraws a claim marked `withdraw`; (2) a response missing `executive` raises `ValueError`; (3) `redteam_questions` caps at 12 and returns `[]` on bad JSON. Use the same `FakeClient`.

- [ ] Commit: `feat(archeology): coordinator pass with adjudications and bounded red-team round`.

---

## O3. `build.py` — `ArcheologyBuild`

**Files:** create `src/prep/core/archeology/build.py`, `tests/test_archeology_build.py`; modify `src/prep/services/pipeline_provenance.py` (`_STAGE_MANIFEST_FILE["archeology"] = "trace_archeology_manifest.json"` if the concurrent session has not already added it).

Sequence (each step file-backed so a restart loses nothing, D6):
1. `clusters = cluster_map(cluster_for_archeology(idx_dir, resolution))`; `paths = {cid: member_paths(c.member_node_ids)}`; `names = {cid: c.primary_tag}`.
2. Write the manifest with `started`, `trace_files_hash` (from `compute_trace_files_hash(idx_dir)` in `clustering.py`), `endpoint_id/provider/model_name` from the resolved client, `token_ceiling`, `consent`, `clusters` all `pending`, `finished=None`.
3. `SubsystemWorker(...).run(paths, edges, names)`; update manifest `clusters[cid]` and totals after every cluster via `on_progress`.
4. `run_reflexion(idx_dir)` (F2). Deterministic.
5. `coordinate(...)`; write `trace_protocols.jsonl` from `protocol_objects` after running `verify_claim` on each (kind `protocol`, source/target = cluster ids, members map); write `executive` into the manifest; rewrite blueprints with renamed clusters and adjudicated claims.
6. Red-team round: for each question, one worker call on `files_needed` (reuse `SubsystemWorker` with a one-cluster map named `q-<n>`), appended to the owning dossier's `unknowns` if unanswered. Skip entirely when the remaining ceiling is under 10%.
7. Manifest `finished = now`; `tokens_in_total/out_total`.

Cancel: a `threading.Event` set by `BuildOrchestrator.cancel(project_id, BuildType.ARCHEOLOGY)`; the worker checks it between clusters and flushes. Mirror how `start()` hands the signal to other build functions.

Tests: with `FakeClient`, a two-cluster tmp index produces all four files, manifest `finished` is set, `reflexion_audit.json` has `convergence_rate`, and a second run makes zero new calls.

- [ ] Commit: `feat(archeology): ArcheologyBuild runs the three passes and writes the manifest`.

---

## O4. Router `api/routers/archeology.py`

Endpoints (register the router where `pipeline.py`'s router is registered):
- `GET /projects/{id}/archeology/preflight?resolution=0.8` → `{clusters:[{cluster_id,name,file_count,prompt_tokens,output_tokens,parts_needed}], largest_prompt_tokens, total_input_tokens, total_output_tokens, window_tokens, fits, reason, endpoint:{id, display_name, context_window}, gate:{allowed:bool, tier}}`. Window order (F1): listed-model `context_window`/`context_length` → endpoint record `context_window` → `null` (modal asks). Uses `estimate_run` (F3) with `file_sizes` from `trace_manifest.json` or `os.stat`.
- `POST /projects/{id}/archeology/run` body `{consent:{origin, acknowledged:true}, token_ceiling:int, resolution:float, window_tokens?:int}` → refuses (`409`) when `fits` is false, when consent is missing, when `_get_llm_client_for_task("archeology.subsystem")` is `None`, or when `feature_gate` denies `"archeology"`. Starts `ArcheologyBuild` via `BuildOrchestrator.start(..., BuildType.ARCHEOLOGY)`. Stores `window_tokens` on the endpoint record when supplied.
- `POST /projects/{id}/archeology/discard` → deletes the four files (the only path that removes them, B3).

Add `"archeology": Tier.<decide>` to `src/prep/core/feature_gate.py` (B9 — product decision; default `Tier.MONTHLY` until ruled).

- [ ] Tests with FastAPI `TestClient` and a monkeypatched client factory: preflight refuses on unknown window; run refuses without consent; discard removes files.

---

## O5. MCP levels of detail (`src/prep/mcp/archeology_lod.py`)

- `load_l0(idx_dir) -> str` = manifest `executive` + one line per cluster (`name`, verdict counts from `reflexion_audit.per_cluster`) + staleness flag. Budget: under 3,000 chars so it fits inside `prep()`'s 12,000 (A9).
- `load_l1(idx_dir, cluster_id)`, `load_l2(idx_dir, cluster_id, kind=None)`, `load_l3(idx_dir, cluster_id)`.
- `attach_to_hits(idx_dir, hits)`: for each search hit, map its `source_path` to `cluster_id` via `member_files`, and attach up to 5 L2 claims citing that file with their `verdict` (E5, F3). Applied in `src/prep/mcp/server.py` where module mapping already happens; never inside `index.search()`.
- `prep()` gains an "Archeology" section from `load_l0` when the manifest exists. `prep_search(intent="trace"|"rationale")` adds attachments. New prompt `prep-archeology` in `_PROMPTS` (`mcp/server.py` ~3831) returning L1 + L3 for a named cluster.

- [ ] Test: with a tmp index holding two dossiers, `load_l0` is under 3,000 chars and `attach_to_hits` puts the `verdict` on the hit.

---

## O6. Slot, task, and assignment presets

- `src/prep/server.py:625` `TASK_TO_SLOT`: add `"archeology.subsystem": "frontier_archeology"`, `"archeology.protocol": "frontier_archeology_coordinator"`, `"archeology.redteam": "frontier_archeology_coordinator"`.
- `src/prep/server.py:494` `SLOT_MAP`: add `"frontier_archeology": "frontier_archeology_model"`, `"frontier_archeology_coordinator": "frontier_archeology_coordinator_model"`.
- `src/prep/api/routers/llm.py:922` `_SIDEBAR_SLOTS`: add both.
- `_LONG_TIMEOUT_TASKS` (server.py): add the three task ids (a 1M-token call exceeds 120 s).
- Presets endpoint `POST /llm/assignment-presets/apply` body `{preset: "standard"|"frontier", worker_endpoint_id, worker_model, coordinator_endpoint_id, coordinator_model}`: `frontier` writes assignment blocks for `group_reasoning, clustering, atlas, concepts, audit` → coordinator, `archeology.subsystem` → worker, `archeology.protocol, archeology.redteam` → coordinator; `standard` removes those blocks. Persist which preset is active under `llm_config["active_preset"]` for the rebuild dialog (S4). Model identity comes from the request, never from a literal.

- [ ] Test: applying `frontier` then `standard` leaves `assignment_blocks` as before.

---

## O7. H4.1 neighbour-aware inferred edges on incremental

`src/prep/core/inferred_edges.py:230` skips files where `not self.should_process(fp)`. Before that loop, compute `touch = changeset.added | changeset.modified`, then `neighbours = {node_file(e["source"]) for e in parser_edges if node_file(e["target"]) in touch} | {node_file(e["target"]) for e in parser_edges if node_file(e["source"]) in touch}` (parser edges from `trace_edges.jsonl` only), and process a file when `should_process(fp) or fp in neighbours`. Bounded by degree. Log the count of neighbour re-runs.

- [ ] Test in `tests/test_disabled_stages.py` style: a changeset with one modified file whose parser neighbour is unchanged still processes the neighbour.

---

## O8. H4.3 synthesis on incremental

`src/prep/core/group_reasoning.py:1006–1030`: after the non-swarm path finishes, when `to_analyze` was non-empty and the resolved coordinator `get_swarm_tier(...).can_coordinate`, run the synthesis step over `reuse ∪ new` entries and write `trace_swarm_synthesis.json` (reuse the body of `_write_synthesis`, building a `SwarmResult` with `synthesis` only). Also: `min_threshold = 1 if <assigned coordinator is a frontier entry in swarm_models.json> else get_min_groups_threshold()` — add a boolean `frontier` field to entries in `src/prep/data/swarm_models.json` and a `get_swarm_entry(provider, model)` helper in `swarm_registry.py`.

- [ ] Test: with one stale group and a coordinating tier, the synthesis file is rewritten.
