"""Phase 145 v2 M1 Task 1 — a worker failure leaves stage_results canonical.

Before: orchestrator.py:3069 overwrote stage_results[stage] with
f"failed: {slot.error}", so live S1 and the journal disagreed on
vocabulary (EVIDENCE E11). After: the value stays "failed" and the
detail is in stage_errors, and the journal records the real failure as
"failed" (the non-user-stop side of the A2 split).
"""
from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services import pipeline_journal as pj_mod
from prep.services.build_orchestrator import BuildOrchestrator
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
    # A journal of our own: the module singleton may be left open on another
    # test's tmp DB.
    j = PipelineJournal()
    j.init(tmp_path / "journal.db")
    monkeypatch.setattr(pj_mod, "journal", j)
    project = SimpleNamespace(id="proj-m1-errors", path=str(tmp_path), mode="embedded", config={})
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


def _failing_on(stage_value: str):
    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value == stage_value:
                raise RuntimeError("boom")
            return {"ok": True}
        return worker
    return worker_factory


def _wait_settled(po, pid, group, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        g = po.status(pid).get(group)
        if g and g["phase"] in ("completed", "failed"):
            return g
        time.sleep(0.05)
    raise AssertionError(f"{group} never settled: {po.status(pid)}")


def test_worker_failure_keeps_failed_canonical_and_records_detail(pipeline):
    po, project, j = pipeline
    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=_failing_on("rules"),
    ), patch(
        "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
        return_value=(False, ""),
    ):
        po.run_finalize(project.id)
        fin = _wait_settled(po, project.id, "finalize")

    assert fin["phase"] == "failed"
    assert fin["stage_results"]["atlas"] == "completed"
    assert fin["stage_results"]["rules"] == "failed"
    assert "boom" in fin["stage_errors"]["rules"]

    run_id = po._runs[(project.id, "finalize")].journal_run_id
    assert run_id
    entry = j.get_run(run_id)
    assert entry is not None
    assert entry.status == "failed"
    assert entry.stage_results["rules"] == "failed"
