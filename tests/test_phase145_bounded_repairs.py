"""Bounded drain and rebuild regressions from the Phase 145 handoff."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from prep.services.build_orchestrator import BuildOrchestrator, BuildPhase
from prep.services.pipeline.orchestrator import PipelineOrchestrator
from prep.services.pipeline.recovery import write_reset_barrier
from prep.services.pipeline.stages import StageId
from prep.services.pipeline.state_machine import PipelineGroupStateMachine, PipelineState


@pytest.fixture
def orchestrator():
    po = PipelineOrchestrator(BuildOrchestrator())
    yield po
    po._stop_drain_timer()
    po._runs.clear()


def test_drain_timeout_cancels_without_revert_and_sweeps(orchestrator):
    calls = []
    orchestrator.cancel_live_runs = lambda pid, *, revert: calls.append((pid, revert)) or True
    timer = MagicMock()
    timer.daemon = False
    with patch("prep.services.pipeline.orchestrator.pipeline_scheduler.check_drain_timeouts", return_value=["p1"]), patch(
        "prep.services.pipeline.orchestrator.pipeline_scheduler.sweep_stale_holds", return_value=[],
    ) as sweep, patch("prep.services.pipeline.orchestrator.threading.Timer", return_value=timer) as timer_type:
        orchestrator._start_drain_timer()
        _check = timer_type.call_args.args[1]
        _check()
    assert calls == [("p1", False)]
    sweep.assert_called_once()


def test_drain_timeout_continues_after_cancel_failure(orchestrator):
    calls = []
    def cancel(pid, *, revert):
        calls.append(pid)
        if pid == "p1":
            raise RuntimeError("cannot cancel")
    orchestrator.cancel_live_runs = cancel
    timer = MagicMock()
    with patch("prep.services.pipeline.orchestrator.pipeline_scheduler.check_drain_timeouts", return_value=["p1", "p2"]), patch(
        "prep.services.pipeline.orchestrator.pipeline_scheduler.sweep_stale_holds", return_value=[],
    ) as sweep, patch("prep.services.pipeline.orchestrator.threading.Timer", return_value=timer) as timer_type:
        orchestrator._start_drain_timer()
        timer_type.call_args.args[1]()
    assert calls == ["p1", "p2"]
    sweep.assert_called_once()


def test_solo_regenerate_cancel_does_not_revert(orchestrator):
    run = PipelineGroupStateMachine("p", "atlas", ["atlas"], rebuild=True)
    run.transition(__import__("prep.services.pipeline.state_machine", fromlist=["Event"]).Event.START)
    orchestrator._runs[("p", "atlas")] = run
    orchestrator._force_from_start_runs.add("p")
    with patch.object(orchestrator, "_rebuild_barrier_up", return_value=True), patch.object(
        orchestrator, "_revert_rebuild_to_backup",
    ) as revert:
        assert orchestrator._cancel_group("p", "atlas") is True
    assert run.state == PipelineState.CANCELLED
    revert.assert_not_called()


def test_forced_group_cancel_without_barrier_does_not_revert(orchestrator):
    run = PipelineGroupStateMachine("p", "fast_sync", ["structural"], rebuild=True)
    run.transition(__import__("prep.services.pipeline.state_machine", fromlist=["Event"]).Event.START)
    orchestrator._runs[("p", "fast_sync")] = run
    orchestrator._force_from_start_runs.add("p")
    with patch.object(orchestrator, "_rebuild_barrier_up", return_value=False), patch.object(
        orchestrator, "_revert_rebuild_to_backup",
    ) as revert:
        assert orchestrator._cancel_group("p", "fast_sync") is True
    revert.assert_not_called()


def test_initial_dispatch_failure_closes_run_and_journal(orchestrator, tmp_path):
    journal = MagicMock()
    orchestrator._force_from_start_runs.add("p")
    with patch("prep.services.project_helpers.get_project_activity_status", return_value="active"), patch(
        "prep.services.pipeline.orchestrator.PipelineOrchestrator._advance_pipeline",
        side_effect=RuntimeError("slot unavailable"),
    ), patch("prep.services.pipeline_journal.journal", journal), patch(
        "prep.services.pipeline.recovery.write_reset_barrier", return_value=True,
    ), patch("prep.services.pipeline.recovery.read_reset_barrier", return_value={"reason": "rebuild"}):
        journal.start_run.return_value = "run-1"
        assert orchestrator.run_fast_sync("p", force_from_start=True) is False
    run = orchestrator._runs[("p", "fast_sync")]
    assert run.state == PipelineState.FAILED
    journal.stage_failed.assert_called_once_with("run-1", "structural", "Failed to start stage: slot unavailable")
    assert "p" not in orchestrator._force_from_start_runs


def test_resume_dispatch_failure_closes_run_and_journal(orchestrator):
    run = PipelineGroupStateMachine("p", "deep_enrichment", ["enrichment"], rebuild=True)
    run.transition(__import__("prep.services.pipeline.state_machine", fromlist=["Event"]).Event.START)
    run.transition(__import__("prep.services.pipeline.state_machine", fromlist=["Event"]).Event.PAUSE)
    run.transition(__import__("prep.services.pipeline.state_machine", fromlist=["Event"]).Event.STAGE_FLUSHED)
    run.journal_run_id = "run-1"
    orchestrator._runs[("p", "deep_enrichment")] = run
    journal = MagicMock()
    with patch("prep.services.pipeline.orchestrator.PipelineOrchestrator._locality_gate_blocks", return_value=False), patch(
        "prep.services.pipeline.orchestrator.PipelineOrchestrator._advance_pipeline",
        side_effect=RuntimeError("slot unavailable"),
    ), patch("prep.services.pipeline_journal.journal", journal):
        assert orchestrator.resume_paused("p", "deep_enrichment") is False
    assert run.state == PipelineState.FAILED
    journal.stage_failed.assert_called_once_with("run-1", "enrichment", "Failed to resume stage: slot unavailable")
