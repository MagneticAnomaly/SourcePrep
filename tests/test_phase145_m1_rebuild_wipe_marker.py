"""Phase 145 M1 Task 2 follow-up: a forced rebuild records which groups it wiped.

_wipe_rebuild_caches empties finalize's concept and antibody stores and
drops finalize's state machine. When the rebuild's chain stops before
finalize runs again, nothing is running and the scoped barrier has
cleared, so /pipeline/status would serve finalize's last journal run as
"completed" over the emptied stores. <idx>/rebuild_wiped_at.json records
when each group was wiped; journal runs that finished earlier are not
served (see test_phase145_m1_status_last_runs.py). A forced solo
Regenerate stamps only its own stage, as "finalize.<stage>": U15 deletes
that stage's files before its worker runs, and the solo run is journaled
under its own stage id; its own verdict, newer than finalize's, is served
for that stage (U1, test_phase145_m1_solo_verdict_overlay.py).
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.core.project_registry import ProjectRegistry, project_index_dir
from prep.server import app
from prep.services import pipeline_journal as pj_mod
from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline.orchestrator import (
    REBUILD_WIPED_AT_FILENAME,
    PipelineOrchestrator,
    read_rebuild_wiped_at,
)
from prep.services.pipeline.recovery import clear_reset_barrier, read_reset_barrier
from prep.services.pipeline_journal import PipelineJournal


@pytest.fixture()
def project(tmp_path: Path, monkeypatch):
    """A registered embedded project in tmp_path, with a tmp journal."""
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    server._project_trace_indexes.clear()
    j = PipelineJournal()
    j.init(tmp_path / "journal.db")
    monkeypatch.setattr(pj_mod, "journal", j)
    root = tmp_path / "repo"
    root.mkdir()
    res = TestClient(app).post(
        "/projects", json={"path": str(root), "name": "t", "mode": "embedded"},
    )
    assert res.status_code == 200
    pid = str(res.json()["data"]["project"]["id"])
    idx_dir = Path(project_index_dir(ph.require_project(pid)))
    idx_dir.mkdir(parents=True, exist_ok=True)
    yield pid, idx_dir
    j.close()


@pytest.fixture()
def pipeline():
    from prep.services.pipeline.scheduler import pipeline_scheduler
    pipeline_scheduler._slots.clear()
    pipeline_scheduler._queues.clear()
    pipeline_scheduler._priority_projects.clear()
    pipeline_scheduler._swarm_window = None
    pipeline_scheduler._capacity_listeners.clear()
    pipeline_scheduler._last_broadcast_times.clear()
    pipeline_scheduler._init_embedding_slot()
    with patch("prep.services.project_helpers.get_project_activity_status", return_value="active"):
        po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield po
        po._runs.clear()
        po._incremental_runs.clear()
        po._explicit_runs.clear()
        po._force_from_start_runs.clear()
        pipeline_scheduler._slots.clear()
        pipeline_scheduler._queues.clear()
        pipeline_scheduler._priority_projects.clear()


def _settle(po: PipelineOrchestrator, pid: str, timeout: float = 15.0) -> None:
    """Wait until no group has been active for a few polls (the chain hands
    from one group to the next on a completion callback)."""
    deadline = time.monotonic() + timeout
    idle_polls = 0
    while time.monotonic() < deadline and idle_polls < 5:
        idle_polls = 0 if po.status(pid)["any_running"] else idle_polls + 1
        time.sleep(0.05)
    if idle_polls < 5:
        raise AssertionError(f"pipeline never settled: {po.status(pid)}")


def _instant_workers():
    return patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        return_value=lambda slot, cb: {"ok": True},
    )


def test_forced_fast_sync_marks_finalize_wiped(project, pipeline):
    pid, idx_dir = project
    before = time.time()
    with _instant_workers():
        assert pipeline.run_fast_sync(pid, force_from_start=True) is True
        marker = read_rebuild_wiped_at(idx_dir)
        _settle(pipeline, pid)
    # Only finalize: its stores and state machine are wiped. fast_sync's own
    # outputs are wiped per stage inside the new run (U15), whose journal
    # row is newer than any marker; deep_enrichment's outputs are untouched.
    assert set(marker) == {"finalize"}
    assert before <= marker["finalize"] <= time.time()


def test_forced_deep_enrichment_marks_finalize_wiped(project, pipeline):
    pid, idx_dir = project
    before = time.time()
    with _instant_workers():
        assert pipeline.run_deep_enrichment(pid, force_from_start=True) is True
        marker = read_rebuild_wiped_at(idx_dir)
        _settle(pipeline, pid)
    assert set(marker) == {"finalize"}
    assert before <= marker["finalize"] <= time.time()


FIN = ["atlas", "rules", "concepts", "audit", "antibodies"]


def _boom(slot, cb):
    raise RuntimeError("boom")


def _old_finalize_run(pid: str) -> str:
    j = pj_mod.journal
    run_id = j.start_run(pid, "finalize", FIN)
    for s in FIN:
        j.stage_completed(run_id, s)
    j.run_completed(run_id)
    return run_id


def test_rebuild_stopped_before_finalize_hides_the_pre_wipe_finalize_run(project, pipeline):
    """The gap end to end: deep fails, so finalize never runs again."""
    from prep.api.routers.pipeline import _journal_last_runs
    from prep.services.pipeline.stages import StageId

    pid, idx_dir = project
    _old_finalize_run(pid)

    def _worker(_pid, stage):
        return _boom if stage == StageId.ENRICHMENT else (lambda slot, cb: {"ok": True})

    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=_worker,
    ):
        assert pipeline.run_fast_sync(pid, force_from_start=True) is True
        _settle(pipeline, pid)
    state = pipeline.status(pid)
    # The scenario itself: deep failed and finalize never ran.
    assert not state["any_running"]
    assert state["deep_enrichment"]["phase"] == "failed"
    assert state["finalize"] is None
    # Since M3a (8d67ff94) the chained forced deep run registers its own
    # rebuild barrier, and a failed rebuild keeps it until Stop or Clear
    # (DEC-8's rollback window). While it is up it already hides the run.
    barrier = read_reset_barrier(pid)
    assert barrier is not None and barrier["reason"] == "rebuild"
    last = _journal_last_runs(pid, state, barrier_active=True, idx_dir=idx_dir)
    assert last["finalize"] is None
    # The gap the wipe marker closes: once the barrier is cleared, neither
    # A4 nor A9 hides the old run, so only the marker keeps it unserved.
    assert clear_reset_barrier(pid)
    assert read_reset_barrier(pid) is None
    last = _journal_last_runs(pid, state, barrier_active=False, idx_dir=idx_dir)
    assert last["finalize"] is None


def test_failed_forced_solo_regenerate_hides_its_pre_wipe_stage_verdict(project, pipeline):
    """Regenerate is forced by default, so U15 deletes the stage's files
    before its worker runs, and nothing restores them when the worker
    fails. The solo run is journaled under its stage id (R8) and leaves
    status() once it ends, so finalize's older verdict for that stage must
    not be served over the deleted files: the stage reads the Regenerate's
    own failure (U1). The other stages' verdicts still describe their own
    outputs."""
    from prep.api.routers.pipeline import _journal_last_runs
    from prep.services.pipeline.stages import StageId

    pid, idx_dir = project
    _old_finalize_run(pid)
    (idx_dir / "atlas.json").write_text("{}", encoding="utf-8")

    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        return_value=_boom,
    ):
        assert pipeline.run_single_stage(pid, StageId.ATLAS, force=True) is True
        _settle(pipeline, pid)
    # The Regenerate really failed, live and in the journal: a patch that
    # missed the worker would leave a completed run and still pass below.
    assert pipeline._runs[(pid, "atlas")].state.value == "failed"
    solo = pj_mod.journal.get_latest_run(pid, "atlas")
    assert solo is not None
    assert solo.status == "failed"
    assert solo.stage_results == {"atlas": "failed"}
    assert not (idx_dir / "atlas.json").exists()
    assert set(read_rebuild_wiped_at(idx_dir)) == {"finalize.atlas"}
    state = pipeline.status(pid)
    assert state["finalize"] is None
    last = _journal_last_runs(pid, state, barrier_active=False, idx_dir=idx_dir)
    assert last["finalize"] is not None
    assert last["finalize"]["stage_results"] == {
        **{s: "completed" for s in FIN if s != "atlas"}, "atlas": "failed",
    }


def test_successful_forced_solo_regenerate_keeps_an_unrelated_failed_verdict(project, pipeline):
    """A Regenerate of atlas says nothing about concepts: finalize's older
    concepts failure still explains that row."""
    from prep.api.routers.pipeline import _journal_last_runs
    from prep.services.pipeline.stages import StageId

    pid, idx_dir = project
    j = pj_mod.journal
    run_id = j.start_run(pid, "finalize", FIN)
    j.stage_completed(run_id, "atlas")
    j.stage_completed(run_id, "rules")
    j.stage_failed(run_id, "concepts", "boom")

    with _instant_workers():
        assert pipeline.run_single_stage(pid, StageId.ATLAS, force=True) is True
        _settle(pipeline, pid)
    # The Regenerate itself succeeded (journaled under its stage id, R8),
    # and stamped only its own stage.
    solo = j.get_latest_run(pid, "atlas")
    assert solo is not None
    assert solo.status == "completed"
    assert solo.stage_results == {"atlas": "completed"}
    assert set(read_rebuild_wiped_at(idx_dir)) == {"finalize.atlas"}
    state = pipeline.status(pid)
    assert state["finalize"] is None
    last = _journal_last_runs(pid, state, barrier_active=False, idx_dir=idx_dir)
    assert last["finalize"] is not None
    assert last["finalize"]["run_id"] == run_id
    # atlas reads the Regenerate's own, newer verdict (U1).
    assert last["finalize"]["stage_results"] == {
        "atlas": "completed", "rules": "completed", "concepts": "failed",
    }


def test_finalize_group_stages_do_not_stamp_the_marker(project, pipeline):
    """Only a solo run stamps at stage start: a finalize group run's own
    journal row is newer than any wipe it does."""
    pid, idx_dir = project
    # As a forced rebuild's chain leaves it, so U15 wipes each stage.
    pipeline._force_from_start_runs.add(pid)
    with _instant_workers():
        assert pipeline.run_finalize(pid, force_from_start=True) is True
        _settle(pipeline, pid)
    assert not (idx_dir / REBUILD_WIPED_AT_FILENAME).exists()


def test_completed_rebuild_serves_its_own_finalize_run(project, pipeline):
    from prep.api.routers.pipeline import _journal_last_runs

    pid, idx_dir = project
    old = _old_finalize_run(pid)
    with _instant_workers():
        assert pipeline.run_fast_sync(pid, force_from_start=True) is True
        _settle(pipeline, pid)
    last = _journal_last_runs(pid, {}, barrier_active=False, idx_dir=idx_dir)
    assert last["finalize"] is not None
    assert last["finalize"]["run_id"] != old
    assert last["finalize"]["status"] == "completed"


def test_unforced_fast_sync_writes_no_marker(project, pipeline):
    pid, idx_dir = project
    with _instant_workers():
        pipeline.run_fast_sync(pid)
        _settle(pipeline, pid)
    assert not (idx_dir / REBUILD_WIPED_AT_FILENAME).exists()


def test_wipe_marker_is_written_before_the_stores_are_cleared(project, pipeline):
    """Safe direction: a status build between the two never sees emptied
    stores without the marker."""
    from prep.services.concept_store import concept_store

    pid, idx_dir = project
    seen: list[bool] = []

    def _clear(_pid):
        seen.append((idx_dir / REBUILD_WIPED_AT_FILENAME).exists())
        return 0

    with patch.object(concept_store, "clear_project", side_effect=_clear):
        pipeline._wipe_rebuild_caches(pid, scope="fast_sync")
    assert seen == [True]


def test_wipe_marker_merges_and_survives_a_garbled_file(project, pipeline):
    pid, idx_dir = project
    path = idx_dir / REBUILD_WIPED_AT_FILENAME
    path.write_text(json.dumps({"other": 1.0, "finalize": 2.0}), encoding="utf-8")
    pipeline._wipe_rebuild_caches(pid, scope="fast_sync")
    marker = read_rebuild_wiped_at(idx_dir)
    assert marker["other"] == 1.0
    assert marker["finalize"] > 2.0

    path.write_text("{not json", encoding="utf-8")
    pipeline._wipe_rebuild_caches(pid, scope="deep_enrichment")
    assert set(read_rebuild_wiped_at(idx_dir)) == {"finalize"}
    assert not list(idx_dir.glob("*.tmp"))


def test_read_rebuild_wiped_at_ignores_non_numeric_values(tmp_path: Path):
    (tmp_path / REBUILD_WIPED_AT_FILENAME).write_text(
        json.dumps({"finalize": 5, "deep_enrichment": "x", "fast_sync": True}),
        encoding="utf-8",
    )
    assert read_rebuild_wiped_at(tmp_path) == {"finalize": 5.0}
    assert read_rebuild_wiped_at(tmp_path / "missing") == {}
