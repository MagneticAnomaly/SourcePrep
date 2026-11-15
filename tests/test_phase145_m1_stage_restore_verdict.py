"""Phase 145 v2 M1 (review) — a Recover restore is a "restored_from_backup" verdict.

Before M1 no row resolved to 'error', so the Recover panel showed only on
warning or stale rows, and a restore cleared it once the restored files
made the cold state complete. M1 resolves rows from the stage's verdict
first, so a failed stage renders 'error' and offers Recover. The restore
endpoint only copied files: the verdict stayed "failed", live and in the
journal, so the row stayed red over the restored output and kept offering
Recover until the group ran again, and after a restart too.

After: the restore records "restored_from_backup" (REFERENCE §1.1) in the
ended in-memory run that covers the stage and in the journal row
last_runs serves, so /pipeline/status carries it either way and the
dashboard renders the row complete.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.api.routers.pipeline import _zero_output_stages
from prep.core.project_registry import ProjectRegistry, project_index_dir
from prep.server import app
from prep.services import pipeline_journal as pj_mod
from prep.services.pipeline.stages import stage_manifest_name
from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine
from prep.services.pipeline_journal import PipelineJournal
from prep.services.pipeline_orchestrator import pipeline_orchestrator
from prep.services.project_helpers import require_project

DEEP = ["enrichment", "group_reasoning", "clustering", "deepening", "deep_knowledge"]
FIN = ["atlas", "rules", "concepts", "audit", "antibodies"]


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    server._project_trace_indexes.clear()
    j = PipelineJournal()
    j.init(tmp_path / "journal.db")
    monkeypatch.setattr(pj_mod, "journal", j)
    yield TestClient(app), j, tmp_path
    pids = {p.id for p in reg.list_projects()}
    for key in [k for k in pipeline_orchestrator._runs if k[0] in pids]:
        pipeline_orchestrator._runs.pop(key, None)
    j.close()


def _add_project(c: TestClient, root: Path) -> tuple[str, Path]:
    res = c.post("/projects", json={"path": str(root), "name": "t", "mode": "embedded"})
    assert res.status_code == 200
    pid = str(res.json()["data"]["project"]["id"])
    idx_dir = Path(project_index_dir(require_project(pid)))
    idx_dir.mkdir(parents=True, exist_ok=True)
    return pid, idx_dir


def _seed_golden(idx_dir: Path, stage_id: str) -> None:
    golden = idx_dir / ".checkpoints" / "_golden"
    golden.mkdir(parents=True, exist_ok=True)
    (golden / stage_manifest_name(stage_id)).write_text('{"status":"complete"}')


def _restore(c: TestClient, pid: str, stage_id: str) -> None:
    res = c.post(
        f"/projects/{pid}/pipeline/stages/{stage_id}/restore",
        json={"snapshot_id": "golden"},
    )
    assert res.status_code == 200, res.text


def _status(c: TestClient, pid: str) -> dict:
    from prep.api.routers.pipeline import _status_cache, _status_cache_lock
    with _status_cache_lock:
        _status_cache.pop(pid, None)
    res = c.get(f"/projects/{pid}/pipeline/status")
    assert res.status_code == 200
    return res.json()["data"]


def _failed_run(pid: str, group: str, stages: list[str], failed_at: int) -> PipelineGroupStateMachine:
    sm = PipelineGroupStateMachine(project_id=pid, group=group, stages=stages)
    assert sm.transition(Event.START)
    for _ in range(failed_at):
        assert sm.transition(Event.STAGE_COMPLETED)
    assert sm.transition(Event.STAGE_FAILED, detail=f"Stage {stages[failed_at]} failed: boom")
    pipeline_orchestrator._runs[(pid, group)] = sm
    return sm


def test_restore_replaces_a_failed_live_verdict(client):
    c, _, root = client
    pid, idx_dir = _add_project(c, root)
    sm = _failed_run(pid, "deep_enrichment", DEEP, failed_at=2)
    assert sm.stage_errors == {"clustering": "Stage clustering failed: boom"}
    _seed_golden(idx_dir, "clustering")

    _restore(c, pid, "clustering")

    assert sm.stage_results == {
        "enrichment": "completed", "group_reasoning": "completed",
        "clustering": "restored_from_backup",
    }
    assert sm.stage_errors == {}
    deep = _status(c, pid)["deep_enrichment"]
    assert deep["phase"] == "failed"  # the run's own outcome is history
    assert deep["stage_results"]["clustering"] == "restored_from_backup"
    assert "clustering" not in deep["stage_errors"]


def test_restore_replaces_a_failed_journal_verdict(client):
    # After a restart: no live run, last_runs serves the journal row.
    c, j, root = client
    pid, idx_dir = _add_project(c, root)
    run_id = j.start_run(pid, "deep_enrichment", DEEP)
    j.stage_completed(run_id, "enrichment")
    j.stage_completed(run_id, "group_reasoning")
    j.stage_failed(run_id, "clustering", "boom")
    _seed_golden(idx_dir, "clustering")

    _restore(c, pid, "clustering")

    entry = j.get_run(run_id)
    assert entry.status == "failed"
    assert entry.stage_results["clustering"] == "restored_from_backup"
    last = _status(c, pid)["last_runs"]["deep_enrichment"]
    assert last["stage_results"] == {
        "enrichment": "completed", "group_reasoning": "completed",
        "clustering": "restored_from_backup",
    }


def test_restore_of_a_finalize_stage_writes_whichever_row_is_served(client):
    # A newer failed solo Regenerate is served over the finalize row (U1),
    # so both rows must carry the restore.
    c, j, root = client
    pid, idx_dir = _add_project(c, root)
    fin = j.start_run(pid, "finalize", FIN)
    for s in FIN:
        j.stage_completed(fin, s)
    j.run_completed(fin)
    solo = j.start_run(pid, "atlas", ["atlas"])
    j.stage_failed(solo, "atlas", "solo boom")
    conn = j._require_conn()
    conn.execute(
        "UPDATE pipeline_runs SET finished_at = ? WHERE run_id = ?",
        (j.get_run(fin).finished_at + 1, solo),
    )
    conn.commit()
    assert _status(c, pid)["last_runs"]["finalize"]["stage_results"]["atlas"] == "failed"
    _seed_golden(idx_dir, "atlas")

    _restore(c, pid, "atlas")

    assert j.get_run(fin).stage_results["atlas"] == "restored_from_backup"
    assert j.get_run(solo).stage_results["atlas"] == "restored_from_backup"
    last = _status(c, pid)["last_runs"]["finalize"]
    assert last["stage_results"]["atlas"] == "restored_from_backup"


def test_restore_of_a_finalize_stage_reaches_a_live_solo_run(client):
    # status() overlays the newer solo run's verdict onto the group run's.
    c, _, root = client
    pid, idx_dir = _add_project(c, root)
    fin = PipelineGroupStateMachine(project_id=pid, group="finalize", stages=FIN)
    assert fin.transition(Event.START)
    for _ in FIN:
        assert fin.transition(Event.STAGE_COMPLETED)
    assert fin.transition(Event.ALL_STAGES_DONE)
    pipeline_orchestrator._runs[(pid, "finalize")] = fin
    solo = _failed_run(pid, "atlas", ["atlas"], failed_at=0)
    solo.finished_at = (fin.finished_at or 0.0) + 1
    assert _status(c, pid)["finalize"]["stage_results"]["atlas"] == "failed"
    _seed_golden(idx_dir, "atlas")

    _restore(c, pid, "atlas")

    assert solo.stage_results == {"atlas": "restored_from_backup"}
    assert fin.stage_results["atlas"] == "restored_from_backup"
    view = _status(c, pid)["finalize"]
    assert view["stage_results"]["atlas"] == "restored_from_backup"
    assert "atlas" not in view["stage_errors"]


@pytest.mark.parametrize("phase", ["running", "paused"])
def test_restore_leaves_an_active_or_paused_run_alone(client, phase):
    # The run decides the stage itself; the journal row behind it is not
    # served while it exists, so it is not written either.
    c, j, root = client
    pid, idx_dir = _add_project(c, root)
    old = j.start_run(pid, "deep_enrichment", DEEP)
    j.stage_failed(old, "enrichment", "boom")
    sm = PipelineGroupStateMachine(project_id=pid, group="deep_enrichment", stages=DEEP)
    assert sm.transition(Event.START)
    assert sm.transition(Event.STAGE_COMPLETED)
    if phase == "paused":
        assert sm.transition(Event.PAUSE)
        assert sm.transition(Event.STAGE_FLUSHED)
    pipeline_orchestrator._runs[(pid, "deep_enrichment")] = sm
    _seed_golden(idx_dir, "enrichment")

    _restore(c, pid, "enrichment")

    assert sm.stage_results == {"enrichment": "completed"}
    assert j.get_run(old).stage_results == {"enrichment": "failed"}


def test_restore_without_any_run_still_restores(client):
    c, _, root = client
    pid, idx_dir = _add_project(c, root)
    _seed_golden(idx_dir, "clustering")
    _restore(c, pid, "clustering")
    assert (idx_dir / stage_manifest_name("clustering")).is_file()
    assert _status(c, pid)["last_runs"]["deep_enrichment"] is None


def test_restored_verdict_with_an_empty_artifact_is_zero_output():
    # A restored snapshot with no modules is as empty as a completed run's.
    state = {"deep_enrichment": {"stage_results": {"clustering": "restored_from_backup"}}}
    assert _zero_output_stages(state, {}, {"clustering": {"module_count": 0}}) == ["clustering"]
    last = {"deep_enrichment": {"stage_results": {"clustering": "restored_from_backup"}}}
    assert _zero_output_stages({}, last, {"clustering": {"module_count": 0}}) == ["clustering"]


@pytest.mark.parametrize("ended", [True, False])
def test_state_machine_writes_the_restore_only_on_an_ended_run(ended):
    sm = PipelineGroupStateMachine(project_id="p", group="deep_enrichment", stages=DEEP)
    assert sm.transition(Event.START)
    if ended:
        assert sm.transition(Event.STAGE_FAILED, detail="boom")
    before = dict(sm.stage_results)
    assert sm.record_restored_from_backup("enrichment") is ended
    if ended:
        assert sm.stage_results["enrichment"] == "restored_from_backup"
        assert "enrichment" not in sm.stage_errors
    else:
        assert sm.stage_results == before
    # A stage the run does not cover is never written.
    assert sm.record_restored_from_backup("atlas") is False
    assert "atlas" not in sm.stage_results
