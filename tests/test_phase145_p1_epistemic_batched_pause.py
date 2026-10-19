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
