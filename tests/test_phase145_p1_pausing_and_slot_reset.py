"""Phase 145 P1 — the two backend defects M1 made visible (SCORECARD D7).

1. A worker that returns normally while its run is PAUSING was not a
   flush: (PAUSING, STAGE_COMPLETED) had no rule, so the index stayed, and
   ``_on_build_transition`` still called ``_advance_pipeline`` because
   PAUSING is an active state. The same stage was re-dispatched with a
   fresh, unpaused token, and a re-dispatched worker could keep running
   after PAUSED was set (ROADMAP §9 PAUSING row).
2. ``_advance_pipeline``'s stuck-slot reset cancelled the busy slot with
   ``BuildOrchestrator.cancel``'s "Cancelled by user" text, so
   ``_on_build_transition`` took it for a user stop: S1 ``user_stopped`` on
   the retried stage (rendered ``idle`` while it ran), scheduler slot
   released, heartbeat stopped, journal ``stage_stopped`` (ROADMAP §9
   stuck-slot row).

Together they were D7: after Pause → Resume, the Deep Reasoning row read
idle while its retried worker ran.

Real ``PipelineOrchestrator`` + ``BuildOrchestrator`` + ``PipelineJournal``
on a temp DB; only the workers and the freshness check are stubbed, and the
workers block on ``threading.Event``.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services import pipeline_journal as pj_mod
from prep.services.build_orchestrator import BuildOrchestrator, BuildPhase, BuildType
from prep.services.cancellation import PipelinePausedError
from prep.services.pipeline.recovery import (
    RecoveryManager,
    read_reset_barrier,
    write_reset_barrier,
)
from prep.services.pipeline.resume import ResumeStrategy
from prep.services.pipeline.scheduler import pipeline_scheduler
from prep.services.pipeline.stages import (
    DEEP_ENRICHMENT_STAGES,
    FAST_SYNC_STAGES,
    FINALIZE_STAGES,
)
from prep.services.pipeline.workers import WorkerFactory
from prep.services.pipeline_journal import PipelineJournal
from prep.services.pipeline_orchestrator import PipelineOrchestrator

FINALIZE = [s.value for s in FINALIZE_STAGES]
ALL_COMPLETED = dict.fromkeys(FINALIZE, "completed")


def _clear_scheduler() -> None:
    pipeline_scheduler._slots.clear()
    pipeline_scheduler._queues.clear()
    pipeline_scheduler._priority_projects.clear()


@pytest.fixture
def pipeline(tmp_path: Path, monkeypatch):
    _clear_scheduler()
    pipeline_scheduler._swarm_window = None
    pipeline_scheduler._capacity_listeners.clear()
    pipeline_scheduler._last_broadcast_times.clear()
    pipeline_scheduler._init_embedding_slot()
    j = PipelineJournal()
    j.init(tmp_path / "journal.db")
    monkeypatch.setattr(pj_mod, "journal", j)
    # No stage is fresh: every stage dispatches a worker.
    monkeypatch.setattr(
        ResumeStrategy, "should_skip_stage_freshness",
        staticmethod(lambda *a, **k: (False, "")),
    )
    project = SimpleNamespace(id="proj-p1", path=str(tmp_path), mode="embedded", config={})
    with patch(
        "prep.services.project_helpers.get_project_activity_status", return_value="active",
    ), patch(
        "prep.services.project_helpers.require_project", return_value=project,
    ):
        po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield po, project, j
        for slot in po._orchestrator.all_slots():
            if slot.thread is not None:
                slot.thread.join(timeout=5)
        po._runs.clear()
        po._incremental_runs.clear()
        po._explicit_runs.clear()
        po._force_from_start_runs.clear()
        _clear_scheduler()
    j.close()


def _use_workers(monkeypatch, worker_factory) -> None:
    monkeypatch.setattr(WorkerFactory, "create_worker", staticmethod(worker_factory))


def _recording(dispatches: list[str], blocks=lambda stage, n: None):
    """A worker factory that records each dispatched stage. ``blocks(stage,
    n)`` returns an Event the n-th dispatch of ``stage`` waits on, or None."""
    def worker_factory(project_id, stage):
        dispatches.append(stage.value)
        gate = blocks(stage.value, dispatches.count(stage.value))

        def worker(slot, progress_cb):
            if gate is not None:
                gate.started.set()
                gate.release.wait(timeout=10)
            return {"ok": True}
        return worker
    return worker_factory


class _Gate:
    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()


def _wait_phase(po, pid, group, phases, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        g = po.status(pid).get(group)
        if g and g["phase"] in phases:
            return g
        time.sleep(0.05)
    raise AssertionError(f"{group} never reached {phases}: {po.status(pid)}")


# ── 1. A completion under PAUSING dispatches nothing ─────────────────


def _pause_while_blocked_on(
    po, project, monkeypatch, block_stage, group="finalize", start=None,
):
    """Start ``group`` (finalize unless ``start`` starts another), pause it
    while ``block_stage``'s worker runs, and let that worker return normally
    while the run is PAUSING (it finished its last batch before it looked at
    its token).

    Returns ``(dispatches, seen, pause_result)``: every stage dispatched, in
    order; the run as it stood once the completion was handled, still under
    PAUSING; and what ``_pause_group`` returned.
    """
    pid = project.id
    dispatches: list[str] = []
    gate = _Gate()
    _use_workers(monkeypatch, _recording(
        dispatches, lambda stage, n: gate if (stage, n) == (block_stage, 1) else None,
    ))

    real_pause = po._orchestrator.pause
    seen: dict = {}

    def pause_then_return(project_id, build_type):
        ok = real_pause(project_id, build_type)
        # _pause_group is now PAUSING and about to wait for the slot. The
        # worker returns instead of flushing; its completion is handled on
        # its own thread, so joining it means the completion is done.
        worker_thread = po._orchestrator.status(project_id, build_type).thread
        gate.release.set()
        worker_thread.join(timeout=5)
        run = po._runs[(project_id, group)]
        seen.update(
            state=run.state.value,
            current_stage=run.current_stage,
            stage_results=dict(run.stage_results),
            dispatches=list(dispatches),
        )
        return ok

    monkeypatch.setattr(po._orchestrator, "pause", pause_then_return)
    assert (start or (lambda: po.run_finalize(pid)))()
    assert gate.started.wait(timeout=5), f"{block_stage} worker never started"
    result = po._pause_group(pid, group)
    return dispatches, seen, result


def test_completion_under_pausing_records_the_verdict_and_dispatches_nothing(
    pipeline, monkeypatch,
):
    po, project, j = pipeline
    pid = project.id
    dispatches, seen, paused = _pause_while_blocked_on(po, project, monkeypatch, "atlas")

    # The completion recorded atlas and moved the index, still PAUSING.
    assert seen == {
        "state": "pausing",
        "current_stage": "rules",
        "stage_results": {"atlas": "completed"},
        "dispatches": ["atlas"],
    }

    # The pause flush settled the run: PAUSED at rules, no worker running,
    # atlas not re-dispatched.
    assert paused
    fin = po.status(pid)["finalize"]
    assert fin["phase"] == "paused"
    assert fin["current_stage"] == "rules"
    assert fin["stage_results"] == {"atlas": "completed"}
    assert dispatches == ["atlas"]
    assert not po._orchestrator.is_any_active(pid)

    entry = j.get_run(po._runs[(pid, "finalize")].journal_run_id)
    assert entry.status == "paused"
    assert entry.stage_results == {"atlas": "completed"}
    # A restart must hydrate the run at rules, not re-run atlas.
    assert RecoveryManager.read_user_pause_marker(pid, "finalize")["stage"] == "rules"


def test_resume_after_a_completion_under_pausing_continues_at_the_next_stage(
    pipeline, monkeypatch,
):
    po, project, j = pipeline
    pid = project.id
    dispatches, _, paused = _pause_while_blocked_on(po, project, monkeypatch, "atlas")
    assert paused

    _use_workers(monkeypatch, _recording(dispatches))
    assert po.resume_paused(pid, "finalize")
    fin = _wait_phase(po, pid, "finalize", ("completed",))

    assert dispatches == FINALIZE
    assert fin["stage_results"] == ALL_COMPLETED
    entry = j.get_run(po._runs[(pid, "finalize")].journal_run_id)
    assert entry.status == "completed"
    assert entry.stage_results == ALL_COMPLETED


def test_last_stage_completing_under_pausing_settles_the_run_completed(
    pipeline, monkeypatch,
):
    """Every stage finished during the flush, so there is nothing to pause:
    the run settles COMPLETED (as ``reconcile_if_settled`` already makes a
    PAUSED run whose stages all finished), and the journal and the pause
    marker agree with it."""
    po, project, j = pipeline
    pid = project.id
    dispatches, seen, paused = _pause_while_blocked_on(po, project, monkeypatch, "antibodies")

    assert seen["state"] == "pausing"
    assert seen["stage_results"] == ALL_COMPLETED
    assert seen["dispatches"] == FINALIZE

    assert paused
    fin = po.status(pid)["finalize"]
    assert fin["phase"] == "completed"
    assert fin["stage_results"] == ALL_COMPLETED
    assert dispatches == FINALIZE
    assert not po._orchestrator.is_any_active(pid)

    entry = j.get_run(po._runs[(pid, "finalize")].journal_run_id)
    assert entry.status == "completed"
    assert entry.stage_results == ALL_COMPLETED
    assert RecoveryManager.read_user_pause_marker(pid, "finalize") is None


def test_last_stage_settle_survives_a_status_read_during_the_pause(
    pipeline, monkeypatch,
):
    """P1 review: the settle checked the label (``run.is_paused``) after
    STAGE_FLUSHED, so a status read in between (the SSE bridge, a
    /pipeline/status build, /queue) ran ``reconcile_if_settled`` on the
    PAUSED-but-done run and moved it to COMPLETED with no bookkeeping. The
    pause branch then wrote the pause marker at the last stage and journaled
    ``run_paused``, and a restart hydrated the run PAUSED at antibodies. The
    run now settles from PAUSING, before any PAUSED state a reader can see.
    """
    po, project, j = pipeline
    pid = project.id
    real_is_held_by = pipeline_scheduler.is_held_by

    def is_held_by_and_read_status(project_id):
        # Any status reader that runs while the pause is settling.
        po.status(project_id)
        return real_is_held_by(project_id)

    monkeypatch.setattr(pipeline_scheduler, "is_held_by", is_held_by_and_read_status)
    dispatches, _, paused = _pause_while_blocked_on(po, project, monkeypatch, "antibodies")

    assert paused
    fin = po.status(pid)["finalize"]
    assert fin["phase"] == "completed"
    assert fin["stage_results"] == ALL_COMPLETED
    assert dispatches == FINALIZE
    entry = j.get_run(po._runs[(pid, "finalize")].journal_run_id)
    assert entry.status == "completed"
    assert RecoveryManager.read_user_pause_marker(pid, "finalize") is None


FAST = [s.value for s in FAST_SYNC_STAGES]
DEEP = [s.value for s in DEEP_ENRICHMENT_STAGES]


def _no_post_deep_side_work(po, monkeypatch):
    """Deep enrichment's completion builds the code index and may re-trigger
    deepening; neither is part of what these tests pin."""
    monkeypatch.setattr(po, "_trigger_code_index_build", lambda *a, **k: None)
    monkeypatch.setattr(po, "_maybe_retrigger_deepening", lambda *a, **k: None)


def test_rebuild_all_paused_as_fast_syncs_last_stage_ends_parks_deep_enrichment(
    pipeline, monkeypatch,
):
    """P1 review (important): pausing a Rebuild All while fast_sync's last
    stage returned normally completed fast_sync with nothing chained. The
    scope=all rebuild barrier clears only at finalize, so it stayed up with
    no group running and none paused: the panel kept its rebuilding row,
    Resume answered 409, and a later Run treated deep enrichment's old
    outputs as current. The pause now carries over the group boundary: the
    rebuild's next group starts parked, PAUSED at its first stage, and
    Resume continues the rebuild."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")

    dispatches, seen, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "knowledge", group="fast_sync",
        start=lambda: po.run_fast_sync(pid, force_from_start=True),
    )

    assert seen["state"] == "pausing"
    assert seen["dispatches"] == FAST
    assert paused
    st = po.status(pid)
    assert st["fast_sync"]["phase"] == "completed"
    deep = st["deep_enrichment"]
    assert deep is not None, "the rebuild's next group was not parked"
    assert deep["phase"] == "paused"
    assert deep["current_stage"] == DEEP[0]
    assert deep["stage_results"] == {}
    assert dispatches == FAST  # nothing of deep enrichment ran
    assert not po._orchestrator.is_any_active(pid)

    # The rebuild is still in flight, paused, and survives a restart there.
    assert read_reset_barrier(pid)["scope"] == "all"
    assert RecoveryManager.read_user_pause_marker(pid, "fast_sync") is None
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment")["stage"] == DEEP[0]
    assert j.get_run(po._runs[(pid, "fast_sync")].journal_run_id).status == "completed"
    assert j.get_run(po._runs[(pid, "deep_enrichment")].journal_run_id).status == "paused"

    # Resume continues the rebuild through finalize, which clears the barrier.
    _use_workers(monkeypatch, _recording(dispatches))
    assert po.resume_paused(pid, "deep_enrichment")
    _wait_phase(po, pid, "finalize", ("completed",), timeout=20)
    assert dispatches == FAST + DEEP + FINALIZE
    assert read_reset_barrier(pid) is None


def test_plain_run_paused_as_fast_syncs_last_stage_ends_chains_nothing(
    pipeline, monkeypatch,
):
    """Without a rebuild barrier past fast_sync, the pause still completes
    fast_sync with nothing chained: no group is left paused, and the next
    Run starts deep enrichment."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)

    dispatches, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "knowledge", group="fast_sync",
        start=lambda: po.run_fast_sync(pid),
    )

    assert paused
    st = po.status(pid)
    assert st["fast_sync"]["phase"] == "completed"
    assert st["deep_enrichment"] is None
    assert dispatches == FAST
    assert read_reset_barrier(pid) is None
    assert RecoveryManager.read_user_pause_marker(pid, "fast_sync") is None
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None


def test_cancel_during_the_pause_flush_is_not_overwritten_by_the_pause(
    pipeline, monkeypatch,
):
    """ROADMAP §9 (found in P1): a Cancel during the flush wait finished the
    run CANCELLED, then the pause carried on, wrote the pause marker again
    and journaled ``run_paused`` over ``cancelled``, so a restart hydrated
    the cancelled run as paused. A pause whose STAGE_FLUSHED is rejected
    did not land and records nothing."""
    po, project, j = pipeline
    pid = project.id
    gate = _Gate()
    dispatches: list[str] = []
    _use_workers(monkeypatch, _recording(
        dispatches, lambda stage, n: gate if (stage, n) == ("rules", 1) else None,
    ))
    real_pause = po._orchestrator.pause

    def pause_then_cancel(project_id, build_type):
        ok = real_pause(project_id, build_type)
        # The user cancels while the pause waits for the worker to flush.
        cancel = threading.Thread(target=po._cancel_group, args=(project_id, "finalize"))
        cancel.start()
        gate.release.set()
        cancel.join(timeout=10)
        return ok

    monkeypatch.setattr(po._orchestrator, "pause", pause_then_cancel)
    assert po.run_finalize(pid)
    assert gate.started.wait(timeout=5)
    paused = po.pause_finalize(pid)

    assert not paused
    assert po.status(pid)["finalize"]["phase"] == "cancelled"
    assert RecoveryManager.read_user_pause_marker(pid, "finalize") is None
    assert j.get_run(po._runs[(pid, "finalize")].journal_run_id).status == "cancelled"


# ── 2. The stuck-slot reset is a reset, not a user stop ──────────────

BEFORE_CONCEPTS = {"atlas": "completed", "rules": "completed"}


def _finalize_over_a_busy_concepts_slot(po, project, monkeypatch, ghost_exit):
    """Occupy the concepts build slot with a ghost worker, then run
    finalize: atlas and rules complete, ``_advance_pipeline`` finds the
    concepts slot busy and force-resets it, and the retried concepts worker
    starts and blocks. Concepts is an LLM stage, so it runs under a
    scheduler slot, like D7's enrichment.

    The ghost, like a real worker, holds the token it was started with
    (workers pass ``slot.cancel_token`` into their engine at start), waits
    for ``ghost_release`` and then ends with ``ghost_exit(token)``.

    Returns ``(ghost_thread, ghost_release, concepts_gate, dispatches,
    failed_errors)``; ``failed_errors`` is the slot error each FAILED
    notification carried.
    """
    pid = project.id
    ghost_started = threading.Event()
    ghost_release = threading.Event()

    def ghost_worker(slot, progress_cb):
        token = slot.cancel_token
        ghost_started.set()
        ghost_release.wait(timeout=10)
        return ghost_exit(token)

    assert po._orchestrator.start(pid, BuildType.CONCEPTS, ghost_worker)
    assert ghost_started.wait(timeout=5)
    ghost_thread = po._orchestrator.status(pid, BuildType.CONCEPTS).thread

    # Runs right after _on_build_transition, before the retry starts.
    failed_errors: list[str | None] = []
    po._orchestrator.add_listener(
        lambda project_id, build_type, old, new: failed_errors.append(
            po._orchestrator.snapshot(project_id, build_type).error,
        ) if new == BuildPhase.FAILED else None,
    )

    dispatches: list[str] = []
    concepts_gate = _Gate()
    _use_workers(monkeypatch, _recording(
        dispatches, lambda stage, n: concepts_gate if stage == "concepts" else None,
    ))
    assert po.run_finalize(pid)
    if not concepts_gate.started.wait(timeout=5):
        ghost_release.set()
        raise AssertionError("retried concepts worker never started")
    return ghost_thread, ghost_release, concepts_gate, dispatches, failed_errors


def _assert_concepts_still_running(po, j, pid):
    run = po._runs[(pid, "finalize")]
    assert run.state.value == "running"
    assert run.current_stage == "concepts"
    assert run.stage_results == BEFORE_CONCEPTS
    assert po._orchestrator.status(pid, BuildType.CONCEPTS).phase == BuildPhase.RUNNING
    entry = j.get_run(run.journal_run_id)
    assert entry.status == "running"
    assert entry.stage_results == BEFORE_CONCEPTS


def _assert_finalize_completes(po, j, pid, concepts_gate, dispatches):
    concepts_gate.release.set()
    fin = _wait_phase(po, pid, "finalize", ("completed",))
    assert dispatches == FINALIZE
    assert fin["stage_results"] == ALL_COMPLETED
    entry = j.get_run(po._runs[(pid, "finalize")].journal_run_id)
    assert entry.status == "completed"
    assert entry.stage_results == ALL_COMPLETED


def _honours_cancel(token):
    token.raise_if_cancelled()
    return {"ok": "ghost"}


def test_stuck_slot_reset_is_not_a_user_stop(pipeline, monkeypatch):
    po, project, j = pipeline
    pid = project.id
    ghost_thread, ghost_release, concepts_gate, dispatches, failed_errors = (
        _finalize_over_a_busy_concepts_slot(po, project, monkeypatch, _honours_cancel)
    )
    try:
        # The reset carried its own marker, not a user-stop one.
        assert len(failed_errors) == 1
        assert failed_errors[0] and "by user" not in failed_errors[0].lower()

        # The retried stage keeps no stop verdict, and the run keeps the
        # scheduler slot and heartbeat timer the retried stage runs under.
        _assert_concepts_still_running(po, j, pid)
        run = po._runs[(pid, "finalize")]
        assert pipeline_scheduler.is_held_by(pid)
        assert getattr(run, "_heartbeat_timer", None) is not None

        # The cancelled ghost stops when it next looks at its token.
        ghost_release.set()
        ghost_thread.join(timeout=5)
        _assert_concepts_still_running(po, j, pid)
    finally:
        ghost_release.set()
        concepts_gate.release.set()
    _assert_finalize_completes(po, j, pid, concepts_gate, dispatches)


def _ignores_cancel(token):
    return {"ok": "ghost"}


def _crashes(token):
    raise RuntimeError("ghost worker crashed")


def _was_paused(token):
    raise PipelinePausedError("Pipeline paused by user")


@pytest.mark.parametrize(
    "ghost_exit", [_ignores_cancel, _crashes, _was_paused],
    ids=["returns", "raises", "pauses"],
)
def test_superseded_worker_exit_does_not_touch_the_retried_stage(
    pipeline, monkeypatch, ghost_exit,
):
    """The reset's cancel is cooperative: the superseded worker runs until
    it looks at its token, and may never look. Its exit is not the retried
    worker's: a return would complete the stage early and advance, an error
    would fail the run, and a pause error (its token was paused before the
    reset, when a pause flush timed out) would write ``user_stopped``."""
    po, project, j = pipeline
    pid = project.id
    ghost_thread, ghost_release, concepts_gate, dispatches, _ = (
        _finalize_over_a_busy_concepts_slot(po, project, monkeypatch, ghost_exit)
    )
    try:
        ghost_release.set()
        ghost_thread.join(timeout=5)
        _assert_concepts_still_running(po, j, pid)
        assert dispatches == ["atlas", "rules", "concepts"]
    finally:
        ghost_release.set()
        concepts_gate.release.set()
    _assert_finalize_completes(po, j, pid, concepts_gate, dispatches)
