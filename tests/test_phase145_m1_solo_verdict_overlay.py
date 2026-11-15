"""Phase 145 M1 (U1): a finalize stage's verdict is the newest finished run's.

A solo Regenerate (run_single_stage) runs under its stage id as the group
key, e.g. (pid, "atlas"), and leaves status() once it ends. Before U1 the
finalize slot kept serving the finalize group run's verdict for that stage
whatever the Regenerate did after it: a successful retry of a failed atlas
still rendered error, and a failed forced Regenerate (U15 deleted
atlas.json) still rendered complete over the deleted files until a restart,
when the journal path answered differently again.

status() now overlays, onto a copy of a terminal finalize group run's
verdicts, the verdict of every terminal solo run that finished after it.
The run itself is not rewritten and keeps its phase. An active or paused
solo run is still surfaced through the slot as before (A6).
"""
from __future__ import annotations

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
    PipelineOrchestrator,
    _overlay_newer_solo_verdicts,
)
from prep.services.pipeline.stages import StageId
from prep.services.pipeline_journal import PipelineJournal

FIN = ["atlas", "rules", "concepts", "audit", "antibodies"]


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
    """Wait until no group has been active for a few polls."""
    deadline = time.monotonic() + timeout
    idle_polls = 0
    while time.monotonic() < deadline and idle_polls < 5:
        idle_polls = 0 if po.status(pid)["any_running"] else idle_polls + 1
        time.sleep(0.05)
    if idle_polls < 5:
        raise AssertionError(f"pipeline never settled: {po.status(pid)}")


def _ok(slot, cb):
    return {"ok": True}


def _boom(slot, cb):
    raise RuntimeError("boom")


def _workers(failing: StageId | None = None):
    """Every stage succeeds instantly, except ``failing``, which raises."""
    return patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=lambda _pid, stage: _boom if stage == failing else _ok,
    )


def _run_finalize(po: PipelineOrchestrator, pid: str, failing: StageId | None = None) -> None:
    with _workers(failing):
        assert po.run_finalize(pid, force_from_start=True) is True
        _settle(po, pid)


def _regenerate(po: PipelineOrchestrator, pid: str, stage: StageId, *, fail: bool) -> None:
    with _workers(stage if fail else None):
        assert po.run_single_stage(pid, stage, force=True) is True
        _settle(po, pid)
    solo = po._runs[(pid, stage.value)]
    assert solo.state.value == ("failed" if fail else "completed")


# ── Both directions through the live orchestrator ─────────────────────────


def test_successful_regenerate_overrides_the_failed_group_verdict(project, pipeline):
    pid, _ = project
    _run_finalize(pipeline, pid, failing=StageId.ATLAS)
    fin = pipeline.status(pid)["finalize"]
    assert (fin["phase"], fin["stage_results"]) == ("failed", {"atlas": "failed"})
    assert "atlas" in fin["stage_errors"]

    _regenerate(pipeline, pid, StageId.ATLAS, fail=False)
    fin = pipeline.status(pid)["finalize"]
    assert fin["group"] == "finalize"
    assert fin["stage_results"] == {"atlas": "completed"}
    assert fin["stage_errors"] == {}
    # The group run is not rewritten: its phase, and its own record, stand.
    assert fin["phase"] == "failed"
    group_run = pipeline._runs[(pid, "finalize")]
    assert group_run.stage_results == {"atlas": "failed"}
    assert "atlas" in group_run.stage_errors


def test_failed_regenerate_overrides_the_completed_group_verdict(project, pipeline):
    """The R8 gap: U15 deleted atlas.json, so 'completed' would be served
    over deleted files until a restart."""
    pid, idx_dir = project
    _run_finalize(pipeline, pid)
    assert pipeline.status(pid)["finalize"]["stage_results"] == dict.fromkeys(FIN, "completed")
    (idx_dir / "atlas.json").write_text("{}", encoding="utf-8")

    _regenerate(pipeline, pid, StageId.ATLAS, fail=True)
    assert not (idx_dir / "atlas.json").exists()
    fin = pipeline.status(pid)["finalize"]
    assert fin["group"] == "finalize"
    assert fin["phase"] == "completed"
    assert fin["stage_results"] == {**dict.fromkeys(FIN, "completed"), "atlas": "failed"}
    # The failure detail travels with the verdict.
    assert set(fin["stage_errors"]) == {"atlas"}
    assert "boom" in fin["stage_errors"]["atlas"]


def test_a_regenerate_older_than_the_group_run_does_not_override_it(project, pipeline):
    pid, _ = project
    _regenerate(pipeline, pid, StageId.ATLAS, fail=True)
    _run_finalize(pipeline, pid)
    fin = pipeline.status(pid)["finalize"]
    assert fin["stage_results"] == dict.fromkeys(FIN, "completed")
    assert fin["stage_errors"] == {}


# ── The overlay itself (pure) ─────────────────────────────────────────────


def _view(group: str, phase: str, finished_at: float | None, results: dict, errors=None) -> dict:
    return {
        "group": group, "phase": phase, "finished_at": finished_at,
        "stage_results": dict(results), "stage_errors": dict(errors or {}),
    }


def test_overlay_leaves_its_inputs_alone():
    group = _view("finalize", "failed", 10.0, {"atlas": "failed"}, {"atlas": "boom"})
    solo = _view("atlas", "completed", 20.0, {"atlas": "completed"})
    out = _overlay_newer_solo_verdicts(group, [solo])
    assert out["stage_results"] == {"atlas": "completed"}
    assert out["stage_errors"] == {}
    assert group["stage_results"] == {"atlas": "failed"}
    assert group["stage_errors"] == {"atlas": "boom"}


def test_overlay_skips_older_tied_and_unfinished_solo_runs():
    group = _view("finalize", "completed", 10.0, dict.fromkeys(FIN, "completed"))
    solos = [
        _view("atlas", "failed", 9.0, {"atlas": "failed"}, {"atlas": "old"}),
        _view("rules", "failed", 10.0, {"rules": "failed"}, {"rules": "tie"}),
        _view("concepts", "running", None, {}),
        _view("audit", "paused", 12.0, {"audit": "failed"}),
    ]
    out = _overlay_newer_solo_verdicts(group, solos)
    assert out["stage_results"] == dict.fromkeys(FIN, "completed")
    assert out["stage_errors"] == {}


@pytest.mark.parametrize(
    ("later", "earlier", "want_result", "want_errors"),
    [
        (
            _view("atlas", "failed", 30.0, {"atlas": "failed"}, {"atlas": "late"}),
            _view("atlas", "completed", 20.0, {"atlas": "completed"}),
            "failed", {"atlas": "late"},
        ),
        (
            _view("atlas", "completed", 30.0, {"atlas": "completed"}),
            _view("atlas", "failed", 20.0, {"atlas": "failed"}, {"atlas": "mid"}),
            "completed", {},
        ),
    ],
    ids=["later-failed", "later-completed"],
)
def test_overlay_newest_solo_run_per_stage_wins_whatever_the_order(
    later, earlier, want_result, want_errors,
):
    """Two solo runs of one stage, both after the group run, the later one
    listed first: its verdict and failure detail win, not the last seen."""
    group = _view("finalize", "failed", 10.0, {"atlas": "failed"}, {"atlas": "boom"})
    out = _overlay_newer_solo_verdicts(group, [later, earlier])
    assert out["stage_results"] == {"atlas": want_result}
    assert out["stage_errors"] == want_errors


def test_overlay_serves_a_newer_stop_or_skip_without_the_old_failure_detail():
    group = _view(
        "finalize", "failed", 10.0,
        {"atlas": "completed", "rules": "failed"}, {"rules": "boom"},
    )
    stopped = _view("rules", "cancelled", 11.0, {"rules": "user_stopped"})
    out = _overlay_newer_solo_verdicts(group, [stopped])
    assert out["stage_results"] == {"atlas": "completed", "rules": "user_stopped"}
    assert out["stage_errors"] == {}


def test_overlay_applies_only_to_a_terminal_group_run():
    paused = _view("finalize", "paused", None, {"atlas": "completed"})
    solo = _view("atlas", "failed", 20.0, {"atlas": "failed"}, {"atlas": "boom"})
    assert _overlay_newer_solo_verdicts(paused, [solo]) == paused


def test_active_solo_run_is_still_surfaced_through_the_slot(project, pipeline):
    """A6 unchanged: a running Regenerate takes the finalize slot."""
    import threading

    pid, _ = project
    _run_finalize(pipeline, pid)
    release = threading.Event()

    def _blocked(slot, cb):
        release.wait(10)
        return {"ok": True}

    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        return_value=_blocked,
    ):
        assert pipeline.run_single_stage(pid, StageId.ATLAS, force=True) is True
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not pipeline.status(pid)["any_running"]:
                time.sleep(0.02)
            fin = pipeline.status(pid)["finalize"]
            assert fin["group"] == "atlas"
            assert fin["is_active"] is True
        finally:
            release.set()
        _settle(pipeline, pid)
    fin = pipeline.status(pid)["finalize"]
    assert fin["group"] == "finalize"
    assert fin["stage_results"] == dict.fromkeys(FIN, "completed")
