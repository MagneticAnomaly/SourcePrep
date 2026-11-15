"""Phase 117: scoped-rebuild body params on /pipeline/fast and /pipeline/deep."""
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
    def _noop(_pid):
        return None
    monkeypatch.setattr(
        "prep.services.project_helpers.require_project_writable", _noop
    )
    return "proj-test"


def test_pipeline_fast_with_force_from_start_writes_sync_barrier(
    client, fake_project, monkeypatch
):
    from prep.services.pipeline import recovery

    writes: list[tuple[str, str, str]] = []

    def fake_write(pid, reason, scope="all"):
        writes.append((pid, reason, scope))
        return True

    monkeypatch.setattr(recovery, "write_reset_barrier", fake_write)

    started = MagicMock(return_value=True)
    orch = MagicMock()
    orch.run_fast_sync = started
    monkeypatch.setattr(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator", orch
    )

    resp = client.post(
        f"/projects/{fake_project}/pipeline/fast",
        json={"force_from_start": True},
    )
    assert resp.status_code == 200
    assert writes == [(fake_project, "rebuild", "sync")]
    orch.run_fast_sync.assert_called_once_with(fake_project, force_from_start=True)


def test_pipeline_deep_with_force_from_start_writes_enrichment_barrier(
    client, fake_project, monkeypatch
):
    from prep.services.pipeline import recovery
    writes: list[tuple[str, str, str]] = []

    def fake_write(pid, reason, scope="all"):
        writes.append((pid, reason, scope))
        return True

    monkeypatch.setattr(recovery, "write_reset_barrier", fake_write)

    orch = MagicMock()
    orch.run_deep_enrichment = MagicMock(return_value=True)
    monkeypatch.setattr(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator", orch
    )

    resp = client.post(
        f"/projects/{fake_project}/pipeline/deep",
        json={"force_from_start": True},
    )
    assert resp.status_code == 200
    assert writes == [(fake_project, "rebuild", "enrichment")]
    orch.run_deep_enrichment.assert_called_once_with(fake_project, force_from_start=True)


def test_pipeline_fast_without_force_from_start_does_not_write_barrier(
    client, fake_project, monkeypatch
):
    from prep.services.pipeline import recovery
    writes: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        recovery, "write_reset_barrier",
        lambda pid, reason, scope="all": writes.append((pid, reason, scope)) or True,
    )

    orch = MagicMock()
    orch.run_fast_sync = MagicMock(return_value=True)
    monkeypatch.setattr(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator", orch
    )

    resp = client.post(f"/projects/{fake_project}/pipeline/fast", json={})
    assert resp.status_code == 200
    assert writes == []
    orch.run_fast_sync.assert_called_once_with(fake_project, force_from_start=False)


def test_pipeline_fast_clears_barrier_when_orchestrator_refuses(
    client, fake_project, monkeypatch
):
    """When force=True but orchestrator returns False, barrier should not linger."""
    from prep.services.pipeline import recovery

    write_calls: list[tuple] = []
    clear_calls: list[str] = []

    def fake_write(pid, reason, scope="all"):
        write_calls.append((pid, reason, scope))
        return True

    def fake_clear(pid):
        clear_calls.append(pid)
        return True

    monkeypatch.setattr(recovery, "write_reset_barrier", fake_write)
    monkeypatch.setattr(recovery, "clear_reset_barrier", fake_clear)

    orch = MagicMock()
    orch.run_fast_sync = MagicMock(return_value=False)  # orchestrator refuses
    orch.status = MagicMock(return_value={})
    monkeypatch.setattr(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator", orch
    )

    resp = client.post(
        f"/projects/{fake_project}/pipeline/fast",
        json={"force_from_start": True},
    )
    assert resp.status_code == 409
    assert write_calls == [(fake_project, "rebuild", "sync")]
    assert clear_calls == [fake_project]


def test_pipeline_deep_clears_barrier_when_orchestrator_refuses(
    client, fake_project, monkeypatch
):
    """When force=True but orchestrator returns False, barrier should not linger."""
    from prep.services.pipeline import recovery

    write_calls: list[tuple] = []
    clear_calls: list[str] = []

    def fake_write(pid, reason, scope="all"):
        write_calls.append((pid, reason, scope))
        return True

    def fake_clear(pid):
        clear_calls.append(pid)
        return True

    monkeypatch.setattr(recovery, "write_reset_barrier", fake_write)
    monkeypatch.setattr(recovery, "clear_reset_barrier", fake_clear)

    orch = MagicMock()
    orch.run_deep_enrichment = MagicMock(return_value=False)
    orch.status = MagicMock(return_value={})
    monkeypatch.setattr(
        "prep.services.pipeline_orchestrator.pipeline_orchestrator", orch
    )

    resp = client.post(
        f"/projects/{fake_project}/pipeline/deep",
        json={"force_from_start": True},
    )
    assert resp.status_code == 409
    assert write_calls == [(fake_project, "rebuild", "enrichment")]
    assert clear_calls == [fake_project]


# ── A forced rebuild never starts over a live run (2026-10-16) ───────────
#
# Live repro: POST /pipeline/fast {"force_from_start": true} while finalize
# was mid-`concepts` deleted the finalize state machine and started fast_sync
# alongside it. These use a real PipelineOrchestrator so the route and the
# orchestrator's guard are exercised together (no mocked seam).


@pytest.fixture
def live_finalize(monkeypatch, fake_project):
    from prep.services.build_orchestrator import BuildOrchestrator
    from prep.services.pipeline.orchestrator import PipelineOrchestrator
    from prep.services.pipeline.state_machine import (
        PipelineGroupStateMachine,
        PipelineState,
    )

    po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
    fin = PipelineGroupStateMachine(
        project_id=fake_project, group="finalize", stages=["atlas", "concepts"],
    )
    fin.state = PipelineState.RUNNING
    po._runs[(fake_project, "finalize")] = fin
    monkeypatch.setattr("prep.services.pipeline_orchestrator.pipeline_orchestrator", po)
    return po, fin


@pytest.fixture
def barrier_calls(monkeypatch):
    from prep.services.pipeline import recovery

    calls: list[tuple] = []
    monkeypatch.setattr(
        recovery, "write_reset_barrier",
        lambda pid, reason, scope="all": calls.append(("write", pid, scope)) or True,
    )
    monkeypatch.setattr(
        recovery, "clear_reset_barrier",
        lambda pid: calls.append(("clear", pid)) or True,
    )
    return calls


@pytest.mark.parametrize("route", ["fast", "deep"])
def test_forced_rebuild_over_a_running_group_is_409_and_leaves_it_alone(
    client, fake_project, live_finalize, barrier_calls, route,
):
    po, fin = live_finalize

    resp = client.post(
        f"/projects/{fake_project}/pipeline/{route}",
        json={"force_from_start": True},
    )

    assert resp.status_code == 409, resp.text[:300]
    error = resp.json()["error"]
    assert error["code"] == "PIPELINE_ALREADY_RUNNING"
    assert "Finalize" in error["message"]
    # The running run's barrier is neither overwritten nor cleared.
    assert barrier_calls == []
    assert po._runs.get((fake_project, "finalize")) is fin
    assert fin.state.value == "running"
    assert [k for k in po._runs if k[0] == fake_project] == [(fake_project, "finalize")]


def test_forced_fast_over_a_paused_fast_sync_is_409_paused(
    client, fake_project, live_finalize, barrier_calls,
):
    from prep.services.pipeline.state_machine import PipelineState

    po, fin = live_finalize
    fin.state = PipelineState.PAUSED
    fast = type(fin)(project_id=fake_project, group="fast_sync", stages=["structural"])
    fast.state = PipelineState.PAUSED
    po._runs[(fake_project, "fast_sync")] = fast

    resp = client.post(
        f"/projects/{fake_project}/pipeline/fast",
        json={"force_from_start": True},
    )

    assert resp.status_code == 409, resp.text[:300]
    assert resp.json()["error"]["code"] == "PIPELINE_PAUSED"
    assert barrier_calls == []
    assert po._runs.get((fake_project, "finalize")) is fin


# ── Rebuild all follows the same rule (2026-10-17) ───────────────────────
#
# /pipeline/rebuild wrote its barrier before asking whether anything was
# live, and start_pipeline refused a paused downstream run that the
# rebuild redoes (F-87b drops those on the Fast Sync and Deep paths).


def test_rebuild_all_over_a_running_group_is_409_and_leaves_it_alone(
    client, fake_project, live_finalize, barrier_calls,
):
    po, fin = live_finalize

    resp = client.post(f"/projects/{fake_project}/pipeline/rebuild")

    assert resp.status_code == 409, resp.text[:300]
    error = resp.json()["error"]
    assert error["code"] == "PIPELINE_ALREADY_RUNNING"
    assert "Finalize" in error["message"]
    assert barrier_calls == []
    assert po._runs.get((fake_project, "finalize")) is fin
    assert fin.state.value == "running"


def test_rebuild_all_drops_a_paused_downstream_run_instead_of_refusing(
    client, fake_project, live_finalize, barrier_calls, monkeypatch,
):
    from prep.services.pipeline.state_machine import PipelineState

    po, fin = live_finalize
    fin.state = PipelineState.PAUSED
    started: list[tuple[str, bool]] = []
    monkeypatch.setattr(
        po, "run_fast_sync",
        lambda pid, force_from_start=False: started.append((pid, force_from_start)) or True,
    )

    resp = client.post(f"/projects/{fake_project}/pipeline/rebuild")

    assert resp.status_code == 200, resp.text[:300]
    assert started == [(fake_project, True)]
    assert barrier_calls == [("write", fake_project, "all")]
