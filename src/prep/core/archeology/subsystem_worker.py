"""Pass 1: one frontier call per cluster, checkpointed (plan O1; addenda A6, C5, G5).

Three properties the build path depends on:

* **Resume without re-spending** (A6). Every completed cluster is appended to
  ``trace_subsystem_blueprints.jsonl`` immediately, keyed by ``cluster_id``
  plus the bundle's ``input_hash``. A restart re-reads that file and skips
  any cluster whose source has not moved.
* **A hard ceiling** checked *before* the call, so the run can never overshoot
  the figure the user authorised in the pre-flight modal.
* **Cooperative cancel** checked between clusters, after the previous cluster
  has been flushed.

Token accounting: ``LLMClient.generate`` returns ``(text, tokens)`` where
``tokens`` is prompt **plus** completion (``llm_client.py:926`` and the cloud
paths all sum both). Adding it to ``tokens_out`` would count the input twice,
so the estimated prompt size is recorded as ``tokens_in`` — the same
deterministic figure the pre-flight estimator shows — and the remainder of
the reported total becomes ``tokens_out``. Their sum is the real spend.
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from prep.core.archeology import BLUEPRINTS_FILE, TASK_SUBSYSTEM
from prep.core.archeology.bundle import (
    boundary_surface,
    cluster_edges,
    input_hash,
    neighbour_ids,
    read_files,
)
from prep.core.archeology.estimator import tokens_for_chars
from prep.core.archeology.models import ClusterDossier, dossier_from_dict, to_dict
from prep.core.archeology.prompts import (
    REQUIRED_WORKER_KEYS,
    WORKER_SYSTEM,
    missing_keys,
    render_worker_prompt,
)

logger = logging.getLogger(__name__)

WORKER_NUM_PREDICT = 16_000


class TokenCeilingExceeded(RuntimeError):
    """The next call would take the run past its authorised ceiling."""


class SubsystemWorker:
    """Runs pass 1 over a ``{cluster_id: [member paths]}`` map."""

    def __init__(
        self,
        idx_dir: Path,
        repo_root: Path,
        client_factory: Callable[[], Any],
        token_ceiling: int,
        cancel: threading.Event,
        on_progress: Optional[Callable[[str, str, int, int], None]] = None,
        task_id: str = TASK_SUBSYSTEM,
    ) -> None:
        self.idx_dir = idx_dir
        self.repo_root = repo_root
        self.client_factory = client_factory
        self.token_ceiling = token_ceiling
        self.cancel = cancel
        self.on_progress = on_progress or (lambda *_: None)
        self.task_id = task_id
        self.tokens_in = 0
        self.tokens_out = 0

    # ── checkpoint (A6) ──────────────────────────────────────────────

    def load_checkpoint(self) -> Dict[str, ClusterDossier]:
        """Last line wins per ``cluster_id`` — a retried cluster supersedes."""
        path = self.idx_dir / BLUEPRINTS_FILE
        if not path.is_file():
            return {}
        out: Dict[str, ClusterDossier] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                d = dossier_from_dict(json.loads(line))
            except (json.JSONDecodeError, TypeError):
                logger.warning("[Archeology] skipping unreadable blueprint line")
                continue
            out[d.cluster_id] = d
        return out

    def _append(self, d: ClusterDossier) -> None:
        with open(self.idx_dir / BLUEPRINTS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(to_dict(d), ensure_ascii=False) + "\n")

    # ── run ──────────────────────────────────────────────────────────

    def run(
        self,
        clusters: Dict[str, List[str]],
        edges: List[dict],
        names: Dict[str, str],
    ) -> Dict[str, ClusterDossier]:
        done = self.load_checkpoint()
        for cid in sorted(clusters):
            if self.cancel.is_set():
                logger.info("[Archeology] cancelled before %s", cid)
                break

            files = read_files(self.repo_root, clusters[cid])
            h = input_hash(files)
            prev = done.get(cid)
            if prev is not None and prev.state == "complete" and prev.input_hash == h:
                continue  # resume without re-spending

            self.on_progress(cid, "running", self.tokens_in, self.tokens_out)
            nbrs = neighbour_ids(cid, clusters, edges)
            nbr_files = read_files(self.repo_root, [p for n in nbrs for p in clusters[n]])
            prompt = render_worker_prompt(
                cluster_id=cid,
                cluster_name=names.get(cid, cid),
                files=files,
                edges=cluster_edges(clusters[cid], edges),
                boundary_surface=boundary_surface(nbr_files),
            )

            est_in = tokens_for_chars(len(prompt))
            if self.tokens_in + self.tokens_out + est_in > self.token_ceiling:
                raise TokenCeilingExceeded(
                    f"{cid}: {self.tokens_in + self.tokens_out + est_in} > {self.token_ceiling}"
                )

            client = self.client_factory()
            if client is None:
                raise RuntimeError(
                    f"no client for {self.task_id} (unconfigured or blocked by policy)"
                )
            from prep.core.prefix_gate import call_llm_with_cache, make_cache_key
            from prep.core.prompt_budget import budget_for_client
            worker_budget = budget_for_client(client, WORKER_NUM_PREDICT)
            cache_key = make_cache_key("archeology_worker", str(self.idx_dir), WORKER_SYSTEM)
            text, total = call_llm_with_cache(
                client,
                prompt,
                system=WORKER_SYSTEM,
                num_predict=worker_budget.output_reserve,
                json_mode=True,
                think=True,
                prompt_cache_key=cache_key,
            )
            out_tokens = max(0, int(total or 0) - est_in)
            self.tokens_in += est_in
            self.tokens_out += out_tokens

            d = self._parse(cid, names.get(cid, cid), text, clusters[cid], h, est_in, out_tokens)
            done[cid] = d
            self._append(d)
            self.on_progress(cid, d.state, self.tokens_in, self.tokens_out)
        return done

    def _parse(
        self, cid: str, name: str, text: str, members: List[str],
        h: str, tokens_in: int, tokens_out: int,
    ) -> ClusterDossier:
        failed = ClusterDossier(
            cid, name, state="failed", input_hash=h, member_files=members,
            tokens_in=tokens_in, tokens_out=tokens_out,
        )
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            logger.warning("[Archeology] %s: non-JSON response", cid)
            return failed
        if not isinstance(payload, dict):
            logger.warning("[Archeology] %s: response was %s, not an object", cid, type(payload).__name__)
            return failed

        gaps = missing_keys(payload, REQUIRED_WORKER_KEYS)
        if gaps:
            logger.warning("[Archeology] %s: missing keys %s", cid, gaps)
        payload.update({
            "cluster_id": cid,
            "name": payload.get("name") or name,
            "state": "failed" if gaps else "complete",
            "input_hash": h,
            "member_files": members,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
        })
        return dossier_from_dict(payload)
