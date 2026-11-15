"""Phase 145 P1 review — a pause in the last batched tier must not read as
a finished enrichment stage.

P1 treats a worker that returns normally while its run is PAUSING as one
that finished its stage: the orchestrator records "completed" and moves on,
and Resume skips the stage. The batched epistemic path (BYOK batch
profiles) stops a tier's batch loop on the token and returns normally; its
next cancel check is at the top of the following tier, so when the pause
lands in the last tier there is none, and ``run()`` returned a partial
stage as done. Before P1 the stage was re-dispatched and finished.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from prep.core.batch_profiles import BatchProfile, BatchProfileName
from prep.core.epistemic_enrichment import EpistemicEnricher
from prep.services.cancellation import CancellationToken, PipelinePausedError

NODES = [{"id": f"file:{i}.py", "kind": "file", "file_path": f"{i}.py"} for i in range(4)]


def _batched_enricher(tmp_path: Path, monkeypatch, pause_in_tier) -> tuple[EpistemicEnricher, list]:
    """An enricher on the batched path over ``NODES`` (no edges, so one
    tier). ``pause_in_tier(token)`` runs inside the tier's batch loop,
    which then stops early with half the tier done, as the real loop does
    after a batch once the token is paused."""
    enr = EpistemicEnricher(
        MagicMock(), tmp_path, tmp_path / "idx",
        batch_profile=BatchProfile(name=BatchProfileName.STANDARD, output_class="test"),
    )
    writes: list = []
    monkeypatch.setattr(enr, "load_trace_nodes", lambda: list(NODES))
    monkeypatch.setattr(enr, "load_trace_edges", lambda: [])
    monkeypatch.setattr(enr, "load_augmentations", lambda: {})
    monkeypatch.setattr(enr, "load_existing", lambda: {})
    monkeypatch.setattr(enr, "_get_file_excerpt", lambda fp, max_lines=1: "x = 1")
    monkeypatch.setattr(enr, "_needs_enrichment", lambda n, existing, aug: True)
    monkeypatch.setattr(enr, "_write_epistemic", lambda entries: writes.append(dict(entries)))

    def tier_batched(tier, *args, cancel_token=None, **kwargs):
        pause_in_tier(cancel_token)
        return len(tier) // 2, 0

    monkeypatch.setattr(enr, "_enrich_tier_batched", tier_batched)
    return enr, writes


def test_a_pause_in_the_last_batched_tier_raises_instead_of_returning(tmp_path, monkeypatch):
    token = CancellationToken()
    enr, writes = _batched_enricher(tmp_path, monkeypatch, lambda t: t.pause())

    with pytest.raises(PipelinePausedError):
        enr.run(cancel_token=token)
    assert writes, "the partial results were not flushed before the pause"


def test_an_unpaused_batched_run_returns(tmp_path, monkeypatch):
    token = CancellationToken()
    enr, _ = _batched_enricher(tmp_path, monkeypatch, lambda t: None)

    stats = enr.run(cancel_token=token)
    assert stats["paused"] is False
    assert stats["enriched_this_run"] == len(NODES) // 2


def test_a_pause_after_the_last_tier_finished_returns(tmp_path, monkeypatch):
    """P1 review, second round: the check after the tier loop raised on any
    set token, even when the last tier had finished every node (the pause
    landed during or after its final batch). The stage was then recorded
    PAUSED at enrichment, and an incremental Resume re-enriched every
    modified file. A finished tier stopped nothing: the stage returns."""
    token = CancellationToken()
    enr, _ = _batched_enricher(tmp_path, monkeypatch, lambda t: None)

    def tier_batched(tier, *args, cancel_token=None, **kwargs):
        cancel_token.pause()  # lands as the tier's final batch returns
        return len(tier), 0

    monkeypatch.setattr(enr, "_enrich_tier_batched", tier_batched)
    stats = enr.run(cancel_token=token)
    assert stats["enriched_this_run"] == len(NODES)


class _SlowLLM:
    """A cloud-like client: each batch takes ``delay`` seconds."""

    provider = "openai"
    model = "test-model"

    def __init__(self, delay: float) -> None:
        self.delay = delay
        self.calls: list[str] = []
        self._lock = threading.Lock()

    def generate(self, prompt, **kwargs):
        nid = next(n["id"] for n in CONCURRENT_NODES if n["file_path"] in prompt)
        with self._lock:
            self.calls.append(nid)
        time.sleep(self.delay)
        return json.dumps([{
            "extended_summary": f"summary of {nid}",
            "domain_tags": [],
            "architecture_layer": "unknown",
            "epistemic_confidence": 0.5,
        }]), 10


CONCURRENT_NODES = [
    {"id": f"file:mod{i}.py", "kind": "file", "file_path": f"pkg/mod{i}.py", "language": "python"}
    for i in range(8)
]


def test_a_pause_in_a_concurrent_tier_stops_dispatch_and_keeps_inflight_results(
    tmp_path, monkeypatch,
):
    """P1 review, second round: with concurrency > 1 (the cloud batch path)
    the cancel ``break`` closed the result generator inside its
    ``with ThreadPoolExecutor``, whose ``shutdown(wait=True)`` then ran every
    submitted batch and threw the results away: the pause spent the tier's
    remaining LLM calls, overran the 30 s flush window and lost the work.
    Batches not yet started are cancelled now, and those in flight are
    kept."""
    import prep.core.batch_profiles as batch_profiles

    monkeypatch.setattr(batch_profiles, "get_batch_concurrency", lambda *a, **k: 2)
    llm = _SlowLLM(delay=0.3)
    enr = EpistemicEnricher(
        llm, tmp_path, tmp_path / "idx",
        batch_profile=BatchProfile(name=BatchProfileName.STANDARD, output_class="test"),
    )
    monkeypatch.setattr(enr, "_get_file_excerpt", lambda fp, max_lines=1: "x = 1")
    monkeypatch.setattr(enr, "_write_epistemic", lambda entries: None)
    monkeypatch.setattr(enr, "_hold_paused", lambda: False)

    token = CancellationToken()
    timer = threading.Timer(0.35, token.pause)  # while batches 3 and 4 run
    enriched: dict = {}
    timer.start()
    try:
        done, failed = enr._enrich_tier_batched(
            list(CONCURRENT_NODES), [], {n["id"]: n for n in CONCURRENT_NODES}, {}, enriched,
            code_batch_size=1, doc_batch_size=1, cancel_token=token,
        )
    finally:
        timer.cancel()

    assert token.is_cancelled
    assert len(llm.calls) <= 4, f"the pause did not stop dispatch: {len(llm.calls)} LLM calls"
    # Every batch whose LLM call ran is kept, the ones in flight included.
    assert set(enriched) == set(llm.calls)
    assert (done, failed) == (len(llm.calls), 0)
