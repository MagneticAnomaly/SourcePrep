"""Phase 145 v2 M1 amendment A2 — the journal mirrors a user stop.

Before: ``_cancel_group`` cancels the build slot, which fails synchronously
with "Cancelled by user". ``_on_build_transition`` wrote the live verdict
``"user_stopped"`` but then journaled the stage as ``"failed"`` (and the run
as ``failed`` until ``run_cancelled`` overwrote it), so after a daemon restart
the journal said the stage failed while live S1 had said the user stopped it.
After: both say ``"user_stopped"``.

Drives the real cancel path (``cancel_finalize`` -> ``_cancel_group`` ->
``BuildOrchestrator.cancel`` -> ``_on_build_transition``) with a real
``BuildOrchestrator`` and a real ``PipelineJournal`` on a temp DB; only the
workers and the freshness check are stubbed.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services import pipeline_journal as pj_mod
from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline.stages import STAGE_BUILD_TYPE, StageId
from prep.services.pipeline_journal import PipelineJournal
from prep.services.pipeline_orchestrator import PipelineOrchestrator


@pytest.fixture
def pipeline(tmp_path: Path, monkeypatch):
    from prep.services.pipeline.scheduler import pipeline_scheduler
    pipeline_scheduler._slots.clear()
    pipeline_scheduler._queues.clear()
    pipeline_scheduler._priority_projects.clear()
    pipeline_scheduler._swarm_window = None
    pipeline_scheduler._capacity_listeners.clear()
    pipeline_scheduler._last_broadcast_times.clear()
    pipeline_scheduler._init_embedding_slot()
    j = PipelineJournal()
    j.init(tmp_path / "journal.db")
    monkeypatch.setattr(pj_mod, "journal", j)
    project = SimpleNamespace(id="proj-m1-stop", path=str(tmp_path), mode="embedded", config={})
    with patch(
        "prep.services.project_helpers.get_project_activity_status", return_value="active",
    ), patch(
        "prep.services.project_helpers.require_project", return_value=project,
    ):
        po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield po, project, j
        po._runs.clear()
        po._incremental_runs.clear()
        po._explicit_runs.clear()
        po._force_from_start_runs.clear()
        pipeline_scheduler._slots.clear()
        pipeline_scheduler._queues.clear()
        pipeline_scheduler._priority_projects.clear()
    j.close()


def _blocking_on(stage_value: str, started: threading.Event, release: threading.Event):
    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value == stage_value:
                started.set()
                release.wait(timeout=10)
            return {"ok": True}
        return worker
    return worker_factory


def _wait_phase(po, pid, group, phases, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        g = po.status(pid).get(group)
        if g and g["phase"] in phases:
            return g
        time.sleep(0.05)
    raise AssertionError(f"{group} never reached {phases}: {po.status(pid)}")


def _cancel_mid_rules(po, project):
    """Run finalize, cancel it while the rules worker is running, and return
    the settled finalize status."""
    started = threading.Event()
    release = threading.Event()
    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=_blocking_on("rules", started, release),
    ), patch(
        "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
        return_value=(False, ""),
    ):
        assert po.run_finalize(project.id)
        assert started.wait(timeout=5), "rules worker never started"
        try:
            assert po.cancel_finalize(project.id)
        finally:
            release.set()
        fin = _wait_phase(po, project.id, "finalize", ("cancelled",))
        # Let the released worker thread exit before teardown.
        slot = po._orchestrator.status(project.id, STAGE_BUILD_TYPE[StageId.RULES])
        if slot.thread is not None:
            slot.thread.join(timeout=5)
    return fin


def test_user_cancel_mid_stage_journals_user_stopped(pipeline):
    po, project, j = pipeline
    fin = _cancel_mid_rules(po, project)

    assert fin["stage_results"] == {"atlas": "completed", "rules": "user_stopped"}

    run_id = po._runs[(project.id, "finalize")].journal_run_id
    assert run_id
    entry = j.get_run(run_id)
    assert entry is not None
    assert entry.status == "cancelled"
    assert entry.stage_results == {"atlas": "completed", "rules": "user_stopped"}


def test_user_stopped_is_written_while_cancelling(pipeline, monkeypatch):
    """The verdict lands while the machine is CANCELLING, not after it is
    CANCELLED: ``_cancel_group`` fires CANCEL, ``BuildOrchestrator.cancel``
    notifies ``_on_build_transition`` synchronously, and STAGE_STOPPED moves
    the machine to CANCELLED only afterwards (state_machine.py known gaps;
    REFERENCE §1.1, §6.2; M1 Task 9 review fix)."""
    po, project, j = pipeline
    seen: list[tuple[str, str | None]] = []
    journal_stage_stopped = po._journal_stage_stopped

    def spy(run, stage):
        seen.append((run.state.value, run.stage_results.get(stage.value)))
        journal_stage_stopped(run, stage)

    monkeypatch.setattr(po, "_journal_stage_stopped", spy)
    fin = _cancel_mid_rules(po, project)

    assert seen == [("cancelling", "user_stopped")]
    assert fin["phase"] == "cancelled"


def test_failure_that_lands_while_cancelling_is_the_stop(pipeline, monkeypatch):
    """A worker can fail for real between ``_cancel_group``'s CANCEL and its
    slot cancel. Its error carries no user-stop marker, and (CANCELLING,
    STAGE_FAILED) has no rule, so before the fix S1 recorded no verdict
    while the journal said "failed", served as "user_stopped" after a
    restart (A2). Only a user cancel reaches CANCELLING, so it is the stop
    in both (Phase 145 M1 review)."""
    po, project, j = pipeline
    started = threading.Event()
    release = threading.Event()

    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value == "rules":
                started.set()
                release.wait(timeout=10)
                raise RuntimeError("rules worker crashed")
            return {"ok": True}
        return worker

    real_cancel = po._orchestrator.cancel

    def cancel_after_the_failure(project_id, build_type):
        # The worker fails, and _on_build_transition runs on its thread,
        # before the slot cancel that would have marked it "Cancelled by user".
        release.set()
        slot = po._orchestrator.status(project_id, build_type)
        if slot.thread is not None:
            slot.thread.join(timeout=5)
        return real_cancel(project_id, build_type)

    monkeypatch.setattr(po._orchestrator, "cancel", cancel_after_the_failure)
    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=worker_factory,
    ), patch(
        "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
        return_value=(False, ""),
    ):
        assert po.run_finalize(project.id)
        assert started.wait(timeout=5), "rules worker never started"
        assert po.cancel_finalize(project.id)
        fin = _wait_phase(po, project.id, "finalize", ("cancelled",))

    assert "rules worker crashed" in (
        po._orchestrator.status(project.id, STAGE_BUILD_TYPE[StageId.RULES]).error or ""
    )
    assert fin["stage_results"] == {"atlas": "completed", "rules": "user_stopped"}
    assert fin["stage_errors"] == {}
    entry = j.get_run(po._runs[(project.id, "finalize")].journal_run_id)
    assert entry.status == "cancelled"
    assert entry.stage_results == {"atlas": "completed", "rules": "user_stopped"}
