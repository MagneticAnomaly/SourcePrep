"""Phase 145 v2 M1 Task 2 — durable verdicts and same-snapshot zero output.

last_runs: after a daemon restart the orchestrator holds no run for most
groups, so the dashboard lost every stage verdict (EVIDENCE E8). The
journal keeps them; /pipeline/status now returns the latest journal run
for each group with no live run, if that run finished (A12), while no
group runs (A4), unless a forced rebuild wiped that group's outputs after
the run finished (rebuild_wiped_at.json); a forced solo Regenerate's
per-stage stamp drops only that stage's verdict. A tie with a stamp counts
as before the wipe. A solo Regenerate is journaled under its stage id; its
verdict replaces finalize's for that stage when it finished later (U1).

zero_output_stages: completed stages whose artifact is empty, for the
stages where empty means a silent failure (REFERENCE §7.3).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal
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
FAST = ["structural", "inferred_edges", "catalogue", "validation", "knowledge"]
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
    _finish(j, pid, "fast_sync", FAST, FAST)
    # The helper keys off the orchestrator's real status() field.
    assert "any_running" in pipeline_orchestrator.status(pid)

    idle = {"fast_sync": {"phase": "completed"}, "any_running": False}
    last = _journal_last_runs(pid, idle, barrier_active=False, idx_dir=root)
    assert last["finalize"] is not None
    # A group with an in-memory run is served live, never from the journal.
    assert last["fast_sync"] is None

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


# A tie hides: the stamp is written before the wipe, so a run (or verdict)
# that finished at its stamp finished at or before the wipe.

def test_group_wipe_stamp_equal_to_finished_at_hides_the_run(client):
    _, j, root = client
    run_id = _finish(j, "p1", "finalize", FIN, FIN)
    _write_wiped_at(root, {"finalize": j.get_run(run_id).finished_at})
    assert _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)["finalize"] is None


def test_stage_wipe_stamp_equal_to_finished_at_drops_the_verdict(client):
    _, j, root = client
    run_id = _finish(j, "p1", "finalize", FIN, FIN)
    _write_wiped_at(root, {"finalize.atlas": j.get_run(run_id).finished_at})
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["finalize"] is not None
    assert last["finalize"]["stage_results"] == {s: "completed" for s in FIN if s != "atlas"}


# ── U1: a finalize stage's verdict is the newest finished run's. A solo
# Regenerate (run_single_stage) is journaled under its stage id, so
# get_latest_run(pid, "finalize") never sees it ──

def _set_finished_at(j: PipelineJournal, run_id: str, ts: float) -> None:
    """Pin a row's finished_at so the newer-than comparisons are exact."""
    conn = j._require_conn()
    conn.execute("UPDATE pipeline_runs SET finished_at = ? WHERE run_id = ?", (ts, run_id))
    conn.commit()


def _group(j: PipelineJournal, results: dict[str, str], finished_at: float) -> str:
    run_id = j.start_run("p1", "finalize", FIN)
    for sid, val in results.items():
        if val == "completed":
            j.stage_completed(run_id, sid)
        else:
            j.stage_failed(run_id, sid, "boom")
    if "failed" not in results.values():
        j.run_completed(run_id)
    _set_finished_at(j, run_id, finished_at)
    return run_id


SoloVerdict = Literal["completed", "failed", "legacy_cancelled", "running"]


def _solo(
    j: PipelineJournal, stage: str, verdict: SoloVerdict, finished_at: float | None,
) -> str:
    run_id = j.start_run("p1", stage, [stage])
    if verdict == "completed":
        j.stage_completed(run_id, stage)
        j.run_completed(run_id)
    elif verdict == "failed":
        j.stage_failed(run_id, stage, "solo boom")
    elif verdict == "legacy_cancelled":
        j.stage_failed(run_id, stage, "Cancelled by user")
        j.run_cancelled(run_id)
    elif verdict == "running":
        pass  # started, never finished: a crashed or paused Regenerate
    else:
        raise ValueError(f"unknown solo verdict {verdict!r}")
    if finished_at is not None:
        _set_finished_at(j, run_id, finished_at)
    return run_id


def _finalize_last(root: Path, barrier_active: bool = False) -> dict | None:
    return _journal_last_runs("p1", {}, barrier_active=barrier_active, idx_dir=root)["finalize"]


def test_newer_successful_solo_replaces_a_failed_finalize_verdict(client):
    _, j, root = client
    run_id = _group(j, {"atlas": "failed"}, finished_at=100.0)
    _solo(j, "atlas", "completed", finished_at=200.0)
    last = _finalize_last(root)
    assert last["run_id"] == run_id
    assert last["status"] == "failed"  # the row as recorded
    assert last["stage_results"] == {"atlas": "completed"}


def test_newer_failed_solo_replaces_a_completed_finalize_verdict(client):
    _, j, root = client
    _group(j, dict.fromkeys(FIN, "completed"), finished_at=100.0)
    _solo(j, "atlas", "failed", finished_at=200.0)
    assert _finalize_last(root)["stage_results"] == {
        **dict.fromkeys(FIN, "completed"), "atlas": "failed",
    }


@pytest.mark.parametrize("solo_finished_at", [50.0, 100.0])
def test_solo_not_newer_than_the_finalize_run_does_not_replace_it(client, solo_finished_at):
    _, j, root = client
    _solo(j, "atlas", "failed", finished_at=solo_finished_at)
    _group(j, dict.fromkeys(FIN, "completed"), finished_at=100.0)
    assert _finalize_last(root)["stage_results"] == dict.fromkeys(FIN, "completed")


def test_unfinished_solo_row_does_not_replace_the_finalize_verdict(client):
    # A crashed or paused Regenerate decided nothing.
    _, j, root = client
    _group(j, dict.fromkeys(FIN, "completed"), finished_at=100.0)
    _solo(j, "atlas", "running", finished_at=None)
    assert _finalize_last(root)["stage_results"] == dict.fromkeys(FIN, "completed")


def test_solo_rows_without_a_finalize_entry_serve_nothing(client):
    _, j, root = client
    _solo(j, "atlas", "completed", finished_at=200.0)
    assert _finalize_last(root) is None


def test_legacy_cancelled_solo_row_reports_the_stop(client):
    _, j, root = client
    _group(j, dict.fromkeys(FIN, "completed"), finished_at=100.0)
    _solo(j, "atlas", "legacy_cancelled", finished_at=200.0)
    assert _finalize_last(root)["stage_results"]["atlas"] == "user_stopped"


def test_legacy_cancel_mapping_stays_with_its_own_row(client):
    # A cancelled finalize row maps its own legacy "failed"; a newer solo
    # failure for another stage is a real failure.
    _, j, root = client
    run_id = j.start_run("p1", "finalize", FIN)
    j.stage_failed(run_id, "atlas", "Cancelled by user")
    j.run_cancelled(run_id)
    _set_finished_at(j, run_id, 100.0)
    _solo(j, "rules", "failed", finished_at=200.0)
    assert _finalize_last(root)["stage_results"] == {"atlas": "user_stopped", "rules": "failed"}


def test_solo_verdict_after_its_stamp_restores_an_entry_the_stamp_emptied(client):
    # The forced Regenerate stamped atlas before wiping it, then succeeded.
    _, j, root = client
    _group(j, {"atlas": "failed"}, finished_at=100.0)
    _write_wiped_at(root, {"finalize.atlas": 150.0})
    _solo(j, "atlas", "completed", finished_at=200.0)
    assert _finalize_last(root)["stage_results"] == {"atlas": "completed"}


@pytest.mark.parametrize("stamp", [200.0, 250.0])
def test_solo_verdict_at_or_before_its_stamp_is_not_served(client, stamp):
    _, j, root = client
    _group(j, dict.fromkeys(FIN, "completed"), finished_at=100.0)
    _solo(j, "atlas", "failed", finished_at=200.0)
    _write_wiped_at(root, {"finalize.atlas": stamp})
    assert _finalize_last(root)["stage_results"] == {
        s: "completed" for s in FIN if s != "atlas"
    }


def test_group_wipe_still_hides_finalize_despite_newer_solo_rows(client):
    _, j, root = client
    _group(j, dict.fromkeys(FIN, "completed"), finished_at=100.0)
    _write_wiped_at(root, {"finalize": 150.0})
    _solo(j, "atlas", "completed", finished_at=200.0)
    assert _finalize_last(root) is None


def test_barrier_keeps_a_newer_solo_failure(client):
    _, j, root = client
    _group(j, dict.fromkeys(FIN, "completed"), finished_at=100.0)
    _solo(j, "atlas", "failed", finished_at=200.0)
    assert _finalize_last(root, barrier_active=True)["stage_results"] == {"atlas": "failed"}


def test_solo_overlay_reaches_the_status_endpoint(client):
    c, j, root = client
    pid = _add_project(c, root)
    run_id = j.start_run(pid, "finalize", FIN)
    j.stage_failed(run_id, "atlas", "boom")
    solo = j.start_run(pid, "atlas", ["atlas"])
    j.stage_completed(solo, "atlas")
    j.run_completed(solo)
    _set_finished_at(j, solo, j.get_run(run_id).finished_at + 1)
    assert _status(c, pid)["last_runs"]["finalize"]["stage_results"] == {"atlas": "completed"}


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


# ── Legacy worker skips (M1 review): before A3 a worker-reported skip was
# journaled "completed". Its stage keeps the skip signature on disk: a
# manifest with no finished_at (a skip return has no _stage_timing) over a
# missing or empty output file ──

def _manifest(idx_dir: Path, stage: str, **fields: object) -> None:
    from prep.services.pipeline.stages import stage_manifest_name
    (idx_dir / stage_manifest_name(stage)).write_text(
        json.dumps({"stage_id": stage, **fields}), encoding="utf-8",
    )


def test_legacy_completed_worker_skip_is_served_as_skipped(client):
    _, j, root = client
    _finish(j, "p1", "deep_enrichment", DEEP, DEEP)
    _manifest(root, "enrichment")  # no finished_at, no trace_epistemic.jsonl
    _manifest(root, "clustering")
    (root / "trace_modules.jsonl").write_text("", encoding="utf-8")
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    verdicts = last["deep_enrichment"]["stage_results"]
    assert verdicts["enrichment"] == "skipped"
    assert verdicts["clustering"] == "skipped"
    # No manifest at all: not the skip signature, so not remapped.
    assert verdicts["group_reasoning"] == "completed"
    counts = {"enrichment": {"enriched_nodes": 0}, "clustering": {"module_count": 0}}
    assert _zero_output_stages({}, last, counts) == []


@pytest.mark.parametrize("case", ["finished_manifest", "output_present", "no_output_file"])
def test_completed_verdict_without_the_skip_signature_is_kept(client, case):
    _, j, root = client
    _finish(j, "p1", "deep_enrichment", DEEP, DEEP)
    stage = "enrichment"
    if case == "finished_manifest":
        # The worker finished and wrote nothing: a silent failure.
        _manifest(root, stage, finished_at="2026-10-17T00:00:00+00:00")
    elif case == "output_present":
        _manifest(root, stage)
        (root / "trace_epistemic.jsonl").write_text('{"id": "n1"}\n', encoding="utf-8")
    else:
        # deep_knowledge has no output file, so the manifest signature can
        # never match it; with an input to embed its build was not empty.
        stage = "deep_knowledge"
        _manifest(root, stage)
        (root / "trace_augmented.jsonl").write_text('{"node_id": "n1"}\n', encoding="utf-8")
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["deep_enrichment"]["stage_results"][stage] == "completed"


# ── Legacy empty knowledge builds (M1 final review): until then a
# knowledge build with nothing to embed was journaled "completed", and its
# return carried _stage_timing, so its manifest has finished_at. Neither
# knowledge stage has an output file. KnowledgeIndex.build reads only
# trace_augmented, trace_epistemic and trace_modules; with all three missing
# or empty it can only have returned status "empty" ──

def test_legacy_completed_empty_knowledge_build_is_served_as_skipped(client):
    _, j, root = client
    _finish(j, "p1", "fast_sync", FAST, FAST)
    _finish(j, "p1", "deep_enrichment", DEEP, DEEP)
    for stage in ("knowledge", "deep_knowledge"):
        _manifest(root, stage, finished_at="2026-10-01T00:00:00+00:00")
    (root / "trace_modules.jsonl").write_text("", encoding="utf-8")
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["fast_sync"]["stage_results"]["knowledge"] == "skipped"
    assert last["deep_enrichment"]["stage_results"]["deep_knowledge"] == "skipped"
    counts = {"knowledge": {"chunks_embedded": 0}, "deep_knowledge": {"deep_chunks_embedded": 0}}
    assert _zero_output_stages({}, last, counts) == []


@pytest.mark.parametrize(
    "input_file", ["trace_augmented.jsonl", "trace_epistemic.jsonl", "trace_modules.jsonl"],
)
def test_completed_knowledge_build_with_an_input_is_kept(client, input_file):
    _, j, root = client
    _finish(j, "p1", "fast_sync", FAST, FAST)
    _finish(j, "p1", "deep_enrichment", DEEP, DEEP)
    (root / input_file).write_text('{"node_id": "n1"}\n', encoding="utf-8")
    last = _journal_last_runs("p1", {}, barrier_active=False, idx_dir=root)
    assert last["fast_sync"]["stage_results"]["knowledge"] == "completed"
    assert last["deep_enrichment"]["stage_results"]["deep_knowledge"] == "completed"
    counts = {"knowledge": {"chunks_embedded": 0}, "deep_knowledge": {"deep_chunks_embedded": 0}}
    assert _zero_output_stages({}, last, counts) == ["knowledge", "deep_knowledge"]


def test_no_llm_project_pre_m1_rows_flag_nothing_at_the_status_endpoint(client):
    """The upgrade path: a no-LLM project's pre-M1 rows journaled every stage
    "completed". The no-LLM workers' skip returns left manifests without
    finished_at; the empty knowledge builds' returns were timed."""
    from prep.core.project_registry import project_index_dir
    from prep.services.project_helpers import require_project
    c, j, root = client
    pid = _add_project(c, root)
    idx_dir = Path(project_index_dir(require_project(pid)))
    idx_dir.mkdir(parents=True, exist_ok=True)
    _finish(j, pid, "fast_sync", FAST, FAST)
    _finish(j, pid, "deep_enrichment", DEEP, DEEP)
    for stage in ("catalogue", "enrichment", "clustering"):
        _manifest(idx_dir, stage)
    for stage in ("knowledge", "deep_knowledge"):
        _manifest(idx_dir, stage, finished_at="2026-10-01T00:00:00+00:00")
    data = _status(c, pid)
    fast = data["last_runs"]["fast_sync"]["stage_results"]
    deep = data["last_runs"]["deep_enrichment"]["stage_results"]
    assert fast["catalogue"] == fast["knowledge"] == "skipped"
    assert deep["enrichment"] == deep["clustering"] == deep["deep_knowledge"] == "skipped"
    for stage in ("catalogue", "knowledge", "enrichment", "clustering", "deep_knowledge"):
        assert stage not in data["zero_output_stages"]


def test_legacy_skip_mapping_reaches_the_status_endpoint(client):
    from prep.core.project_registry import project_index_dir
    from prep.services.project_helpers import require_project
    c, j, root = client
    pid = _add_project(c, root)
    idx_dir = Path(project_index_dir(require_project(pid)))
    idx_dir.mkdir(parents=True, exist_ok=True)
    _finish(j, pid, "deep_enrichment", DEEP, DEEP)
    _manifest(idx_dir, "enrichment")
    data = _status(c, pid)
    assert data["last_runs"]["deep_enrichment"]["stage_results"]["enrichment"] == "skipped"
    assert "enrichment" not in data["zero_output_stages"]


# ── deep_knowledge (M1 review): its count comes from its manifest, written
# after STAGE_COMPLETED has set the live verdict ──

def test_live_completed_deep_knowledge_waits_for_its_manifest():
    state = {"deep_enrichment": {"stage_results": {"deep_knowledge": "completed"}}}
    data = {"deep_knowledge": {"deep_chunks_embedded": 0}}
    pending = frozenset({"deep_knowledge"})
    assert _zero_output_stages(state, {}, data, live_count_pending=pending) == []
    assert _zero_output_stages(state, {}, data) == ["deep_knowledge"]


def test_journal_deep_knowledge_verdict_is_judged_even_when_pending():
    # No run is writing the manifest, so nothing is imminent.
    last = {"deep_enrichment": {"stage_results": {"deep_knowledge": "completed"}}}
    data = {"deep_knowledge": {"deep_chunks_embedded": 0}}
    pending = frozenset({"deep_knowledge"})
    assert _zero_output_stages({}, last, data, live_count_pending=pending) == ["deep_knowledge"]


def test_status_does_not_flag_live_deep_knowledge_before_its_manifest(client):
    from prep.core.project_registry import project_index_dir
    from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine
    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    from prep.services.project_helpers import require_project
    c, _, root = client
    pid = _add_project(c, root)
    idx_dir = Path(project_index_dir(require_project(pid)))
    idx_dir.mkdir(parents=True, exist_ok=True)
    sm = PipelineGroupStateMachine(project_id=pid, group="deep_enrichment", stages=DEEP)
    assert sm.transition(Event.START)
    for _ in DEEP:
        assert sm.transition(Event.STAGE_COMPLETED)
    pipeline_orchestrator._runs[(pid, "deep_enrichment")] = sm
    try:
        # STAGE_COMPLETED has fired; the manifest write has not happened yet.
        assert "deep_knowledge" not in _status(c, pid)["zero_output_stages"]
        # The manifest lands with no items: a completed, empty stage.
        (idx_dir / "deep_knowledge_manifest.json").write_text("{}", encoding="utf-8")
        assert "deep_knowledge" in _status(c, pid)["zero_output_stages"]
    finally:
        pipeline_orchestrator._runs.pop((pid, "deep_enrichment"), None)
