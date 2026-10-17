"""Phase 145 v2 M1 Task 2 — durable verdicts and same-snapshot zero output.

last_runs: after a daemon restart the orchestrator holds no run for most
groups, so the dashboard lost every stage verdict (EVIDENCE E8). The
journal keeps them; /pipeline/status now returns the latest journal run
for each group with no live run, if that run finished (A12), while no
group runs (A4), unless a forced rebuild wiped that group's outputs after
the run finished (rebuild_wiped_at.json); a forced solo Regenerate's
per-stage stamp drops only that stage's verdict.

zero_output_stages: completed stages whose artifact is empty, for the
stages where empty means a silent failure (REFERENCE §7.3).
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.api.routers.pipeline import _journal_last_runs, _zero_output_stages
from prep.core.project_registry import ProjectRegistry
from prep.server import app
from prep.services import pipeline_journal as pj_mod
from prep.services.pipeline_journal import PipelineJournal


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
    j.close()


def _add_project(c: TestClient, root: Path) -> str:
    res = c.post("/projects", json={"path": str(root), "name": "t", "mode": "embedded"})
    assert res.status_code == 200
    return str(res.json()["data"]["project"]["id"])


def _status(c: TestClient, pid: str) -> dict:
    from prep.api.routers.pipeline import _status_cache, _status_cache_lock
    with _status_cache_lock:
        _status_cache.pop(pid, None)
    res = c.get(f"/projects/{pid}/pipeline/status")
    assert res.status_code == 200
    return res.json()["data"]


def _finish(
    j: PipelineJournal, pid: str, group: str, stages: list[str], completed: list[str],
) -> str:
    run_id = j.start_run(pid, group, stages)
    for s in completed:
        j.stage_completed(run_id, s)
    j.run_completed(run_id)
    return run_id


GROUPS = ("fast_sync", "deep_enrichment", "finalize")
FIN = ["atlas", "rules", "concepts", "audit", "antibodies"]
DEEP = ["enrichment", "group_reasoning", "clustering", "deepening", "deep_knowledge"]


def test_no_journal_rows_gives_null_last_runs(client):
    c, _, root = client
    pid = _add_project(c, root)
    data = _status(c, pid)
    assert data["last_runs"] == {"fast_sync": None, "deep_enrichment": None, "finalize": None}
    assert data["zero_output_stages"] == []


def test_latest_finished_run_is_reported_with_its_verdicts(client):
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "finalize", FIN, FIN)
    last = _status(c, pid)["last_runs"]["finalize"]
    assert last["source"] == "journal"
    assert last["status"] == "completed"
    assert last["stage_results"]["antibodies"] == "completed"


def test_running_journal_rows_are_ignored(client):
    c, j, root = client
    pid = _add_project(c, root)
    j.start_run(pid, "finalize", FIN)  # never finished
    assert _status(c, pid)["last_runs"]["finalize"] is None


def test_newer_unfinished_row_hides_an_older_finished_run(client):
    # A12: the latest run per group, if that run finished, not the latest
    # finished run. A newer paused, crashed or running row hides the older
    # one; accepted.
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "finalize", FIN, FIN)
    j.start_run(pid, "finalize", FIN)
    assert _status(c, pid)["last_runs"]["finalize"] is None


def test_status_reads_live_verdicts_before_any_artifact_count(client):
    # A5: a verdict read after the counts could be a fresh "completed"
    # paired with a pre-run count, which _zero_output_stages would flag.
    from prep.services.build_manager import build_manager
    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    c, _, root = client
    pid = _add_project(c, root)
    calls: list[str] = []
    real_status = pipeline_orchestrator.status
    real_trace_index = build_manager.get_project_trace_index

    def _spy_status(project_id):
        calls.append("status")
        return real_status(project_id)

    def _spy_trace_index(proj):
        calls.append("count")
        return real_trace_index(proj)

    with (
        patch.object(pipeline_orchestrator, "status", side_effect=_spy_status),
        patch.object(build_manager, "get_project_trace_index", side_effect=_spy_trace_index),
    ):
        _status(c, pid)
    assert "status" in calls and "count" in calls
    assert calls.index("status") < calls.index("count")


def test_legacy_cancelled_row_reports_the_stop_not_a_failure(client):
    # A2: before stage_stopped existed, a user cancel journaled the stage
    # as "failed" and then run_cancelled set the run "cancelled".
    c, j, root = client
    pid = _add_project(c, root)
    run_id = j.start_run(pid, "finalize", FIN)
    j.stage_completed(run_id, "atlas")
    j.stage_failed(run_id, "rules", "Cancelled by user")
    j.run_cancelled(run_id)
    last = _status(c, pid)["last_runs"]["finalize"]
    assert last["status"] == "cancelled"
    assert last["stage_results"] == {"atlas": "completed", "rules": "user_stopped"}


def test_real_failure_keeps_its_failed_verdict(client):
    c, j, root = client
    pid = _add_project(c, root)
    run_id = j.start_run(pid, "finalize", FIN)
    j.stage_completed(run_id, "atlas")
    j.stage_failed(run_id, "rules", "boom")
    last = _status(c, pid)["last_runs"]["finalize"]
    assert last["status"] == "failed"
    assert last["stage_results"] == {"atlas": "completed", "rules": "failed"}


def test_last_runs_suppressed_while_reset_barrier_active(client):
    from prep.services.pipeline.recovery import write_reset_barrier
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "finalize", FIN, FIN)
    assert write_reset_barrier(pid, "m1_test")
    assert _status(c, pid)["last_runs"]["finalize"] is None


def test_barrier_keeps_only_the_failure_that_explains_it(client):
    # A9: a stuck barrier must still show why it is stuck.
    from prep.services.pipeline.recovery import write_reset_barrier
    c, j, root = client
    pid = _add_project(c, root)
    run_id = j.start_run(pid, "finalize", FIN)
    j.stage_completed(run_id, "atlas")
    j.stage_failed(run_id, "rules", "boom")
    assert write_reset_barrier(pid, "m1_test")
    last = _status(c, pid)["last_runs"]["finalize"]
    assert last is not None
    assert last["status"] == "failed"
    assert last["stage_results"] == {"rules": "failed"}


def test_last_runs_suppressed_while_any_group_runs(client):
    # A4: a forced Fast rebuild wipes the concept/antibody stores and its
    # sync barrier clears at the fast boundary; an old finalize run must
    # not paint those stages complete while the deep phase runs.
    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "finalize", FIN, FIN)
    # The helper keys off the orchestrator's real status() field.
    assert "any_running" in pipeline_orchestrator.status(pid)

    idle = {"fast_sync": {"phase": "completed"}, "any_running": False}
    last = _journal_last_runs(pid, idle, barrier_active=False, idx_dir=root)
    assert last["finalize"] is not None

    running = {"fast_sync": {"phase": "running"}, "any_running": True}
    last = _journal_last_runs(pid, running, barrier_active=False, idx_dir=root)
    assert last == dict.fromkeys(GROUPS)


# ── Rebuild wipe marker: a forced rebuild that stops early leaves no live
# run and no barrier, but _wipe_rebuild_caches emptied finalize's stores ──

def _write_wiped_at(idx_dir: Path, payload: object) -> None:
    from prep.services.pipeline.orchestrator import REBUILD_WIPED_AT_FILENAME
    text = payload if isinstance(payload, str) else json.dumps(payload)
    (idx_dir / REBUILD_WIPED_AT_FILENAME).write_text(text, encoding="utf-8")


def test_journal_run_older_than_the_rebuild_wipe_is_not_served(client):
    _, j, root = client
    run_id = _finish(j, "p1", "finalize", FIN, FIN)
    finished_at = j.get_run(run_id).finished_at
    _write_wiped_at(root, {"finalize": finished_at + 1})
    assert _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)["finalize"] is None


def test_journal_run_newer_than_the_rebuild_wipe_is_served(client):
    _, j, root = client
    run_id = _finish(j, "p1", "finalize", FIN, FIN)
    finished_at = j.get_run(run_id).finished_at
    _write_wiped_at(root, {"finalize": finished_at - 1})
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["finalize"]["run_id"] == run_id


def test_wipe_marker_only_drops_the_groups_it_names(client):
    _, j, root = client
    _finish(j, "p1", "deep_enrichment", DEEP, DEEP)
    fin_id = _finish(j, "p1", "finalize", FIN, FIN)
    _write_wiped_at(root, {"finalize": j.get_run(fin_id).finished_at + 1})
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["finalize"] is None
    assert last["deep_enrichment"] is not None


# A forced solo Regenerate stamps "<group>.<stage>": only that stage's
# verdict predates what is on disk.

def test_stage_wipe_stamp_drops_only_that_stage_verdict(client):
    _, j, root = client
    run_id = _finish(j, "p1", "finalize", FIN, FIN)
    finished_at = j.get_run(run_id).finished_at
    _write_wiped_at(root, {"finalize.atlas": finished_at + 1, "finalize.rules": finished_at - 1})
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["finalize"]["run_id"] == run_id
    assert last["finalize"]["stage_results"] == {s: "completed" for s in FIN if s != "atlas"}


def test_entry_whose_every_verdict_was_wiped_is_not_served(client):
    _, j, root = client
    run_id = j.start_run("p1", "finalize", FIN)
    j.stage_failed(run_id, "atlas", "boom")
    _write_wiped_at(root, {"finalize.atlas": j.get_run(run_id).finished_at + 1})
    assert _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)["finalize"] is None


def test_stage_wipe_stamp_never_hides_an_entry_that_had_no_verdicts(client):
    _, j, root = client
    run_id = _finish(j, "p1", "finalize", FIN, [])
    _write_wiped_at(root, {"finalize.atlas": j.get_run(run_id).finished_at + 1})
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["finalize"]["run_id"] == run_id
    assert last["finalize"]["stage_results"] == {}


# Only a run (or verdict) that finished strictly before its stamp is
# dropped; a tie keeps it.

def test_group_wipe_stamp_equal_to_finished_at_keeps_the_run(client):
    _, j, root = client
    run_id = _finish(j, "p1", "finalize", FIN, FIN)
    _write_wiped_at(root, {"finalize": j.get_run(run_id).finished_at})
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["finalize"] is not None
    assert last["finalize"]["run_id"] == run_id


def test_stage_wipe_stamp_equal_to_finished_at_keeps_the_verdict(client):
    _, j, root = client
    run_id = _finish(j, "p1", "finalize", FIN, FIN)
    _write_wiped_at(root, {"finalize.atlas": j.get_run(run_id).finished_at})
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["finalize"] is not None
    assert last["finalize"]["stage_results"] == dict.fromkeys(FIN, "completed")


@pytest.mark.parametrize("payload", ["{not json", '["finalize"]', {"finalize": "soon"}])
def test_garbled_wipe_marker_counts_as_no_marker(client, payload):
    _, j, root = client
    _finish(j, "p1", "finalize", FIN, FIN)
    _write_wiped_at(root, payload)
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["finalize"] is not None


def test_status_endpoint_honours_the_wipe_marker(client):
    from prep.core.project_registry import project_index_dir
    from prep.services.project_helpers import require_project
    c, j, root = client
    pid = _add_project(c, root)
    run_id = _finish(j, pid, "finalize", FIN, FIN)
    idx_dir = Path(project_index_dir(require_project(pid)))
    idx_dir.mkdir(parents=True, exist_ok=True)
    _write_wiped_at(idx_dir, {"finalize": j.get_run(run_id).finished_at + 1})
    assert _status(c, pid)["last_runs"]["finalize"] is None


def test_completed_enrichment_with_empty_artifact_is_flagged(client):
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "deep_enrichment", DEEP, DEEP)  # no trace_epistemic.jsonl on disk
    assert "enrichment" in _status(c, pid)["zero_output_stages"]


def test_empty_antibodies_are_never_flagged(client):
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "finalize", FIN, FIN)  # no antibodies on disk
    assert "antibodies" not in _status(c, pid)["zero_output_stages"]


# ── _zero_output_stages is pure: pin the same-snapshot contract ──

def test_zero_output_requires_completed_verdict():
    state = {"deep_enrichment": {"stage_results": {}}}
    assert _zero_output_stages(state, {}, {"enrichment": {"enriched_nodes": 0}}) == []


def test_zero_output_ignores_skipped_verdict():
    # A3: a worker-reported skip (e.g. no LLM) did no work by design.
    state = {"deep_enrichment": {"stage_results": {"enrichment": "skipped"}}}
    assert _zero_output_stages(state, {}, {"enrichment": {"enriched_nodes": 0}}) == []


def test_zero_output_prefers_live_verdicts_over_journal():
    state = {"deep_enrichment": {"stage_results": {"enrichment": "failed"}}}
    last = {"deep_enrichment": {"stage_results": {"enrichment": "completed"}}}
    assert _zero_output_stages(state, last, {"enrichment": {"enriched_nodes": 0}}) == []


def test_zero_output_ignores_nonzero_and_missing_counts():
    state = {
        "deep_enrichment": {
            "stage_results": {"enrichment": "completed", "clustering": "completed"},
        },
    }
    data = {"enrichment": {"enriched_nodes": 12}, "clustering": {}}
    assert _zero_output_stages(state, {}, data) == []
