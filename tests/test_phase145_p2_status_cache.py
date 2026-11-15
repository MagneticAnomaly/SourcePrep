"""Phase 145 M1 follow-up P2 — /pipeline/status must not serve a run's past.

SCORECARD_uat_m1_2026-10-18 D1/D5/A2: when a group finished, the dashboard
applied the completion SSE, then its own completion refresh was served a
snapshot cached while the group was still running (`_status_cache`, 0.5 s
running TTL), and the finished row went back to running for up to a poll.

Each cache entry, and each in-flight build, now carries the orchestrator's
`status_version` read before the build: a cheap token that changes whenever
one of the project's group runs starts, advances, settles or gets a verdict.
A request whose version differs neither takes the entry nor joins the build.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.api.routers import pipeline as pipeline_router
from prep.core.project_registry import ProjectRegistry
from prep.server import app
from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine
from prep.services.pipeline_orchestrator import pipeline_orchestrator

FIN = ["atlas", "rules", "concepts", "audit", "antibodies"]
DEEP = ["enrichment", "group_reasoning", "clustering", "deepening", "deep_knowledge"]


@pytest.fixture()
def client(tmp_path: Path):
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    server._project_trace_indexes.clear()
    pipeline_router._reset_status_cache_for_tests()
    c = TestClient(app)
    res = c.post("/projects", json={"path": str(tmp_path), "name": "t", "mode": "embedded"})
    assert res.status_code == 200
    pid = str(res.json()["data"]["project"]["id"])
    yield c, pid
    with pipeline_orchestrator._lock:
        for key in [k for k in pipeline_orchestrator._runs if k[0] == pid]:
            del pipeline_orchestrator._runs[key]
    pipeline_router._reset_status_cache_for_tests()


def _register_finalize_run(pid: str) -> PipelineGroupStateMachine:
    sm = PipelineGroupStateMachine(project_id=pid, group="finalize", stages=list(FIN))
    assert sm.transition(Event.START)
    with pipeline_orchestrator._lock:
        pipeline_orchestrator._runs[(pid, "finalize")] = sm
    return sm


def _finalize(c: TestClient, pid: str) -> dict:
    res = c.get(f"/projects/{pid}/pipeline/status")
    assert res.status_code == 200
    return res.json()["data"]["finalize"]


def test_a_snapshot_cached_while_running_is_not_served_after_the_group_completes(
    client, monkeypatch,
):
    # D1: the completion refresh lands inside the running TTL. A long TTL
    # makes the cache hit deterministic instead of a race against 0.5 s.
    monkeypatch.setattr(pipeline_router, "_STATUS_CACHE_TTL_RUNNING", 60.0)
    c, pid = client
    sm = _register_finalize_run(pid)
    assert _finalize(c, pid)["phase"] == "running"

    for _ in FIN:
        assert sm.transition(Event.STAGE_COMPLETED)
    assert sm.transition(Event.ALL_STAGES_DONE)

    fin = _finalize(c, pid)
    assert fin["phase"] == "completed"
    assert fin["stage_results"]["antibodies"] == "completed"


def test_a_snapshot_cached_before_a_stage_advance_is_not_served_after_it(client, monkeypatch):
    # The per-stage refreshes (atlas -> rules, ...) have the same carrier.
    monkeypatch.setattr(pipeline_router, "_STATUS_CACHE_TTL_RUNNING", 60.0)
    c, pid = client
    sm = _register_finalize_run(pid)
    assert _finalize(c, pid)["current_stage"] == "atlas"

    assert sm.transition(Event.STAGE_COMPLETED)

    fin = _finalize(c, pid)
    assert fin["current_stage"] == "rules"
    assert fin["stage_results"]["atlas"] == "completed"


def test_a_snapshot_cached_while_idle_is_not_served_after_a_run_starts(client, monkeypatch):
    # The idle TTL is 3 s: without the version, the first polls of a run
    # that just started were served the pre-run snapshot.
    monkeypatch.setattr(pipeline_router, "_STATUS_CACHE_TTL", 60.0)
    c, pid = client
    assert _finalize(c, pid) is None

    _register_finalize_run(pid)

    assert _finalize(c, pid)["phase"] == "running"


def test_the_cache_still_serves_polls_between_transitions(client, monkeypatch):
    # The version only moves at transitions; progress inside a stage keeps
    # hitting the cache (F-57's reason for existing).
    monkeypatch.setattr(pipeline_router, "_STATUS_CACHE_TTL_RUNNING", 60.0)
    c, pid = client
    _register_finalize_run(pid)
    calls: list[str] = []
    real_status = pipeline_orchestrator.status

    def _counting_status(project_id: str):
        calls.append(project_id)
        return real_status(project_id)

    monkeypatch.setattr(pipeline_orchestrator, "status", _counting_status)
    _finalize(c, pid)
    _finalize(c, pid)
    _finalize(c, pid)
    assert len(calls) == 1


def test_status_version_moves_with_each_run_transition(client):
    _, pid = client
    v0 = pipeline_orchestrator.status_version(pid)
    sm = _register_finalize_run(pid)
    v1 = pipeline_orchestrator.status_version(pid)
    assert sm.transition(Event.STAGE_COMPLETED)
    v2 = pipeline_orchestrator.status_version(pid)
    assert sm.transition(Event.CANCEL)
    v3 = pipeline_orchestrator.status_version(pid)
    assert len({v0, v1, v2, v3}) == 4
    assert pipeline_orchestrator.status_version(pid) == v3


def test_status_version_does_not_come_back_after_pause_and_resume(client):
    # RESUME clears finished_at, so state/index/times/verdicts are what they
    # were before the pause. Without a transition marker in the token, a
    # build that read the paused run and landed after Resume was served as
    # fresh for the running run (code review, ABA).
    _, pid = client
    sm = _register_finalize_run(pid)
    running = pipeline_orchestrator.status_version(pid)
    assert sm.transition(Event.PAUSE)
    assert sm.transition(Event.STAGE_FLUSHED)
    paused = pipeline_orchestrator.status_version(pid)
    assert sm.transition(Event.RESUME)
    resumed = pipeline_orchestrator.status_version(pid)
    assert len({running, paused, resumed}) == 3


def test_status_version_moves_when_a_verdict_is_written_without_an_event(client):
    # The skip, cancel and restore paths write stage_results directly
    # (state_machine.py "Known gaps"), with the index unchanged.
    _, pid = client
    sm = _register_finalize_run(pid)
    before = pipeline_orchestrator.status_version(pid)
    sm.stage_results["atlas"] = "user_stopped"
    assert pipeline_orchestrator.status_version(pid) != before


def test_status_version_ignores_other_projects(client):
    _, pid = client
    before = pipeline_orchestrator.status_version(pid)
    other = PipelineGroupStateMachine(project_id="someone-else", group="finalize", stages=list(FIN))
    assert other.transition(Event.START)
    with pipeline_orchestrator._lock:
        pipeline_orchestrator._runs[("someone-else", "finalize")] = other
    try:
        assert pipeline_orchestrator.status_version(pid) == before
    finally:
        with pipeline_orchestrator._lock:
            del pipeline_orchestrator._runs[("someone-else", "finalize")]


def test_a_snapshot_cached_before_the_journal_row_opens_is_not_served_after_it(
    client, monkeypatch,
):
    # P2 review: _start_group registers the STARTed run, then sets
    # journal_run_id after journal.start_run, outside the lock. A build in
    # between cached journal_run_id None under the post-START token, and
    # polls with that token kept getting it until the TTL ran out.
    monkeypatch.setattr(pipeline_router, "_STATUS_CACHE_TTL_RUNNING", 60.0)
    c, pid = client
    sm = _register_finalize_run(pid)
    assert _finalize(c, pid)["journal_run_id"] is None

    sm.journal_run_id = "run-p2-review"

    assert _finalize(c, pid)["journal_run_id"] == "run-p2-review"


def test_status_version_moves_when_a_run_error_is_set(client):
    _, pid = client
    sm = _register_finalize_run(pid)
    before = pipeline_orchestrator.status_version(pid)
    sm.error = "Stage atlas failed: boom"
    assert pipeline_orchestrator.status_version(pid) != before


# ── P1's transitions under PAUSING (P2 review) ──────────────────────


def _pausing_at(c: TestClient, pid: str, stage_index: int) -> PipelineGroupStateMachine:
    """A finalize run PAUSING at ``stage_index``, with a body cached there."""
    sm = _register_finalize_run(pid)
    for _ in range(stage_index):
        assert sm.transition(Event.STAGE_COMPLETED)
    assert sm.transition(Event.PAUSE)
    fin = _finalize(c, pid)
    assert fin["phase"] == "pausing"
    assert fin["current_stage"] == FIN[stage_index]
    return sm


def test_a_completion_under_pausing_is_served_past_a_body_cached_while_pausing(
    client, monkeypatch,
):
    # P1: a worker that returns while its run is PAUSING completes the stage
    # and moves the index with nothing dispatched; the pause flush then
    # settles the run PAUSED at the next stage.
    monkeypatch.setattr(pipeline_router, "_STATUS_CACHE_TTL_RUNNING", 60.0)
    c, pid = client
    sm = _pausing_at(c, pid, 1)

    assert sm.transition(Event.STAGE_COMPLETED)
    fin = _finalize(c, pid)
    assert fin["phase"] == "pausing"
    assert fin["current_stage"] == FIN[2]
    assert fin["stage_results"][FIN[1]] == "completed"

    assert sm.transition(Event.STAGE_FLUSHED)
    fin = _finalize(c, pid)
    assert fin["phase"] == "paused"
    assert fin["current_stage"] == FIN[2]


@pytest.mark.parametrize("settle", [Event.ALL_STAGES_DONE, Event.STAGE_FLUSHED], ids=[
    "pause-flush-settles-from-pausing",   # _pause_group, P1 review
    "status-reconciles-a-paused-run",     # reconcile_if_settled in the build
])
def test_the_last_stage_completing_under_pausing_is_served_completed(
    client, monkeypatch, settle,
):
    monkeypatch.setattr(pipeline_router, "_STATUS_CACHE_TTL_RUNNING", 60.0)
    c, pid = client
    sm = _pausing_at(c, pid, len(FIN) - 1)

    assert sm.transition(Event.STAGE_COMPLETED)
    fin = _finalize(c, pid)
    assert fin["current_stage"] is None
    assert fin["stage_results"][FIN[-1]] == "completed"

    assert sm.transition(settle)
    fin = _finalize(c, pid)
    assert fin["phase"] == "completed"
    assert fin["stage_results"] == dict.fromkeys(FIN, "completed")


def test_a_fallback_body_from_before_a_transition_says_it_is_superseded(client, monkeypatch):
    # P2 tidy-up: when the build for the new state overruns the request's
    # wait, the newest cached body is still served, marked, so the dashboard
    # drops it instead of applying a view from before the transition.
    import time

    monkeypatch.setattr(pipeline_router, "_STATUS_CACHE_TTL_RUNNING", 60.0)
    monkeypatch.setattr(pipeline_router, "_STATUS_BUILD_TIMEOUT", 0.05)
    c, pid = client
    sm = _register_finalize_run(pid)
    first = c.get(f"/projects/{pid}/pipeline/status").json()["data"]
    assert first["finalize"]["current_stage"] == "atlas"
    assert "snapshot_superseded" not in first

    assert sm.transition(Event.STAGE_COMPLETED)
    real_status = pipeline_orchestrator.status

    def slow_status(project_id: str):
        time.sleep(0.4)
        return real_status(project_id)

    monkeypatch.setattr(pipeline_orchestrator, "status", slow_status)
    fallback = c.get(f"/projects/{pid}/pipeline/status").json()["data"]
    assert fallback["snapshot_superseded"] is True
    assert fallback["finalize"]["current_stage"] == "atlas"

    # A build that finishes inside the wait is served unmarked. (This client
    # runs each request on its own event loop, so the slow build above died
    # with its request; in the daemon it would land and be served. Landing is
    # covered by test_timed_out_build_still_populates_the_cache_when_it_finishes.)
    monkeypatch.setattr(pipeline_orchestrator, "status", real_status)
    monkeypatch.setattr(pipeline_router, "_STATUS_BUILD_TIMEOUT", 2.0)
    with pipeline_router._status_cache_lock:
        pipeline_router._status_tasks.pop(pid, None)
    fresh = c.get(f"/projects/{pid}/pipeline/status").json()["data"]
    assert "snapshot_superseded" not in fresh
    assert fresh["finalize"]["current_stage"] == "rules"


def test_a_body_read_before_the_next_group_started_says_it_is_superseded(client, monkeypatch):
    # Phase 145 review: deep enrichment has completed, and while a poll's
    # build reads files after its S1 snapshot the chain starts finalize (here
    # parked PAUSED, as a system pause's settle does). The build returns
    # inside the wait; served unmarked, the dashboard applied its empty
    # finalize slot over the parked run SSE had shown.
    c, pid = client
    deep = PipelineGroupStateMachine(project_id=pid, group="deep_enrichment", stages=list(DEEP))
    assert deep.transition(Event.START)
    for _ in DEEP:
        assert deep.transition(Event.STAGE_COMPLETED)
    assert deep.transition(Event.ALL_STAGES_DONE)
    with pipeline_orchestrator._lock:
        pipeline_orchestrator._runs[(pid, "deep_enrichment")] = deep

    real_status = pipeline_orchestrator.status
    started: list[PipelineGroupStateMachine] = []

    def status_then_chain(project_id: str):
        snap = real_status(project_id)
        if not started:
            fin = PipelineGroupStateMachine(project_id=pid, group="finalize", stages=list(FIN))
            assert fin.transition(Event.START)
            with pipeline_orchestrator._lock:
                pipeline_orchestrator._runs[(pid, "finalize")] = fin
            assert fin.transition(Event.PAUSE)
            assert fin.transition(Event.STAGE_FLUSHED)
            started.append(fin)
        return snap

    monkeypatch.setattr(pipeline_orchestrator, "status", status_then_chain)
    body = c.get(f"/projects/{pid}/pipeline/status").json()["data"]

    assert started, "the chain did not run"
    assert body["deep_enrichment"]["phase"] == "completed"
    assert body["finalize"] is None
    assert body["snapshot_superseded"] is True

    # The next poll's build reads the parked run and is served as it is.
    monkeypatch.setattr(pipeline_orchestrator, "status", real_status)
    fresh = c.get(f"/projects/{pid}/pipeline/status").json()["data"]
    assert "snapshot_superseded" not in fresh
    assert fresh["finalize"]["phase"] == "paused"


def test_the_still_building_stub_says_it_is_superseded(client, monkeypatch):
    # Phase 145 review: nothing cached (the first poll of a project since the
    # daemon started) and the build overruns the wait. The stub's every slot
    # is null; unmarked, a dashboard that held runs, last runs or zero-output
    # flags applied it and lost them.
    import time

    monkeypatch.setattr(pipeline_router, "_STATUS_BUILD_TIMEOUT", 0.05)
    c, pid = client
    _register_finalize_run(pid)
    real_status = pipeline_orchestrator.status

    def slow_status(project_id: str):
        time.sleep(0.3)
        return real_status(project_id)

    monkeypatch.setattr(pipeline_orchestrator, "status", slow_status)
    body = c.get(f"/projects/{pid}/pipeline/status").json()["data"]
    assert body["finalize"] is None and body["fast_sync"] is None
    assert body["snapshot_superseded"] is True


def test_the_entry_is_tagged_with_the_version_read_before_its_snapshot(client, monkeypatch):
    # Pins the order the cache depends on: read after the S1 snapshot, a tag
    # could claim a newer state than the payload it labels, and that payload
    # would be served as fresh for it.
    c, pid = client
    _register_finalize_run(pid)
    tokens: list[tuple[int, object]] = []
    real_version = pipeline_orchestrator.status_version
    real_status = pipeline_orchestrator.status
    tokens_at_snapshot: list[int] = []

    def counting_version(project_id: str):
        token = (len(tokens), real_version(project_id))
        tokens.append(token)
        return token

    def recording_status(project_id: str):
        tokens_at_snapshot.append(len(tokens))
        return real_status(project_id)

    monkeypatch.setattr(pipeline_orchestrator, "status_version", counting_version)
    monkeypatch.setattr(pipeline_orchestrator, "status", recording_status)
    c.get(f"/projects/{pid}/pipeline/status")

    assert tokens_at_snapshot, "no build ran"
    with pipeline_router._status_cache_lock:
        tag = pipeline_router._status_cache[pid][2]
    assert tag == tokens[tokens_at_snapshot[0] - 1]
