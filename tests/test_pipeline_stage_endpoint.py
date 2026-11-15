"""Tests for POST /projects/{id}/pipeline/stages/{stage_id}/run (Phase 105a)."""
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.core.events import get_progress_manager
from prep.core.project_registry import ProjectRegistry
from prep.server import app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    server._project_trace_indexes.clear()
    with server._project_build_lock:
        server._project_build_threads.clear()
        server._project_last_build_result.clear()
        server._project_last_build_error.clear()
    with server._project_trace_build_lock:
        server._project_trace_build_threads.clear()
    return TestClient(app)


def _add_embedded_project(client: TestClient, repo_root: Path) -> str:
    res = client.post(
        "/projects",
        json={"path": str(repo_root), "name": "test", "mode": "embedded"},
    )
    assert res.status_code == 200
    return str(res.json()["data"]["project"]["id"])


def test_post_stage_run_invalid_stage_returns_400(client, tmp_path):
    pid = _add_embedded_project(client, tmp_path)
    res = client.post(f"/projects/{pid}/pipeline/stages/not-a-stage/run")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_STAGE_ID"


def test_post_stage_run_sync_stage_returns_400(client, tmp_path):
    """Sync/enrich stages cannot be run solo — they must use group endpoints."""
    pid = _add_embedded_project(client, tmp_path)
    res = client.post(f"/projects/{pid}/pipeline/stages/structural/run")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_STAGE_ID"


def test_post_stage_run_atlas_returns_200(client, tmp_path):
    pid = _add_embedded_project(client, tmp_path)
    with patch(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator.run_single_stage",
        return_value=True,
    ):
        res = client.post(f"/projects/{pid}/pipeline/stages/atlas/run")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["started"] is True
    assert body["data"]["group"] == "atlas"


def test_post_stage_run_orchestrator_rejects_returns_409(client, tmp_path):
    pid = _add_embedded_project(client, tmp_path)
    with patch(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator.run_single_stage",
        return_value=False,
    ):
        res = client.post(f"/projects/{pid}/pipeline/stages/atlas/run")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PIPELINE_GROUP_ACTIVE"


def test_post_stage_run_accepts_force_query_param(client, tmp_path):
    pid = _add_embedded_project(client, tmp_path)
    with patch(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator.run_single_stage",
        return_value=True,
    ) as mock_run:
        res = client.post(f"/projects/{pid}/pipeline/stages/atlas/run?force=true")
    assert res.status_code == 200
    _args, kwargs = mock_run.call_args
    assert kwargs.get("force") is True


def test_post_stage_run_defaults_to_force_true(client, tmp_path):
    """Regenerate button path: no explicit `force` query param → force=True.

    Without this default, freshness-skip can silently no-op the button
    when outputs are newer than inputs.
    """
    pid = _add_embedded_project(client, tmp_path)
    with patch(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator.run_single_stage",
        return_value=True,
    ) as mock_run:
        res = client.post(f"/projects/{pid}/pipeline/stages/atlas/run")
    assert res.status_code == 200
    _args, kwargs = mock_run.call_args
    assert kwargs.get("force") is True


def test_post_stage_run_explicit_force_false_is_honoured(client, tmp_path):
    """Caller can still opt out of force via explicit ?force=false."""
    pid = _add_embedded_project(client, tmp_path)
    with patch(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator.run_single_stage",
        return_value=True,
    ) as mock_run:
        res = client.post(f"/projects/{pid}/pipeline/stages/atlas/run?force=false")
    assert res.status_code == 200
    _args, kwargs = mock_run.call_args
    assert kwargs.get("force") is False


def test_cancel_accepts_solo_finalize_group(client, tmp_path):
    """A solo atlas run must be cancelable via POST /pipeline/cancel?group=atlas."""
    pid = _add_embedded_project(client, tmp_path)
    with patch(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator._cancel_group",
        return_value=True,
    ) as mock_cancel:
        res = client.post(f"/projects/{pid}/pipeline/cancel", json={"group": "atlas"})
    assert res.status_code == 200
    assert res.json()["data"]["cancelled"] is True
    # Verify the orchestrator got called with the raw stage name.
    args, _ = mock_cancel.call_args
    assert args[1] == "atlas"


def test_pause_accepts_solo_finalize_group(client, tmp_path):
    """A solo atlas run must be pausable via POST /pipeline/pause?group=atlas."""
    from prep.services.pipeline.state_machine import Event
    from prep.services.pipeline_orchestrator import pipeline_orchestrator as po

    pid = _add_embedded_project(client, tmp_path)
    try:
        # The route reports the run the pause left (pause_outcome), so the
        # stand-in leaves a paused solo atlas run.
        with patch.object(
            po, "_pause_group", side_effect=_settle_finalize(po, Event.STAGE_FLUSHED),
        ) as mock_pause:
            res = client.post(f"/projects/{pid}/pipeline/pause", json={"group": "atlas"})
    finally:
        with po._lock:
            po._runs.pop((pid, "atlas"), None)
    assert res.status_code == 200
    assert res.json()["data"]["paused"] is True
    # Verify the orchestrator got called with the raw stage name.
    args, _ = mock_pause.call_args
    assert args[1] == "atlas"


def _settle_finalize(po, last_event):
    """A ``_pause_group`` stand-in that leaves the finalize run as the
    flush would: PAUSED at its next stage, or (``ALL_STAGES_DONE``) settled
    COMPLETED because the flush finished the last stage (Phase 145 P1)."""
    from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine

    def pause_group(project_id, group):
        sm = PipelineGroupStateMachine(project_id=project_id, group=group, stages=["atlas"])
        assert sm.transition(Event.START)
        assert sm.transition(Event.PAUSE)
        if last_event == Event.ALL_STAGES_DONE:
            assert sm.transition(Event.STAGE_COMPLETED)
        if last_event == Event.CANCEL:
            assert sm.transition(Event.STAGE_FLUSHED)
        assert sm.transition(last_event)
        with po._lock:
            po._runs[(project_id, group)] = sm
        return True
    return pause_group


@pytest.mark.parametrize("last_event_name,expected", [
    ("STAGE_FLUSHED", {"paused": True, "phase": "paused", "paused_group": "finalize"}),
    ("ALL_STAGES_DONE", {"paused": False, "phase": "completed", "paused_group": None}),
    # A cancel that landed after the pause settled: not paused (P1 review).
    ("CANCEL", {"paused": False, "phase": "cancelled", "paused_group": None}),
])
def test_pause_reports_whether_the_run_is_paused(client, tmp_path, last_event_name, expected):
    """P1 review: the route waits out the flush, and a stage that finished
    during it settles the run COMPLETED. `paused` was True regardless, and
    the dashboard marked the group paused over the finished run (Resume
    shown, Run hidden, Resume answering 409)."""
    from prep.services.pipeline.state_machine import Event
    from prep.services.pipeline_orchestrator import pipeline_orchestrator as po

    pid = _add_embedded_project(client, tmp_path)
    try:
        with patch.object(po, "_pause_group", side_effect=_settle_finalize(po, Event[last_event_name])):
            res = client.post(f"/projects/{pid}/pipeline/pause", json={"group": "finalize"})
    finally:
        with po._lock:
            po._runs.pop((pid, "finalize"), None)
    assert res.status_code == 200
    data = res.json()["data"]
    groups = data.pop("groups")
    assert data == {"group": "finalize", **expected}
    # The group runs as /pipeline/status serves them, read after the pause
    # (P1 review, second round): the dashboard orders them by transition_seq.
    assert set(groups) == {"fast_sync", "deep_enrichment", "finalize"}
    assert groups["finalize"]["phase"] == expected["phase"]
    assert groups["finalize"]["transition_seq"] >= 3


def test_resume_reports_the_group_runs_it_left(client, tmp_path):
    """P1 review, second round: an optimistic Resume carried no ordering, so
    a poll body read before it (PAUSED) set the paused flag back over the
    running run. The route answers with the group runs read after RESUME."""
    from prep.services.pipeline.state_machine import Event
    from prep.services.pipeline_orchestrator import pipeline_orchestrator as po

    pid = _add_embedded_project(client, tmp_path)

    def resume(project_id, group):
        run = po._runs[(project_id, group)]
        assert run.transition(Event.RESUME)
        return True

    try:
        _settle_finalize(po, Event.STAGE_FLUSHED)(pid, "finalize")
        paused_seq = po._runs[(pid, "finalize")].transition_seq
        with patch.object(po, "resume_paused", side_effect=resume):
            res = client.post(f"/projects/{pid}/pipeline/resume", json={"group": "finalize"})
    finally:
        with po._lock:
            po._runs.pop((pid, "finalize"), None)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["resumed"] is True
    fin = data["groups"]["finalize"]
    assert fin["phase"] == "running"
    assert fin["transition_seq"] > paused_seq


def test_cancel_unknown_group_is_a_task_type_miss(client, tmp_path, monkeypatch):
    """Unknown names remain valid ProgressManager task types, not group errors.

    The queue sends ProgressManager types (index_build, trace_build,
    knowledge_build and delta_build) through this same endpoint. Restricting
    the fallback to the known pipeline groups would break their cancellation.
    """
    import prep.core.events as events

    pid = _add_embedded_project(client, tmp_path)
    manager = events.get_progress_manager()
    with manager._lock:
        saved_tasks = manager.active_tasks.copy()
        manager.active_tasks.clear()
    monkeypatch.setattr(events, "_progress_manager", manager)
    try:
        res = client.post(f"/projects/{pid}/pipeline/cancel", json={"group": "not_a_group"})
    finally:
        with manager._lock:
            manager.active_tasks.clear()
            manager.active_tasks.update(saved_tasks)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "NOT_RUNNING"


@pytest.mark.parametrize(
    "task_type", ["index_build", "trace_build", "knowledge_build", "delta_build"],
)
def test_cancel_dispatches_progress_manager_task_types(client, tmp_path, task_type):
    """The queue's non-orchestrator build tasks keep their cancel route."""
    pid = _add_embedded_project(client, tmp_path)
    manager = get_progress_manager()
    task_id = manager.start_task(task_type, pid)
    try:
        res = client.post(f"/projects/{pid}/pipeline/cancel", json={"group": task_type})
    finally:
        manager.finish_task(task_id)
    assert res.status_code == 200
    assert res.json()["data"]["cancelled"] is True


def test_cancel_unknown_group_uses_task_type_fallback(client, tmp_path):
    """Unknown names reach the extensible ProgressManager fallback."""
    pid = _add_embedded_project(client, tmp_path)
    manager = get_progress_manager()
    with manager._lock:
        saved_tasks = manager.active_tasks.copy()
        manager.active_tasks.clear()
    try:
        res = client.post(f"/projects/{pid}/pipeline/cancel", json={"group": "not_a_group"})
    finally:
        with manager._lock:
            manager.active_tasks.clear()
            manager.active_tasks.update(saved_tasks)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "NOT_RUNNING"


def test_pause_unknown_group_returns_400(client, tmp_path):
    """Groups not in the allow-list must return 400 INVALID_GROUP."""
    pid = _add_embedded_project(client, tmp_path)
    res = client.post(f"/projects/{pid}/pipeline/pause", json={"group": "not_a_group"})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_GROUP"
