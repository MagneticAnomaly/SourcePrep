# Archeology Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the one-time "Deep Codebase Archeology" build path (frontier worker + coordinator over structural clusters, deterministic Reflexion verification, layered dossier store behind MCP) and the four regular-pipeline improvements from addendum H, without extending the 15-stage pipeline.

**Architecture:** A separate build slot (`BuildType.ARCHEOLOGY`) runs three passes over `build_clusters_structural()` clusters: worker per cluster with full source in context, deterministic Reflexion against the edge graph, coordinator over all dossiers. Outputs are four files that survive both reset scopes and are served by the MCP layer in four levels of detail. Regular incremental builds stay on the standard model assignment; a "frontier" assignment preset applies to full rebuilds.

**Tech Stack:** Python 3.11 (`src/prep`), pytest (`tests/`, run with `.venv/bin/pytest`), React 18 + TypeScript + `@xyflow/react` 12 + `elkjs` (`packages/ui`), FastAPI routers (`src/prep/api/routers`).

**Design source:** `.handoff/PLAN-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md`, addenda A–H. Addendum ids in parentheses below are references into that document.

---

## 0. Coordination ledger (read first)

> **Status 2026-09-08 (evening): RECONCILED.** The concurrent session's plumbing is committed on `main` as 25c04714 (re-applied from its recorded diff after an accidental revert) and `feat/archeology-core` is merged as e0da28ed. Ten suites, 95 tests, pass. The manifest field is `trace_files_hash` everywhere. Start the Opus packet at O1 on top of `main`. The table below is historical.

**Two agents were working on this at once.** As of 2026-09-08 a concurrent session has these changes **uncommitted in the main working tree** at `/Volumes/4TB-BAD/HumanAI/CoDRAG`:

| File | What it already does |
|---|---|
| `src/prep/core/pipeline_profiles.py` | `reverse_engineer` matrix (A4, B5) and mode-aware layer-3 default via `_PROFILE_BY_PIPELINE_MODE` and `ProfileGate._resolve_default_profile()` |
| `src/prep/services/pipeline/stages.py` | `ARCHEOLOGY_OUTPUTS` (four files) unioned into `build_keep_set()` for every scope (B3) |
| `src/prep/services/build_orchestrator.py` | `BuildType.ARCHEOLOGY` |
| `src/prep/services/pipeline/orchestrator.py` | `cancel_archeology(project_id)` (D2) |
| `src/prep/services/pipeline_provenance.py` | archeology entries in the scope and manifest maps (B4) |
| `src/prep/api/routers/pipeline.py` | file-derived `archeology` status block in `pipeline_status()` (D6) and `group == "archeology"` cancel branch |
| `src/prep/core/archeology/__init__.py`, `clustering.py` | file names, task ids, `cluster_for_archeology()`, `cluster_map()` |

This plan's branch `feat/archeology-core` (worktree `.claude/worktrees/archeology-core`) adds **only new files** so the two merge cleanly:

| Task | File | Commit |
|---|---|---|
| F1 | `src/prep/core/archeology/models.py`, `tests/test_archeology_models.py` | dd4a52c5 |
| F2 | `src/prep/core/archeology/reflexion_verifier.py`, `tests/test_reflexion_verifier.py` | eb3ddda6 |
| F3 | `src/prep/core/archeology/estimator.py`, `tests/test_archeology_estimator.py` | 330e7f09 |
| F4 | `src/prep/core/archeology/prompts.py`, `tests/test_archeology_prompts.py` | af49cb76 |

`src/prep/core/archeology/__init__.py` exists on both sides with the same constants; the branch copy adds `TASK_REDTEAM`. Resolve by keeping the union.

**Merge order:** the concurrent session commits its working tree first; then `git merge feat/archeology-core`; then execute the packets below on top.

**Tiering:** `[FABLE]` done on this branch. `[OPUS]` in `.handoff/HANDOFF-ARCHEOLOGY-OPUS-2026-09-08.md`. `[SONNET]` in `.handoff/HANDOFF-ARCHEOLOGY-SONNET-2026-09-08.md`. Each packet is self-contained.

---

## 1. File structure

```
src/prep/core/archeology/
  __init__.py            constants: file names, task ids, DEFAULT_RESOLUTION
  models.py              [F1] contracts for every output file           (done)
  reflexion_verifier.py  [F2] deterministic verdicts + divergences       (done)
  estimator.py           [F3] per-cluster tokens, fit check, calibration (done)
  prompts.py             [F4] worker / coordinator / red-team prompts    (done)
  clustering.py          (concurrent session) structural clusters
  bundle.py              [O1] source bundle + boundary surface builder
  subsystem_worker.py    [O1] pass 1: one cluster -> ClusterDossier, checkpointed
  coordinator.py         [O2] pass 3: protocols, adjudications, naming, executive
  build.py               [O3] ArcheologyBuild: passes, manifest, ceiling, cancel
src/prep/api/routers/archeology.py   [O4] preflight / run / discard endpoints
src/prep/mcp/archeology_lod.py       [O5] L0–L3 loaders + search attachments
src/prep/server.py                   [O6] TASK_TO_SLOT, SLOT_MAP entries
src/prep/api/routers/llm.py          [O6] _SIDEBAR_SLOTS; presets endpoint
src/prep/core/inferred_edges.py      [O7] neighbour-aware incremental (H4.1)
src/prep/core/group_reasoning.py     [O8] synthesis on incremental (H4.3)
packages/ui/src/components/archeology/ArcheologyPreflightModal.tsx   [S1]
packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx         [S2] archeology prop + 3-wave view
packages/ui/src/components/archeology/SubsystemBlueprintsPanel.tsx   [S3] on @xyflow/react
packages/ui/src/config/panelRegistry.ts                              [S3] 'subsystem-blueprints' under 'context'
src/prep/dashboard/src/hooks/useProjectManager.ts                    [S4] pipeline_mode + rebuild shape
src/prep/core/inferred_edges.py                                      [S5] slot-aware MAX_SOURCE_CHARS (H4.2)
packages/ui (pipeline status row)                                    [S5] run report (H4.4)
tests/…                                                              [S6] keep set, provenance, disabled stages, profiles
```

---

## 2. Contracts (source of truth: `models.py`)

Every output line or file is a `to_dict()` of one of these. Readers use the tolerant `*_from_dict` helpers.

- **`trace_subsystem_blueprints.jsonl`** — one `ClusterDossier` per line. Keys the status block reads: `cluster_id, name, state, tokens_in, tokens_out, state_machine, workarounds`. Levels: L1 = dossier minus `claims` and `narrative`; L2 = `claims`; L3 = `narrative`.
- **`trace_protocols.jsonl`** — one `ProtocolEnvelope` per line, from the coordinator pass, `verdict` set by the verifier.
- **`reflexion_audit.json`** — `ReflexionAudit`: `convergences, plausible, absences, divergences, unchecked, convergence_rate, per_cluster, divergent_edges`.
- **`trace_archeology_manifest.json`** — `ArcheologyManifest`: `started, finished, trace_files_hash, endpoint_id, provider, model_name, coordinator_*, resolution, token_ceiling, tokens_in_total, tokens_out_total, clusters{cluster_id: ClusterRunRecord}, consent, executive (L0), version`.
- **Verdicts:** `verified` (parser edge), `plausible` (inferred edge only), `absent` (neither), `unchecked` (no edge form). Edge-form claim kinds: `calls`, `imports`, `protocol`.
- **Task ids:** `archeology.subsystem`, `archeology.protocol`, `archeology.redteam` → slot `frontier_archeology` (structured mode) or an assignment block (mapped mode).

---

## 3. `[FABLE]` tasks — done on `feat/archeology-core`

### Task F1: Contracts — DONE (dd4a52c5)
- [x] `tests/test_archeology_models.py` (4 tests) written first, failed on import, then `models.py` written, tests pass.

### Task F2: Reflexion verifier — DONE (eb3ddda6)
- [x] `tests/test_reflexion_verifier.py` (6 tests): node-id reduction, three verdicts plus unchecked, untagged edges count as parser edges, protocol claims across member sets, divergences and rate, `run_reflexion` rewrites blueprints and writes the audit.
- [x] Public API: `index_edges(edges, *, inferred)`, `verify_claim(claim, parser, inferred, members_by_cluster)`, `divergent_edges(dossier, parser)`, `build_audit(dossiers, edges)`, `run_reflexion(idx_dir)`.

### Task F3: Estimator — DONE (330e7f09)
- [x] `tests/test_archeology_estimator.py` (6 tests). Public API: `tokens_for_chars`, `chars_per_token_from_run`, `estimate_cluster`, `estimate_run(clusters, file_sizes, window_tokens, neighbours)` → `RunEstimate(fits, reason, oversize, largest_prompt_tokens, total_input_tokens, total_output_tokens, clusters[ClusterEstimate(parts_needed)])`.

### Task F4: Prompts — DONE (af49cb76)
- [x] `tests/test_archeology_prompts.py` (5 tests). Public API: `source_bundle(files)`, `edge_summary(edges)`, `render_worker_prompt(...)`, `render_coordinator_prompt(...)`, `render_redteam_prompt(...)`, `missing_keys(payload, required)`, `REQUIRED_WORKER_KEYS`, `REQUIRED_COORDINATOR_KEYS`, `WORKER_SYSTEM`, `COORDINATOR_SYSTEM`.

Run all four: `.venv/bin/pytest tests/test_archeology_models.py tests/test_reflexion_verifier.py tests/test_archeology_estimator.py tests/test_archeology_prompts.py -q` → `21 passed`.

---

## 4. Task index for the packets

| Id | Tier | Task | Depends on | State |
|---|---|---|---|---|
| O1 | OPUS | `bundle.py` + `subsystem_worker.py` (pass 1, checkpoint, ceiling, cancel) | F1–F4, concurrent `clustering.py` | **done** 3e9e4948 |
| O2 | OPUS | `coordinator.py` (pass 3 + bounded red-team round) | O1 | **done** 8e3d96e2 |
| O3 | OPUS | `build.py` ArcheologyBuild + manifest + provenance manifest map | O1, O2 | **done** 94ffaca1 |
| O4 | OPUS | `api/routers/archeology.py`: preflight, run (consent), discard | O3 | **done** 83e770cf |
| O5 | OPUS | MCP LOD: `mcp/archeology_lod.py`, `prep()` L0 section, `prep_search` attachments, `/prep-archeology` prompt | O3 | **done** a56a208e |
| O6 | OPUS | slot + task registration; `standard` / `frontier` assignment presets | none | **done** bf67a5f6 |
| O7 | OPUS | H4.1 neighbour-aware inferred edges on incremental | none | **done** a8355ae8 |
| O8 | OPUS | H4.3 synthesis on incremental; threshold 1 under a frontier coordinator | none | **done** |

### Opus packet — corrections and open decisions (2026-09-08)

Four things the packet got wrong about the code it was written against, and
two calls it left to the founder. Branch: `feat/archeology-opus`.

**Corrections**

1. `LLMClient.generate` returns `(text, prompt+completion)`, not completion
   tokens (`llm_client.py:926`, and every cloud path sums both). The packet's
   `tokens_out += n` double-counted the input. `tokens_in` now holds the
   deterministic pre-flight estimate and `tokens_out` the remainder, so the
   two sum to the real spend.
2. Cancellation is a `CancellationToken` (`services/cancellation.py:79`,
   `is_cancelled`), not a `threading.Event`. The passes keep the tested
   `is_set()` contract; `build._TokenAsEvent` bridges at the orchestrator
   seam.
3. The packet's edge filter matched member paths with `str.endswith`, so a
   cluster owning `a.py` absorbed the edges of `data.py`. `bundle.cluster_edges`
   compares whole reduced paths.
4. `trace_manifest.json` records hashes, not sizes, so the pre-flight's
   `file_sizes` come from `os.stat` on the working tree.

**Found by the review pass, after merging main**

5. **Archeology bypassed the model-locality gate.** Main's gate runs on the
   15-stage group entry points (`PipelineOrchestrator._locality_gate_blocks`);
   archeology starts through `BuildOrchestrator` and never passed it. A
   host-scope project that had opted into `require_local_models` could still
   have its whole source tree sent to a cloud endpoint — and archeology sends
   more source than any pipeline stage, so this was the widest hole in that
   control. `build.assert_local_models()` now enforces it on the *resolved
   clients* (same check in structured and mapped mode), before the manifest is
   written and before the first call. The run endpoint refuses with
   `ARCHEOLOGY_NONLOCAL_MODEL`; the pre-flight reports `locality` so the modal
   can say why Authorize is off. **The Sonnet packet's `PreflightData` was
   updated to match.**
6. **H4.3's synthesis call was an unguarded `llm.generate` site** whose
   `except Exception` swallowed `HoldPausedError` — a pause would have been
   downgraded to "synthesis failed" and the run would have reported success.
   The F2 contract test caught the line shift but would *not* have caught the
   new site: `_is_llm_generate_call` only recognised `self.<x>llm`, and the
   coordinator arrives as a bare parameter. Detector widened, catalog
   re-anchored.
7. **The synthesis prompt was unbounded** — every group's full `to_dict()`,
   including all member node ids and an unbounded `architectural_insight`.
   Hundreds of kilobytes over a few hundred groups. Compact projection under a
   char ceiling, and it says how many groups it left out.
8. **`standard` discarded edits made while the preset was active** — it
   restored a whole snapshot. It now puts back exactly the tasks the preset
   took, at the positions it took them from.
9. **`discard` could run under a live build**, deleting files the build would
   immediately rewrite. Refused with `ARCHEOLOGY_RUNNING`.

Also un-rotted `test_llm_task_resolver`'s task-id guard: `advisor`, `concepts`
and `goalposts` were registered and unlisted, so it had been failing on main
and guarding nothing.

**Deliberate departures**

- The red-team round records its questions as `unknowns` on the owning
  dossier. The packet's route — one `SubsystemWorker` call per question with a
  one-cluster map named `q-<n>` — would write bogus `q-N` cluster lines into
  the blueprint store, which then flow into Reflexion, L0 and the panel. An
  answering pass needs its own prompt and its own output file; it is not built.
- The token ceiling caps the whole snapshot, not one process: pass-1 spend is
  read back out of the checkpoint and seeded into the worker, so authorising N
  tokens means N across every resumed attempt.
- Both clients are resolved before pass 1, so an unconfigured coordinator
  refuses the run instead of surfacing after every worker call is paid for.

**Open founder decisions**

- **B9 tier.** `feature_gate.FEATURE_TIERS["archeology"] = Tier.MONTHLY`,
  provisional.
- **H4.3 frontier flag.** `swarm_models.json` entries now carry a boolean
  `frontier`, defaulted to `tier == "coordinator"` — the registry's own
  designation. It is what lowers the swarm threshold to 1. Which models
  qualify is a product call; flip the flags in that one file.
| S1 | SONNET | `ArcheologyPreflightModal.tsx` | O4 | **done** 5a5756c5 |
| S2 | SONNET | `archeology` prop + 3-wave view in `GraphEnrichmentPipeline.tsx` | concurrent status block | **done** 2a12a97c |
| S3 | SONNET | `SubsystemBlueprintsPanel.tsx` + registry entry | O3 outputs | **done** 8a2e36be |
| S4 | SONNET | `pipeline_mode`, rebuild shape picker, auto_rebuild guard (crud + watcher) | O6 | **backend done** 9607e504; pickers deferred to D1a |
| S5 | SONNET | H4.2 slot-aware `MAX_SOURCE_CHARS`; H4.4 run report | none | **done** abad5969 |
| S6 | SONNET | tests: keep set both scopes, provenance `archeology`, disabled stages, profile layer-3; example-repo exclusions | concurrent changes | partly pre-existing |

### Sonnet packet — what was built 2026-09-10, and what it needed that did not exist

Components live in `packages/ui/src/components/archeology/`, all
callback-driven and placement-independent, because **where they sit is an open
question** — see `docs/Phase150_Dashboard-IA-Redesign/D1a_ADDENDUM_two-left-panels.md`.
API plumbing is on `ApiClient` (`getArcheologyPreflight`, `runArcheology`,
`getArcheologySnapshot`, `discardArcheology`), so the redesign wires callbacks
rather than inventing fetch calls.

**Four things the S-packet assumed but did not exist:**

1. **No endpoint served the index directory.** S3 said to read the blueprints
   "through the existing project file endpoints used by the Architecture
   panel" — but `getProjectFileContent` reads the *repo*, not the index. Added
   `GET /projects/{id}/archeology/snapshot`: dossiers, protocols, audit and
   manifest, narratives excluded unless asked for (thousands of words per
   subsystem), and model identity never sent at all (A1).
2. **No `ResizeObserver`.** React Flow measures its container on mount; happy-dom
   implements neither `ResizeObserver` nor `DOMMatrix` and reports 0×0 for
   everything, so any React Flow component threw under test. Polyfilled in
   `packages/ui/vitest.setup.ts`. These are the package's first React Flow
   tests — the architecture diagram components still have none and will need
   the same three.
3. **`packages/ui` sets `globals: false`**, so RTL cannot auto-register
   cleanup. The house pattern is an explicit `afterEach(cleanup)`.
4. **`lucide-react` here has no `Telescope`.** `Microscope` does exist.

**Deviation, deliberate:** S2 says the three waves render *instead of* the
stage list. They render *above* it. A `reverse_engineer` project still runs
stages — S6 gates `deepening/antibodies/audit/rules` and leaves
`inferred_edges` on, and archeology reads the clusters the trace stage
produces. Hiding the stage list would hide live work the snapshot depends on.

**Not built, and why:**

- The **rebuild-shape picker** (standard/frontier before a full rebuild) and
  the **header badge placement**. `ArcheologyFreezeBadge` exists and is
  exported but wired to nothing; where it and the launch affordance sit is
  exactly the D1a question. The panel's empty state carries an
  `onRunArcheology` hook so there is at least one door once it is wired.
- **The dogfood run.** Nothing has ever run against a real model — every test
  uses a fake client. Plan §5's run against
  `/Volumes/Thunderbolt/AI/OSS/open-claude-code` has not happened, and that
  repo is not currently mounted. Whether a real frontier model returns JSON
  satisfying `REQUIRED_WORKER_KEYS`, and at what convergence rate, is unknown.

---

## 5. Verification (whole feature)

```bash
.venv/bin/pytest tests/test_archeology_models.py tests/test_reflexion_verifier.py tests/test_archeology_estimator.py tests/test_archeology_prompts.py tests/test_archeology_worker.py tests/test_archeology_build.py tests/test_pipeline_profiles.py tests/test_stage_outputs_registry.py -q
cd packages/ui && npm run test -- archeology
```

Dogfood: project `/Volumes/Thunderbolt/AI/OSS/open-claude-code` with `exclude_globs` `["archive/open_claude_code/cli.mjs", "assets/**", "**/vendor/**", "**/*.map"]` (H5); pull first; full build with the `frontier` preset; confirm `reflexion_audit.json` `convergence_rate` and `divergences`, and that `prep()` stays within 12,000 chars.
