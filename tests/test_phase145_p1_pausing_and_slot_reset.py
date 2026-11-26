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

3. The P1 follow-up (ROADMAP §9): a system pause-then-resume (``swap_model``,
   ``hot_scope_reload``, the LLM mode switch) lost the chain when the flush
   finished the group's last stage. Section 1 also covers the follow-up's
   late Cancel, accepted after the pause landed but before it recorded itself.

Real ``PipelineOrchestrator`` + ``BuildOrchestrator`` + ``PipelineJournal``
on a temp DB; only the workers and the freshness check are stubbed, and the
workers block on ``threading.Event``.
"""
from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services import pipeline_journal as pj_mod
from prep.services.build_orchestrator import BuildOrchestrator, BuildPhase, BuildType
from prep.services.cancellation import PipelinePausedError
from prep.services.pipeline.orchestrator import _WriteGuardBlocked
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
    STAGE_BUILD_TYPE,
    StageId,
)
from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine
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


def _wait_completed(po, pid, group, timeout=10.0):
    """Wait for ``group`` to complete and for its completion handler, and
    return its status. The run reads COMPLETED before the handler, on the
    last worker's thread, has journaled it, cleared a barrier or chained, so
    an assertion on that bookkeeping right after the phase raced it."""
    _wait_phase(po, pid, group, ("completed",), timeout)
    for slot in po._orchestrator.all_slots():
        if slot.thread is not None:
            slot.thread.join(timeout=5)
    return po.status(pid)[group]


# ── 1. A completion under PAUSING dispatches nothing ─────────────────


def _pause_while_blocked_on(
    po, project, monkeypatch, block_stage, group="finalize", start=None, pause=None,
    dispatches=None,
):
    """Start ``group`` (finalize unless ``start`` starts another), pause it
    while ``block_stage``'s worker runs, and let that worker return normally
    while the run is PAUSING (it finished its last batch before it looked at
    its token).

    ``pause`` is the call that pauses (a user's ``_pause_group`` unless
    given, such as ``swap_model``, which pauses and resumes). ``dispatches``
    is the list to record dispatched stages in, if the caller needs it
    before this returns.

    Returns ``(dispatches, seen, pause_result)``: every stage dispatched, in
    order; the run as it stood once the completion was handled, still under
    PAUSING; and what ``pause`` returned.
    """
    pid = project.id
    dispatches = [] if dispatches is None else dispatches
    gate = _Gate()
    _use_workers(monkeypatch, _recording(
        dispatches, lambda stage, n: gate if (stage, n) == (block_stage, 1) else None,
    ))

    real_pause = po._orchestrator.pause
    seen: dict = {}

    def pause_then_return(project_id, build_type):
        ok = real_pause(project_id, build_type)
        if seen:
            return ok  # a later pause, of another run, is a plain one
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
    result = (pause or (lambda: po._pause_group(pid, group)))()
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
    fin = _wait_completed(po, pid, "finalize")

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
PIPELINE_GROUPS = ["fast_sync", "deep_enrichment", "finalize"]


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
    _wait_completed(po, pid, "finalize", timeout=20)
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


def test_cancel_just_after_the_pause_lands_is_not_overwritten_by_the_pause(
    pipeline, monkeypatch,
):
    """The same overwrite, one step later: a Cancel accepted after
    STAGE_FLUSHED, while the pause had not yet recorded itself. (PAUSED,
    CANCEL) → CANCELLED, and ``_cancel_group`` journaled ``run_cancelled``
    and cleared the marker; the pause then wrote the marker and journaled
    ``run_paused`` all the same, so a restart hydrated the cancelled run as
    paused. The pause records itself only on a run that is still PAUSED."""
    po, project, j = pipeline
    pid = project.id
    real_is_held_by = pipeline_scheduler.is_held_by
    cancelled: list[bool] = []

    def is_held_by_after_a_cancel(project_id):
        # _pause_group's first call once STAGE_FLUSHED has landed: the
        # user's Cancel is accepted here.
        run = po._runs.get((project_id, "finalize"))
        if not cancelled and run is not None and run.is_paused:
            cancelled.append(po._cancel_group(project_id, "finalize"))
        return real_is_held_by(project_id)

    monkeypatch.setattr(pipeline_scheduler, "is_held_by", is_held_by_after_a_cancel)
    _, _, paused = _pause_while_blocked_on(po, project, monkeypatch, "atlas")

    assert cancelled == [True]
    assert not paused
    assert po.status(pid)["finalize"]["phase"] == "cancelled"
    assert RecoveryManager.read_user_pause_marker(pid, "finalize") is None
    assert j.get_run(po._runs[(pid, "finalize")].journal_run_id).status == "cancelled"


def test_a_cancel_while_the_pause_records_itself_waits_for_the_record(
    pipeline, monkeypatch,
):
    """P1 follow-up review: nothing pinned the lock the pause records itself
    under. Without it, a Cancel accepted while the pause writes its marker
    journals ``run_cancelled`` and clears the marker, and the pause then
    writes both back over it, so a restart hydrates the cancelled run as
    paused. Under the lock the cancel waits for the record, and its writes
    follow the pause's."""
    po, project, j = pipeline
    pid = project.id
    real_write = RecoveryManager.write_user_pause_marker
    writes: list[str | None] = []
    cancel: list[threading.Thread] = []
    cancelled: list[bool] = []

    def write_while_the_user_cancels(project_id, group, stage, **kwargs):
        writes.append(stage)
        if len(writes) == 2:
            # The record's write (the first is U23's early one): the user's
            # Cancel arrives now. Bounded, so a cancel that waits on the
            # lock, as it must, cannot hang the test.
            cancel.append(threading.Thread(
                target=lambda: cancelled.append(po._cancel_group(project_id, group)),
            ))
            cancel[0].start()
            cancel[0].join(timeout=0.5)
        return real_write(project_id, group, stage)

    monkeypatch.setattr(
        RecoveryManager, "write_user_pause_marker", staticmethod(write_while_the_user_cancels),
    )
    _, _, paused = _pause_while_blocked_on(po, project, monkeypatch, "atlas")
    cancel[0].join(timeout=5)

    assert writes == ["atlas", "rules"]
    assert paused  # the pause recorded itself before the cancel
    assert cancelled == [True]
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
    fin = _wait_completed(po, pid, "finalize")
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


# ── 3. P1 review, second round ───────────────────────────────────────


class _OneProject:
    """The registry and settings hydration reads, for the fixture's project."""

    def __init__(self, project) -> None:
        self._project = project

    def list_projects(self):
        return [self._project]

    def get(self, key):
        return None


def _restart(po, project, monkeypatch, detected: dict[str, int]) -> None:
    """A daemon restart: every in-memory run is gone, startup_recovery's U22
    re-marks the rebuild from its barrier, and the real
    ``hydrate_paused_runs_from_disk`` runs. ``detected`` maps each group's
    first stage to the index the resume detector reports (the stub workers
    write no stage outputs for the real one to read)."""
    po._runs.clear()
    po._force_from_start_runs.clear()
    if read_reset_barrier(project.id):
        po._force_from_start_runs.add(project.id)
    one = _OneProject(project)
    monkeypatch.setattr("prep.services.project_helpers.get_registry", lambda: one)
    monkeypatch.setattr("prep.services.settings_store.settings", one)
    monkeypatch.setattr(
        po, "_detect_resume_point",
        lambda pid, stages, skip_mtime_cascade=False: detected[stages[0].value],
    )
    po._hydrate_paused_runs_from_disk()


def test_finalize_parked_by_a_rebuild_all_pause_survives_a_restart(
    pipeline, monkeypatch,
):
    """P1 review, second round (important): hydration looked only at
    fast_sync and deep enrichment and nothing read finalize's pause marker.
    A Pause that settled deep enrichment's last stage inside a Rebuild All
    parked finalize, and a restart then dropped it: the scope=all barrier
    stayed up with nothing running or paused, the marker went stale and
    Resume answered 409, the state the park set out to remove. A finalize
    with a recorded pause now hydrates PAUSED where it stopped."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")

    dispatches, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "deep_knowledge", group="deep_enrichment",
        start=lambda: po.run_deep_enrichment(pid, force_from_start=True),
    )
    assert paused
    assert po.status(pid)["finalize"]["phase"] == "paused"
    assert dispatches == DEEP

    _restart(po, project, monkeypatch, detected={
        FAST[0]: len(FAST), DEEP[0]: len(DEEP), FINALIZE[0]: 0,
    })

    st = po.status(pid)
    assert st["fast_sync"] is None and st["deep_enrichment"] is None
    fin = st["finalize"]
    assert fin is not None, "the parked finalize did not survive the restart"
    assert fin["phase"] == "paused"
    assert fin["current_stage"] == FINALIZE[0]

    # Resume runs the rebuild's finalize from its first stage, wiping each
    # stage before it runs (U15), and finalize clears the barrier.
    wiped: list[str] = []
    monkeypatch.setattr(
        po, "_wipe_stage_files_for_rebuild",
        lambda project_id, stage, pfl=None, attempt=None: wiped.append(stage),
    )
    _use_workers(monkeypatch, _recording(dispatches))
    assert po.resume_paused(pid, "finalize")
    fin = _wait_completed(po, pid, "finalize", timeout=20)
    assert dispatches == DEEP + FINALIZE
    assert wiped == FINALIZE
    assert fin["stage_results"] == ALL_COMPLETED
    assert read_reset_barrier(pid) is None
    assert RecoveryManager.read_user_pause_marker(pid, "finalize") is None


def test_finalize_without_a_recorded_pause_does_not_hydrate(pipeline, monkeypatch):
    """Partial finalize state alone still hydrates nothing: only a pause
    marker (or the U23 journal row) does, so a plain finalize a restart
    interrupted keeps its old semantics."""
    po, project, _ = pipeline
    _restart(po, project, monkeypatch, detected={
        FAST[0]: len(FAST), DEEP[0]: len(DEEP), FINALIZE[0]: 2,
    })
    assert po.status(project.id)["finalize"] is None


def test_a_rebuild_over_a_parked_deep_leaves_no_pause_behind(pipeline, monkeypatch):
    """P1 review, second round: a forced rebuild drops a parked deep run
    (F-87b, correct per §5.4) but left its pause marker on disk and its
    journal row paused. A restart during the new rebuild's fast_sync then
    hydrated both fast_sync and the stale deep (two paused groups, F-64),
    and Resume on the stale deep would run it over a half-rebuilt
    fast_sync."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    _, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "knowledge", group="fast_sync",
        start=lambda: po.run_fast_sync(pid, force_from_start=True),
    )
    assert paused
    parked_row = po._runs[(pid, "deep_enrichment")].journal_run_id
    assert j.get_run(parked_row).status == "paused"

    # Rebuild All again, the natural reaction to a parked rebuild; its
    # first stage blocks so the restart lands mid-fast_sync.
    gate = _Gate()
    _use_workers(monkeypatch, _recording(
        [], lambda stage, n: gate if stage == FAST[0] else None,
    ))
    try:
        result = po.start_pipeline(pid, force_from_start=True)
        assert (result.outcome, result.group) == ("started", "fast_sync")
        assert gate.started.wait(timeout=5)
        assert (pid, "deep_enrichment") not in po._runs
        assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None
        assert j.get_run(parked_row).status == "cancelled"

        _restart(po, project, monkeypatch, detected={
            FAST[0]: 2, DEEP[0]: 0, FINALIZE[0]: 0,
        })
        st = po.status(pid)
        assert st["fast_sync"]["phase"] == "paused"
        assert st["deep_enrichment"] is None
        assert st["finalize"] is None
    finally:
        gate.release.set()


@pytest.mark.parametrize("system", [False, True], ids=["users-pause", "system-pause"])
def test_a_rebuild_that_drops_the_run_as_the_pause_lands_leaves_no_pause_behind(
    pipeline, monkeypatch, system,
):
    """P1 follow-up review: a forced rebuild drops a PAUSED run (F-87b)
    without moving it out of PAUSED, and the pause's record block checked
    only ``run.is_paused``. A Rebuild All accepted between STAGE_FLUSHED
    and the record dropped the run, found its row still running and left
    it; the pause then wrote the marker and journaled ``run_paused`` for
    the dropped run, and a restart hydrated it PAUSED, for a Resume to run
    deep enrichment over a half-rebuilt fast_sync. The pause records only on
    the registered run now, and closes the row the drop left running."""
    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    real_is_held_by = pipeline_scheduler.is_held_by
    fast_gate = _Gate()
    rebuilt: list = []
    deep_row: list[str] = []

    def is_held_by_after_a_rebuild_all(project_id):
        # _pause_group's first call once STAGE_FLUSHED has landed: the
        # user's Rebuild All is accepted here, its first stage blocking.
        run = po._runs.get((project_id, "deep_enrichment"))
        if not rebuilt and run is not None and run.is_paused:
            rebuilt.append(None)
            deep_row.append(run.journal_run_id)
            _use_workers(monkeypatch, _recording(
                [], lambda stage, n: fast_gate if stage == FAST[0] else None,
            ))
            assert write_reset_barrier(project_id, "rebuild", "all")
            rebuilt[0] = po.start_pipeline(project_id, force_from_start=True)
            assert fast_gate.started.wait(timeout=5)
        return real_is_held_by(project_id)

    monkeypatch.setattr(pipeline_scheduler, "is_held_by", is_held_by_after_a_rebuild_all)
    pause = po.system_pause if system else po._pause_group
    try:
        dispatches, _, paused = _pause_while_blocked_on(
            po, project, monkeypatch, DEEP[0], group="deep_enrichment",
            start=lambda: po.run_deep_enrichment(pid),
            pause=lambda: pause(pid, "deep_enrichment"),
        )

        assert (rebuilt[0].outcome, rebuilt[0].group) == ("started", "fast_sync")
        assert not paused
        assert dispatches == [DEEP[0]]
        assert (pid, "deep_enrichment") not in po._runs  # dropped (F-87b)
        assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None
        assert j.get_run(deep_row[0]).status == "cancelled"
        assert deep_row[0] not in j._heartbeat_threads

        # A restart during the rebuild does not bring the dropped run back.
        _restart(po, project, monkeypatch, detected={
            FAST[0]: 0, DEEP[0]: 0, FINALIZE[0]: 0,
        })
        assert po.status(pid)["deep_enrichment"] is None
    finally:
        fast_gate.release.set()


@pytest.mark.parametrize("parked_since", [False, True], ids=["dropped", "dropped-then-parked"])
def test_a_rebuild_revert_that_drops_the_run_during_the_pause_leaves_no_pause_behind(
    pipeline, monkeypatch, parked_since,
):
    """P1 follow-up review, round 2: a rebuild's cancel reverts it (F-84),
    and the revert drops every run of the project, a PAUSING one too, with
    no marker cleared. Cancelling the hydrated fast_sync of a Rebuild All
    while the user's pause of the resumed deep run flushed dropped that run
    before its pause recorded itself: the pause closed the run's row but
    left the early U23 marker it had written, for the drop to clear, which
    only F-87b's does. A restart then hydrated the dropped run PAUSED. The
    pause clears the marker itself now, unless a newer run of the group
    registered since has written its own (a deep run started parked, as a
    rebuild's continuation starts it)."""
    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    # A restart during the rebuild brings back both groups PAUSED, and the
    # rebuild with them (U22). Its manifest recorded both groups' runs.
    attempt = _attempt_owns_restarted_runs(po, project, ["fast_sync", "deep_enrichment"])
    _restart(po, project, monkeypatch, detected={FAST[0]: 2, DEEP[0]: 2, FINALIZE[0]: 0})
    st = po.status(pid)
    assert st["fast_sync"]["phase"] == "paused"
    assert st["deep_enrichment"]["phase"] == "paused"
    assert pid in po._force_from_start_runs
    assert {po._runs[(pid, g)].rebuild_attempt_id for g in ("fast_sync", "deep_enrichment")} == {
        attempt.attempt_id,
    }
    # The revert's backup source (F-87c's pre-rebuild checkpoint).
    (Path(project.path) / ".sourceprep" / ".checkpoints" / "pre_rebuild_0").mkdir(parents=True)
    real_checkpoint = po._create_checkpoint_if_needed
    deep_row: list[str] = []
    cancelled: list[bool] = []

    def checkpoint_then_cancel(run, stage):
        # The deep pause's flush is done and the pause not yet settled: the
        # user cancels the hydrated fast_sync, which reverts the rebuild.
        if not cancelled and run.state.value == "pausing":
            deep_row.append(run.journal_run_id)
            cancelled.append(po._cancel_group(pid, "fast_sync"))
            assert po._runs[(pid, "deep_enrichment")].state.value == "pausing"
            if parked_since:
                # The old run was dropped; the replacement is a distinct
                # attempt and must not be touched by the old confirmation.
                po._runs.pop((pid, "deep_enrichment"), None)
                with po._parked_starts(pid):
                    assert po.run_deep_enrichment(pid, force_from_start=True)
            elif not parked_since:
                _confirm_rebuild_rollback(po, pid, monkeypatch)
        return real_checkpoint(run, stage)

    monkeypatch.setattr(po, "_create_checkpoint_if_needed", checkpoint_then_cancel)
    dispatches, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, DEEP[2], group="deep_enrichment",
        start=lambda: po.resume_paused(pid, "deep_enrichment"),
    )

    assert cancelled == [True]
    assert not paused
    assert dispatches == [DEEP[2]]
    assert j.get_run(deep_row[0]).status == "cancelled"
    if not parked_since:
        _confirm_rebuild_rollback(po, pid, monkeypatch)
    deep = po.status(pid)["deep_enrichment"]
    if parked_since:
        # The newer run's pause is its own: the dropped run's left it alone.
        assert (deep["phase"], deep["current_stage"]) == ("paused", DEEP[0])
        marker = RecoveryManager.read_user_pause_marker(pid, "deep_enrichment")
        assert marker is not None, "the dropped run's pause cleared the newer run's marker"
        assert marker["stage"] == DEEP[0]
        return
    assert deep is None
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None

    # A restart does not bring the dropped run back.
    _restart(po, project, monkeypatch, detected={
        FAST[0]: len(FAST), DEEP[0]: 0, FINALIZE[0]: 0,
    })
    assert po.status(pid)["deep_enrichment"] is None


@pytest.mark.parametrize("overtake", ["cancel", "pause"])
def test_a_park_overtaken_during_the_start_dispatches_nothing(
    pipeline, monkeypatch, overtake,
):
    """P1 review, second round: _start_group registers the run RUNNING and
    parks it only after the journal row, run metadata and rules files. A
    cancel or pause in that gap made PAUSE fail, and the fallback called
    _advance_pipeline, which checked no state: stage 1's worker ran under
    PAUSED (the P1 defect class), or after the cancel's F-84 revert,
    holding a scheduler slot no listener released."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    real_start_run = j.start_run
    cancelled_rows: list[str] = []

    def start_run(project_id, group, stages, chain_deep=False):
        run_id = real_start_run(project_id, group, stages, chain_deep=chain_deep)
        if group == "deep_enrichment":
            # Another request moves the run between START and the park.
            if overtake == "cancel":
                cancelled_rows.append(run_id)
                po._cancel_group(project_id, group)
            else:
                po._pause_group(project_id, group)
        return run_id

    monkeypatch.setattr(j, "start_run", start_run)
    dispatches, _, _ = _pause_while_blocked_on(
        po, project, monkeypatch, "knowledge", group="fast_sync",
        start=lambda: po.run_fast_sync(pid, force_from_start=True),
    )

    deep = po.status(pid)["deep_enrichment"]
    expected = "cancelled" if overtake == "cancel" else "paused"
    if overtake == "cancel":
        assert deep is None or deep["phase"] == expected
    else:
        assert deep["phase"] == expected
    assert dispatches == FAST, "a worker ran for a run that was not RUNNING"
    assert not po._orchestrator.is_any_active(pid)
    assert not pipeline_scheduler.is_held_by(pid)
    # The other actor could not journal a row that did not exist yet.
    row_id = cancelled_rows[0] if overtake == "cancel" else po._runs[(pid, "deep_enrichment")].journal_run_id
    assert j.get_run(row_id).status == expected


def test_a_park_whose_run_was_dropped_during_the_start_records_nothing(
    pipeline, monkeypatch,
):
    """P1 follow-up review: ``_park_started_run`` wrote the pause marker
    and journaled ``run_paused`` after the park, outside the lock, whatever
    had happened to the run since ``_start_group`` registered it. A run
    dropped from the registry in between (a rebuild's F-84 revert drops
    every run of the project, running or not) still had its pause recorded,
    and a restart hydrated it PAUSED. The park records itself in the hold of
    the lock that lands it, on the registered run only, and the dropped
    run's row, which nothing else closes, ends cancelled."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    real_start_run = j.start_run
    deep_row: list[str] = []

    def start_run(project_id, group, stages, chain_deep=False):
        run_id = real_start_run(project_id, group, stages, chain_deep=chain_deep)
        if group == "deep_enrichment":
            deep_row.append(run_id)
            # The run is dropped between START and the park.
            with po._lock:
                del po._runs[(project_id, group)]
        return run_id

    monkeypatch.setattr(j, "start_run", start_run)
    dispatches, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "knowledge", group="fast_sync",
        start=lambda: po.run_fast_sync(pid, force_from_start=True),
    )

    assert paused
    assert po.status(pid)["deep_enrichment"] is None
    assert dispatches == FAST, "a worker ran for a dropped run"
    assert not po._orchestrator.is_any_active(pid)
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None
    assert j.get_run(deep_row[0]).status == "cancelled"
    assert deep_row[0] not in j._heartbeat_threads

    _restart(po, project, monkeypatch, detected={
        FAST[0]: len(FAST), DEEP[0]: 0, FINALIZE[0]: 0,
    })
    assert po.status(pid)["deep_enrichment"] is None


def test_a_cancel_during_the_pause_settle_is_not_journaled_completed(
    pipeline, monkeypatch,
):
    """P1 review, second round: _pause_group checked PAUSING and no stage
    left without a lock, then did file I/O (marker clear, barrier read)
    before ALL_STAGES_DONE, and _advance_pipeline ran the completion
    bookkeeping even when that transition was rejected. A cancel in the
    gap ended the run CANCELLED with its journal row completed. The settle
    is one step now, so the run and its row agree."""
    po, project, j = pipeline
    pid = project.id
    real_clear = RecoveryManager.clear_user_pause_marker
    cancelled: list[bool] = []

    def clear_and_cancel(project_id, group):
        if not cancelled:
            cancelled.append(True)
            po._cancel_group(project_id, group)
        return real_clear(project_id, group)

    monkeypatch.setattr(RecoveryManager, "clear_user_pause_marker", staticmethod(clear_and_cancel))
    _, _, paused = _pause_while_blocked_on(po, project, monkeypatch, "antibodies")

    assert cancelled
    run = po._runs[(pid, "finalize")]
    assert run.state.value == "completed"
    assert j.get_run(run.journal_run_id).status == "completed"
    assert paused


def test_the_pause_settle_waits_for_the_last_stages_completion(pipeline, monkeypatch):
    """P1 review, second round: the build slot reads COMPLETED before its
    listener records the stage, so the pause could settle PAUSED at a stage
    that had finished (Resume then ran it again), or, with the completion
    landing between the check and STAGE_FLUSHED, PAUSED with every stage
    done. The settle gives the listener a moment and then decides under the
    state machine's lock."""
    po, project, j = pipeline
    pid = project.id
    def slow_listener(project_id, build_type, old, new):
        if build_type == BuildType.ANTIBODIES and new == BuildPhase.COMPLETED:
            time.sleep(1.0)  # longer than _pause_group's 0.5 s slot poll
        po._on_build_transition(project_id, build_type, old, new)

    monkeypatch.setattr(po._orchestrator, "_listeners", [
        slow_listener if listener == po._on_build_transition else listener
        for listener in po._orchestrator._listeners
    ])

    dispatches: list[str] = []
    gate = _Gate()
    _use_workers(monkeypatch, _recording(
        dispatches, lambda stage, n: gate if stage == "antibodies" else None,
    ))
    real_pause = po._orchestrator.pause

    def pause_then_return(project_id, build_type):
        ok = real_pause(project_id, build_type)
        gate.release.set()  # the worker returns; its listener is slow
        return ok

    monkeypatch.setattr(po._orchestrator, "pause", pause_then_return)
    assert po.run_finalize(pid)
    assert gate.started.wait(timeout=5)
    assert po._pause_group(pid, "finalize")

    fin = po.status(pid)["finalize"]
    assert fin["phase"] == "completed"
    assert fin["stage_results"] == ALL_COMPLETED
    assert dispatches == FINALIZE
    assert j.get_run(po._runs[(pid, "finalize")].journal_run_id).status == "completed"
    assert RecoveryManager.read_user_pause_marker(pid, "finalize") is None


def test_a_chain_that_only_parks_is_not_budget_throttled(pipeline, monkeypatch):
    """P1 review, second round: a Pause that settled fast_sync turned the
    chain reason from "explicit" into "paused", so a Rebuild All got the
    token-budget throttle only when paused, and an exhausted budget parked
    nothing: the scope=all barrier stayed up with nothing to resume.
    Parking dispatches nothing and spends no tokens."""
    from prep.services.pipeline_budget import budget

    po, project, _ = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    monkeypatch.setattr(budget, "check_allowed", lambda project_id: False)
    assert write_reset_barrier(pid, "rebuild", "all")

    _, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "knowledge", group="fast_sync",
        start=lambda: po.run_fast_sync(pid, force_from_start=True),
    )
    assert paused
    deep = po.status(pid)["deep_enrichment"]
    assert deep is not None and deep["phase"] == "paused"


# ── 4. P1 review, third round: a cancelled hydrated run stays cancelled ──


def _hydrate_cancel_and_restart(po, project, monkeypatch, group, detected, at_stage):
    """Restart, check ``group`` hydrated PAUSED at ``at_stage`` with no
    journal row of its own, cancel it, and restart again."""
    pid = project.id
    _restart(po, project, monkeypatch, detected)
    hydrated = po.status(pid)[group]
    assert hydrated is not None and hydrated["phase"] == "paused"
    assert hydrated["current_stage"] == at_stage
    assert po._runs[(pid, group)].journal_run_id is None  # hydration opens no row

    assert po._cancel_group(pid, group)
    # A rebuild's cancel reverts it and drops the project's runs (F-84).
    after = po.status(pid)[group]
    assert after is None or after["phase"] == "cancelled"
    assert RecoveryManager.read_user_pause_marker(pid, group) is None
    _restart(po, project, monkeypatch, detected)


def test_a_cancelled_parked_finalize_stays_cancelled_after_a_restart(
    pipeline, monkeypatch,
):
    """P1 review, third round (important): hydration opens no journal row,
    so cancelling a finalize hydrated at startup journaled nothing and the
    park's row stayed paused. Finalize hydrates on that row (the U23
    backstop) since parked runs survive a restart, so the next restart
    brought the cancelled finalize back PAUSED. Cancel now closes the
    group's paused row for a run that has none of its own."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    _, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "deep_knowledge", group="deep_enrichment",
        start=lambda: po.run_deep_enrichment(pid, force_from_start=True),
    )
    assert paused
    parked_row = po._runs[(pid, "finalize")].journal_run_id
    assert j.get_run(parked_row).status == "paused"

    _hydrate_cancel_and_restart(
        po, project, monkeypatch, "finalize",
        detected={FAST[0]: len(FAST), DEEP[0]: len(DEEP), FINALIZE[0]: 0},
        at_stage=FINALIZE[0],
    )

    assert po.status(pid)["finalize"] is None, "the cancelled finalize came back"
    assert RecoveryManager.read_user_pause_marker(pid, "finalize") is None
    assert j.get_run(parked_row).status == "cancelled"


def test_a_cancelled_paused_finalize_stays_cancelled_after_a_restart(
    pipeline, monkeypatch,
):
    """The same through a user pause, no rebuild: concepts completes under
    PAUSING, so the run is PAUSED at audit. The row's current_stage still
    names concepts (the journal moves it when a stage starts), so the
    resurrected run sat at concepts, and Resume re-ran an LLM stage of a
    run the user had cancelled."""
    po, project, j = pipeline
    pid = project.id
    _, _, paused = _pause_while_blocked_on(po, project, monkeypatch, "concepts")
    assert paused
    assert po.status(pid)["finalize"]["current_stage"] == "audit"
    row = po._runs[(pid, "finalize")].journal_run_id
    assert j.get_run(row).status == "paused"

    _hydrate_cancel_and_restart(
        po, project, monkeypatch, "finalize",
        detected={FAST[0]: len(FAST), DEEP[0]: len(DEEP), FINALIZE[0]: FINALIZE.index("audit")},
        at_stage="audit",
    )

    assert po.status(pid)["finalize"] is None, "the cancelled finalize came back"
    assert RecoveryManager.read_user_pause_marker(pid, "finalize") is None
    assert j.get_run(row).status == "cancelled"


def test_a_cancelled_paused_deep_enrichment_stays_cancelled_after_a_restart(
    pipeline, monkeypatch,
):
    """Deep enrichment has the same hole. Partial state on disk hydrates it
    anyway, so the detector reports none here: only the pause's journal
    row can bring the cancelled run back."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    _, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, DEEP[1], group="deep_enrichment",
        start=lambda: po.run_deep_enrichment(pid),
    )
    assert paused
    assert po.status(pid)["deep_enrichment"]["phase"] == "paused"
    row = po._runs[(pid, "deep_enrichment")].journal_run_id
    assert j.get_run(row).status == "paused"

    # The detector's 0 wins over the marker's later stage (marker rule).
    _hydrate_cancel_and_restart(
        po, project, monkeypatch, "deep_enrichment",
        detected={FAST[0]: len(FAST), DEEP[0]: 0, FINALIZE[0]: 0},
        at_stage=DEEP[0],
    )

    assert po.status(pid)["deep_enrichment"] is None, "the cancelled run came back"
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None
    assert j.get_run(row).status == "cancelled"


# ── 5. A system pause-then-resume keeps the chain ────────────────────


def _no_post_completion_side_work(po, monkeypatch):
    """As ``_no_post_deep_side_work``; also fast_sync's completion, which
    schedules a coverage re-check that would outlive the test."""
    _no_post_deep_side_work(po, monkeypatch)
    monkeypatch.setattr(po, "_maybe_retrigger_for_coverage", lambda *a, **k: None)


def _dispatches_when_the_pause_returns(po, monkeypatch, dispatches) -> list[list[str]]:
    """Record the stages dispatched by the time each ``_pause_group`` call
    returns: the caller's change (an LLM config, a scope) is not in yet."""
    real = po._pause_group
    at_return: list[list[str]] = []

    def pause_group(*args, **kwargs):
        result = real(*args, **kwargs)
        at_return.append(list(dispatches))
        return result

    monkeypatch.setattr(po, "_pause_group", pause_group)
    return at_return


def _assert_ran_to_finalize(po, j, pid, groups):
    """Every group in ``groups`` completed, journaled completed, and left no
    pause marker behind; finalize is the last of them."""
    fin = _wait_completed(po, pid, "finalize", timeout=20)
    assert fin["stage_results"] == ALL_COMPLETED
    st = po.status(pid)
    for group in groups:
        assert st[group]["phase"] == "completed", group
        assert j.get_run(po._runs[(pid, group)].journal_run_id).status == "completed", group
    for group in ("fast_sync", "deep_enrichment", "finalize"):
        assert RecoveryManager.read_user_pause_marker(pid, group) is None, group


@pytest.mark.parametrize(
    "group, rebuild",
    [("fast_sync", False), ("fast_sync", True), ("deep_enrichment", False)],
    ids=["fast_sync", "fast_sync-in-rebuild-all", "deep_enrichment"],
)
def test_model_swap_as_the_groups_last_stage_ends_continues_the_pipeline(
    pipeline, monkeypatch, group, rebuild,
):
    """ROADMAP §9 (found in P1): ``swap_model`` pauses a group and resumes
    it so the stage's worker re-reads the LLM config. When the stage the
    flush waited on was the group's last, the pause completed the run with
    nothing chained, as a user's Pause does, and the resume found nothing
    paused: the next group never started (inside a Rebuild All it was
    parked and waited for the user's Resume). A pause its caller resumes
    continues the pipeline, the next group parked at its first stage until
    the resume, so none of its stages runs before the caller's change."""
    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    if rebuild:
        assert write_reset_barrier(pid, "rebuild", "all")
    stages = FAST if group == "fast_sync" else DEEP
    start = po.run_fast_sync if group == "fast_sync" else po.run_deep_enrichment
    dispatches: list[str] = []
    at_pause_return = _dispatches_when_the_pause_returns(po, monkeypatch, dispatches)

    _, seen, swap = _pause_while_blocked_on(
        po, project, monkeypatch, stages[-1], group=group,
        start=lambda: start(pid, force_from_start=rebuild),
        pause=lambda: po.swap_model(pid, group), dispatches=dispatches,
    )

    assert seen["state"] == "pausing"
    assert seen["dispatches"] == stages
    assert at_pause_return == [stages]
    assert swap == {"swapped": True, "paused_at_stage": stages[-1], "resumed": True}
    after = DEEP + FINALIZE if group == "fast_sync" else FINALIZE
    groups = PIPELINE_GROUPS[PIPELINE_GROUPS.index(group):]
    _assert_ran_to_finalize(po, j, pid, groups)
    assert dispatches == stages + after
    assert read_reset_barrier(pid) is None


def test_model_swap_mid_group_resumes_the_same_group(pipeline, monkeypatch):
    """The usual case is unchanged: the pause lands at the next stage and
    the swap resumes the same group there."""
    po, project, j = pipeline
    pid = project.id
    dispatches, _, swap = _pause_while_blocked_on(
        po, project, monkeypatch, "atlas", pause=lambda: po.swap_model(pid, "finalize"),
    )

    assert swap == {"swapped": True, "paused_at_stage": "atlas", "resumed": True}
    _assert_ran_to_finalize(po, j, pid, ["finalize"])
    assert dispatches == FINALIZE


def test_hot_scope_reload_as_fast_syncs_last_stage_ends_rebuilds_the_trace_first(
    pipeline, monkeypatch,
):
    """``hot_scope_reload`` pauses, rebuilds the trace graph with the new
    scope, then resumes. When fast_sync's last stage finished during the
    flush, deep enrichment now runs after the rebuild instead of never."""
    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)

    dispatches, _, reload = _pause_while_blocked_on(
        po, project, monkeypatch, "knowledge", group="fast_sync",
        start=lambda: po.run_fast_sync(pid),
        pause=lambda: po.hot_scope_reload(pid),
    )

    assert reload["reloaded"] and reload["group"] == "fast_sync"
    _assert_ran_to_finalize(po, j, pid, PIPELINE_GROUPS)
    # The reload's own trace rebuild ran before any deep enrichment stage.
    assert dispatches == FAST + ["structural"] + DEEP + FINALIZE


def test_llm_mode_switch_as_fast_syncs_last_stage_ends_continues_the_pipeline(
    pipeline, monkeypatch,
):
    """The LLM mode switch pauses the active groups, writes the new config,
    then resumes them; like ``swap_model`` it lost the chain."""
    import prep.server as server
    import prep.services.pipeline_orchestrator as po_shim
    from prep.api.routers import llm as llm_router

    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    monkeypatch.setattr(po_shim, "pipeline_orchestrator", po)
    monkeypatch.setattr(
        "prep.services.project_helpers.get_registry",
        lambda: SimpleNamespace(list_projects=lambda: [project]),
    )
    saved: list[dict] = []
    monkeypatch.setattr(server, "_load_ui_config", lambda: {"llm_config": {}})
    monkeypatch.setattr(server, "_save_ui_config", saved.append)
    dispatches: list[str] = []
    at_pause_return = _dispatches_when_the_pause_returns(po, monkeypatch, dispatches)

    _pause_while_blocked_on(
        po, project, monkeypatch, "knowledge", group="fast_sync",
        start=lambda: po.run_fast_sync(pid),
        pause=lambda: llm_router.mode_switch(llm_router.ModeSwitchRequest(mode="mapped")),
        dispatches=dispatches,
    )

    assert at_pause_return == [FAST]
    assert saved and saved[0]["llm_config"]["assignment_mode"] == "mapped"
    _assert_ran_to_finalize(po, j, pid, PIPELINE_GROUPS)
    assert dispatches == FAST + DEEP + FINALIZE


def _route_the_mode_switch_here(po, project, monkeypatch, save=lambda cfg: None):
    """Point the LLM mode switch at this orchestrator and project; ``save``
    stands in for its config write."""
    import prep.server as server
    import prep.services.pipeline_orchestrator as po_shim

    monkeypatch.setattr(po_shim, "pipeline_orchestrator", po)
    monkeypatch.setattr(
        "prep.services.project_helpers.get_registry",
        lambda: SimpleNamespace(list_projects=lambda: [project]),
    )
    monkeypatch.setattr(server, "_load_ui_config", lambda: {"llm_config": {}})
    monkeypatch.setattr(server, "_save_ui_config", save)


def _mode_switch():
    from prep.api.routers import llm as llm_router

    return llm_router.mode_switch(llm_router.ModeSwitchRequest(mode="mapped"))["data"]


@pytest.mark.parametrize("caller", ["swap_model", "hot_scope_reload", "mode_switch"])
def test_a_system_pause_resumes_no_hydrated_group_it_did_not_pause(
    pipeline, monkeypatch, caller,
):
    """P1 follow-up review: ``system_resume`` resumed the project's first
    paused group, since no other group could be paused while ``group`` ran
    (F-64). Hydration can leave two: a restart over partial fast_sync and
    deep enrichment state brings both back PAUSED. The user resumes
    fast_sync, a system pause settles its last stage, the continuation stops
    at the paused deep run, and the resume then started that deep run, which
    nobody had resumed. A system resume now resumes only what its own pause
    left paused: here nothing."""
    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    _restart(po, project, monkeypatch, detected={FAST[0]: 2, DEEP[0]: 2, FINALIZE[0]: 0})
    st = po.status(pid)
    assert st["fast_sync"]["phase"] == "paused"
    assert st["deep_enrichment"]["phase"] == "paused"
    _route_the_mode_switch_here(po, project, monkeypatch)

    pause = {
        "swap_model": lambda: po.swap_model(pid, "fast_sync"),
        "hot_scope_reload": lambda: po.hot_scope_reload(pid),
        "mode_switch": _mode_switch,
    }[caller]
    dispatches, seen, result = _pause_while_blocked_on(
        po, project, monkeypatch, FAST[-1], group="fast_sync",
        start=lambda: po.resume_paused(pid, "fast_sync"), pause=pause,
    )

    assert seen["state"] == "pausing"
    if caller == "swap_model":
        assert result == {"swapped": False, "paused_at_stage": FAST[-1], "resumed": False}
    elif caller == "hot_scope_reload":
        assert not result["reloaded"] and result["group"] == "fast_sync"
    else:
        # The switch paused fast_sync, and resumed nothing.
        assert result["paused_groups"] == [{"project_id": pid, "group": "fast_sync"}]
        assert result["resumed_groups"] == []
    st = po.status(pid)
    assert st["fast_sync"]["phase"] == "completed"
    assert st["deep_enrichment"]["phase"] == "paused"
    assert st["deep_enrichment"]["current_stage"] == DEEP[2]
    assert not set(DEEP) & set(dispatches), "a stage of the hydrated deep run ran"


def test_a_system_resume_leaves_a_pause_the_user_made_since_alone(pipeline, monkeypatch):
    """The record names a run, and a run can be paused again: the user
    resumes the run a system pause left (from another tab, say, while the
    mode switch unloads models) and pauses it again. That pause is the
    user's, and the system resume must not undo it."""
    po, project, j = pipeline
    pid = project.id
    dispatches, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "atlas", pause=lambda: po.system_pause(pid, "finalize"),
    )
    assert paused
    assert po.status(pid)["finalize"]["current_stage"] == "rules"

    # The user's Resume, then the user's Pause while rules runs.
    _, _, user_paused = _pause_while_blocked_on(
        po, project, monkeypatch, "rules",
        start=lambda: po.resume_paused(pid, "finalize"), dispatches=dispatches,
    )
    assert user_paused

    assert not po.system_resume(pid, "finalize")
    fin = po.status(pid)["finalize"]
    assert fin["phase"] == "paused"
    assert fin["current_stage"] == "concepts"
    assert dispatches == ["atlas", "rules"]


def test_a_users_pause_of_the_run_a_system_pause_parked_is_the_users(
    pipeline, monkeypatch,
):
    """P1 follow-up review, round 2: a system pause recorded the run its
    settle parked only once ``_finish_completed_run`` had returned, in a
    later hold of the lock than the park. The parked run is the user's to
    resume as soon as the park lands, and a Resume and Pause of it in
    between found no record to spend; the record then named a run the user
    had paused, and the system resume undid the user's pause. The park
    records itself in the hold that lands it now, so the user's pause spends
    the record."""
    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    dispatches: list[str] = []
    user_paused: list[bool] = []

    def users_resume_and_pause(*args, **kwargs):
        # fast_sync's completion, once deep enrichment is parked and before
        # it returns: the user resumes the parked run and pauses it while its
        # first stage runs.
        assert po.status(pid)["deep_enrichment"]["phase"] == "paused"
        _, _, paused = _pause_while_blocked_on(
            po, project, monkeypatch, DEEP[0], group="deep_enrichment",
            start=lambda: po.resume_paused(pid, "deep_enrichment"), dispatches=dispatches,
        )
        user_paused.append(paused)

    monkeypatch.setattr(po, "_maybe_retrigger_for_coverage", users_resume_and_pause)
    _, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, FAST[-1], group="fast_sync",
        start=lambda: po.run_fast_sync(pid),
        pause=lambda: po.system_pause(pid, "fast_sync"), dispatches=dispatches,
    )
    assert paused
    assert user_paused == [True]

    assert not po.system_resume(pid, "fast_sync")
    deep = po.status(pid)["deep_enrichment"]
    assert deep["phase"] == "paused"
    assert deep["current_stage"] == DEEP[1]
    assert dispatches == FAST + [DEEP[0]], "the system resume undid the user's pause"


@pytest.mark.parametrize("ended", ["cancelled", "dropped"])
def test_a_system_resume_resumes_no_other_run_of_the_group(pipeline, monkeypatch, ended):
    """The record names a run, not a group. The run a system pause left
    PAUSED can end before the system resume and another paused run of the
    group take its key: the user cancels it, runs the group again and
    pauses that run; or a Rebuild All drops it (F-87b) and the user's Pause
    as fast_sync's last stage ends parks the rebuild's deep run. That run's
    pause is the user's, and the system resume must not start it."""
    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    dispatches, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, DEEP[1], group="deep_enrichment",
        start=lambda: po.run_deep_enrichment(pid),
        pause=lambda: po.system_pause(pid, "deep_enrichment"),
    )
    assert paused
    left = po._runs[(pid, "deep_enrichment")]
    assert left.current_stage == DEEP[2]

    if ended == "cancelled":
        assert po._cancel_group(pid, "deep_enrichment")
        # Paused on the first stage the cancelled run never dispatched.
        _, _, user_paused = _pause_while_blocked_on(
            po, project, monkeypatch, DEEP[2], group="deep_enrichment",
            start=lambda: po.run_deep_enrichment(pid), dispatches=dispatches,
        )
        at, ran = DEEP[3], DEEP[:2] + DEEP[:3]
    else:
        assert write_reset_barrier(pid, "rebuild", "all")
        _, _, user_paused = _pause_while_blocked_on(
            po, project, monkeypatch, FAST[-1], group="fast_sync",
            start=lambda: po.start_pipeline(pid, force_from_start=True).outcome == "started",
            dispatches=dispatches,
        )
        at, ran = DEEP[0], DEEP[:2] + FAST
    assert user_paused
    newer = po._runs[(pid, "deep_enrichment")]
    assert newer is not left
    assert (newer.state.value, newer.current_stage) == ("paused", at)

    assert not po.system_resume(pid, "deep_enrichment")
    deep = po.status(pid)["deep_enrichment"]
    assert (deep["phase"], deep["current_stage"]) == ("paused", at)
    assert dispatches == ran, "the system resume started the newer run"


def test_a_later_system_pause_of_the_group_replaces_the_record(pipeline, monkeypatch):
    """A system pause replaces the record an earlier one of the same group
    left, and sets it only when it leaves something paused. The first leaves
    finalize PAUSED, the user resumes it, and a second system pause finds
    its last stage finished: the run completes, nothing follows finalize to
    park, and the second pause's system resume resumes nothing."""
    po, project, j = pipeline
    pid = project.id
    dispatches, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, "atlas", pause=lambda: po.system_pause(pid, "finalize"),
    )
    assert paused
    assert po.status(pid)["finalize"]["current_stage"] == "rules"

    # The user's Resume, then a second system pause as the last stage ends.
    _, _, paused_again = _pause_while_blocked_on(
        po, project, monkeypatch, FINALIZE[-1],
        start=lambda: po.resume_paused(pid, "finalize"),
        pause=lambda: po.system_pause(pid, "finalize"), dispatches=dispatches,
    )
    assert paused_again
    assert po.status(pid)["finalize"]["phase"] == "completed"
    assert (pid, "finalize") not in po._system_paused, "the first pause's record outlived it"

    assert not po.system_resume(pid, "finalize")
    assert po.status(pid)["finalize"]["phase"] == "completed"
    assert dispatches == FINALIZE


def test_llm_mode_switch_resumes_nothing_its_refused_pause_did_not_pause(
    pipeline, monkeypatch,
):
    """P1 follow-up review: the mode switch listed every active group as
    paused whether ``system_pause`` took it or not, and reported each one as
    resumed. A user's Pause in flight (PAUSING) refuses the system pause;
    here it then settles deep enrichment's last stage inside a Rebuild All
    and parks finalize for the user's Resume, and the switch's resume
    resumed the parked finalize. The switch now resumes and reports only
    what its own pause took."""
    po, project, j = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    users_pause: list[threading.Thread] = []
    user_paused: list[bool] = []
    switch_saved = threading.Event()

    def save(cfg):
        # The user's pause settles while the switch writes its config.
        switch_saved.set()
        users_pause[0].join(timeout=10)

    _route_the_mode_switch_here(po, project, monkeypatch, save=save)

    def users_pause_then_the_switch():
        releases_the_worker = po._orchestrator.pause
        pausing = threading.Event()

        def pause_once_the_switch_saved(project_id, build_type):
            pausing.set()  # _pause_group is PAUSING
            assert switch_saved.wait(timeout=10)
            return releases_the_worker(project_id, build_type)

        monkeypatch.setattr(po._orchestrator, "pause", pause_once_the_switch_saved)
        users_pause.append(threading.Thread(
            target=lambda: user_paused.append(po._pause_group(pid, "deep_enrichment")),
        ))
        users_pause[0].start()
        assert pausing.wait(timeout=5)
        return _mode_switch()

    dispatches, _, switched = _pause_while_blocked_on(
        po, project, monkeypatch, DEEP[-1], group="deep_enrichment",
        start=lambda: po.run_deep_enrichment(pid, force_from_start=True),
        pause=users_pause_then_the_switch,
    )

    assert user_paused == [True]
    assert switched["paused_groups"] == []
    assert switched["resumed_groups"] == []
    st = po.status(pid)
    assert st["deep_enrichment"]["phase"] == "completed"
    assert st["finalize"]["phase"] == "paused"
    assert st["finalize"]["current_stage"] == FINALIZE[0]
    assert dispatches == DEEP, "the switch resumed the finalize the user's pause parked"
    assert RecoveryManager.read_user_pause_marker(pid, "finalize")["stage"] == FINALIZE[0]


# ── 6. Dismissing a zombie card during a rebuild ─────────────────────


def test_cancelling_a_group_with_no_run_during_a_rebuild_does_not_restore_or_deadlock(pipeline):
    """A Cancel for a group that has no run while the project is mid-rebuild
    (the dashboard dismissing a zombie card) reverts the rebuild. It called
    the revert while holding ``self._lock``, which is not reentrant, and the
    revert takes it to drop the project's runs whenever a backup exists: the
    cancel never returned and every later pipeline call hung on the lock.
    """
    po, project, _ = pipeline
    pid = project.id
    golden = Path(project.path) / ".sourceprep" / ".checkpoints" / "_golden"
    golden.mkdir(parents=True)
    (golden / "trace_manifest.json").write_text("{}")
    assert write_reset_barrier(pid, "rebuild", "all")
    po._force_from_start_runs.add(pid)

    result: list[bool] = []
    t = threading.Thread(
        target=lambda: result.append(po._cancel_group(pid, "deep_enrichment")), daemon=True,
    )
    t.start()
    t.join(timeout=5)

    assert not t.is_alive(), "the cancel deadlocked on the orchestrator lock"
    assert not po._lock.locked()
    assert result == [False]
    assert pid not in po._force_from_start_runs
    assert not (Path(project.path) / ".sourceprep" / "trace_manifest.json").exists(), "unconfirmed cancel overlaid a backup"


@pytest.mark.parametrize(
    "barrier",
    [None, ("enrichment_reset", "enrichment"), ("full_reset", "all")],
    ids=["no-barrier", "scoped-reset", "full-reset"],
)
def test_a_cancel_with_no_run_outside_a_rebuild_reverts_nothing(pipeline, barrier):
    """The no-run branch reverted whenever the project's rebuild flag was
    set, and the flag outlived a Regenerate or a Rebuild Enrichment
    (integration review BACK-2). It reverts only while a rebuild is in
    flight now: the reset barrier the rebuild routes write is up."""
    po, project, _ = pipeline
    pid = project.id
    idx = Path(project.path) / ".sourceprep"
    golden = idx / ".checkpoints" / "_golden"
    golden.mkdir(parents=True)
    (golden / "trace_nodes.jsonl").write_text("BACKUP")
    (idx / "trace_nodes.jsonl").write_text("CURRENT")
    if barrier is not None:
        assert write_reset_barrier(pid, *barrier)
    po._force_from_start_runs.add(pid)

    assert po._cancel_group(pid, "deep_enrichment") is False
    assert (idx / "trace_nodes.jsonl").read_text() == "CURRENT"


# ── 7. Stop rebuild after a restart mid-Rebuild-All ──────────────────


def _attempt_owns_restarted_runs(po, project, groups: list[str]):
    """Persist, before a restart, the evidence DEC-8 hydration reads: a
    rebuild attempt manifest recording the journal row of each group the
    restart will hydrate. Hydration then restores the attempt's ownership
    from that identity; nothing assigns it later."""
    from prep.services.pipeline.rebuild_attempt import RebuildAttempt
    from prep.services.pipeline_journal import journal

    idx = Path(project.path) / ".sourceprep"
    idx.mkdir(parents=True, exist_ok=True)
    attempt = RebuildAttempt.create("all")
    for group in groups:
        stages = {"fast_sync": FAST, "deep_enrichment": DEEP, "finalize": FINALIZE}[group]
        attempt.bind_run(group, journal.start_run(project.id, group, stages))
    attempt.save(idx)
    po._rebuild_attempts[project.id] = attempt
    return attempt


def _confirm_rebuild_rollback(po, pid: str, monkeypatch) -> None:
    """Use DEC-8's explicit manifest restore, never the legacy F-84 overlay.
    Every live run must already belong to the attempt: confirmation refuses
    unknown ownership, and this helper never assigns it."""
    idx = Path(_project_path_for_test(po, pid)) / ".sourceprep"
    from prep.services.pipeline.rebuild_attempt import RebuildAttempt

    attempt = po._rebuild_attempts.get(pid)
    if attempt is None:
        attempt = RebuildAttempt.create("all")
        po._rebuild_attempts[pid] = attempt
    # These synthetic worker fixtures assert cancellation ordering, not file
    # manifest coverage. Supply one valid pre-attempt snapshot and write record
    # for the file they restore, rather than incomplete synthetic stage entries.
    nodes = idx / "trace_nodes.jsonl"
    checkpoint = idx / attempt.checkpoint_path
    checkpoint.mkdir(parents=True, exist_ok=True)
    (checkpoint / "trace_nodes.jsonl").write_text("BACKUP")
    current = nodes.read_text() if nodes.exists() else "CURRENT"
    # Consistent evidence: the attempt first saw the checkpoint's bytes,
    # then wrote the current ones.
    nodes.write_text("BACKUP")
    attempt.files.clear()
    attempt.record(nodes, idx, checkpoint=checkpoint)
    nodes.write_text(current)
    attempt.record_write(nodes, idx)
    for run in po._runs.values():
        if run.project_id == pid and (run.is_active or run.is_paused):
            assert run.rebuild_attempt_id == attempt.attempt_id, (run.group, run.state)
        if run.project_id == pid and run.rebuild_attempt_id == attempt.attempt_id:
            attempt.bind_run(run.group, run.journal_run_id)
    attempt.save(idx)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)
    assert result["complete"] is True, (result, attempt.files)
    assert nodes.read_text() == "BACKUP"


def _project_path_for_test(po, pid: str) -> str:
    from prep.services.project_helpers import require_project
    return require_project(pid).path


def _rebuild_backup(project, po=None) -> Path:
    """Write an index file reading CURRENT and F-87c's pre-rebuild
    checkpoint of it reading BACKUP, the revert's first choice. Returns the
    index file."""
    idx = Path(project.path) / ".sourceprep"
    checkpoint = idx / ".checkpoints" / "pre_rebuild_9999999999"
    if po is not None and po._rebuild_attempts.get(project.id) is not None:
        checkpoint = idx / po._rebuild_attempts[project.id].checkpoint_path
    checkpoint.mkdir(parents=True, exist_ok=True)
    (idx / "trace_nodes.jsonl").write_text("BACKUP")
    (checkpoint / "trace_nodes.jsonl").write_text("BACKUP")
    if po is not None and po._rebuild_attempts.get(project.id) is not None:
        # The fixture explicitly supplies the file's pre-rebuild snapshot;
        # its CURRENT bytes are the recorded attempt write.
        attempt = po._rebuild_attempts[project.id]
        attempt.record(idx / "trace_nodes.jsonl", idx, checkpoint=checkpoint)
    (idx / "trace_nodes.jsonl").write_text("CURRENT")
    if po is not None and po._rebuild_attempts.get(project.id) is not None:
        attempt = po._rebuild_attempts[project.id]
        attempt.record(idx / "trace_nodes.jsonl", idx)
        attempt.record_write(idx / "trace_nodes.jsonl", idx)
        attempt.save(idx)
    return idx / "trace_nodes.jsonl"


def _count_reverts(po, monkeypatch) -> list[str]:
    """Record each F-84 revert; the revert itself still runs."""
    reverts: list[str] = []
    real = po._revert_rebuild_to_backup

    def revert(project_id):
        reverts.append(project_id)
        real(project_id)

    monkeypatch.setattr(po, "_revert_rebuild_to_backup", revert)
    return reverts


def _restart_mid_rebuild_all(po, project, monkeypatch) -> None:
    """A restart while a Rebuild All is in deep enrichment, fast_sync done
    on disk: U22 re-marks the rebuild, and only deep enrichment hydrates,
    PAUSED at its third stage. fast_sync has no run."""
    pid = project.id
    assert write_reset_barrier(pid, "rebuild", "all")
    _restart(po, project, monkeypatch, detected={FAST[0]: len(FAST), DEEP[0]: 2, FINALIZE[0]: 0})
    st = po.status(pid)
    assert st["fast_sync"] is None
    assert (st["deep_enrichment"]["phase"], st["deep_enrichment"]["current_stage"]) == (
        "paused", DEEP[2],
    )
    assert pid in po._force_from_start_runs


def _blocks_until_cancelled(started: threading.Event, only: str | None = None):
    """A worker factory whose workers run until their token is cancelled,
    as a long LLM stage does, and then stop the way a real worker does.
    With ``only``, the other stages' workers return at once."""
    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            if only is not None and stage.value != only:
                return {"ok": True}
            token = slot.cancel_token
            started.set()
            deadline = time.monotonic() + 10
            while not token.is_cancelled and time.monotonic() < deadline:
                time.sleep(0.02)
            token.raise_if_cancelled()
            return {"ok": True}
        return worker
    return worker_factory


def _resume_deep_worker(po, pid, monkeypatch):
    """Resume the hydrated deep enrichment and return its run and the slot
    its worker runs on, once that worker runs."""
    started = threading.Event()
    _use_workers(monkeypatch, _blocks_until_cancelled(started))
    assert po.resume_paused(pid, "deep_enrichment")
    assert started.wait(timeout=5)
    run = po._runs[(pid, "deep_enrichment")]
    slot = po._orchestrator.status(pid, STAGE_BUILD_TYPE[StageId(DEEP[2])])
    assert pipeline_scheduler.is_held_by(pid)
    return run, slot


def _stop_rebuild(po, pid, monkeypatch) -> dict:
    """POST /pipeline/rebuild/stop against this orchestrator."""
    from prep.api.routers.pipeline import pipeline_rebuild_stop

    monkeypatch.setattr("prep.services.pipeline_orchestrator.pipeline_orchestrator", po)
    monkeypatch.setattr(
        "prep.services.embedder_factory.close_shared_embedders",
        lambda active_project_id=None: 0,
    )
    return pipeline_rebuild_stop(pid)["data"]


def test_stop_rebuild_after_a_restart_cancels_the_resumed_deep_run(pipeline, monkeypatch):
    """Integration review BACK-1 (high): after a restart mid-Rebuild-All,
    Stop rebuild cancelled fast_sync first. fast_sync has no run, so its
    no-run branch (a zombie card's dismissal) reverted the rebuild, and the
    revert dropped the resumed deep run without cancelling it: its worker
    kept writing into the reverted index, the scheduler stayed held, the
    journal row stayed running, and the route answered cancelled:false. The
    route cancels the project's live run now."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    attempt = _attempt_owns_restarted_runs(po, project, ["deep_enrichment"])
    _restart_mid_rebuild_all(po, project, monkeypatch)
    nodes = _rebuild_backup(project, po)
    reverts = _count_reverts(po, monkeypatch)
    deep, slot = _resume_deep_worker(po, pid, monkeypatch)
    assert deep.rebuild_attempt_id == attempt.attempt_id

    stopped = _stop_rebuild(po, pid, monkeypatch)

    assert (stopped["was_active"], stopped["cancelled"]) == (True, True)
    assert slot.cancel_token.is_cancelled, "the deep worker was never told to stop"
    slot.thread.join(timeout=5)
    assert not po._orchestrator.is_any_active(pid)
    assert not pipeline_scheduler.is_held_by(pid)
    assert deep.state.value == "cancelled"
    assert j.get_run(deep.journal_run_id).status == "cancelled"
    assert deep.journal_run_id not in j._heartbeat_threads
    _confirm_rebuild_rollback(po, pid, monkeypatch)
    assert reverts == []
    assert nodes.read_text() == "BACKUP"
    assert po.status(pid)["deep_enrichment"] is None, po._runs


def test_stop_rebuild_after_a_restart_cancels_the_paused_deep_run(pipeline, monkeypatch):
    """BACK-1, paused: the user paused the rebuild's deep enrichment before
    the restart and clicks Stop rebuild without resuming. The revert dropped
    the hydrated run but left its pause marker and its paused journal row,
    so the next restart hydrated the stopped rebuild's deep enrichment
    PAUSED again, over the reverted data."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    _, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, DEEP[1], group="deep_enrichment",
        start=lambda: po.run_deep_enrichment(pid, force_from_start=True),
    )
    assert paused
    row = po._runs[(pid, "deep_enrichment")].journal_run_id
    assert j.get_run(row).status == "paused"
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment")["stage"] == DEEP[2]
    _restart_mid_rebuild_all(po, project, monkeypatch)
    _rebuild_backup(project, po)
    reverts = _count_reverts(po, monkeypatch)

    stopped = _stop_rebuild(po, pid, monkeypatch)

    assert stopped["cancelled"] is True
    _confirm_rebuild_rollback(po, pid, monkeypatch)
    assert reverts == []
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None
    assert j.get_run(row).status == "cancelled"
    # A restart does not bring the stopped rebuild's deep enrichment back.
    _restart(po, project, monkeypatch, detected={FAST[0]: len(FAST), DEEP[0]: 0, FINALIZE[0]: 0})
    assert po.status(pid)["deep_enrichment"] is None


def test_a_cancel_of_a_group_with_no_run_leaves_a_live_rebuild_run_alone(
    pipeline, monkeypatch,
):
    """BACK-1: fast_sync's no-run branch reverted although deep enrichment
    had a run. It reverts only when the project has no run at all now, and
    leaves the rebuild flag for the live group's cancel, which reverts the
    usual way."""
    po, project, _ = pipeline
    pid = project.id
    _restart_mid_rebuild_all(po, project, monkeypatch)
    nodes = _rebuild_backup(project, po)
    reverts = _count_reverts(po, monkeypatch)

    assert po.cancel_fast_sync(pid) is False
    assert reverts == []
    assert nodes.read_text() == "CURRENT"
    assert pid in po._force_from_start_runs
    assert po.status(pid)["deep_enrichment"]["phase"] == "paused"

    assert po.cancel_deep_enrichment(pid) is True
    _confirm_rebuild_rollback(po, pid, monkeypatch)
    assert reverts == []
    assert nodes.read_text() == "BACKUP"
    assert pid not in po._force_from_start_runs


def _restart_with_fast_and_deep_paused(po, project, monkeypatch) -> str:
    """A rebuild paused in deep enrichment, then a restart that hydrates
    fast_sync and deep enrichment both PAUSED. Returns the paused deep
    run's journal row."""
    pid = project.id
    assert write_reset_barrier(pid, "rebuild", "all")
    _, _, paused = _pause_while_blocked_on(
        po, project, monkeypatch, DEEP[1], group="deep_enrichment",
        start=lambda: po.run_deep_enrichment(pid, force_from_start=True),
    )
    assert paused
    paused_row = po._runs[(pid, "deep_enrichment")].journal_run_id
    _restart(po, project, monkeypatch, detected={FAST[0]: 2, DEEP[0]: 2, FINALIZE[0]: 0})
    st = po.status(pid)
    assert (st["fast_sync"]["phase"], st["deep_enrichment"]["phase"]) == ("paused", "paused")
    return paused_row


@pytest.mark.parametrize("deep_state", ["paused", "running"])
def test_a_rebuild_revert_retires_the_runs_it_drops(pipeline, monkeypatch, deep_state):
    """BACK-1, defence in depth: the F-84 revert drops every run of the
    project, and dropped them bare. A restart can hydrate fast_sync and deep
    enrichment both PAUSED, and Resume runs deep beside the paused
    fast_sync. Cancelling fast_sync then reverted and dropped deep
    enrichment with its worker running, the scheduler held and its journal
    row open; or, still paused, with the pause marker and paused row a
    restart hydrates it from. The revert retires each run it drops now."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    paused_row = _restart_with_fast_and_deep_paused(po, project, monkeypatch)
    nodes = _rebuild_backup(project, po)
    if deep_state == "running":
        deep, slot = _resume_deep_worker(po, pid, monkeypatch)
        row = deep.journal_run_id
    else:
        deep, slot, row = po._runs[(pid, "deep_enrichment")], None, paused_row

    assert po.cancel_fast_sync(pid)
    assert nodes.read_text() == "CURRENT"
    _confirm_rebuild_rollback(po, pid, monkeypatch)
    assert (pid, "deep_enrichment") not in po._runs  # dropped (F-84)
    if slot is not None:
        assert slot.cancel_token.is_cancelled, "the dropped run's worker was never told to stop"
        slot.thread.join(timeout=5)
        assert not po._orchestrator.is_any_active(pid)
        assert not pipeline_scheduler.is_held_by(pid)
        assert deep.state.value == "cancelled"
        assert row not in j._heartbeat_threads
    assert j.get_run(row).status == "cancelled"
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None

    # A restart does not bring the dropped run back.
    _restart(po, project, monkeypatch, detected={FAST[0]: len(FAST), DEEP[0]: 0, FINALIZE[0]: 0})
    assert po.status(pid)["deep_enrichment"] is None


@pytest.mark.parametrize("stop", ["cancel-fast-sync", "stop-rebuild"])
def test_a_rebuild_revert_stops_the_live_worker_before_its_overlay(pipeline, monkeypatch, stop):
    """Integration review, BACK-1 follow-up: the revert cancelled the
    project's other running run only once it had copied the backup over the
    index. Cancelling the paused fast_sync beside a resumed deep enrichment
    left deep's worker running through the overlay, free to write into the
    reverted index, or to finish its stage and have the next one dispatched
    there. Every live worker of the project is told to stop before the
    overlay now, as the cancelled run's own is."""
    po, project, _ = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    _restart_with_fast_and_deep_paused(po, project, monkeypatch)
    nodes = _rebuild_backup(project, po)
    deep, slot = _resume_deep_worker(po, pid, monkeypatch)
    at_overlay: list[tuple[bool, str]] = []
    real_copy2 = shutil.copy2

    def copy2(src, dst, *args, **kwargs):
        # Evidence-store copies are not overlays. Only the checkpoint's copy
        # onto the live index file is the restore this test is ordering; it
        # goes through a temporary sibling of that file, then os.replace.
        target = Path(dst)
        if target.parent != nodes.parent or nodes.name not in target.name:
            return real_copy2(src, dst, *args, **kwargs)
        at_overlay.append((slot.cancel_token.is_cancelled, deep.state.value))
        return real_copy2(src, dst, *args, **kwargs)

    monkeypatch.setattr(shutil, "copy2", copy2)
    if stop == "cancel-fast-sync":
        assert po.cancel_fast_sync(pid)
    else:
        assert _stop_rebuild(po, pid, monkeypatch)["cancelled"]

    assert at_overlay == [], "cancel must not copy a backup before confirmation"
    if stop == "stop-rebuild":
        # A plain Stop clears the barrier and keeps the current data: every
        # live worker is told to stop, nothing is overlaid, and the attempt
        # is retired, so no later confirmation can restore over the index
        # (DEC-8 review round 2, finding 4).
        from prep.services.pipeline.rebuild_attempt import RebuildAttempt

        assert slot.cancel_token.is_cancelled
        slot.thread.join(timeout=5)
        assert at_overlay == []
        assert nodes.read_text() == "CURRENT"
        assert pid not in po._rebuild_attempts
        assert RebuildAttempt.load(nodes.parent) is None
        assert not pipeline_scheduler.is_held_by(pid)
        return
    _confirm_rebuild_rollback(po, pid, monkeypatch)
    assert at_overlay == [(True, "cancelled")], "confirmed restore ran under deep's worker"
    assert nodes.read_text() == "BACKUP"
    slot.thread.join(timeout=5)
    assert not pipeline_scheduler.is_held_by(pid)


def test_a_rebuild_revert_whose_restore_raises_still_stops_the_runs_it_drops(
    pipeline, monkeypatch,
):
    """BACK-1, the revert's error path: a restore that raised before its
    overlay (the project's lookup, say) skipped the cancel that comes before
    the copy, and the drop that follows took the resumed deep run bare, its
    worker running and the scheduler held. The drop cancels what is still
    running first."""
    po, project, j = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    _restart_with_fast_and_deep_paused(po, project, monkeypatch)
    nodes = _rebuild_backup(project, po)
    deep, slot = _resume_deep_worker(po, pid, monkeypatch)

    # Fail the file restore itself, after the confirmation has identified
    # its attempt. Cancellation and terminal-run retirement must still finish.
    with patch(
        "prep.services.pipeline.rebuild_attempt.RebuildAttempt.restore",
        side_effect=RuntimeError("file restore failed"),
    ):
        assert po.cancel_fast_sync(pid)
        with pytest.raises(RuntimeError, match="file restore failed"):
            _confirm_rebuild_rollback(po, pid, monkeypatch)

    assert nodes.read_text() == "CURRENT", "the restore was meant to fail"
    assert (pid, "deep_enrichment") not in po._runs  # dropped (F-84)
    assert slot.cancel_token.is_cancelled, "the dropped run's worker was never told to stop"
    slot.thread.join(timeout=5)
    assert not po._orchestrator.is_any_active(pid)
    assert not pipeline_scheduler.is_held_by(pid)
    assert deep.state.value == "cancelled"
    assert j.get_run(deep.journal_run_id).status == "cancelled"


def test_a_forced_full_reset_after_a_restart_stops_the_resumed_deep_worker(
    pipeline, monkeypatch,
):
    """BACK-1, the full reset's force path: it cancelled fast_sync, deep
    enrichment and finalize in turn, so fast_sync's no-run branch reverted
    and dropped the resumed deep run first, and the wipe ran under its live
    worker. It cancels the project's live run now."""
    from prep.api.routers.trace_routes.enrichment import index_destroy_project

    po, project, _ = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    _restart_mid_rebuild_all(po, project, monkeypatch)
    _rebuild_backup(project)
    deep, slot = _resume_deep_worker(po, pid, monkeypatch)
    monkeypatch.setattr("prep.services.pipeline_orchestrator.pipeline_orchestrator", po)

    reverts = _count_reverts(po, monkeypatch)

    index_destroy_project(pid, force=True)

    assert slot.cancel_token.is_cancelled, "the wipe ran under the deep worker"
    slot.thread.join(timeout=5)
    assert deep.state.value == "cancelled"
    assert not pipeline_scheduler.is_held_by(pid)
    assert not po.has_active_run(pid)
    # An infrastructure cancel: the reset wipes the outputs itself (BACK-2).
    assert reverts == []


def _restart_with_nothing_to_hydrate(po, project, monkeypatch) -> None:
    """A restart mid-Rebuild-All with every group's stages on disk: U22
    re-marks the rebuild from its barrier, and no run hydrates."""
    assert write_reset_barrier(project.id, "rebuild", "all")
    _restart(po, project, monkeypatch, detected={
        FAST[0]: len(FAST), DEEP[0]: len(DEEP), FINALIZE[0]: len(FINALIZE),
    })
    assert all(po.status(project.id)[group] is None for group in PIPELINE_GROUPS)
    assert project.id in po._force_from_start_runs


def _regenerate_atlas_until_cancelled(po, pid, monkeypatch):
    """Regenerate atlas (a solo run under its stage's own group) with a
    worker that runs until it is cancelled. Returns the run and its slot,
    once the worker runs."""
    started = threading.Event()
    _use_workers(monkeypatch, _blocks_until_cancelled(started))
    assert po.run_single_stage(pid, StageId.ATLAS, force=True)
    assert started.wait(timeout=5)
    assert pipeline_scheduler.is_held_by(pid)
    return po._runs[(pid, "atlas")], po._orchestrator.status(pid, STAGE_BUILD_TYPE[StageId.ATLAS])


@pytest.mark.parametrize("stop", ["stop-rebuild", "forced-full-reset"])
def test_stopping_a_rebuild_cancels_a_regenerate_the_group_cancels_miss(
    pipeline, monkeypatch, stop,
):
    """BACK-1: Stop rebuild and the forced full reset cancelled fast_sync,
    deep enrichment and finalize in turn. A Regenerate runs under its
    stage's own group, which none of those finds, so with one running under
    a rebuild's barrier (the restart re-marked the rebuild, nothing
    hydrated), Stop rebuild answered cancelled:false, and both left its
    worker running with the scheduler held. They cancel the live run of
    whichever group holds it now."""
    from prep.api.routers.trace_routes.enrichment import index_destroy_project

    po, project, j = pipeline
    pid = project.id
    _restart_with_nothing_to_hydrate(po, project, monkeypatch)
    regen, slot = _regenerate_atlas_until_cancelled(po, pid, monkeypatch)

    if stop == "stop-rebuild":
        stopped = _stop_rebuild(po, pid, monkeypatch)
        assert (stopped["was_active"], stopped["cancelled"]) == (True, True)
    else:
        monkeypatch.setattr("prep.services.pipeline_orchestrator.pipeline_orchestrator", po)
        index_destroy_project(pid, force=True)

    assert slot.cancel_token.is_cancelled, "the Regenerate's worker was never told to stop"
    slot.thread.join(timeout=5)
    assert not pipeline_scheduler.is_held_by(pid)
    assert regen.state.value == "cancelled"
    if stop == "stop-rebuild":  # the full reset deletes the journal's rows
        assert j.get_run(regen.journal_run_id).status == "cancelled"


def test_stop_rebuild_with_no_run_left_reverts_the_rebuild_once(pipeline, monkeypatch):
    """BACK-1: with no live run, Stop rebuild still reverts a rebuild in
    flight (F-84), as the old chain's no-run cancels did: after a restart
    that hydrated nothing, the stopped rebuild's fresh structural data must
    not stay beside the older deep enrichment. Once, and nothing was
    cancelled."""
    po, project, _ = pipeline
    pid = project.id
    _restart_with_nothing_to_hydrate(po, project, monkeypatch)
    nodes = _rebuild_backup(project, po)
    reverts = _count_reverts(po, monkeypatch)

    stopped = _stop_rebuild(po, pid, monkeypatch)

    assert (stopped["was_active"], stopped["cancelled"]) == (True, False)
    _confirm_rebuild_rollback(po, pid, monkeypatch)
    assert reverts == []
    assert nodes.read_text() == "BACKUP"
    assert read_reset_barrier(pid) is None
    assert pid not in po._force_from_start_runs


# ── 8. The rebuild flag ends with its forced work ────────────────────


def _settle_run(po, pid, group, timeout=10.0):
    """Wait for ``group``'s run to end and its workers' threads to finish
    (its completion or failure handling runs on the last one), and return
    the run. A solo stage's run is not one of status()'s groups."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = po._runs.get((pid, group))
        if run is not None and run.is_terminal:
            break
        time.sleep(0.05)
    for slot in po._orchestrator.all_slots():
        if slot.thread is not None:
            slot.thread.join(timeout=5)
    run = po._runs.get((pid, group))
    assert run is not None and run.is_terminal, f"{group} never ended: {run and run.state}"
    return run


def _golden_backup(project) -> Path:
    """An index file reading CURRENT, and the _golden checkpoint's copy of
    it reading BACKUP. Returns the index file."""
    idx = Path(project.path) / ".sourceprep"
    golden = idx / ".checkpoints" / "_golden"
    golden.mkdir(parents=True)
    (golden / "trace_nodes.jsonl").write_text("BACKUP")
    (idx / "trace_nodes.jsonl").write_text("CURRENT")
    return idx / "trace_nodes.jsonl"


def test_a_completed_regenerate_leaves_no_rebuild_flag(pipeline, monkeypatch):
    """Integration review BACK-2: Regenerate (run_single_stage, force=True)
    set the rebuild flag, and nothing cleared it when the run ended. A
    later Reset enrichment or Reset finalize called clear_project, whose
    cancels then took the F-84 revert and overlaid _golden onto the index,
    so the stage outputs the reset keeps were the backup's older copies.
    The flag ends with the forced run now; while the run is live it holds
    it, so its stage skips no work on freshness."""
    po, project, _ = pipeline
    pid = project.id
    nodes = _golden_backup(project)
    gate = _Gate()
    _use_workers(monkeypatch, _recording([], lambda stage, n: gate))

    assert po.run_single_stage(pid, StageId.ATLAS, force=True)
    assert gate.started.wait(timeout=5)
    assert pid in po._force_from_start_runs
    gate.release.set()
    assert _settle_run(po, pid, "atlas").state.value == "completed"
    assert pid not in po._force_from_start_runs

    po.clear_project(pid)
    assert nodes.read_text() == "CURRENT"


def test_a_failed_regenerate_leaves_no_rebuild_flag(pipeline, monkeypatch):
    """A forced run that fails has ended its forced work as well."""
    po, project, _ = pipeline
    pid = project.id

    def failing(project_id, stage):
        def worker(slot, progress_cb):
            raise RuntimeError("atlas worker crashed")
        return worker

    _use_workers(monkeypatch, failing)
    assert po.run_single_stage(pid, StageId.ATLAS, force=True)
    assert _settle_run(po, pid, "atlas").state.value == "failed"
    assert pid not in po._force_from_start_runs


def _a_later_plain_cancel_reverts_nothing(po, project, monkeypatch) -> None:
    """No rebuild flag is left, so cancelling a later plain finalize run
    reverts nothing: a flag that outlived its forced work made that cancel
    overlay the newest backup onto the index (F-84, integration review
    BACK-2)."""
    pid = project.id
    assert pid not in po._force_from_start_runs
    idx = Path(project.path) / ".sourceprep"
    golden = idx / ".checkpoints" / "_golden"
    golden.mkdir(parents=True, exist_ok=True)
    (golden / "trace_nodes.jsonl").write_text("BACKUP")
    (idx / "trace_nodes.jsonl").write_text("CURRENT")
    reverts = _count_reverts(po, monkeypatch)
    started = threading.Event()
    _use_workers(monkeypatch, _blocks_until_cancelled(started, only="atlas"))
    assert po.run_finalize(pid)
    assert started.wait(timeout=5)
    assert po.cancel_finalize(pid)
    assert reverts == []
    assert (idx / "trace_nodes.jsonl").read_text() == "CURRENT"


def test_a_regenerate_failed_by_the_write_guard_leaves_no_rebuild_flag(pipeline, monkeypatch):
    """BACK-2: a stage the write guard blocks fails its run, and that ends
    the run's forced work as a worker failure does."""
    po, project, _ = pipeline
    pid = project.id

    def blocked(run, stage, pfl):
        raise _WriteGuardBlocked("atlas.json shrank by 90%")

    monkeypatch.setattr(po, "_write_guard_check", blocked)
    _use_workers(monkeypatch, _recording([]))
    assert po.run_single_stage(pid, StageId.ATLAS, force=True)
    assert _settle_run(po, pid, "atlas").state.value == "failed"

    monkeypatch.setattr(po, "_write_guard_check", lambda run, stage, pfl: None)
    _a_later_plain_cancel_reverts_nothing(po, project, monkeypatch)


@pytest.mark.parametrize("guarded", ["atlas", "antibodies"])
def test_the_write_guard_fails_the_stage_it_guards(pipeline, monkeypatch, guarded):
    """A write-guard block fails the guarded stage in S1, as the journal
    does. STAGE_COMPLETED had already moved the index, so the failure used
    to land on the next stage (atlas → rules) or, after a group's last
    stage (antibodies), on none, leaving the guarded stage "completed"."""
    po, project, _ = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)

    def check(run, stage, pfl):
        if stage.value == guarded:
            raise _WriteGuardBlocked(f"{guarded} output shrank by 90%")

    monkeypatch.setattr(po, "_write_guard_check", check)
    _use_workers(monkeypatch, _recording([]))
    assert po.run_finalize(pid)
    run = _settle_run(po, pid, "finalize")
    assert run.state.value == "failed"
    assert run.stage_results.get(guarded) == "failed"
    assert "WRITE GUARD BLOCKED" in run.stage_errors.get(guarded, "")
    assert run.current_stage == guarded
    later = run.stages[run.stages.index(guarded) + 1:]
    assert not any(run.stage_results.get(s) == "failed" for s in later)


def test_fail_completed_stage_refuses_a_terminal_run():
    """A cancelled run cannot take STAGE_FAILED; the method changes nothing."""
    sm = PipelineGroupStateMachine(project_id="p", group="finalize", stages=["atlas", "rules"])
    assert sm.transition(Event.START)
    assert sm.transition(Event.STAGE_COMPLETED)
    assert sm.transition(Event.CANCEL)
    frontier = sm.current_stage_index
    assert not sm.fail_completed_stage("atlas", "late guard")
    assert sm.current_stage_index == frontier
    assert sm.stage_results.get("atlas") == "completed"
    assert not sm.fail_completed_stage("unknown", "x")


@pytest.mark.parametrize("failure", ["zero-nodes", "advance-raises"])
def test_a_run_failed_after_its_stage_completed_leaves_no_rebuild_flag(
    pipeline, monkeypatch, failure,
):
    """BACK-2: a forced run whose stage completed can still fail in the
    completion handler: Phase 48-F8's check fails a structural stage that
    produced no nodes from a repo with code in it, and a raising advance
    fails the run. Either ends its forced work."""
    po, project, _ = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    if failure == "zero-nodes":
        (Path(project.path) / "app.py").write_text("x = 1\n")

        def worker_factory(project_id, stage):
            def worker(slot, progress_cb):
                return {"nodes": 0}
            return worker

        _use_workers(monkeypatch, worker_factory)
        assert po.run_fast_sync(pid, force_from_start=True)
        group = "fast_sync"
    else:
        real_advance = po._advance_pipeline
        advances: list[int] = []

        def advance(run):
            advances.append(run.current_stage_index)
            if len(advances) > 1:  # the advance after the stage completed
                raise RuntimeError("advance failed")
            real_advance(run)

        monkeypatch.setattr(po, "_advance_pipeline", advance)
        _use_workers(monkeypatch, _recording([]))
        assert po.run_single_stage(pid, StageId.ATLAS, force=True)
        group = "atlas"
    run = _settle_run(po, pid, group)
    assert run.state.value == "failed"
    if failure == "zero-nodes":
        # The check rejects structural's own output, so structural fails,
        # not the stage after it (REFERENCE §6.2, 2026-11-17).
        assert run.stage_results.get("structural") == "failed"
        assert "inferred_edges" not in run.stage_results
    else:
        # The stage completed; the advance after it failed.
        assert run.stage_results.get(run.stages[0]) == "completed"
    assert ("produced 0 nodes" if failure == "zero-nodes" else "Failed to advance") in run.error

    if failure == "advance-raises":
        monkeypatch.setattr(po, "_advance_pipeline", real_advance)
    _a_later_plain_cancel_reverts_nothing(po, project, monkeypatch)


def test_a_forced_run_reset_as_stale_leaves_no_rebuild_flag(pipeline, monkeypatch):
    """BACK-2: force_reset_stale_runs fails a run whose worker ended without
    its completion callback (the slot idle, the run still running for longer
    than the staleness window), and that ends the run's forced work."""
    po, project, _ = pipeline
    pid = project.id
    stale = PipelineGroupStateMachine(project_id=pid, group="atlas", stages=["atlas"])
    assert stale.transition(Event.START)
    stale.started_at = time.time() - 3600
    po._runs[(pid, "atlas")] = stale
    po._force_from_start_runs.add(pid)  # a Regenerate in flight

    assert po.force_reset_stale_runs(pid) == ["atlas"]
    assert stale.state.value == "failed"
    _a_later_plain_cancel_reverts_nothing(po, project, monkeypatch)


def test_a_refused_regenerate_leaves_no_rebuild_flag(pipeline, monkeypatch):
    """A Regenerate refused because another finalize run is live set the
    flag on that run: its cancel would revert the project, and its stages
    ran with rebuild semantics."""
    po, project, _ = pipeline
    pid = project.id
    gate = _Gate()
    _use_workers(monkeypatch, _recording(
        [], lambda stage, n: gate if (stage, n) == ("atlas", 1) else None,
    ))
    assert po.run_finalize(pid)
    try:
        assert gate.started.wait(timeout=5)
        assert po.run_single_stage(pid, StageId.RULES, force=True) is False
        assert pid not in po._force_from_start_runs
    finally:
        gate.release.set()
    _wait_completed(po, pid, "finalize")


@pytest.mark.parametrize(
    "finalize_has_work", [True, False], ids=["continues-to-finalize", "finalize-up-to-date"],
)
def test_a_completed_forced_deep_run_leaves_no_rebuild_flag(
    pipeline, monkeypatch, finalize_has_work,
):
    """BACK-2: Rebuild Enrichment (run_deep_enrichment, force=True) left
    the flag set once its chain ended, at finalize's end or, finalize
    having nothing to do, at deep enrichment's."""
    po, project, _ = pipeline
    pid = project.id
    _no_post_deep_side_work(po, monkeypatch)
    dispatches: list[str] = []
    _use_workers(monkeypatch, _recording(dispatches))
    if not finalize_has_work:
        monkeypatch.setattr(po, "run_finalize", lambda project_id, force_from_start=False: False)

    assert po.run_deep_enrichment(pid, force_from_start=True)
    _wait_completed(
        po, pid, "finalize" if finalize_has_work else "deep_enrichment", timeout=20,
    )

    assert dispatches == DEEP + (FINALIZE if finalize_has_work else [])
    assert pid not in po._force_from_start_runs


def test_a_completed_rebuild_all_leaves_no_rebuild_flag(pipeline, monkeypatch):
    """BACK-2: a Rebuild All that ran to stage 15 left the flag set too."""
    po, project, _ = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    dispatches: list[str] = []
    _use_workers(monkeypatch, _recording(dispatches))

    assert po.start_pipeline(pid, force_from_start=True).started
    _wait_completed(po, pid, "finalize", timeout=20)

    assert dispatches == FAST + DEEP + FINALIZE
    assert read_reset_barrier(pid) is None
    assert pid not in po._force_from_start_runs


def test_a_rebuild_all_still_in_deep_enrichment_keeps_its_flag_and_reverts_on_cancel(
    pipeline, monkeypatch,
):
    """The flag outlives the group that set it while the rebuild goes on:
    fast_sync's completion hands it to deep enrichment, whose stages read it
    (U15's wipe, the freshness bypass) and whose cancel reverts the rebuild
    (F-84)."""
    po, project, _ = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    reverts = _count_reverts(po, monkeypatch)
    started = threading.Event()
    _use_workers(monkeypatch, _blocks_until_cancelled(started, only=DEEP[0]))

    assert po.start_pipeline(pid, force_from_start=True).started
    assert started.wait(timeout=10)
    assert po.status(pid)["fast_sync"]["phase"] == "completed"
    assert pid in po._force_from_start_runs
    nodes = _rebuild_backup(project, po)

    assert po.cancel_deep_enrichment(pid)
    _confirm_rebuild_rollback(po, pid, monkeypatch)
    assert reverts == []
    assert nodes.read_text() == "BACKUP"
    assert pid not in po._force_from_start_runs


def _hold_first_call(monkeypatch, obj, name) -> _Gate:
    """Hold the first call of ``obj.name`` until the gate is released; the
    call then runs as usual."""
    gate = _Gate()
    real = getattr(obj, name)
    calls: list[int] = []

    def held(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            gate.started.set()
            assert gate.release.wait(timeout=10)
        return real(*args, **kwargs)

    monkeypatch.setattr(obj, name, held)
    return gate


@pytest.mark.parametrize("tail", ["completed", "failed"])
def test_a_run_ending_during_a_rebuilds_setup_leaves_the_rebuild_its_flag(
    pipeline, monkeypatch, tail,
):
    """Integration review, BACK-2 follow-up (race): a forced fast_sync set
    the rebuild flag before its setup (the cache wipe and the coverage walk,
    seconds on a big repo) and registered its run only after. A run that had
    just completed or failed, its handler still in its tail, read "no live
    run" as "no forced work" and dropped the flag, so the rebuild ran as a
    plain run: structural not forced, freshness skips, no per-stage wipe, a
    plain chain into deep enrichment, and a cancel that did not revert. The
    ending run shows idle at once, so a client that waits for idle and then
    starts a rebuild (the UAT harness) lands in that tail."""
    po, project, _ = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    structural = _Gate()
    recording = _recording([], lambda stage, n: structural if stage == FAST[0] else None)
    if tail == "completed":
        ending = _hold_first_call(monkeypatch, po, "_record_finalize_consumed_changeset")
        _use_workers(monkeypatch, recording)
        assert po.run_finalize(pid)
        group = "finalize"
    else:
        ending = _hold_first_call(monkeypatch, po, "_release_group_models_via_sm")

        def crash_atlas(project_id, stage):
            if stage == StageId.ATLAS:
                def worker(slot, progress_cb):
                    raise RuntimeError("atlas worker crashed")
                return worker
            return recording(project_id, stage)

        _use_workers(monkeypatch, crash_atlas)
        assert po.run_single_stage(pid, StageId.ATLAS, force=True)
        group = "atlas"
    assert ending.started.wait(timeout=10)
    assert po._runs[(pid, group)].is_terminal
    setup = _hold_first_call(monkeypatch, po, "check_coverage_gap")
    reverts = _count_reverts(po, monkeypatch)
    started: list[bool] = []
    rebuild = threading.Thread(
        target=lambda: started.append(po.run_fast_sync(pid, force_from_start=True)),
    )
    rebuild.start()
    try:
        assert setup.started.wait(timeout=10)
        ending.release.set()  # the ending run's tail runs to its end
        for slot in po._orchestrator.all_slots():
            if slot.thread is not None:
                slot.thread.join(timeout=5)
        setup.release.set()
        assert structural.started.wait(timeout=10)

        assert po.status(pid)["fast_sync"]["phase"] == "running"
        assert pid in po._force_from_start_runs, "the rebuild runs as a plain run"
        assert pid in WorkerFactory._force_from_start, "structural was not forced"
        assert po.cancel_fast_sync(pid)
        _confirm_rebuild_rollback(po, pid, monkeypatch)
        assert reverts == [], "unconfirmed cancel used the legacy whole-index revert"
    finally:
        ending.release.set()
        setup.release.set()
        structural.release.set()
        rebuild.join(timeout=10)
        WorkerFactory._force_from_start.discard(pid)
    assert started == [True]


def test_an_ending_runs_check_and_discard_of_the_flag_are_one_step(pipeline, monkeypatch):
    """BACK-2 follow-up (race): an ending run drops the rebuild flag when
    the project has no live run, and a forced start registers its run and
    sets the flag in one hold of our lock (_start_group). Checked in one
    hold and discarded in another, a forced start that registered between
    the two lost its flag to the ending run, and the rebuild ran as a plain
    run. The check and the discard are one hold: a start lands before both
    or after both."""
    import sys

    po, project, _ = pipeline
    pid = project.id
    real = po._lock
    rebuild = PipelineGroupStateMachine(project_id=pid, group="fast_sync", stages=FAST)
    assert rebuild.transition(Event.START)
    registered: list[bool] = []

    class _Lock:
        """Our lock, with a forced start's registration let in after the
        first hold _drop_leftover_rebuild_flag releases."""

        def __enter__(self):
            real.acquire()

        def __exit__(self, *exc):
            real.release()
            frame = sys._getframe(1)
            while frame is not None and not registered:
                if frame.f_code.co_name == "_drop_leftover_rebuild_flag":
                    registered.append(True)
                    with real:  # as _start_group registers a forced run
                        po._runs[(pid, "fast_sync")] = rebuild
                        po._force_from_start_runs.add(pid)
                frame = frame.f_back
            return False

        def locked(self):
            return real.locked()

    monkeypatch.setattr(po, "_lock", _Lock())

    po._drop_leftover_rebuild_flag(pid)

    assert registered, "the drop took no hold of the lock"
    assert pid in po._force_from_start_runs, "the ending run dropped the new rebuild's flag"


@pytest.mark.parametrize("live", [True, False], ids=["rebuild-running", "no-run"])
def test_clear_project_never_reverts_a_rebuild(pipeline, monkeypatch, live):
    """BACK-2: clear_project, which the resets call before they wipe,
    cancelled through the F-84 revert: a rebuild's live run reverted the
    usual way, and with none, the no-run branch did. The resets wipe the
    outputs themselves, and a scoped one keeps stages 1-5 or 1-10, which
    the revert had overlaid with the backup's older copies. It cancels
    every live run without a revert now, and forgets the flag."""
    po, project, _ = pipeline
    pid = project.id
    _no_post_completion_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    reverts = _count_reverts(po, monkeypatch)
    slot = None
    if live:
        started = threading.Event()
        _use_workers(monkeypatch, _blocks_until_cancelled(started, only=FAST[1]))
        assert po.start_pipeline(pid, force_from_start=True).started
        assert started.wait(timeout=10)
        slot = po._orchestrator.status(pid, STAGE_BUILD_TYPE[StageId(FAST[1])])
    else:
        # A restart that hydrated nothing: U22 re-marked the rebuild.
        po._force_from_start_runs.add(pid)
    nodes = _rebuild_backup(project, po)

    po.clear_project(pid)

    assert reverts == []
    assert nodes.read_text() == "CURRENT"
    assert pid not in po._force_from_start_runs
    assert not po.has_active_run(pid)
    if slot is not None:
        assert slot.cancel_token.is_cancelled
        slot.thread.join(timeout=5)
        assert not pipeline_scheduler.is_held_by(pid)


@pytest.mark.parametrize("start", ["finalize", "regenerate"])
def test_clear_project_cancels_a_running_finalize_or_solo_run(pipeline, monkeypatch, start):
    """clear_project cancelled fast_sync and deep enrichment, then dropped
    every run of the project: a running finalize, or a Regenerate's solo
    run, was dropped with its worker running, the scheduler held and its
    journal row open (integration review BACK-2). It cancels every live
    run before the drop now."""
    po, project, j = pipeline
    pid = project.id
    if start == "finalize":
        started = threading.Event()
        _use_workers(monkeypatch, _blocks_until_cancelled(started, only="atlas"))
        assert po.run_finalize(pid)
        assert started.wait(timeout=5)
        run = po._runs[(pid, "finalize")]
        slot = po._orchestrator.status(pid, STAGE_BUILD_TYPE[StageId.ATLAS])
    else:
        run, slot = _regenerate_atlas_until_cancelled(po, pid, monkeypatch)
    assert pipeline_scheduler.is_held_by(pid)

    po.clear_project(pid)

    assert slot.cancel_token.is_cancelled, "the run was dropped with its worker running"
    slot.thread.join(timeout=5)
    assert not pipeline_scheduler.is_held_by(pid)
    assert run.state.value == "cancelled"
    assert j.get_run(run.journal_run_id).status == "cancelled"
    assert not po._runs


def test_a_cancel_reads_the_rebuild_flag_in_the_hold_that_cancels_the_run(pipeline):
    """The rebuild flag is set in the same hold of ``self._lock`` that
    registers a forced run, so the cancel must read it in the hold that finds
    and cancels the run. Read before the lock, a forced start registering in
    between was cancelled with no F-84 revert and kept its flag, which a later
    plain cancel then reverted on (review of the 3e5f6924 merge)."""
    po, project, _ = pipeline
    pid = project.id
    reads: list[bool] = []

    class _Flags(set):
        def __contains__(self, item: object) -> bool:
            if item == pid:
                reads.append(po._lock.locked())
            return super().__contains__(item)

    po._force_from_start_runs = _Flags()
    po._runs[(pid, "deep_enrichment")] = PipelineGroupStateMachine(
        project_id=pid, group="deep_enrichment", stages=list(DEEP),
    )
    po._runs[(pid, "deep_enrichment")].transition(Event.START)

    po._cancel_group(pid, "deep_enrichment")

    assert reads and all(reads), "the cancel read the rebuild flag outside the lock"
