"""Phase 145 v2 M1 (review) — a resumed hydrated run is journaled.

Restart hydration builds a PAUSED state machine with no journal row
(``hydrate_paused_runs_from_disk``), and ``resume_paused`` opened none, so
every ``_journal_*`` helper returned early for the resumed run. After a
later restart, last_runs served the group's previous journal row: a deep
run that failed at group_reasoning kept rendering 'error' over a stage the
resumed run had completed.

Real BuildOrchestrator, real PipelineJournal on a temp DB and the real
hydration code; only workers, freshness, project lookup and deep's
post-flight CodeIndex build are stubbed.
"""
from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.api.routers.pipeline import _journal_last_runs
from prep.services import pipeline_journal as pj_mod
from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline import recovery as recovery_mod
from prep.services.pipeline.recovery import RecoveryManager
from prep.services.pipeline.stages import DEEP_ENRICHMENT_STAGES, FAST_SYNC_STAGES
from prep.services.pipeline_journal import PipelineJournal
from prep.services.pipeline_orchestrator import PipelineOrchestrator

DEEP = [s.value for s in DEEP_ENRICHMENT_STAGES]
PID = "proj-m1-resume-journal"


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
    idx_dir = tmp_path / ".sourceprep"
    idx_dir.mkdir()
    monkeypatch.setattr(recovery_mod, "_resolve_idx_dir", lambda pid: idx_dir)
    project = SimpleNamespace(id=PID, path=str(tmp_path), mode="embedded", config={})
    registry = SimpleNamespace(list_projects=lambda: [project])
    with patch(
        "prep.services.project_helpers.get_project_activity_status", return_value="active",
    ), patch(
        "prep.services.project_helpers.require_project", return_value=project,
    ), patch(
        "prep.services.project_helpers.get_registry", return_value=registry,
    ), patch(
        "prep.services.auto_run.is_project_locked", return_value=False,
    ), patch.object(
        # Deep's post-flight starts a real CodeIndex build in a thread, which
        # swaps idx_dir mid-test and drops the files the test wrote.
        PipelineOrchestrator, "_trigger_code_index_build", lambda self, pid, pfl=None: None,
    ):
        po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield po, j, idx_dir
        po._runs.clear()
        po._incremental_runs.clear()
        po._explicit_runs.clear()
        po._force_from_start_runs.clear()
        po._run_metadata.clear()
        pipeline_scheduler._slots.clear()
        pipeline_scheduler._queues.clear()
        pipeline_scheduler._priority_projects.clear()
    j.close()


def _hydrate(po: PipelineOrchestrator, deep_resume: int) -> None:
    """The restart path, with the resume detector stubbed."""
    def detect(pid, stages, skip_mtime):
        return len(FAST_SYNC_STAGES) if list(stages) == list(FAST_SYNC_STAGES) else deep_resume

    def register(pid, group, sm):
        po._runs[(pid, group)] = sm

    RecoveryManager.hydrate_paused_runs_from_disk(
        detect_resume_fn=detect,
        register_run_fn=register,
        is_run_active_fn=lambda pid: False,
        default_guard=po._default_guard,
    )


def _no_freshness_skip(pid, stage, inc, pfl=None):
    return (False, "")


def _ok_workers(project_id, stage):
    # A real success return carries _stage_timing, so the stage's manifest
    # gets finished_at. Without it a completed stage with no output carries
    # the legacy worker-skip signature and last_runs serves it as skipped.
    def worker(slot, progress_cb):
        return {"ok": True, "_stage_timing": {"started_at": time.time(), "elapsed": 0.0}}
    return worker


def test_resumed_hydrated_run_journals_its_verdicts(pipeline):
    po, j, idx_dir = pipeline
    # Catalogue output, so the knowledge stages had something to embed: an
    # empty knowledge build's legacy "completed" is served as skipped.
    (idx_dir / "trace_augmented.jsonl").write_text('{"node_id": "n1"}\n', encoding="utf-8")
    # The run before the restart failed at group_reasoning.
    old = j.start_run(PID, "deep_enrichment", DEEP)
    j.stage_completed(old, "enrichment")
    j.stage_failed(old, "group_reasoning", "boom")

    _hydrate(po, deep_resume=1)
    deep = po._runs[(PID, "deep_enrichment")]
    assert deep.is_paused
    assert deep.journal_run_id is None
    assert deep.stage_results == {"enrichment": "completed"}

    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=_ok_workers,
    ), patch(
        "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
        side_effect=_no_freshness_skip,
    ):
        assert po.resume_paused(PID, "deep_enrichment")
        # The completed deep run continues into finalize; wait for both
        # inside the patches so no real worker runs.
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            status = po.status(PID)
            if all(
                (status.get(g) or {}).get("phase") in ("completed", "failed")
                for g in ("deep_enrichment", "finalize")
            ):
                break
            time.sleep(0.1)
        else:
            raise AssertionError(f"resume never settled: {po.status(PID)}")

    assert status["deep_enrichment"]["phase"] == "completed"
    run_id = deep.journal_run_id
    assert run_id is not None and run_id != old
    entry = j.get_run(run_id)
    assert entry.status == "completed"
    assert entry.stage_results == dict.fromkeys(DEEP, "completed")
    assert j.get_latest_run(PID, "deep_enrichment").run_id == run_id

    # After the next restart no live run exists: last_runs serves the
    # resumed run, not the failure before it.
    last = _journal_last_runs(PID, {}, barrier_active=False, idx_dir=idx_dir)
    assert last["deep_enrichment"]["run_id"] == run_id
    assert last["deep_enrichment"]["stage_results"] == dict.fromkeys(DEEP, "completed")


def test_resume_keeps_a_run_that_already_has_a_journal_row(pipeline):
    """A run paused by the user in this daemon has its row; Resume keeps it."""
    po, j, _ = pipeline
    _hydrate(po, deep_resume=2)
    deep = po._runs[(PID, "deep_enrichment")]
    deep.journal_run_id = j.start_run(PID, "deep_enrichment", DEEP)
    before = deep.journal_run_id
    with patch.object(po, "_advance_pipeline", lambda run: None):
        assert po.resume_paused(PID, "deep_enrichment")
    assert deep.journal_run_id == before


def test_resume_journals_each_prior_stage_verdict_as_recorded(pipeline):
    po, j, _ = pipeline
    _hydrate(po, deep_resume=3)
    deep = po._runs[(PID, "deep_enrichment")]
    deep.stage_results["group_reasoning"] = "skipped"
    deep.stage_results["clustering"] = "restored_from_backup"
    with patch.object(po, "_advance_pipeline", lambda run: None):
        assert po.resume_paused(PID, "deep_enrichment")
    entry = j.get_run(deep.journal_run_id)
    assert entry.status == "running"
    assert entry.stage_results == {
        "enrichment": "completed",
        "group_reasoning": "skipped",
        "clustering": "restored_from_backup",
    }
