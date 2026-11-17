"""M3c Gate 1: a soft-hold pauses without failing or completing a stage."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services import pipeline_journal as journal_module
from prep.services.build_orchestrator import BuildOrchestrator, BuildType
from prep.services.pipeline.holds import HoldPausedError
from prep.services.pipeline.orchestrator import PipelineOrchestrator
from prep.services.pipeline.recovery import RecoveryManager
from prep.services.pipeline.scheduler import pipeline_scheduler
from prep.services.pipeline.stages import StageId
from prep.services.pipeline.state_machine import PipelineGroupStateMachine, PipelineState
from prep.services.pipeline.workers import WorkerFactory
from prep.services.pipeline_journal import PipelineJournal


@pytest.fixture
def pipeline(tmp_path: Path, monkeypatch):
    scheduler = pipeline_scheduler
    scheduler._slots.clear()
    scheduler._queues.clear()
    scheduler._holds.clear()
    scheduler._priority_projects.clear()
    scheduler._swarm_window = None
    scheduler._capacity_listeners.clear()
    scheduler._last_broadcast_times.clear()
    scheduler._init_embedding_slot()
    scheduler.configure_node("cloud:stage", 4)
    scheduler.configure_node("cloud:coordinator", 4)
    journal = PipelineJournal()
    journal.init(tmp_path / "journal.db")
    monkeypatch.setattr(journal_module, "journal", journal)
    monkeypatch.setattr(
        "prep.services.pipeline.orchestrator.PipelineOrchestrator._resolve_node_for_stage",
        lambda self, pid, stage: "cloud:stage",
    )
    monkeypatch.setattr(
        "prep.services.pipeline.orchestrator.PipelineOrchestrator._resolve_model_for_stage",
        lambda self, pid, stage: (None, None),
    )
    monkeypatch.setattr(
        "prep.services.pipeline.orchestrator.PipelineOrchestrator._locality_gate_blocks",
        lambda self, pid, group: False,
    )
    project = SimpleNamespace(id="proj-m3c", path=str(tmp_path), mode="embedded", config={})
    with patch("prep.services.project_helpers.get_project_activity_status", return_value="active"), patch(
        "prep.services.project_helpers.require_project", return_value=project,
    ):
        orchestrator = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield orchestrator, journal
        for slot in orchestrator._orchestrator.all_slots():
            if slot.thread:
                slot.thread.join(timeout=5)
        orchestrator._runs.clear()
        scheduler._slots.clear()
        scheduler._queues.clear()
        scheduler._holds.clear()
        scheduler._priority_projects.clear()
        scheduler._swarm_window = None
    journal.close()


def _paused_run(po: PipelineOrchestrator) -> PipelineGroupStateMachine:
    run = PipelineGroupStateMachine("proj-m3c", "deep_enrichment", [StageId.ENRICHMENT.value])
    run.transition(__import__("prep.services.pipeline.state_machine", fromlist=["Event"]).Event.START)
    run.journal_run_id = journal_module.journal.start_run(
        run.project_id, run.group, list(run.stages),
    )
    po._runs[(run.project_id, run.group)] = run
    return run


def test_held_stage_does_not_wipe_or_dispatch(pipeline, monkeypatch):
    po, _journal = pipeline
    run = _paused_run(po)
    run.pause_origin = "soft_hold"
    pipeline_scheduler.set_hold(run.project_id, "cloud:stage", reason="manual", set_by_project="test")
    wiped = []
    monkeypatch.setattr(po, "_wipe_stage_files_for_rebuild", lambda *args, **kwargs: wiped.append(args))
    po._force_from_start_runs.add(run.project_id)
    po._advance_pipeline(run)
    assert run.state == PipelineState.QUEUED
    assert run.current_stage == StageId.ENRICHMENT.value
    assert wiped == []
    assert not po._orchestrator.is_active(run.project_id, BuildType.EPISTEMIC)
    pipeline_scheduler.clear_hold(run.project_id, "cloud:stage")
    with patch.object(WorkerFactory, "create_worker", return_value=lambda slot, cb: {"ok": True}):
        assert po.resume_paused(run.project_id, run.group) is True


def test_hold_result_is_pause_not_failure_or_completion(pipeline):
    po, journal = pipeline
    run = _paused_run(po)
    started = threading.Event()
    finished = threading.Event()

    def worker(slot, progress):
        started.set()
        return {"paused": True, "pause_info": {"project_id": run.project_id, "endpoint_id": "cloud:stage"}}

    with patch.object(WorkerFactory, "create_worker", return_value=worker):
        po._advance_pipeline(run)
        assert started.wait(timeout=2)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and run.state != PipelineState.PAUSED:
            time.sleep(0.02)
    finished.set()
    slot = po._orchestrator.snapshot(run.project_id, BuildType.EPISTEMIC)
    if slot is not None and slot.thread is not None:
        slot.thread.join(timeout=5)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and journal.get_run(run.journal_run_id).status != "paused":
        time.sleep(0.02)
    assert run.state == PipelineState.PAUSED
    assert run.stage_results == {}
    assert run.pause_origin == "soft_hold"
    assert run.pause_info["endpoint_id"] == "cloud:stage"
    entry = journal.get_run(run.journal_run_id)
    assert entry.status == "paused"
    assert entry.stage_results == {}
    marker = RecoveryManager.read_user_pause_marker(run.project_id, run.group)
    assert marker is not None
    assert marker["origin"] == "soft_hold"
    assert marker["pause_info"]["endpoint_id"] == "cloud:stage"


def test_hold_pause_does_not_resume_another_project(pipeline):
    po, _journal = pipeline
    other = PipelineGroupStateMachine("other", "deep_enrichment", [StageId.ENRICHMENT.value])
    other.transition(__import__("prep.services.pipeline.state_machine", fromlist=["Event"]).Event.START)
    other.transition(__import__("prep.services.pipeline.state_machine", fromlist=["Event"]).Event.ENQUEUE)
    po._runs[("other", "deep_enrichment")] = other
    pipeline_scheduler.enqueue("other", StageId.ENRICHMENT, "cloud:stage")
    run = _paused_run(po)
    assert pipeline_scheduler.acquire(run.project_id, StageId.ENRICHMENT, "cloud:stage") is True
    run._current_node_id = "cloud:stage"
    with patch.object(WorkerFactory, "create_worker", return_value=lambda slot, cb: {"paused": True, "pause_info": {"project_id": run.project_id, "endpoint_id": "cloud:stage"}}):
        po._advance_pipeline(run)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and run.state != PipelineState.PAUSED:
        time.sleep(0.02)
    assert run.state == PipelineState.PAUSED
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and other.state != PipelineState.COMPLETED:
        time.sleep(0.02)
    assert other.state == PipelineState.COMPLETED
    assert other.stage_results.get(StageId.ENRICHMENT.value) in ("completed", "skipped")
    assert pipeline_scheduler.dequeue_next("cloud:stage") is None


def test_resume_while_hold_remains_preserves_pause(pipeline):
    po, _journal = pipeline
    run = _paused_run(po)
    with patch.object(WorkerFactory, "create_worker", return_value=lambda slot, cb: {"paused": True, "pause_info": {"project_id": run.project_id, "endpoint_id": "cloud:stage"}}):
        po._advance_pipeline(run)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and run.state != PipelineState.PAUSED:
        time.sleep(0.02)
    assert run.state == PipelineState.PAUSED
    pipeline_scheduler.set_hold(run.project_id, "cloud:stage", reason="manual", set_by_project="test")
    assert po.resume_paused(run.project_id, run.group) is False
    assert run.state == PipelineState.PAUSED
    assert RecoveryManager.read_user_pause_marker(run.project_id, run.group)["origin"] == "soft_hold"


def test_hold_cancel_race_keeps_cancel_winner(pipeline):
    po, journal = pipeline
    run = _paused_run(po)
    run.pause_origin = "soft_hold"
    with patch.object(WorkerFactory, "create_worker", return_value=lambda slot, cb: {"paused": True, "pause_info": {"project_id": run.project_id, "endpoint_id": "cloud:stage"}}):
        po._advance_pipeline(run)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and run.state != PipelineState.PAUSED:
        time.sleep(0.02)
    assert run.state == PipelineState.PAUSED
    assert po.cancel_deep_enrichment(run.project_id) is True
    assert run.state == PipelineState.CANCELLED
    assert journal.get_run(run.journal_run_id).status == "cancelled"
    assert RecoveryManager.read_user_pause_marker(run.project_id, run.group) is None

def test_coordinator_hold_blocks_stage(pipeline, monkeypatch):
    po, _journal = pipeline
    run = _paused_run(po)
    monkeypatch.setattr(po, "_resolve_model_for_stage", lambda pid, stage: ("cloud", "swarm"))
    monkeypatch.setattr("prep.services.pipeline.scheduler.is_swarm_active_for_stage", lambda *args: True)
    client = SimpleNamespace(_resolve_scheduler_node_id=lambda: "cloud:coordinator")
    monkeypatch.setattr("prep.server._get_llm_client_for_slot", lambda slot: client)
    pipeline_scheduler.set_hold(run.project_id, "cloud:coordinator", reason="manual", set_by_project="test")
    with patch("prep.services.pipeline.scheduler.SWARM_CAPABLE_STAGES", frozenset()):
        po._advance_pipeline(run)
    assert run.state == PipelineState.RUNNING
    assert run.current_stage == StageId.ENRICHMENT.value
    assert not po._orchestrator.is_active(run.project_id, BuildType.EPISTEMIC)
    assert po.pause_deep_enrichment(run.project_id) is True
    assert run.state == PipelineState.PAUSED


def test_queued_hold_resume_removes_only_its_queue_entry(pipeline):
    po, _journal = pipeline
    other = PipelineGroupStateMachine("other", "deep_enrichment", [StageId.ENRICHMENT.value])
    pipeline_scheduler.enqueue(other.project_id, StageId.ENRICHMENT, "cloud:stage")
    run = _paused_run(po)
    run.pause_origin = "soft_hold"
    pipeline_scheduler.set_hold(run.project_id, "cloud:stage", reason="manual", set_by_project="test")
    po._advance_pipeline(run)
    pipeline_scheduler.enqueue(run.project_id, StageId.ENRICHMENT, "cloud:stage")
    pipeline_scheduler.clear_hold(run.project_id, "cloud:stage")
    with patch.object(WorkerFactory, "create_worker", return_value=lambda slot, cb: {"ok": True}):
        assert po.resume_paused(run.project_id, run.group) is True
    assert pipeline_scheduler.dequeue_next("cloud:stage") is not None


def test_user_pause_is_not_converted_to_hold_pause(pipeline):
    po, _journal = pipeline
    run = _paused_run(po)
    run.pause_origin = "user"
    pipeline_scheduler.set_hold(run.project_id, "cloud:stage", reason="manual", set_by_project="test")
    po._advance_pipeline(run)
    assert run.state == PipelineState.RUNNING
    assert run.pause_origin == "user"
    assert run.queued_by_hold is False
    assert po.pause_deep_enrichment(run.project_id) is True
    assert run.pause_origin == "user"
    pipeline_scheduler.clear_hold(run.project_id, "cloud:stage")
    with patch.object(WorkerFactory, "create_worker", return_value=lambda slot, cb: {"ok": True}):
        assert po.resume_paused(run.project_id, run.group) is True


def test_hold_pause_survives_hydration(pipeline, tmp_path, monkeypatch):
    po, _journal = pipeline
    run = _paused_run(po)
    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    monkeypatch.setattr("prep.services.pipeline.recovery._resolve_idx_dir", lambda pid: idx_dir)
    RecoveryManager.write_user_pause_marker(
        run.project_id, run.group, run.current_stage,
        origin="soft_hold", run_id=run.journal_run_id, pause_info={"endpoint_id": "cloud:stage"},
    )
    registry = SimpleNamespace(list_projects=lambda: [SimpleNamespace(id=run.project_id)])
    monkeypatch.setattr("prep.services.project_helpers.get_registry", lambda: registry)
    monkeypatch.setattr("prep.services.settings_store.settings", SimpleNamespace(get=lambda key: {}))
    registered = []
    RecoveryManager.hydrate_paused_runs_from_disk(
        detect_resume_fn=lambda pid, stages, skip: 0,
        register_run_fn=lambda pid, group, sm: registered.append(sm),
        is_run_active_fn=lambda pid: False,
        default_guard=po._default_guard,
    )
    assert len(registered) == 1
    assert registered[0].pause_origin == "soft_hold"
    assert registered[0].pause_info["endpoint_id"] == "cloud:stage"
    po._runs[(run.project_id, run.group)] = registered[0]
    pipeline_scheduler.set_hold(run.project_id, "cloud:stage", reason="manual", set_by_project="test")
    assert po.resume_paused(run.project_id, run.group) is False


def test_hold_retry_skips_one_rebuild_wipe(pipeline, monkeypatch):
    po, _journal = pipeline
    run = _paused_run(po)
    run.pause_origin = "soft_hold"
    run.hold_retry_pending = True
    po._force_from_start_runs.add(run.project_id)
    pipeline_scheduler.set_hold(run.project_id, "cloud:stage", reason="manual", set_by_project="test")
    wiped = []
    monkeypatch.setattr(po, "_wipe_stage_files_for_rebuild", lambda *args, **kwargs: wiped.append(args))
    po._advance_pipeline(run)
    assert run.state == PipelineState.QUEUED
    assert wiped == []
    pipeline_scheduler.clear_hold(run.project_id, "cloud:stage")
    with patch.object(WorkerFactory, "create_worker", return_value=lambda slot, cb: {"ok": True}):
        assert po.resume_paused(run.project_id, run.group) is True
    assert wiped == []


def test_journal_resume_clears_paused_status(pipeline):
    _po, journal = pipeline
    run_id = journal.start_run("proj-m3c", "deep_enrichment", [StageId.ENRICHMENT.value])
    journal.run_paused(run_id)
    journal.run_resumed(run_id)
    assert journal.get_run(run_id).status == "running"
    journal.run_cancelled(run_id)
