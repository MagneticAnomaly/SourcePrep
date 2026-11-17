"""Phase 117: /pipeline/rebuild/stop atomic cancel + barrier clear."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from prep.server import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def fake_project(monkeypatch):
    monkeypatch.setattr(
        "prep.services.project_helpers.require_project_writable", lambda _pid: None
    )
    return "proj-test"


def test_rebuild_stop_clears_barrier_when_idle(client, fake_project, monkeypatch):
    """If no rebuild is active, endpoint still returns success and no-ops."""
    from prep.services.pipeline import recovery

    monkeypatch.setattr(recovery, "read_reset_barrier", lambda _pid: None)
    monkeypatch.setattr(recovery, "clear_reset_barrier", lambda _pid: False)

    orch = MagicMock()
    orch._cancel_group = MagicMock(return_value=False)
    monkeypatch.setattr(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator", orch
    )

    resp = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop")
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["stopped"] is True
    assert body["was_active"] is False


def _rebuild_barrier(monkeypatch, scope, reason="rebuild"):
    """Stub the reset barrier to one of ``reason`` and ``scope``; returns a
    dict whose ``v`` turns True when the route clears it."""
    from prep.services.pipeline import recovery

    monkeypatch.setattr(
        recovery, "read_reset_barrier",
        lambda _pid: {"reason": reason, "scope": scope, "written_at": 1.0, "age_seconds": 0.0},
    )
    cleared = {"v": False}

    def _clear(_pid):
        cleared["v"] = True
        return True

    monkeypatch.setattr(recovery, "clear_reset_barrier", _clear)
    return cleared


def _orchestrator(monkeypatch, cancelled):
    orch = MagicMock()
    orch.cancel_live_runs = MagicMock(return_value=cancelled)
    monkeypatch.setattr(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator", orch
    )
    return orch


@pytest.mark.parametrize("scope", ["sync", "enrichment", "all"])
def test_rebuild_stop_cancels_the_live_run_and_clears_barrier(
    client, fake_project, monkeypatch, scope
):
    """Integration review BACK-1: the route cancelled a group picked from
    the barrier's scope (fast_sync first for "all"), and after a restart
    mid-Rebuild-All fast_sync had no run, so its no-run revert dropped the
    live deep run uncancelled. It cancels the project's live run now,
    whichever group holds it, for every scope."""
    cleared = _rebuild_barrier(monkeypatch, scope)
    orch = _orchestrator(monkeypatch, cancelled=True)

    resp = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop")
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert (body["was_active"], body["cancelled"]) == (True, True)
    assert cleared["v"] is True
    orch.cancel_live_runs.assert_called_once_with(fake_project)
    orch.cancel_fast_sync.assert_not_called()
    orch.cancel_deep_enrichment.assert_not_called()
    orch.cancel_finalize.assert_not_called()


def test_rebuild_stop_with_no_live_run_answers_not_cancelled(
    client, fake_project, monkeypatch
):
    """Nothing live to cancel: the route still clears the barrier and
    answers cancelled:false."""
    cleared = _rebuild_barrier(monkeypatch, "all")
    orch = _orchestrator(monkeypatch, cancelled=False)

    resp = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop")
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert (body["stopped"], body["was_active"], body["cancelled"]) == (True, True, False)
    assert cleared["v"] is True
    orch.cancel_live_runs.assert_called_once_with(fake_project)


def test_rebuild_stop_under_a_reset_barrier_cancels_nothing(
    client, fake_project, monkeypatch
):
    """A reset's barrier is no rebuild: nothing is cancelled, and the
    barrier is cleared as before."""
    cleared = _rebuild_barrier(monkeypatch, "all", reason="full_reset")
    _orchestrator(monkeypatch, cancelled=True)

    resp = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop")
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert (body["was_active"], body["cancelled"]) == (False, False)
    assert cleared["v"] is True
def test_rebuild_preview_does_not_cancel_or_revert(client, fake_project, monkeypatch):
    orch = _orchestrator(monkeypatch, cancelled=True)
    orch.rebuild_rollback_preview = MagicMock(return_value={"attempt_id": "attempt-1", "files": ["changed.jsonl"], "conflicts": []})
    response = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop", json={"preview": True})
    assert response.status_code == 200
    assert response.json()["data"]["attempt_id"] == "attempt-1"
    orch.cancel_live_runs.assert_not_called()


def test_rebuild_confirm_rejects_stale_attempt(client, fake_project, monkeypatch):
    orch = _orchestrator(monkeypatch, cancelled=False)
    orch.confirm_rebuild_rollback.side_effect = ValueError("Rebuild attempt is no longer current")
    response = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop", json={"confirm_attempt_id": "stale"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REBUILD_ROLLBACK_REFUSED"


def test_rebuild_confirm_returns_conflict_report_without_clearing_barrier(client, fake_project, monkeypatch):
    orch = _orchestrator(monkeypatch, cancelled=False)
    orch.confirm_rebuild_rollback.return_value = {"restored": ["changed.jsonl"], "preserved_conflicts": ["external.jsonl"], "complete": False}
    response = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop", json={"confirm_attempt_id": "attempt-1"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REBUILD_ROLLBACK_INCOMPLETE"
    assert response.json()["error"]["details"]["rollback"]["preserved_conflicts"] == ["external.jsonl"]


def test_rebuild_confirm_incomplete_keeps_barrier_and_uses_no_legacy_cancel(
    client, fake_project, monkeypatch
):
    from prep.services.pipeline import recovery

    orch = _orchestrator(monkeypatch, cancelled=True)
    orch.confirm_rebuild_rollback.return_value = {
        "restored": ["changed.jsonl"], "preserved_conflicts": [], "missing_evidence": ["uncertain.jsonl"], "complete": False,
    }
    cleared = []
    monkeypatch.setattr(recovery, "clear_reset_barrier", lambda _pid: cleared.append(True) or True)
    response = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop", json={"confirm_attempt_id": "attempt-1"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REBUILD_ROLLBACK_INCOMPLETE"
    assert response.json()["error"]["details"]["rollback"]["missing_evidence"] == ["uncertain.jsonl"]
    assert cleared == []
    orch.cancel_live_runs.assert_not_called()


def test_rebuild_confirm_reports_barrier_clear_failure(client, fake_project, monkeypatch):
    """The orchestrator owns the attempt-fenced barrier clear; the route
    reports its failure and never clears a barrier itself."""
    from prep.services.pipeline import recovery

    orch = _orchestrator(monkeypatch, cancelled=True)
    orch.confirm_rebuild_rollback.return_value = {
        "restored": [], "preserved_conflicts": [], "missing_evidence": [], "complete": True,
        "barrier_cleared": False,
    }
    cleared = []
    monkeypatch.setattr(recovery, "clear_reset_barrier", lambda *a, **k: cleared.append(True) or True)
    response = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop", json={"confirm_attempt_id": "attempt-1"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "REBUILD_STOP_INCOMPLETE"
    assert response.json()["error"]["details"]["rollback"]["complete"] is True
    assert cleared == []
    orch.cancel_live_runs.assert_not_called()


def test_rebuild_confirm_complete_does_not_clear_a_barrier_itself(client, fake_project, monkeypatch):
    from prep.services.pipeline import recovery

    orch = _orchestrator(monkeypatch, cancelled=True)
    orch.confirm_rebuild_rollback.return_value = {
        "restored": ["changed.jsonl"], "preserved_conflicts": [], "missing_evidence": [],
        "complete": True, "barrier_cleared": True,
    }
    cleared = []
    monkeypatch.setattr(recovery, "clear_reset_barrier", lambda *a, **k: cleared.append(True) or True)
    response = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop", json={"confirm_attempt_id": "attempt-1"})
    assert response.status_code == 200
    assert response.json()["data"]["rollback"]["restored"] == ["changed.jsonl"]
    assert cleared == []


def test_rebuild_stop_reports_cancel_failure(client, fake_project, monkeypatch):
    from prep.services.pipeline import recovery

    orch = _orchestrator(monkeypatch, cancelled=False)
    orch.cancel_live_runs.side_effect = RuntimeError("worker did not stop")
    cleared = []
    monkeypatch.setattr(recovery, "read_reset_barrier", lambda _pid: {"reason": "rebuild", "scope": "all"})
    monkeypatch.setattr(recovery, "clear_reset_barrier", lambda _pid: cleared.append(True) or True)

    response = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "REBUILD_STOP_INCOMPLETE"
    assert cleared == [True]


def test_rebuild_stop_reports_barrier_clear_failure(client, fake_project, monkeypatch):
    from prep.services.pipeline import recovery

    _orchestrator(monkeypatch, cancelled=True)
    monkeypatch.setattr(recovery, "read_reset_barrier", lambda _pid: {"reason": "rebuild", "scope": "all"})
    monkeypatch.setattr(recovery, "clear_reset_barrier", lambda _pid: False)
    response = client.post(f"/projects/{fake_project}/pipeline/rebuild/stop")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "REBUILD_STOP_INCOMPLETE"
