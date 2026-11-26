"""
Pipeline State Machine — Phase 25B
====================================

Formalizes the lifecycle of a pipeline group run with explicit states,
guarded transitions, and crash recovery.  Replaces the ad-hoc
``PipelineRunPhase`` enum + magic error strings.

States:
    IDLE        — No run in progress
    QUEUED      — Waiting for compute capacity (LLM slot)
    RUNNING     — Actively executing stages
    PAUSING     — Pause signal sent, waiting for stage to flush
    PAUSED      — Stopped cleanly, checkpoint saved, can resume
    CANCELLING  — Cancel signal sent, waiting for stage to stop
    CANCELLED   — Cancelled by user
    COMPLETED   — All stages finished successfully
    FAILED      — A stage failed (actual error, not pause/cancel)

Valid transitions::

    IDLE ──────→ RUNNING ──────→ COMPLETED
      ↑             │  ↑
      │             │  └──────── (advance to next stage)
      │             ↓
      │         PAUSING ──→ PAUSED ──→ RUNNING (resume)
      │             │  │          │
      │             │  │          ├──→ CANCELLED (cancel)
      │             │  │          └──→ COMPLETED (reconcile: every stage done)
      │             │  └──────→ COMPLETED (last stage finished in the flush)
      │             ↓
      │         CANCELLING ──→ CANCELLED
      │
      │         FAILED ←── (stage error from RUNNING)

Ownership (Phase 145, 2026-10-06):
    This machine is the canonical store for "is the group's run active",
    "which stage is current" and "how did each stage end in this run"
    (``stage_results``; failure detail in ``stage_errors``). The journal
    (pipeline_journal) mirrors verdicts durably; /pipeline/status serves
    both; the dashboard resolves rows from them
    (packages/ui/src/components/trace/stageResolver.ts).

    The ownership table and behavior matrix are in
    docs/Phase145_Pipeline-UI-Reliability/REFERENCE_canonical-pipeline-behavior.md.
    Update it when you add a state, an event or a stage_results value.

    Known gaps (ROADMAP M2): the skip, cancel, resume, hydration and
    backup-restore paths write stage_results directly instead of through an
    Event, so they leave no TransitionRecord in ``history`` and log no
    transition line. Each entry says what happens to current_stage_index.
    The direct ``stage_results`` writes, verdict first:

    - "skipped": freshness skip, index + 1 (orchestrator.py
      ``_should_skip_stage_freshness``). Journaled (``stage_skipped``).
    - "skipped": disabled-by-config skip, index + 1 (orchestrator.py
      ``_skip_stage_disabled_by_config``). Journaled (``stage_skipped``).
    - "skipped": worker-reported skip, written after STAGE_COMPLETED. When
      that event is accepted (RUNNING, QUEUED or PAUSING) it has already
      written "completed" and advanced the index; in any other state
      (PAUSED, CANCELLING) it is rejected and the index stays
      (orchestrator.py ``_on_build_transition``; Phase 145 M1 (A3), P1).
      Journaled (``stage_skipped``).
    - "user_stopped": a user cancel mid-stage, index unchanged. No event:
      the write lands while the cancel path holds the machine in
      CANCELLING, and STAGE_STOPPED → CANCELLED follows in the same
      ``_cancel_group`` call (orchestrator.py ``_on_build_transition``;
      Phase 145 M1 (A2)). A real worker failure that lands while
      CANCELLING is written the same way (M1 final review). The
      ``_advance_pipeline`` stuck-slot reset is not a stop: it cancels
      with its own marker and writes nothing (Phase 145 P1). Journaled
      (``stage_stopped``).
    - "completed": stages before the resume point, index set to
      ``resume_from`` (orchestrator.py ``_start_group``). Journaled
      (``stage_completed``). The live write sits inside the journal
      ``try``, so a journal failure skips it too.
    - "completed": stages before the resume point of a paused run
      rehydrated at startup, index set to the resume point (recovery.py
      ``hydrate_paused_runs_from_disk``). Hydration opens no journal run;
      Resume opens one and journals these (orchestrator.py
      ``_open_journal_for_resumed_run``; Phase 145 M1 review).
    - "restored_from_backup": stage output restored from a snapshot,
      index + 1 (recovery.py ``try_restore_stage_from_backup``). Not
      journaled.
    - "restored_from_backup": the Recover panel restored a stage after its
      run ended, index unchanged (``record_restored_from_backup``, called
      by orchestrator.py ``record_stage_restored`` for
      ``POST /pipeline/stages/{id}/restore``; Phase 145 M1 review). Takes
      the lock; no event, no history. Journaled (``stage_restored``).

    Crash recovery is not an S1 state: the journal marks a run whose
    heartbeat stopped ``crashed`` and the crashed-runs banner offers
    ``recover_crashed_runs``. RECOVERING and its three events were never
    fired and were deleted 2026-11-17 (Phase 145 DEC-6).
"""

from __future__ import annotations

import enum
import itertools
import logging
import threading
import time
import uuid
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

# Phase 145 P1 review (second round): which daemon process issued a run's
# ``run_ordinal``, and the process-wide count it comes from. The dashboard
# orders two runs of one group by the ordinal when both carry this process's
# id, instead of by ``started_at``: a wall clock that steps back between two
# runs made every body of the newer one read as stale.
BOOT_ID = uuid.uuid4().hex[:12]
_RUN_ORDINALS = itertools.count(1)


# ── Stage Snapshot ──────────────────────────────────────────────

@dataclass(frozen=True)
class StageSnapshot:
    """Immutable snapshot of a single stage's status.

    Updated by workers via progress callbacks. Read by the status
    endpoint without locks (snapshot pattern — read a reference).
    """
    stage_id: str = ""
    exists: bool = False
    running: bool = False
    # Data counts (from disk or worker progress)
    item_count: int = 0
    total_items: int = 0
    avg_confidence: float = 0.0
    # Progress (from BuildSlot progress callbacks)
    progress_current: int = 0
    progress_total: int = 0
    progress_baseline: int = 0
    # Extra per-stage data (flexible dict for stage-specific fields)
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "stage_id": self.stage_id,
            "exists": self.exists,
            "running": self.running,
            "item_count": self.item_count,
            "total_items": self.total_items,
            "avg_confidence": self.avg_confidence,
            "progress_current": self.progress_current,
            "progress_total": self.progress_total,
            "progress_baseline": self.progress_baseline,
        }
        if self.extra:
            d.update(self.extra)
        return d


# ── States ────────────────────────────────────────────────────────

class PipelineState(str, enum.Enum):
    IDLE = "idle"
    QUEUED = "queued"
    RUNNING = "running"
    PAUSING = "pausing"
    PAUSED = "paused"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    FAILED = "failed"


# ── Transition table ─────────────────────────────────────────────

# Maps (current_state, event) → target_state.
# If a transition is not in this table, it's invalid and will be rejected.

class Event(str, enum.Enum):
    START = "start"
    STAGE_RECORDED = "stage_recorded"
    ENQUEUE = "enqueue"                    # No compute capacity → wait in queue
    CAPACITY_AVAILABLE = "capacity_available"  # Slot freed → can start running
    STAGE_COMPLETED = "stage_completed"
    ALL_STAGES_DONE = "all_stages_done"
    PAUSE = "pause"
    STAGE_FLUSHED = "stage_flushed"
    RESUME = "resume"
    CANCEL = "cancel"
    STAGE_STOPPED = "stage_stopped"
    STAGE_FAILED = "stage_failed"
    RESET = "reset"


_TRANSITIONS: Dict[tuple, PipelineState] = {
    # Starting — direct start if capacity available
    (PipelineState.IDLE, Event.START): PipelineState.RUNNING,

    # Queuing — no compute capacity, wait in queue
    (PipelineState.IDLE, Event.ENQUEUE): PipelineState.QUEUED,
    (PipelineState.QUEUED, Event.CAPACITY_AVAILABLE): PipelineState.RUNNING,
    (PipelineState.QUEUED, Event.CANCEL): PipelineState.CANCELLED,

    # Normal progression
    (PipelineState.RUNNING, Event.STAGE_COMPLETED): PipelineState.RUNNING,
    (PipelineState.RUNNING, Event.ALL_STAGES_DONE): PipelineState.COMPLETED,

    # Between-stage queuing — next stage needs a different compute node
    # that is currently full.  Park in QUEUED until slot frees.
    (PipelineState.RUNNING, Event.ENQUEUE): PipelineState.QUEUED,

    # Phase 48-F8: Stage completion/failure while QUEUED.
    # This happens when a build starts before the ENQUEUE transition
    # completes, or when capacity becomes available without a formal
    # CAPACITY_AVAILABLE event.  Without these, the pipeline freezes
    # in QUEUED state forever after the stage finishes.
    (PipelineState.QUEUED, Event.STAGE_COMPLETED): PipelineState.RUNNING,
    (PipelineState.QUEUED, Event.ALL_STAGES_DONE): PipelineState.COMPLETED,
    (PipelineState.QUEUED, Event.STAGE_FAILED): PipelineState.FAILED,

    # Pausing
    (PipelineState.RUNNING, Event.PAUSE): PipelineState.PAUSING,
    (PipelineState.PAUSING, Event.STAGE_FLUSHED): PipelineState.PAUSED,
    # A worker that returns instead of flushing finished its stage: record
    # it and advance the index, but stay PAUSING. The orchestrator
    # dispatches nothing under PAUSING; the pause flush settles the run
    # (Phase 145 P1, ROADMAP §9).
    (PipelineState.PAUSING, Event.STAGE_COMPLETED): PipelineState.PAUSING,
    # ...and when that was the run's last stage there is nothing left to
    # pause: _pause_group settles the run COMPLETED straight from PAUSING,
    # so no reader ever sees a PAUSED run whose stages are all done and
    # reconciles it without the completion bookkeeping (P1 review).
    (PipelineState.PAUSING, Event.ALL_STAGES_DONE): PipelineState.COMPLETED,

    # Resuming from pause
    (PipelineState.PAUSED, Event.RESUME): PipelineState.RUNNING,

    # Self-heal: PAUSED with every stage already finished on disk collapses
    # directly to COMPLETED. Normally ALL_STAGES_DONE only fires from RUNNING,
    # but daemon restarts / external resets can leave a run at PAUSED with
    # stage_results fully populated. Without this edge, the queue + panel
    # disagree about "is this done?" (panel overrides client-side, queue shows
    # Paused forever). Added 2026-04-18 as backend half of the fix.
    (PipelineState.PAUSED, Event.ALL_STAGES_DONE): PipelineState.COMPLETED,

    # Cancelling
    (PipelineState.RUNNING, Event.CANCEL): PipelineState.CANCELLING,
    (PipelineState.PAUSED, Event.CANCEL): PipelineState.CANCELLED,
    (PipelineState.CANCELLING, Event.STAGE_STOPPED): PipelineState.CANCELLED,
    (PipelineState.PAUSING, Event.CANCEL): PipelineState.CANCELLING,

    # Failure
    (PipelineState.RUNNING, Event.STAGE_FAILED): PipelineState.FAILED,
    (PipelineState.PAUSING, Event.STAGE_FAILED): PipelineState.FAILED,

    # Reset (return to idle from any terminal state)
    (PipelineState.COMPLETED, Event.RESET): PipelineState.IDLE,
    (PipelineState.FAILED, Event.RESET): PipelineState.IDLE,
    (PipelineState.CANCELLED, Event.RESET): PipelineState.IDLE,
    (PipelineState.PAUSED, Event.RESET): PipelineState.IDLE,
    (PipelineState.QUEUED, Event.RESET): PipelineState.IDLE,
}

# Terminal states — no further progression without explicit reset/resume
TERMINAL_STATES: Set[PipelineState] = {
    PipelineState.COMPLETED,
    PipelineState.FAILED,
    PipelineState.CANCELLED,
}

# Active states — pipeline is "doing something" (including waiting for capacity)
ACTIVE_STATES: Set[PipelineState] = {
    PipelineState.QUEUED,
    PipelineState.RUNNING,
    PipelineState.PAUSING,
    PipelineState.CANCELLING,
}


# ── Transition record ────────────────────────────────────────────

@dataclass
class TransitionRecord:
    """Immutable record of a state transition."""
    timestamp: float
    from_state: PipelineState
    to_state: PipelineState
    event: Event
    stage_index: int
    detail: Optional[str] = None


# ── Guard functions ──────────────────────────────────────────────

class TransitionGuard:
    """Pluggable guard that can veto a transition."""

    def check(self, sm: "PipelineGroupStateMachine", event: Event, **kwargs) -> Optional[str]:
        """Return None to allow, or an error message string to block."""
        return None


class ActiveProjectGuard(TransitionGuard):
    """Blocks START only if the project is archived (locked).

    Serve over MCP is exposure only (spec 2026-09-15); an unserved
    project may still start a pipeline.
    """

    def check(self, sm, event, **kwargs):
        if event != Event.START:
            return None
        from prep.services.auto_run import is_project_locked

        if is_project_locked(sm.project_id):
            return "Project is locked (archived) — cannot start pipeline"
        return None


# ── State Machine ────────────────────────────────────────────────

@dataclass
class PipelineGroupStateMachine:
    """State machine for a single pipeline group run.

    Thread-safe.  State mutations go through ``transition()``, except the direct writes
    under "Known gaps" (module docstring), which bypass ``_lock`` and ``history``.
    """
    project_id: str
    group: str  # "fast_sync" | "deep_enrichment" | "finalize", or a stage id for solo runs
    stages: List[str] = field(default_factory=list)

    # Current state
    state: PipelineState = PipelineState.IDLE
    current_stage_index: int = 0
    # Index the run started at: 0 for a full run, > 0 when it resumed past
    # stages that an earlier run completed.
    resumed_from: int = 0
    rebuild: bool = False
    # Opaque forced-rebuild owner. Stop checks this before cancelling a run;
    # an older confirmation must never cancel or roll back a newer attempt.
    rebuild_attempt_id: Optional[str] = None
    # For a run no attempt owns: the reset barrier's written_at and the
    # project's rebuild attempt id when the run was admitted. Its completion
    # clears only that barrier and retires only that attempt, never a newer
    # one admitted meanwhile (DEC-8 review round 3, finding 2).
    scope_owner: tuple[float | None, str | None] | None = None
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    error: Optional[str] = None
    stage_results: Dict[str, str] = field(default_factory=dict)
    # Phase 145 v2 (M1): failure detail per stage. stage_results keeps the
    # canonical "failed" so live S1 and the journal share one vocabulary.
    stage_errors: Dict[str, str] = field(default_factory=dict)

    # Journal integration
    journal_run_id: Optional[str] = None
    pause_origin: Optional[str] = None
    pause_run_id: Optional[str] = None
    pause_info: Dict[str, Any] = field(default_factory=dict)
    queued_by_hold: bool = False
    hold_retry_pending: bool = False

    # Accepted transitions so far in this run (START resets it to 1). With
    # current_stage_index, which never decreases within a run either, it
    # orders two snapshots of one run that share a phase-changing index:
    # the dashboard drops a status body or SSE event whose run is behind
    # the one it holds (Phase 145 M1 follow-up P2 review).
    transition_seq: int = 0

    # This run's place among every run this daemon process started (START
    # sets it from a process-wide count; 0 before START), with the process's
    # BOOT_ID. Orders two runs of one group without the wall clock.
    run_ordinal: int = 0

    # Transition history (bounded)
    history: List[TransitionRecord] = field(default_factory=list)
    _max_history: int = 100

    # Guards
    _guards: List[TransitionGuard] = field(default_factory=list)

    # Thread safety
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    # Stage snapshots — updated by workers, read by status endpoint
    _stage_snapshots: Dict[str, StageSnapshot] = field(default_factory=dict, repr=False)

    # Callbacks: called AFTER a successful transition
    _on_transition: Optional[Callable[[TransitionRecord], None]] = field(default=None, repr=False)

    def add_guard(self, guard: TransitionGuard) -> None:
        self._guards.append(guard)

    @property
    def current_stage(self) -> Optional[str]:
        if 0 <= self.current_stage_index < len(self.stages):
            return self.stages[self.current_stage_index]
        return None

    @property
    def is_active(self) -> bool:
        return self.state in ACTIVE_STATES

    @property
    def is_terminal(self) -> bool:
        return self.state in TERMINAL_STATES

    @property
    def is_paused(self) -> bool:
        return self.state == PipelineState.PAUSED

    @property
    def is_queued(self) -> bool:
        return self.state == PipelineState.QUEUED

    @property
    def is_effectively_settled(self) -> bool:
        """True when the run is PAUSED but every stage has actually finished.

        Source-of-truth reconciler: ``state`` and ``stage_results`` can drift
        across daemon restarts or external resets. When every stage in
        ``self.stages`` reports ``completed`` or ``skipped``, the run is done
        regardless of the phase label — and should be collapsed to COMPLETED so
        the queue, panel, and SSE consumers see a single consistent view.
        """
        if self.state != PipelineState.PAUSED:
            return False
        if not self.stages:
            return False
        return all(
            self.stage_results.get(stage) in ("completed", "skipped")
            for stage in self.stages
        )

    def reconcile_if_settled(self) -> bool:
        """If ``is_effectively_settled``, fire ALL_STAGES_DONE to reach COMPLETED.

        Safe to call from any read path. Returns True iff a transition fired.
        The ``transition()`` call re-checks state under the lock, so racing
        callers cannot double-transition.
        """
        if not self.is_effectively_settled:
            return False
        return self.transition(
            Event.ALL_STAGES_DONE,
            detail="reconciled: paused with all stages complete",
        )

    def _record_stage_result(
        self, stage: str, result: str, *, detail: str | None = None,
        advance: bool = False, terminal_only: bool = False,
    ) -> bool:
        """Write a stage verdict under S1's lock and append its history."""
        with self._lock:
            if stage not in self.stages or (terminal_only and self.state not in TERMINAL_STATES):
                return False
            if advance and self.state in TERMINAL_STATES:
                return False
            old_state = self.state
            self.stage_results[stage] = result
            self.stage_errors.pop(stage, None)
            if advance:
                self.current_stage_index += 1
            record = TransitionRecord(
                timestamp=time.time(), from_state=old_state, to_state=self.state,
                event=Event.STAGE_RECORDED, stage_index=self.current_stage_index,
                detail=detail or f"{stage}={result}",
            )
            self.history.append(record)
            if len(self.history) > self._max_history:
                self.history = self.history[-self._max_history:]
        self._notify_transition(record)
        return True

    def mark_stage_skipped(self, stage: str, *, advance: bool = False) -> bool:
        return self._record_stage_result(stage, "skipped", advance=advance)

    def mark_user_stopped(self, stage: str) -> bool:
        return self._record_stage_result(stage, "user_stopped")

    def mark_restored_from_backup(self, stage: str, *, advance: bool = False) -> bool:
        return self._record_stage_result(stage, "restored_from_backup", advance=advance)

    def mark_prior_stages_completed(self, count: int) -> None:
        """Record the stages before a resume/hydration frontier in one lock hold."""
        with self._lock:
            for stage in self.stages[:max(0, min(count, len(self.stages)))]:
                self.stage_results[stage] = "completed"
                self.history.append(TransitionRecord(
                    timestamp=time.time(), from_state=self.state, to_state=self.state,
                    event=Event.STAGE_RECORDED, stage_index=self.current_stage_index,
                    detail=f"{stage}=completed",
                ))
            if len(self.history) > self._max_history:
                self.history = self.history[-self._max_history:]

    def record_restored_from_backup(self, stage: str) -> bool:
        """Mark ``stage`` ``"restored_from_backup"`` in a run that has ended.

        Phase 145 M1 (review): the Recover panel restores a stage's files
        after its run ended, and rows resolve from the verdict before the
        files, so the old verdict (often "failed") must give way. Drops the
        stage's failure detail. Under the lock, but no event and no history
        (module docstring, Known gaps). Returns False, writing nothing, for
        a run that is not terminal or does not cover ``stage``.
        """
        return self._record_stage_result(
            stage, "restored_from_backup", terminal_only=True,
        )

    def fail_completed_stage(self, stage: str, detail: str) -> bool:
        """Fail ``stage`` after ``STAGE_COMPLETED`` has already moved past it.

        The write guard and the post-structural check reject a stage's
        output in its completion handler, after ``STAGE_COMPLETED`` recorded
        the stage and advanced the index. A plain ``STAGE_FAILED`` there
        failed the next stage (or, after a group's last stage, none) while
        the journal failed the guarded one. This moves the index back to
        ``stage`` and fails it in one lock hold, so S1 and the journal name
        the same stage. Returns False, changing nothing, when the run cannot
        take ``STAGE_FAILED`` or ``stage`` is not one of its stages.
        """
        with self._lock:
            if stage not in self.stages or (self.state, Event.STAGE_FAILED) not in _TRANSITIONS:
                return False
            frontier = self.current_stage_index
            self.current_stage_index = self.stages.index(stage)
            record = self._transition_locked(Event.STAGE_FAILED, detail)
            if record is None:
                self.current_stage_index = frontier
                return False
        self._notify_transition(record)
        return True

    def cancel_after_pause_flush(self) -> bool:
        """Closes a run whose Stop arrived while its pause was flushing.

        The worker has left its slot, so there is no later STAGE_STOPPED to
        complete CANCELLING. S1 closes as cancelled; the orchestrator then
        performs its normal journal, scheduler, and marker retirement.
        """
        with self._lock:
            if self.state not in (PipelineState.PAUSING, PipelineState.PAUSED, PipelineState.CANCELLING):
                return False
            old_state = self.state
            self.state = PipelineState.CANCELLED
            self.finished_at = time.time()
            record = TransitionRecord(
                timestamp=time.time(), from_state=old_state, to_state=self.state,
                event=Event.STAGE_STOPPED, stage_index=self.current_stage_index,
                detail="cancel completed after pause flush",
            )
            self.history.append(record)
        self._notify_transition(record)
        return True

    def can_transition(self, event: Event) -> bool:
        """Check if a transition is valid without performing it."""
        return (self.state, event) in _TRANSITIONS

    def transition(
        self,
        event: Event,
        detail: str | None = None,
        *,
        from_states: Collection[PipelineState] | None = None,
        **kwargs: Any,
    ) -> bool:
        """Attempt a state transition.

        Returns True if the transition succeeded, False if rejected.
        ``from_states``, when given, also rejects it unless the run is in
        one of them, checked under the same hold of the lock as the
        transition. Thread-safe.
        """
        with self._lock:
            if from_states is not None and self.state not in from_states:
                logger.debug(
                    "Rejected transition: %s + %s (not from %s) [%s/%s]",
                    self.state.value, event.value,
                    sorted(s.value for s in from_states), self.project_id, self.group,
                )
                return False
            record = self._transition_locked(event, detail, **kwargs)
        if record is None:
            return False
        self._notify_transition(record)
        return True

    def settle_pause(self, detail: str | None = None) -> Event | None:
        """Settle a PAUSING run: ``ALL_STAGES_DONE`` (→ COMPLETED) when no
        stage is left, ``STAGE_FLUSHED`` (→ PAUSED) otherwise.

        Phase 145 P1 review: the choice and the transition happen under one
        hold of the lock, so a ``STAGE_COMPLETED`` for the last stage cannot
        land between them and leave a PAUSED run whose stages are all done
        (a status read then reconciles it COMPLETED without the completion
        bookkeeping). Returns the event that fired, or None when the run is
        no longer PAUSING (a cancel or a stage failure overtook the pause).
        """
        with self._lock:
            if self.state != PipelineState.PAUSING:
                return None
            event = Event.ALL_STAGES_DONE if self.current_stage is None else Event.STAGE_FLUSHED
            record = self._transition_locked(event, detail)
        if record is None:
            return None
        self._notify_transition(record)
        return event

    def _transition_locked(
        self, event: Event, detail: str | None = None, **kwargs: Any,
    ) -> TransitionRecord | None:
        """``transition``'s body; the caller holds ``_lock``. Returns the
        record of the transition, or None when it was rejected."""
        key = (self.state, event)
        target = _TRANSITIONS.get(key)

        if target is None:
            logger.debug(
                "Rejected transition: %s + %s (no rule) [%s/%s]",
                self.state.value, event.value, self.project_id, self.group,
            )
            return None

        # Run guards
        for guard in self._guards:
            reason = guard.check(self, event, **kwargs)
            if reason:
                logger.info(
                    "Guard blocked %s + %s: %s [%s/%s]",
                    self.state.value, event.value, reason,
                    self.project_id, self.group,
                )
                return None

        # Perform transition
        old_state = self.state
        self.state = target
        self.transition_seq = 1 if event == Event.START else self.transition_seq + 1
        if event == Event.START:
            self.run_ordinal = next(_RUN_ORDINALS)

        # Side effects based on event
        now = time.time()

        if event == Event.START:
            self.started_at = now
            self.finished_at = None
            self.error = None
            self.stage_results = {}
            self.stage_errors = {}

        elif event == Event.STAGE_COMPLETED:
            stage = self.current_stage
            if stage:
                self.stage_results[stage] = "completed"
            self.current_stage_index += 1

        elif event == Event.ALL_STAGES_DONE:
            self.finished_at = now

        elif event == Event.STAGE_FLUSHED:
            self.finished_at = now

        elif event == Event.STAGE_FAILED:
            stage = self.current_stage
            if stage:
                self.stage_results[stage] = "failed"
                self.stage_errors[stage] = detail or f"Stage {stage} failed"
            self.error = detail or f"Stage {stage} failed"
            self.finished_at = now

        elif event in (Event.CANCEL, Event.STAGE_STOPPED):
            if target in TERMINAL_STATES:
                self.error = detail or "Cancelled by user"
                self.finished_at = now

        elif event == Event.RESUME:
            self.finished_at = None
            self.error = None

        elif event == Event.RESET:
            self.current_stage_index = 0
            self.started_at = None
            self.finished_at = None
            self.error = None
            self.stage_results = {}
            self.stage_errors = {}
            self.journal_run_id = None

        # Record history
        record = TransitionRecord(
            timestamp=now,
            from_state=old_state,
            to_state=target,
            event=event,
            stage_index=self.current_stage_index,
            detail=detail,
        )
        self.history.append(record)
        if len(self.history) > self._max_history:
            self.history = self.history[-self._max_history:]

        logger.info(
            "Pipeline %s/%s: %s → %s (event=%s, stage_idx=%d%s)",
            self.project_id, self.group,
            old_state.value, target.value, event.value,
            self.current_stage_index,
            f", detail={detail}" if detail else "",
        )
        return record

    def _notify_transition(self, record: TransitionRecord) -> None:
        """Run the transition callback, outside the lock."""
        if self._on_transition:
            try:
                self._on_transition(record)
            except Exception:
                logger.debug("Transition callback failed", exc_info=True)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize for API responses (backward-compatible with PipelineRun.to_dict)."""
        with self._lock:
            return {
                "project_id": self.project_id,
                "group": self.group,
                "phase": self.state.value,
                "current_stage": self.current_stage,
                "current_stage_index": self.current_stage_index,
                "total_stages": len(self.stages),
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "error": self.error,
                "stage_results": dict(self.stage_results),
                "stage_errors": dict(self.stage_errors),
                "journal_run_id": self.journal_run_id,
                "transition_seq": self.transition_seq,
                "run_ordinal": self.run_ordinal,
                "boot_id": BOOT_ID,
                "is_active": self.is_active,
                "is_paused": self.is_paused,
                "is_queued": self.is_queued,
            }

    # ── Stage Snapshots ────────────────────────────────────────

    def update_stage_snapshot(self, stage_id: str, **kwargs: Any) -> None:
        """Update a stage's snapshot. Called by workers via progress callback.

        Thread-safe. Creates the snapshot if it doesn't exist.
        Uses replace() on the frozen dataclass for immutability.
        """
        with self._lock:
            old = self._stage_snapshots.get(stage_id, StageSnapshot(stage_id=stage_id))
            # Filter kwargs to only valid StageSnapshot fields, put rest in extra
            valid_fields = {f.name for f in old.__dataclass_fields__.values()} - {"extra"}
            snapshot_kwargs = {k: v for k, v in kwargs.items() if k in valid_fields}
            extra_kwargs = {k: v for k, v in kwargs.items() if k not in valid_fields}
            if extra_kwargs:
                merged_extra = {**old.extra, **extra_kwargs}
                snapshot_kwargs["extra"] = merged_extra
            self._stage_snapshots[stage_id] = replace(old, **snapshot_kwargs)

    def get_stage_snapshots(self) -> Dict[str, StageSnapshot]:
        """Get a copy of all stage snapshots. Lock-free read of immutable objects."""
        with self._lock:
            return dict(self._stage_snapshots)

    def get_stage_snapshot(self, stage_id: str) -> Optional[StageSnapshot]:
        """Get a single stage's snapshot."""
        with self._lock:
            return self._stage_snapshots.get(stage_id)
