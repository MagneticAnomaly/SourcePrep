"""
PipelineOrchestrator — sequences the 11-stage enrichment pipeline.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from prep.services.build_orchestrator import (
    BuildOrchestrator,
    BuildPhase,
    BuildType,
    build_orchestrator,
)


class _WriteGuardBlocked(Exception):
    """Raised when the write guard detects data loss and blocks pipeline advancement."""
    pass

from datetime import UTC

from .manifest_store import ManifestStore
from .post_flight import PostFlightActions
from .recovery import RecoveryManager
from .resume import ResumeStrategy
from .scheduler import pipeline_scheduler
from .stages import (
    DEEP_ENRICHMENT_STAGES,
    FAST_SYNC_STAGES,
    SHARED_OUTPUT_STAGES,
    STAGE_BUILD_TYPE,
    STAGE_CONFIDENCE_FIELD,
    STAGE_MANIFEST_FILE,
    STAGE_MODEL_SLOT,
    STAGE_OUTPUT_FILE,
    STAGE_QUEUE_TYPE,
    STAGE_TASK_ID,
    QueueType,
    StageId,
)
from .state_machine import (
    TERMINAL_STATES,
    ActiveProjectGuard,
    Event,
    PipelineGroupStateMachine,
    PipelineState,
)
from .workers import WorkerFactory

logger = logging.getLogger(__name__)

# 2026-06-08: baseline shrink tolerance applied even when there's no
# changeset or no user deletions. Clustering and other consolidation
# stages legitimately produce slightly fewer output records than
# input records as they merge near-duplicates. Without this floor,
# the Write Guard reverts every such run, selfheal sees the orphan
# manifest, and the same cluster work re-runs in a loop forever
# (the 2026-06-08 incident).
#
# 0.10 means "up to 10% shrink is OK". The 2026-06-08 clustering
# case shrunk by 2.9% (836/861). The destructive-data-loss tests
# (50%+ shrink) still block.
_BASELINE_SHRINK_TOLERANCE = 0.10

# Records which changeset the last full finalize run processed, so the
# Phase 145 incremental hatch in run_finalize fires once per changeset.
_FINALIZE_CONSUMED_FILENAME = "finalize_consumed_changeset.json"


def _read_finalize_consumed_changeset(idx_dir: Path) -> str | None:
    try:
        raw = json.loads((Path(idx_dir) / _FINALIZE_CONSUMED_FILENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    run_id = raw.get("changeset_run_id") if isinstance(raw, dict) else None
    return run_id if isinstance(run_id, str) and run_id else None


# Records when a forced rebuild last wiped each group's outputs, as
# {group: epoch}, and when a forced solo Regenerate wiped one stage's, as
# {"<group>.<stage>": epoch}, so /pipeline/status stops serving journal
# runs, or stage verdicts, that finished before the wipe (Phase 145 M1
# Task 2 follow-up).
REBUILD_WIPED_AT_FILENAME = "rebuild_wiped_at.json"

# Groups whose last finished run no longer describes disk once
# _wipe_rebuild_caches has run. For both scopes it empties finalize's
# concept and antibody stores and drops finalize's state machine. The
# rebuilt group is not listed: U15 defers its file wipes to each stage's
# start inside the new run, whose own journal row is newer than the
# marker. A fast_sync rebuild also drops deep_enrichment's state machine,
# and touches none of its outputs except the deep-typed docs in
# knowledge_documents.json (wiped with fast knowledge); status counts
# deep_knowledge from deep_knowledge_manifest.json, so its verdict and
# cold state agree. A forced solo finalize-stage run stamps only its own
# stage, as "finalize.<stage>" (U15 call site in _advance_pipeline).
_REBUILD_WIPED_GROUPS: tuple[str, ...] = ("finalize",)


def read_rebuild_wiped_at(idx_dir: Path) -> dict[str, float]:
    """``{group or group.stage: epoch}`` from the rebuild wipe marker.

    ``{}`` if absent or garbled; entries without a numeric value are dropped.
    """
    try:
        raw = json.loads((Path(idx_dir) / REBUILD_WIPED_AT_FILENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        str(key): float(ts) for key, ts in raw.items()
        if isinstance(ts, (int, float)) and not isinstance(ts, bool)
    }


_TERMINAL_PHASES: frozenset[str] = frozenset(s.value for s in TERMINAL_STATES)


def _overlay_newer_solo_verdicts(
    group_view: dict[str, Any], solo_views: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """A terminal finalize group run's ``to_dict()``, with each stage's
    verdict taken from the newest finished run that covered it.

    Phase 145 M1 (U1): a solo Regenerate runs under its stage id as the
    group key and leaves status() once it ends, so the finalize slot kept
    serving the group run's older verdict for that stage: a retry that
    fixed a failed atlas still read failed, and a failed forced Regenerate
    (U15 deleted the stage's files) still read completed until a restart.
    A terminal solo run that finished after the group run replaces the
    verdict for its stage; its failure detail replaces ``stage_errors``,
    and any other verdict drops the old detail. When several such solo
    runs cover one stage, the one that finished last wins (a tie keeps the
    first seen). Read-side only, on copies:
    the group run's own record and phase are unchanged. A group run that
    is not terminal is returned as is.
    """
    if group_view.get("phase") not in _TERMINAL_PHASES:
        return group_view
    results = dict(group_view.get("stage_results") or {})
    errors = dict(group_view.get("stage_errors") or {})
    newest: dict[str, float] = {}
    group_finished = group_view.get("finished_at") or 0.0
    for solo in solo_views:
        finished = solo.get("finished_at") or 0.0
        if solo.get("phase") not in _TERMINAL_PHASES or finished <= group_finished:
            continue
        solo_errors = solo.get("stage_errors") or {}
        for sid, verdict in (solo.get("stage_results") or {}).items():
            if finished <= newest.get(sid, group_finished):
                continue
            newest[sid] = finished
            results[sid] = verdict
            if sid in solo_errors:
                errors[sid] = solo_errors[sid]
            else:
                errors.pop(sid, None)
    return {**group_view, "stage_results": results, "stage_errors": errors}


def _apply_worker_quality_overrides(
    quality: Optional[Dict[str, Any]],
    worker_result: Any,
) -> Optional[Dict[str, Any]]:
    """§9.3 #32 (PR-Q): override JSONL-derived quality block with
    worker-provided `_expected_total` and `_processed_count` when
    present. Clamps numerator at denominator to enforce the
    `processed <= total_items` invariant. Recomputes `success_rate`
    consistently. Returns the (possibly-mutated) quality dict.

    Motivation: aggregate_quality_metrics computes `total_items` from
    the JSONL line count and `processed` from lines with valid
    confidence. For stages whose JSONL grows cumulatively across runs
    (and may even be shared across stages — enrichment + deepening
    both write to trace_epistemic.jsonl per stages.py:91/95), the line
    count loses the "expected work" signal. A partial run that
    processes 20 of 2072 expected items writes 20 jsonl lines, then
    aggregate_quality_metrics reports total_items=20, processed=20,
    success_rate=1.0 — silently marking the stage complete. Workers
    that know the authoritative denominator populate
    `_expected_total` in their result dict; this helper hoists those
    values into the manifest quality block.

    Behavior:
      - If worker_result is not a dict, or has no `_expected_total`,
        or `_expected_total <= 0`, returns `quality` unchanged
        (back-compat for workers that haven't migrated).
      - If `_expected_total` is present and > 0, overrides
        `total_items` with it. If quality was None, creates a fresh
        dict.
      - If `_processed_count` is also present and >= 0, overrides
        `processed` with `min(_processed_count, _expected_total)`.
        Otherwise leaves `processed` at the JSONL-derived value (also
        clamped to `_expected_total` to enforce the invariant — a
        JSONL with more lines than the worker expected indicates a
        cross-stage write or a stale file).
      - Recomputes `success_rate` from the final processed/total.

    See: FINDING_incremental-run-shows-50pct-work-after-interrupted-
    rebuild.md §3a; FINDING_stage-progress-non-monotonic.md §9 (the
    2026-06-25 Applifier dogfood case).
    """
    if not isinstance(worker_result, dict):
        return quality
    wr_expected = worker_result.get("_expected_total")
    # PR-Q-fixup-r1 (scrutiny F1): exclude bool from the int check —
    # Python's isinstance(True, int) is True, so a buggy worker that
    # accidentally emits `_expected_total = True` would otherwise
    # write True into manifest.total_items and downstream consumers
    # (Pydantic, JSON serializer, throughput compute, the chip) would
    # treat it inconsistently. The helper is the safety net for
    # buggy/migrating workers; reject bool explicitly.
    if (
        not isinstance(wr_expected, int)
        or isinstance(wr_expected, bool)
        or wr_expected <= 0
    ):
        return quality
    if quality is None:
        quality = {}
    quality["total_items"] = wr_expected
    wr_processed = worker_result.get("_processed_count")
    if (
        isinstance(wr_processed, int)
        and not isinstance(wr_processed, bool)  # same defense as above
        and wr_processed >= 0
    ):
        quality["processed"] = min(wr_processed, wr_expected)
    else:
        # No explicit override — clamp the JSONL-derived value too
        # so a stale-file scenario (jsonl has more lines than the
        # worker expected) doesn't leak as success_rate > 1.0.
        jsonl_processed = quality.get("processed", 0)
        if isinstance(jsonl_processed, int) and not isinstance(jsonl_processed, bool):
            quality["processed"] = min(jsonl_processed, wr_expected)
        else:
            # PR-Q-fixup-r2 (scrutiny FIXUP-2): if jsonl_processed is
            # bool or non-int (upstream aggregate corruption), zero it
            # out so the chip surfaces 0% rather than silently
            # preserving the bogus value through the helper. Bool
            # processed would otherwise survive both bool guards (the
            # min(True, N) call returns True for N >= 1) and leak into
            # manifest.quality.processed.
            quality["processed"] = 0
    proc = quality.get("processed", 0)
    quality["success_rate"] = round(proc / wr_expected, 3)
    return quality


def _copy_safe_worker_result_keys(
    snapshot_data: Dict[str, Any],
    worker_result: Any,
    keys: Iterable[str],
) -> None:
    """PR-Q-fixup-r2 (scrutiny FIXUP-1): copy keys from worker_result
    into snapshot_data, rejecting bool values. Same F1 bug class as
    _apply_worker_quality_overrides — a worker that emits
    `total_items=True` would otherwise write True into the snapshot
    that drives /pipeline/status (read by the dashboard chip). The
    manifest path is already bool-guarded; this is the second blast
    radius the round-2 scrutiny found.

    Mutates snapshot_data in place. No-op when worker_result is not a
    dict (matches the pre-fixup snapshot site behavior).
    """
    if not isinstance(worker_result, dict):
        return
    for key in keys:
        if key in worker_result and not isinstance(worker_result[key], bool):
            snapshot_data[key] = worker_result[key]


def _worker_skip_reason(worker_result: Any) -> str | None:
    """Phase 145 M1 (A3): why a worker reported a skip, or None if it did not.

    Workers with nothing to do (no LLM, no concepts, atlas already current)
    return ``{"skipped": True, "reason": ...}``. Only the bool True counts.
    """
    if isinstance(worker_result, dict) and worker_result.get("skipped") is True:
        return str(worker_result.get("reason") or "skipped by worker")
    return None


# Phase 145 P1: the slot error ``_advance_pipeline``'s stuck-slot reset
# cancels with. ``_on_build_transition`` ignores a FAILED slot that carries
# it, so the reset is never read as a user stop. It must not contain a
# user-stop marker ("paused by user" / "cancelled by user").
_SLOT_RESET_ERROR = "Stuck slot force-reset for a re-dispatch"


# The groups in pipeline order. A run that is started continues through every
# later group (2026-10-16, FINDING_pipeline-stops-at-group-boundaries); the
# groups remain only as rebuild scopes and display headers.
PIPELINE_GROUP_ORDER: tuple[str, ...] = ("fast_sync", "deep_enrichment", "finalize")

GROUP_LABELS: dict[str, str] = {
    "fast_sync": "Fast Sync",
    "deep_enrichment": "Deep Enrichment",
    "finalize": "Finalize",
}


@dataclass(frozen=True)
class PipelineStart:
    """What happened when the pipeline was asked to continue.

    ``outcome`` is one of:

    - ``started``: ``group`` started; the rest chains from its completion.
    - ``up_to_date``: every group asked had nothing to do.
    - ``running`` / ``paused``: ``group`` is active or paused and owns the
      project's files, so nothing was started.
    - ``refused``: the locality gate (``detail`` says why) or an archived
      project stopped it.
    - ``rollback``: a rebuild rollback (or its discard) holds the project's
      fence, so no run may start until it has finished.
    """

    outcome: str
    group: str | None = None
    detail: str = ""
    code: str = ""

    @property
    def started(self) -> bool:
        return self.outcome == "started"


class RebuildRollbackInProgress(RuntimeError):
    """A rebuild rollback or discard holds this project's fence."""


class RebuildAttemptNotRetired(Exception):
    """Files were handled and the barrier cleared, but the attempt's
    manifest could not be retired. ``result`` is the operation's report."""

    def __init__(self, message: str, result: dict[str, Any]) -> None:
        super().__init__(message)
        self.result = result


ROLLBACK_IN_PROGRESS_DETAIL = (
    "A rebuild rollback is in progress for this project; start again once it has finished."
)


class PipelineOrchestrator:
    """Sequences the 15-stage pipeline in three groups.

    Uses BuildOrchestrator (SM-4) for individual stage execution and
    listens for completion events to advance the pipeline.

    Groups:
    - Fast Sync (stages 1-5): structural, catalogue, embeddings, clustering, topics
    - Deep Enrichment (stages 6-10): augmentation, deep knowledge, deepening, epistemic, cross-ref
    - Finalize (stages 11-15): atlas, rules, concepts, audit, antibodies

    Usage::

        pipeline.run_fast_sync("proj-1")
        pipeline.run_deep_enrichment("proj-1")
        pipeline.run_finalize("proj-1")
        pipeline.run_all("proj-1")  # fast sync → deep enrichment → finalize
        pipeline.start_pipeline("proj-1")  # same, returns a PipelineStart

        status = pipeline.status("proj-1")
    """

    def __init__(self, orchestrator: BuildOrchestrator | None = None) -> None:
        self._orchestrator = orchestrator or build_orchestrator
        self._lock = threading.Lock()
        # Active pipeline runs: (project_id, group) → state machine
        self._runs: dict[tuple[str, str], PipelineGroupStateMachine] = {}
        # Default guard: block START for inactive projects
        self._default_guard = ActiveProjectGuard()
        # Per-project pipeline file loggers
        self._file_loggers: dict[str, Any] = {}
        # Register for build completion events
        self._orchestrator.add_listener(self._on_build_transition)
        # Phase 25: cached crashed runs discovered at startup
        self._crashed_runs: list[Any] = []
        # Phase 49: per-run metadata objects
        self._run_metadata: dict[tuple[str, str], Any] = {}  # (project_id, group) → PipelineRunMetadata
        # Why the locality or budget gate last refused a project, keyed by project id.
        # The routes consume this so a refusal reaches the API caller as
        # itself instead of being mistaken for "nothing to do".
        self._gate_refusals: dict[str, str] = {}
        self._gate_refusal_codes: dict[str, str] = {}
        # Phase 53: track which projects are in incremental mode
        self._incremental_runs: set[str] = set()
        # Phase 53+: changed file paths for incremental structural rebuilds
        self._changed_paths: dict[str, set[str]] = {}
        # Projects whose current fast_sync was started by an explicit Run
        # (start_pipeline). Read once by the fast_sync completion handler so
        # an explicit run is not throttled by the Phase 26 budget. Chaining
        # itself never depends on it: every run continues to stage 15.
        self._explicit_runs: set[str] = set()
        # Phase 89: Track force_from_start for chain propagation to deep enrichment
        self._force_from_start_runs: set[str] = set()
        # Phase 145 P1 review: the project whose group start, on this
        # thread, lands PAUSED at its first stage instead of dispatching it
        # (``_parked_starts``, ``_park_started_run``), and, while a system
        # pause settles, the key that pause records the parked run under.
        self._parking = threading.local()
        # What each system pause left paused, keyed by the (project_id,
        # group) it paused: that run, or the run its settle parked. Popped
        # by system_resume, which resumes only that run (P1 follow-up
        # review).
        self._system_paused: dict[tuple[str, str], PipelineGroupStateMachine] = {}
        # Phase 91: Drain timeout checker (runs every 30s while swarm window is active)
        self._drain_timer: threading.Timer | None = None
        self._rebuild_attempts: dict[str, Any] = {}
        # Projects whose rebuild rollback (or discard) is under way: from its
        # ownership check through the barrier clear and manifest retirement,
        # no run of the project may be admitted (review round 2, finding 3).
        self._rollback_fences: set[str] = set()
        # How long a rollback or discard waits for the attempt's cancelled
        # workers to stop before refusing.
        self._rollback_drain_timeout: float = 30.0

    @contextmanager
    def _rollback_fence(self, project_id: str) -> Iterator[None]:
        """Hold the project's rollback fence, or refuse a second holder."""
        with self._lock:
            if project_id in self._rollback_fences:
                raise RebuildRollbackInProgress(
                    "A rebuild rollback is already in progress for this project",
                )
            self._rollback_fences.add(project_id)
        try:
            yield
        finally:
            with self._lock:
                self._rollback_fences.discard(project_id)

    def rollback_in_progress(self, project_id: str) -> bool:
        """Whether a rebuild rollback or discard holds the project's fence."""
        with self._lock:
            return project_id in self._rollback_fences

    @staticmethod
    def _write_own_rebuild_barrier(project_id: str, scope: str) -> float | None:
        """Write a forced start's rebuild barrier; its written_at identifies
        it as this start's for a later removal."""
        from .recovery import read_reset_barrier, write_reset_barrier

        if not write_reset_barrier(project_id, reason="rebuild", scope=scope):
            return None
        info = read_reset_barrier(project_id)
        return info.get("written_at") if info else None

    @staticmethod
    def _remove_own_rebuild_barrier(project_id: str, written_at: float | None) -> None:
        """A forced start refused after writing its barrier (its setup found
        the rollback fence held, review round 4, item 3) removes that
        barrier, and only while it is still the one it wrote."""
        if written_at is None:
            return
        from .recovery import clear_reset_barrier, read_reset_barrier

        try:
            info = read_reset_barrier(project_id)
            if info is not None and info.get("written_at") == written_at:
                clear_reset_barrier(project_id)
        except Exception:
            logger.exception("Removing a refused rebuild's barrier failed for %s", project_id)

    def _rollback_refuses_start(self, project_id: str, what: str) -> bool:
        """Refuse a start decided while the project's rollback fence is held,
        before any destructive pre-start work (selfheal, wipe, barrier)."""
        if not self.rollback_in_progress(project_id):
            return False
        logger.info("[%s] Refusing %s: a rebuild rollback is in progress", project_id, what)
        return True

    def _start_drain_timer(self) -> None:
        """Start a periodic timer to check for drain timeouts."""
        self._stop_drain_timer()
        # Weak ref to self prevents timer from keeping orchestrator alive
        import weakref
        weak_self = weakref.ref(self)

        def _check():
            strong_self = weak_self()
            if strong_self is None:
                return  # Orchestrator was garbage collected
            try:
                timed_out = pipeline_scheduler.check_drain_timeouts()
                for pid in timed_out:
                    logger.warning(
                        "Drain timeout — force-cancelling %s", pid,
                    )
                    try:
                        # Drain timeout: infrastructure-initiated cancel, NOT user_action.
                        # The UI's repeat-click heuristic only counts cancels that arrive
                        # via the HTTP cancel endpoint with reason="user_action".
                        strong_self.cancel_live_runs(pid, revert=False)
                    except Exception:
                        logger.warning(
                            "Failed to cancel drained project %s",
                            pid, exc_info=True,
                        )
            except Exception:
                logger.debug("Drain timeout check failed", exc_info=True)
            # P127-F1: piggyback an orphan-hold sweep on the same tick.
            # Cheap (single dict scan) and covers the scenario where a
            # close_swarm_window / set_priority(none) bug-path left a
            # hold stamped without its backing state.
            try:
                pipeline_scheduler.sweep_stale_holds()
            except Exception:
                logger.debug("P127-F1: stale-hold sweep failed", exc_info=True)
            # Reschedule if swarm window is still active
            if pipeline_scheduler.is_swarm_window_active():
                strong_self._drain_timer = threading.Timer(30.0, _check)
                strong_self._drain_timer.daemon = True
                strong_self._drain_timer.start()
            else:
                strong_self._drain_timer = None

        self._drain_timer = threading.Timer(30.0, _check)
        self._drain_timer.daemon = True
        self._drain_timer.start()

    def _stop_drain_timer(self) -> None:
        """Stop the drain timeout checker."""
        if self._drain_timer:
            self._drain_timer.cancel()
            self._drain_timer = None

    def _get_file_logger(self, project_id: str):
        """Get or create a PipelineFileLogger for a project."""
        if project_id not in self._file_loggers:
            try:
                from prep.core.project_registry import project_index_dir
                from prep.services.project_helpers import require_project
                project = require_project(project_id)
                idx_dir = project_index_dir(project)
                from prep.services.pipeline_logger import PipelineFileLogger
                self._file_loggers[project_id] = PipelineFileLogger(idx_dir)
            except Exception:
                logger.debug("Could not create pipeline file logger for %s", project_id, exc_info=True)
                self._file_loggers[project_id] = None
        return self._file_loggers.get(project_id)

    @staticmethod
    def _persist_incremental_flag(project_id: str, is_incremental: bool) -> None:
        """Persist the incremental run flag to disk so it survives daemon restart."""
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
            state_path = idx_dir / "pipeline_state.json"
            state: dict[str, Any] = {}
            if state_path.exists():
                try:
                    state = json.loads(state_path.read_text())
                except Exception:
                    state = {}
            state["incremental_pending"] = is_incremental
            state["incremental_set_at"] = time.time()
            state_path.write_text(json.dumps(state, indent=2))
        except Exception:
            logger.debug("Failed to persist incremental flag for %s", project_id, exc_info=True)

    @staticmethod
    def _read_and_clear_incremental_flag(project_id: str) -> bool:
        """Read the persisted incremental flag and clear it atomically."""
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
            state_path = idx_dir / "pipeline_state.json"
            if not state_path.exists():
                return False
            state = json.loads(state_path.read_text())
            was_incremental = state.get("incremental_pending", False)
            state["incremental_pending"] = False
            state["incremental_cleared_at"] = time.time()
            state_path.write_text(json.dumps(state, indent=2))
            return was_incremental
        except Exception:
            logger.debug("Failed to read incremental flag for %s", project_id, exc_info=True)
            return False

    @staticmethod
    def _sync_downstream_manifest_mtimes(project_id: str, pfl: Any = None) -> None:
        """Touch all downstream manifest files to match structural mtime."""
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
            store = ManifestStore(idx_dir)

            synced = store.sync_downstream_mtimes(StageId.STRUCTURAL, list(StageId))
            if synced:
                logger.info(
                    "Synced %d downstream manifest mtimes for %s: %s",
                    len(synced), project_id, ", ".join(synced),
                )
                if pfl:
                    pfl.log("structural", f"Synced {len(synced)} downstream manifest mtimes")
        except Exception:
            logger.debug(
                "Failed to sync downstream manifest mtimes for %s (non-fatal)",
                project_id, exc_info=True,
            )

    @staticmethod
    def _try_restore_from_backup(
        project_id: str, stages: list, pfl: Any = None,
    ) -> bool:
        """Delegates to RecoveryManager.try_restore_from_backup."""
        return RecoveryManager.try_restore_from_backup(project_id, stages, pfl)

    @staticmethod
    def _invalidate_deep_manifests_for_incremental(
        project_id: str, pfl: Any = None,
    ) -> None:
        """Invalidate deep enrichment manifests after incremental fast_sync.

        When fast_sync runs incrementally and adds new files to the trace graph,
        the deep enrichment stages (6-11) need to re-run to process those files.

        CRITICAL GUARD: Only invalidate if ALL deep stages were previously
        complete.  If any stages are already incomplete (missing manifests),
        they will naturally re-run — deleting manifests for complete stages
        would destroy checkpoint data (e.g. hours of Module Synthesis LLM
        work) for no benefit.  Workers handle incrementality internally by
        reading existing output and only processing new/changed nodes.
        """
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project

        project = require_project(project_id)
        idx_dir = Path(project_index_dir(project))
        store = ManifestStore(idx_dir)

        # Check if ALL deep stages are complete first
        incomplete = [
            stage for stage in DEEP_ENRICHMENT_STAGES
            if not store.provenance_exists(stage)
        ]
        if incomplete:
            # Some stages are already incomplete — they'll naturally re-run.
            # Don't destroy manifests for stages that already completed.
            msg = (
                f"Skipping deep manifest invalidation for {project_id}: "
                f"{len(incomplete)} stages already incomplete "
                f"({', '.join(s.value for s in incomplete)}) — "
                f"workers will handle incremental updates internally"
            )
            logger.info(msg)
            if pfl:
                pfl.log("fast_sync", msg)
            return

        # All stages were complete — mark as needing re-check by setting
        # a stale timestamp. Workers read existing output and only process
        # new/changed nodes, so this just forces them to wake up.
        #
        # IMPORTANT: We do NOT delete manifest files (p.unlink()).
        # Deleting them causes auto-recovery to interpret "missing manifest"
        # as "stage never ran" and triggers needless full re-runs on every
        # daemon restart, destroying hours of LLM synthesis work.
        # Instead, we just let the orchestrator notice that the deep stages
        # need to re-process the incremental additions organically.
        logger.info(
            "Incremental fast_sync for %s: deep stages were all complete. "
            "Workers will handle new files internally (manifests preserved).",
            project_id,
        )
        if pfl:
            pfl.log(
                "fast_sync",
                "Deep enrichment stages all complete — workers will handle "
                "new files internally (manifests preserved, not deleted)",
            )

    @staticmethod
    def _touch_stale_deep_manifests(project_id: str) -> None:
        """Touch deep enrichment manifests so they match the catalogue mtime."""
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
            store = ManifestStore(idx_dir)

            synced = store.sync_downstream_mtimes(StageId.CATALOGUE, list(DEEP_ENRICHMENT_STAGES))
            if synced:
                logger.debug("Touched %d deep manifests to match catalogue mtime", len(synced))
        except Exception:
            logger.debug(
                "Failed to touch stale deep manifests for %s (non-fatal)",
                project_id, exc_info=True,
            )

    @staticmethod
    def _prune_stale_derivative_files(project_id: str, pfl: Any = None) -> None:
        """Prune derivative files that reference nodes no longer in the trace graph.

        Called after the STRUCTURAL stage completes.  Removes edges from
        trace_inferred_edges.jsonl whose source or target file paths are
        not present in the current trace_nodes.jsonl.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))

            nodes_path = idx_dir / "trace_nodes.jsonl"
            inferred_path = idx_dir / "trace_inferred_edges.jsonl"

            if not inferred_path.exists() or not nodes_path.exists():
                return

            # Build set of valid file paths from current trace graph
            valid_paths: set[str] = set()
            with open(nodes_path) as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        node = json.loads(line)
                        fp = node.get("file_path", "")
                        if fp:
                            valid_paths.add(fp)
                    except json.JSONDecodeError:
                        continue

            if not valid_paths:
                return  # Empty graph — don't prune (safety)

            # Read existing inferred edges and keep only those with valid refs
            kept = []
            pruned = 0
            with open(inferred_path) as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        edge = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    src = edge.get("source", "").replace("file:", "", 1)
                    tgt = edge.get("target", "").replace("file:", "", 1)
                    if src in valid_paths and tgt in valid_paths:
                        kept.append(line)
                    else:
                        pruned += 1

            if pruned == 0:
                logger.debug("No stale inferred edges to prune for %s", project_id)
                return

            # Rewrite the file with only valid edges
            with open(inferred_path, "w") as f:
                for line in kept:
                    f.write(line + "\n")

            logger.info(
                "Pruned %d stale inferred edges for %s (%d kept)",
                pruned, project_id, len(kept),
            )
            if pfl:
                pfl.log("structural", f"Pruned {pruned} stale inferred edges ({len(kept)} kept)")

            # Also prune the inferred manifest's file hash entries
            # Use ManifestStore for atomic write
            try:
                store = ManifestStore(idx_dir)
                provenance = store.read_provenance(StageId.INFERRED_EDGES)
                if provenance:
                    file_hashes = provenance.get("file_hashes", {})
                    if file_hashes:
                        pruned_hashes = {
                            k: v for k, v in file_hashes.items()
                            if k in valid_paths
                        }
                        if len(pruned_hashes) < len(file_hashes):
                            provenance["file_hashes"] = pruned_hashes
                            store.write_provenance(StageId.INFERRED_EDGES, provenance)
            except Exception:
                logger.debug("Failed to prune inferred manifest (non-fatal)", exc_info=True)

        except Exception:
            logger.debug(
                "Failed to prune stale derivative files for %s (non-fatal)",
                project_id, exc_info=True,
            )

    # ── Public API ─────────────────────────────────────────────

    @staticmethod
    def _is_synthetic_paused(run: "PipelineGroupStateMachine") -> bool:
        """Distinguish a hydration synthetic-paused snapshot from a real user pause.

        Synthetic snapshots are constructed by `recovery.hydrate_paused_runs_from_disk`
        (recovery.py:999-1012) when the daemon starts and finds a partially-built
        group on disk. The construction path drives `START → PAUSE → STAGE_FLUSHED`
        within a single microsecond, producing the diagnostic fingerprint:

            - is_paused = True
            - finished_at - started_at < 0.01s (typically ~0.0001s)
            - journal_run_id is None (orchestrator never opened a real journal row)

        A user-triggered pause has the opposite shape:
            - finished_at - started_at >> 1s (real elapsed work)
            - journal_run_id is a uuid

        This is the F-NEW-0 / Phase 118 G3 diagnostic surfaced during the UI
        smoke phase. The state machine itself cannot distinguish the two; the
        orchestrator must.
        """
        if not run.is_paused:
            return False
        if run.journal_run_id is not None:
            return False
        if run.started_at is None or run.finished_at is None:
            return False
        return (run.finished_at - run.started_at) < 0.01

    def _check_project_active(self, project_id: str) -> bool:
        """Block pipelines only for archived (locked) projects.

        Serve over MCP is exposure only (spec 2026-09-15): an unserved
        project still builds. Defense-in-depth on top of the
        ActiveProjectGuard — the guard only fires on the START transition,
        but some callers (auto-run, watcher, Phase 61B direct-call) bypass
        _start_group's guard timing.
        """
        from prep.services.auto_run import is_project_locked

        if is_project_locked(project_id):
            logger.info("Pipeline blocked for %s: project is locked (archived)", project_id[:8])
            return False
        return True

    def run_fast_sync(self, project_id: str, force_from_start: bool = False) -> bool:
        """Start the Fast Sync group (stages 1-5).

        Phase 60D philosophy: ASSUME data exists and USE it.

        1. If all stages are complete and there are stale/untraced files,
           skip structural and start from inferred_edges (stage 1).
           Workers handle incrementality internally.
        2. If no data exists on disk, check backups FIRST.
        3. Only start from scratch if NO data and NO backup found.
        4. ``force_from_start=True`` is the ONLY way to get a true full
           rebuild — this should only be called from the "Destroy Graph"
           UI action, never automatically.
        """
        if not self._check_project_active(project_id):
            return False
        if self._rollback_refuses_start(project_id, "fast_sync"):
            return False
        # Before the force flag, the wipe or any store clear: a refused
        # rebuild must leave a live run exactly as it was.
        if force_from_start and self._rebuild_refused(project_id, "fast_sync"):
            return False
        own_barrier: float | None = None
        if force_from_start and not self._rebuild_barrier_up(project_id):
            # Re-checked just before the write: a rollback that took the
            # fence after the checks above has cleared its barrier, and a
            # barrier written now would be left with no attempt.
            if self.rollback_in_progress(project_id):
                return False
            own_barrier = self._write_own_rebuild_barrier(project_id, "sync")
        incremental = False
        # Phase 98: Selfheal pre-flight — resurrect missing stage data from backups
        if not force_from_start:
            self._selfheal_group(project_id, FAST_SYNC_STAGES)

        # Phase 60D: Always skip mtime cascade — if data exists, USE IT.
        # Content-aware staleness in _detect_resume_point handles edge cases.
        resume = 0 if force_from_start else self._detect_resume_point(
            project_id, FAST_SYNC_STAGES, skip_mtime_cascade=True,
        )

        # Phase 60A: Log the trigger decision to pipeline file logger
        pfl = self._get_file_logger(project_id)

        # Phase 89: force_from_start is tracked (_force_from_start_runs) so
        # the chain to deep enrichment preserves it. A rebuild's flag is set
        # with its run, by _start_group.
        if not force_from_start:
            self._drop_leftover_rebuild_flag(project_id)

        if force_from_start and pfl:
            pfl.decision("mode_selection", "force_from_start", {
                "group": "fast_sync",
                "reason": "Caller requested force_from_start=True",
                "resume_point": 0,
            })

        # F-87: Wipe worker-level content-hash caches so individual workers
        # (InferredEdgesAnalyzer, EpistemicEnricher, KnowledgeIndex, etc.)
        # can't silently skip per-file work based on hash match. F-82 stopped
        # the orchestrator from skipping whole stages; this stops the workers
        # from skipping most of their own work. Branch snapshot (taken at
        # _start_group) and _golden checkpoint still hold the pre-rebuild
        # data, so F-84 cancel-revert is unaffected.
        if force_from_start:
            if not self._wipe_rebuild_caches(project_id, pfl, scope="fast_sync"):
                self._remove_own_rebuild_barrier(project_id, own_barrier)
                return False
            # Phase 118 U16: clear any leftover watcher-derived
            # changed_paths set BEFORE the structural worker pops it.
            # Otherwise a partial set from a recent watcher event acts
            # as an unintended file filter on rebuild — the worker
            # processes only files in that set and silently SKIPS
            # everything else, including new files that the watcher
            # hadn't fired for yet AND stale files in different paths.
            # User-visible symptom: "rebuild seems to skip new and
            # stale files." The fix: a rebuild = full scan, ALWAYS.
            try:
                from prep.services.pipeline.workers import WorkerFactory
                self._changed_paths.pop(project_id, None)
                WorkerFactory._changed_paths.pop(project_id, None)
                if pfl:
                    pfl.decision("rebuild_changed_paths_cleared", "ok", {
                        "reason": "force_from_start: full scan (Phase 118 U16)",
                    })
            except Exception:
                logger.debug("U16 changed_paths clear failed (non-fatal)", exc_info=True)

            # Clear the watcher's queued paths and staleness marker so
            # the dashboard's "stale" badge drops the moment the user
            # clicks Rebuild — the rebuild's full scan is the
            # authoritative consumer of those changes. Without this,
            # pending_paths and stale_since survive an externally-
            # triggered rebuild and the UI keeps reporting stale until
            # the next watcher event clears it.
            try:
                from prep.api.routers.projects.helpers import _srv
                watcher = _srv()._project_watchers.get(project_id)
                if watcher is not None:
                    cleared = watcher.clear_pending_state(reason="force_from_start_rebuild")
                    if pfl and (cleared.get("pending_paths_count") or cleared.get("stale_since")):
                        pfl.decision("watcher_pending_consumed", "ok", cleared)
            except Exception:
                logger.debug("Watcher pending-state clear failed (non-fatal)", exc_info=True)

            # Phase 118 U19: surface the stale/untraced gap on force_from_start.
            # Previously the gap check only ran when all stages were already
            # complete (the resume == len(FAST_SYNC_STAGES) branch below), so a
            # rebuild proceeded blind to which files were stale/new. The rust
            # engine does a full disk walk and should pick them up, but if its
            # filters diverge from compute_trace_coverage's, those files leak
            # through silently. Log the gap so divergence is visible — and so
            # the user sees concrete confirmation that "stale and new files"
            # are part of the rebuild scope.
            try:
                gap = self.check_coverage_gap(project_id, include_paths=True)
                stale = gap.get("stale", 0)
                untraced = gap.get("untraced", 0)
                if pfl:
                    pfl.decision("rebuild_gap_check", "checked", {
                        "stale": stale,
                        "untraced": untraced,
                        "coverage_pct": gap.get("coverage_pct", 0),
                        "total_nodes": gap.get("total_nodes", 0),
                        "reason": "force_from_start: log gap so rebuild picks them up visibly",
                    })
                if stale > 0 or untraced > 0:
                    changed_paths = gap.get("changed_paths") or set()
                    sample = sorted(changed_paths)[:20]
                    logger.info(
                        "[%s] Rebuild scope: %d stale + %d untraced files to rescan%s",
                        project_id, stale, untraced,
                        f" — sample: {', '.join(sample)}"
                        + (f" (+{len(changed_paths) - 20} more)" if len(changed_paths) > 20 else "")
                        if sample else "",
                    )
                else:
                    logger.info(
                        "[%s] Rebuild scope: 0 stale + 0 untraced files "
                        "(coverage already complete; rebuild will rewrite all manifests)",
                        project_id,
                    )
            except Exception:
                logger.debug("U19 rebuild gap check failed (non-fatal)", exc_info=True)

        if resume >= len(FAST_SYNC_STAGES):
            # Phase 98 removed this guard with the assumption that "selfheal
            # + chain-forward handles incomplete deep enrichment naturally."
            # That assumption fails in two ways:
            #   1. Selfheal is BLOCKED while a reset barrier is active. When
            #      the barrier was set (reset / rebuild) and finalize hasn't
            #      cleared it yet, selfheal can't resurrect anything — deep
            #      enrichment ends up stuck and an incremental fast_sync run
            #      kicks off on top of incomplete state.
            #   2. Resurrecting partial mid-run files via stub manifests
            #      causes downstream stages to consume incomplete data
            #      (the original concern the barrier was added to prevent).
            # The guard is restored with one expansion: it now also blocks
            # when deep enrichment OR finalize is *paused* or *active*,
            # not just when manifests are incomplete. Force_from_start
            # rebuilds bypass the guard (intentional full restart).
            from prep.services.pipeline.stages import FINALIZE_STAGES

            # (a) Manifest completeness for downstream groups.
            #
            # The Phase 98 concern this guard protects against is selfheal
            # manufacturing stub manifests from *partial* on-disk data —
            # downstream stages then consume the stubs as real outputs.
            # That risk only exists when a group has SOME manifests but
            # not all (0 < resume < total). When a group has zero
            # manifests (resume == 0, "never started"), there is no
            # partial data for selfheal to extrapolate from, so no stub
            # corruption is possible — fast_sync is safe to proceed.
            #
            # The Manual-deep / Manual-finalize workflow (user explicitly
            # controls when downstream runs) makes the all-zero case
            # common; treating it as "incomplete" caused the watcher
            # auto-trigger and the dashboard Update button to silently
            # skip with a misleading "no new files" toast.
            deep_resume = self._detect_resume_point(
                project_id, DEEP_ENRICHMENT_STAGES, skip_mtime_cascade=True,
            )
            finalize_resume = self._detect_resume_point(
                project_id, FINALIZE_STAGES, skip_mtime_cascade=True,
            )
            deep_partial = 0 < deep_resume < len(DEEP_ENRICHMENT_STAGES)
            finalize_partial = 0 < finalize_resume < len(FINALIZE_STAGES)

            # Phase 145 (§2q/RC#3): "0 < resume < total" is only a proxy
            # for the guard's actual concern — selfheal manufacturing a
            # stub manifest from partial on-disk output.  Tighten it to
            # the real condition: a stage past the resume point that has
            # a dedicated orphan-able output file on disk but no
            # provenance manifest.  Stages that share their output file
            # with an earlier stage (deepening, deep_knowledge) or have
            # no data file at all (rules, concepts, audit, antibodies)
            # can't be stub-resurrected from orphan data, so their
            # incompleteness is not a blocking risk.  This prevents a
            # permanently-incomplete-but-harmless downstream stage from
            # blocking every incremental fast_sync forever.
            if deep_partial or finalize_partial:
                deep_blocking = (
                    deep_partial
                    and self._has_stub_extrapolation_risk(
                        project_id, DEEP_ENRICHMENT_STAGES, deep_resume,
                    )
                )
                finalize_blocking = (
                    finalize_partial
                    and self._has_stub_extrapolation_risk(
                        project_id, FINALIZE_STAGES, finalize_resume,
                    )
                )
                downstream_partial = deep_blocking or finalize_blocking
                if (deep_partial or finalize_partial) and not downstream_partial:
                    logger.info(
                        "[%s] Downstream groups partial (deep=%d/%d, "
                        "finalize=%d/%d) but no stub-extrapolation risk "
                        "(no orphan output files) — allowing incremental "
                        "fast_sync",
                        project_id,
                        deep_resume, len(DEEP_ENRICHMENT_STAGES),
                        finalize_resume, len(FINALIZE_STAGES),
                    )
            else:
                downstream_partial = False

            # (b) Active/paused downstream runs in memory. Hydration on
            # daemon restart should populate self._runs from disk; if a
            # paused deep_enrichment run is sitting there, we MUST not
            # restart fast_sync underneath it.
            blocking_run: Optional[tuple[str, str]] = None
            with self._lock:
                for blocking_group in ("deep_enrichment", "finalize"):
                    other = self._runs.get((project_id, blocking_group))
                    if other and (other.is_active or other.is_paused):
                        blocking_run = (blocking_group, other.state.value)
                        break

            # Phase 145 (§2q/RC#3): a "blocking" run that is actually
            # STALE — worker crashed mid-stage, or a queued run whose
            # capacity notification never fired after a daemon restart —
            # must not block incremental fast_sync forever (observed
            # live: a finalize run stuck "queued" blocked every auto
            # fast_sync for days).  force_reset_stale_runs only resets
            # active runs whose current stage's build slot is idle and
            # whose age exceeds the staleness window, so a genuinely
            # running or legitimately-queued downstream group still
            # blocks.  User-paused runs are deliberate state and remain
            # blocking regardless of age.
            if blocking_run is not None and blocking_run[1] != "paused":
                reset_groups = self.force_reset_stale_runs(project_id)
                if blocking_run[0] in reset_groups:
                    logger.warning(
                        "[%s] Downstream %s run was stale (%s) — force-reset; "
                        "incremental fast_sync may proceed",
                        project_id, blocking_run[0], blocking_run[1],
                    )
                    if pfl:
                        pfl.decision("mode_selection", "stale_blocking_run_reset", {
                            "group": "fast_sync",
                            "reset_group": blocking_run[0],
                            "was_state": blocking_run[1],
                        })
                    blocking_run = None
                    # The reset run owned any rebuild flag kept for it above.
                    self._drop_leftover_rebuild_flag(project_id)

            if downstream_partial or blocking_run is not None:
                reason_parts = []
                if downstream_partial:
                    reason_parts.append(
                        f"deep={deep_resume}/{len(DEEP_ENRICHMENT_STAGES)}, "
                        f"finalize={finalize_resume}/{len(FINALIZE_STAGES)}"
                    )
                if blocking_run is not None:
                    reason_parts.append(
                        f"{blocking_run[0]} is {blocking_run[1]}"
                    )
                reason = "; ".join(reason_parts)
                logger.info(
                    "[%s] Skipping incremental fast_sync — downstream partial or busy: %s. "
                    "Run will be re-attempted after the downstream group settles.",
                    project_id, reason,
                )
                if pfl:
                    pfl.decision("mode_selection", "skip_queue_pipeline_incomplete", {
                        "group": "fast_sync",
                        "reason": reason,
                        "deep_resume": deep_resume,
                        "deep_total": len(DEEP_ENRICHMENT_STAGES),
                        "deep_partial": deep_partial,
                        "finalize_resume": finalize_resume,
                        "finalize_total": len(FINALIZE_STAGES),
                        "finalize_partial": finalize_partial,
                        "blocking_run": blocking_run,
                    })
                return False

            # Phase 53: All manifests exist — but are there stale files?
            try:
                gap = self.check_coverage_gap(project_id, include_paths=True)

                if pfl:
                    pfl.decision("coverage_gap", "checked", {
                        "group": "fast_sync",
                        "needs_rebuild": gap.get("needs_rebuild", False),
                        "stale": gap.get("stale", 0),
                        "untraced": gap.get("untraced", 0),
                        "coverage_pct": gap.get("coverage_pct", 0),
                        "total_nodes": gap.get("total_nodes", 0),
                    })

                stale = gap.get("stale", 0)
                untraced = gap.get("untraced", 0)

                if stale > 0 or untraced > 0:
                    changed_paths: set[str] = gap.get("changed_paths", set())
                    logger.info(
                        "All fast_sync stages complete but %d stale + %d untraced "
                        "files for %s — running %s update",
                        stale, untraced, project_id,
                        "incremental" if stale > 0 and untraced == 0 else "structural",
                    )
                    if changed_paths:
                        logger.info(
                            "[%s] Changed paths (%d): %s%s",
                            project_id, len(changed_paths),
                            ", ".join(sorted(changed_paths)[:20]),
                            f" ... (+{len(changed_paths) - 20} more)" if len(changed_paths) > 20 else "",
                        )

                    if untraced > 0:
                        # Reverting Phase 72's Root Cause 12 workaround:
                        # Skipping Structural (resume=1) causes new files to NEVER enter
                        # trace_nodes.jsonl, locking them in 'untraced' state forever.
                        # Running structural (resume=0) is safe because it only rebuilds
                        # the base AST cleanly and leaves trace_epistemic data fully intact.
                        resume = 0
                        incremental = True
                        logger.info(
                            "[%s] %d untraced files detected — running structural (resume=0) "
                            "to legally integrate them into trace_nodes.jsonl",
                            project_id, untraced,
                        )
                    else:
                        # Stale-only: skip structural (Phase 60D safety).
                        # Existing structural data is valid — only content changed.
                        # Re-running structural with the Rust engine would replace
                        # the rich Python-engine symbol data with a minimal
                        # file-level-only scan.
                        resume = 1  # Skip structural, start from inferred_edges
                        incremental = True

                    # Store changed paths so downstream workers can use them
                    if changed_paths:
                        self._changed_paths[project_id] = changed_paths

                    if pfl:
                        pfl.decision("mode_selection", "incremental" if incremental else "structural_rebuild", {
                            "group": "fast_sync",
                            "reason": f"All stages complete, {stale} stale + {untraced} untraced files",
                            "stale_files": stale,
                            "untraced_files": untraced,
                            "changed_path_count": len(changed_paths),
                            "resume_point": resume,
                        })
                else:
                    logger.info(
                        "All fast_sync stages complete and no stale/untraced files for %s — up to date",
                        project_id,
                    )
                    if pfl:
                        pfl.decision("mode_selection", "skip_up_to_date", {
                            "group": "fast_sync",
                            "reason": "All stages complete, 0 stale, 0 untraced",
                            "coverage_pct": gap.get("coverage_pct", 0),
                        })
                    return False
            except Exception:
                logger.warning(
                    "Coverage gap check failed for %s — skipping structural (Phase 60D safety)",
                    project_id, exc_info=True,
                )
                # Safe default: skip structural, start from inferred_edges
                # to avoid Rust engine overwriting Python symbol data.
                resume = 1
                incremental = True
        if resume > 0:
            logger.info(
                "Resuming fast_sync for %s from stage %d/%d (%s) — stages 0-%d already on disk",
                project_id, resume, len(FAST_SYNC_STAGES),
                FAST_SYNC_STAGES[resume].value, resume - 1,
            )
            if pfl:
                pfl.decision("mode_selection", "resume", {
                    "group": "fast_sync",
                    "reason": f"Stages 0-{resume-1} complete on disk, resuming from {FAST_SYNC_STAGES[resume].value}",
                    "resume_point": resume,
                    "resume_stage": FAST_SYNC_STAGES[resume].value,
                })
        elif not incremental and not force_from_start:
            # Phase 60D: Before starting from scratch, check for backups.
            # ASSUME data exists somewhere — check backups before rebuilding.
            #
            # F-52: Skip the backup-restore path entirely when the caller
            # passed force_from_start=True (Danger Zone "Rebuild" button).
            # Restoring from backup and re-detecting the resume point silently
            # undoes the user's explicit "throw away the existing data and
            # start over" request — every prior Phase 60D restore-then-resume
            # cycle would land at stage 5/5 (all done) and the rebuild would
            # complete in 0.0s without doing any work.
            restored = self._try_restore_from_backup(project_id, FAST_SYNC_STAGES, pfl)
            if restored:
                # Backup restored — re-detect resume point from the restored data
                resume = self._detect_resume_point(project_id, FAST_SYNC_STAGES, skip_mtime_cascade=True)
                logger.info(
                    "[%s] Restored from backup, resuming from stage %d",
                    project_id, resume,
                )
            else:
                if pfl:
                    pfl.decision("mode_selection", "initial_full_run", {
                        "group": "fast_sync",
                        "reason": "No stages complete on disk AND no backup found — starting from scratch",
                        "resume_point": 0,
                    })
        elif force_from_start:
            # F-52: explicit log so the pipeline file logger captures the
            # decision to skip backup restoration on user-triggered rebuild.
            if pfl:
                pfl.decision("mode_selection", "force_from_start_skip_backup", {
                    "group": "fast_sync",
                    "reason": "Caller requested force_from_start=True — skipping backup restore",
                    "resume_point": 0,
                })
        if incremental:
            # Track that this is an incremental run so that:
            # 1. _detect_resume_point skips mtime cascade for deep_enrichment
            # 2. run_deep_enrichment doesn't delete deep manifests
            self._incremental_runs.add(project_id)
            self._persist_incremental_flag(project_id, True)
            logger.info(
                "[%s] Running fast_sync in INCREMENTAL mode — downstream stages "
                "will add new/stale files without full rebuild",
                project_id,
            )
        # GS-2/GS-3: prune orphan enrichments before running stages.
        # Only when data exists (resume > 0) and not a full rebuild.
        if resume > 0 and not force_from_start:
            try:
                from prep.core.project_registry import project_index_dir
                from prep.core.trace import prune_orphan_enrichments
                from prep.services.project_helpers import require_project
                proj = require_project(project_id)
                prune_result = prune_orphan_enrichments(project_index_dir(proj))
                if prune_result.get("total_pruned", 0) > 0 and pfl:
                    pfl.log("fast_sync", f"Pruned {prune_result['total_pruned']} orphan enrichments")
            except Exception:
                logger.debug("Pre-build orphan prune failed (non-fatal)", exc_info=True)

        # The completion handler continues to deep enrichment and finalize
        # whoever started this run (_continue_pipeline in _advance_pipeline).
        return self._start_group(
            project_id, "fast_sync", FAST_SYNC_STAGES, resume_from=resume,
            rebuild=force_from_start,
        )

    def _drop_leftover_rebuild_flag(self, project_id: str) -> None:
        """Forget the rebuild flag unless a live run may still own it.

        Called where forced work ends (a forced run, or the chain it
        continued into, completing or failing; integration review BACK-2)
        and before a non-forced fast_sync, which would otherwise run with
        rebuild semantics. A flag that outlived its work made a later cancel
        revert the project to a backup (F-84). While any group is active or
        paused the flag may be that run's: the file watcher calls
        run_fast_sync on every save without an active-run check, and
        stripping the flag from a rebuild still in deep enrichment or
        finalize made its later stages skip the per-stage wipe (U15) and a
        cancel skip the revert. Such a start is refused anyway, and a chain
        that continued (or parked) into the next group hands the flag on, so
        the flag stays. A forced start's own flag is set as its run
        registers (_start_group), in a hold of our lock, as this check and
        discard are, so a run ending while that start is still in its setup
        cannot take the flag from it.

        A failed run ends its forced work too, a Rebuild All's included,
        whose barrier stays up. The durable attempt manifest then supports
        explicit confirmed rollback without requiring a live run or flag.
        Cancellation alone never restores bytes; the confirmation route
        drains this attempt's workers before using that manifest.
        """
        with self._lock:
            if not any(
                run.is_active or run.is_paused
                for key, run in self._runs.items()
                if key[0] == project_id
            ):
                self._force_from_start_runs.discard(project_id)

    def _locality_gate_blocks(self, project_id: str, group: str) -> bool:
        """True when this project must run local models and a slot is not one.

        Host-scope projects index a machine's own configuration tree, so their
        content must not reach a vendor. Those projects set
        ``admin_policy.model.require_local_models`` in team_config.json.

        The check runs once per group rather than per call: the LLM stages fan
        out across worker threads, so a run that trips partway through has
        already sent earlier payloads. Once a project has opted in, anything
        unverifiable blocks the run — a project that cannot be resolved has not
        opted in and is left alone.
        """
        try:
            from prep.core.team_config import load_admin_policy
            from prep.services.project_helpers import require_project

            project_root = Path(require_project(project_id).path)
            policy = load_admin_policy(project_root)
        except Exception:
            logger.debug(
                "[%s] locality gate: project not resolvable, not gating", project_id,
                exc_info=True,
            )
            return False

        if not policy.model.require_local_models:
            return False

        # Past this point the project HAS opted in, so failure blocks.
        try:
            from prep.core.model_locality import find_nonlocal_slot_targets
            from prep.server import _load_ui_config

            llm_config = _load_ui_config().get("llm_config") or {}
        except Exception as e:
            reason = (
                f"Refusing {group}: this project requires models that run on this "
                f"machine and the LLM configuration could not be read to verify "
                f"that ({e})."
            )
            logger.error("[%s] %s", project_id, reason)
            self._gate_refusals[project_id] = reason
            self._gate_refusal_codes[project_id] = "MODEL_LOCALITY_BLOCKED"
            return True

        violations = find_nonlocal_slot_targets(llm_config, policy)
        if not violations:
            return False

        header = (
            f"Refusing {group}: this project requires models that run on this "
            f"machine. {len(violations)} configured slot(s) cannot be proven local:"
        )
        logger.error("[%s] %s", project_id, header)
        for line in violations:
            logger.error("[%s]   %s", project_id, line)
        self._gate_refusals[project_id] = header + "\n" + "\n".join(f"  {v}" for v in violations)
        self._gate_refusal_codes[project_id] = "MODEL_LOCALITY_BLOCKED"
        return True

    def consume_gate_refusal(self, project_id: str) -> str | None:
        """Return and clear why a gate last refused this project.

        Consumed, not read: a stale reason must not be replayed against a
        later, unrelated refusal.
        """
        self._gate_refusal_codes.pop(project_id, None)
        return self._gate_refusals.pop(project_id, None)

    def consume_gate_refusal_detail(self, project_id: str) -> tuple[str, str] | None:
        """Return and clear ``(code, reason)`` for the last gate refusal."""
        reason = self._gate_refusals.pop(project_id, None)
        code = self._gate_refusal_codes.pop(project_id, None)
        if not reason:
            return None
        return (code or "MODEL_LOCALITY_BLOCKED", reason)

    def run_deep_enrichment(self, project_id: str, force_from_start: bool = False) -> bool:
        """Start the Deep Enrichment group (stages 6-11).

        Auto-detects resume point from disk state.

        Phase 60D philosophy: ASSUME data exists and USE it.  Only start
        from scratch if a stage has genuinely never produced output.
        Workers handle incrementality internally — they read existing
        output and only process new/changed nodes.  Restarting a stage
        that has hours of LLM reasoning is destructive and should NEVER
        happen automatically.
        """
        if not self._check_project_active(project_id):
            return False
        if self._rollback_refuses_start(project_id, "deep_enrichment"):
            return False
        if self._locality_gate_blocks(project_id, "deep_enrichment"):
            return False
        if self._budget_blocks_start(project_id, "deep_enrichment"):
            return False
        # Before the force flag, the wipe or any store clear: a refused
        # rebuild must leave a live run exactly as it was.
        if force_from_start and self._rebuild_refused(project_id, "deep_enrichment"):
            return False
        own_barrier: float | None = None
        if force_from_start and not self._rebuild_barrier_up(project_id):
            # Re-checked just before the write: a rollback that took the
            # fence after the checks above has cleared its barrier, and a
            # barrier written now would be left with no attempt.
            if self.rollback_in_progress(project_id):
                return False
            own_barrier = self._write_own_rebuild_barrier(project_id, "enrichment")
        # Phase 93: Don't start deep enrichment while fast_sync is active.
        # _start_group already has a cross-group guard (line ~1229), but that
        # check can miss timing windows when fast_sync and deep_enrichment
        # are triggered from different threads (e.g., recovery vs auto-run).
        # This early check provides defense-in-depth.
        #
        # Phase 118 G3: hydration synthetic-paused snapshots
        # (recovery.py:999-1012) look identical to user-paused runs — same
        # `is_paused=True`, but with `started_at ≈ finished_at` and
        # `journal_run_id is None` (the diagnostic fingerprint). For a
        # `force_from_start=True` rebuild — a deliberate user action — we
        # MUST NOT let a synthetic snapshot block the run. Detect and
        # discard the synthetic snapshot so the cross-group guard doesn't
        # mistake disk-derived state for an in-flight pause.
        with self._lock:
            fast_run = self._runs.get((project_id, "fast_sync"))
            if fast_run and force_from_start and self._is_synthetic_paused(fast_run):
                logger.info(
                    "[%s] Discarding synthetic-paused fast_sync snapshot for "
                    "deep rebuild (force_from_start=True)", project_id,
                )
                self._runs.pop((project_id, "fast_sync"), None)
                fast_run = None
            # F-64: also block when fast_sync is PAUSED — it will resume
            if fast_run and (fast_run.is_active or fast_run.is_paused):
                logger.info(
                    "[%s] Skipping deep enrichment — fast_sync is %s "
                    "(stage=%s). Deep enrichment will chain after fast_sync completes.",
                    project_id, fast_run.state.value, fast_run.current_stage,
                )
                return False

        # Check if the preceding fast_sync was incremental.
        is_incremental = project_id in self._incremental_runs
        self._incremental_runs.discard(project_id)
        if not is_incremental:
            is_incremental = self._read_and_clear_incremental_flag(project_id)
            if is_incremental:
                logger.info(
                    "[%s] Recovered incremental flag from disk — "
                    "preceding fast_sync was incremental",
                    project_id,
                )

        # Phase 98: Selfheal pre-flight — resurrect missing stage data from backups
        if not force_from_start:
            self._selfheal_group(project_id, DEEP_ENRICHMENT_STAGES)

        # F-87: If Deep Enrichment was started directly with force_from_start=True
        # (not via the fast_sync chain, which already wiped), ensure the rebuild
        # flag (set with the run, by _start_group) + deep-stage cache wipe
        # happen here too.
        # Scope is "deep_enrichment" so trace_augmented.jsonl (Stage 5 output)
        # is preserved — Stage 5 won't run to regenerate it, and Stage 6 reads it.
        if force_from_start:
            if not self._wipe_rebuild_caches(
                project_id,
                self._get_file_logger(project_id),
                scope="deep_enrichment",
            ):
                self._remove_own_rebuild_barrier(project_id, own_barrier)
                return False

        # Phase 60D: Always skip mtime cascade.  If data exists, it's valid.
        # Workers handle incremental updates internally.
        resume = 0 if force_from_start else self._detect_resume_point(
            project_id, DEEP_ENRICHMENT_STAGES, skip_mtime_cascade=True,
        )
        if resume >= len(DEEP_ENRICHMENT_STAGES):
            if is_incremental:
                # Phase 89: After incremental fast_sync added new files, deep
                # enrichment must run to process them — even though all manifests
                # show "complete" from the previous run. Workers handle
                # incrementality internally (read existing output, process only
                # new/changed nodes). Resume from stage 0 so all stages get a
                # chance to pick up the new files.
                resume = 0
                logger.info(
                    "All deep_enrichment stages complete for %s, but preceding "
                    "fast_sync was incremental — re-running to process new files "
                    "(workers will skip already-done items)",
                    project_id,
                )
            else:
                # Truly nothing to do. Touch stale manifests to prevent
                # future false-positive staleness detection.
                self._touch_stale_deep_manifests(project_id)
                logger.info(
                    "All deep_enrichment stages complete for %s — "
                    "nothing to do",
                    project_id,
                )
                # Phase 72: Return False — do NOT reset resume=0.
                # The old code (resume=0) caused an infinite loop: every startup
                # would restart all 6 stages from scratch, burn LLM tokens on
                # clustering, and never actually complete because the next cycle
                # would restart again.
                return False

        if resume > 0:
            logger.info(
                "Resuming deep_enrichment for %s from stage %d/%d (%s)",
                project_id, resume, len(DEEP_ENRICHMENT_STAGES),
                DEEP_ENRICHMENT_STAGES[resume].value,
            )
        # The completion handler continues to finalize whoever started this
        # run (_continue_pipeline in _advance_pipeline).
        return self._start_group(
            project_id, "deep_enrichment", DEEP_ENRICHMENT_STAGES,
            resume_from=resume, rebuild=force_from_start,
        )

    def run_finalize(self, project_id: str, force_from_start: bool = False) -> bool:
        """Start the Finalize group (stages 11-15).

        Runs Atlas, Rules, Concepts, Audit, Antibodies.
        Auto-detects resume point from disk state.
        """
        if not self._check_project_active(project_id):
            return False
        if self._rollback_refuses_start(project_id, "finalize"):
            return False
        if self._locality_gate_blocks(project_id, "finalize"):
            return False
        if self._budget_blocks_start(project_id, "finalize"):
            return False
        from .stages import FINALIZE_STAGES
        # Don't start finalize while enrich is active or paused (F-64)
        with self._lock:
            enrich_run = self._runs.get((project_id, "deep_enrichment"))
            if enrich_run and (enrich_run.is_active or enrich_run.is_paused):
                logger.info(
                    "[%s] Skipping finalize — enrich is %s (stage=%s)",
                    project_id, enrich_run.state.value, enrich_run.current_stage,
                )
                return False

        # Phase 98: Selfheal pre-flight — resurrect missing stage data from backups
        if not force_from_start:
            self._selfheal_group(project_id, FINALIZE_STAGES)

        resume = 0 if force_from_start else self._detect_resume_point(
            project_id, FINALIZE_STAGES, skip_mtime_cascade=True,
        )
        if resume >= len(FINALIZE_STAGES):
            # Phase 145: even when all finalize manifests look complete, an
            # incremental changeset (new/changed files) must flow through
            # atlas/rules/concepts/audit/antibodies. Mirror run_deep_enrichment's
            # Phase 89 hatch. Without this, incremental edits were deep-enriched
            # but never finalized.
            if self._finalize_has_incremental_work(project_id):
                logger.info(
                    "All finalize stages complete for %s, but changeset has "
                    "new/changed files — re-running finalize to process them",
                    project_id,
                )
                resume = 0
            else:
                logger.info("All finalize stages complete for %s — nothing to do", project_id)
                return False

        if resume > 0:
            logger.info(
                "Resuming finalize for %s from stage %d/%d (%s)",
                project_id, resume, len(FINALIZE_STAGES),
                FINALIZE_STAGES[resume].value,
            )
        return self._start_group(
            project_id,
            "finalize",
            FINALIZE_STAGES,
            resume_from=resume,
            rebuild=force_from_start,
        )

    def run_single_stage(
        self,
        project_id: str,
        stage_id: StageId,
        *,
        force: bool = False,
    ) -> bool:
        """Queue a single finalize stage through the orchestrator (Phase 105a).

        Routes the same path as run_finalize but with a one-element stage
        list and the stage_id as the group identity. This gives solo runs
        first-class presence in the queue, journal, history, and UI stage
        state.

        Args:
            project_id: Project to run against.
            stage_id: A StageId from FINALIZE_STAGES. Sync/enrich stages
                are rejected — they must run via their group-level methods.
            force: Skip the selfheal pre-flight.

        Returns:
            True when queued; False when rejected (project inactive, another
            group active, or orchestrator otherwise declined).

        Raises:
            ValueError: stage_id is not a finalize stage.
        """
        from .stages import FINALIZE_STAGES
        if stage_id not in FINALIZE_STAGES:
            raise ValueError(
                f"{stage_id!r} is not a finalize stage; use run_fast_sync / "
                "run_deep_enrichment for sync/enrich stages."
            )

        if not self._check_project_active(project_id):
            return False
        if self._rollback_refuses_start(project_id, stage_id.value):
            return False

        # Don't start a solo finalize stage while sync OR enrich is active
        # or paused — solo finalize runs expect a quiescent pipeline. Stricter
        # than run_finalize's enrich-only guard on purpose: solo runs are
        # opportunistic, not part of the mainline pipeline sequence.
        with self._lock:
            for blocking_group in ("fast_sync", "deep_enrichment"):
                other = self._runs.get((project_id, blocking_group))
                if other and (other.is_active or other.is_paused):
                    logger.info(
                        "[%s] Skipping solo %s — %s is %s (stage=%s)",
                        project_id, stage_id.value, blocking_group,
                        other.state.value, other.current_stage,
                    )
                    return False

        if not force:
            self._selfheal_group(project_id, [stage_id])
            return self._start_group(
                project_id, stage_id.value, [stage_id], resume_from=0,
            )
        # force=True must also bypass the per-stage freshness check
        # (_should_skip_stage_freshness at line ~2972). Mirrors the
        # Rebuild flow (_start_group F-82 path) with the rebuild flag,
        # which _start_group sets as the run registers (a refused start
        # sets none) and which is cleared when the run completes or fails
        # (_drop_leftover_rebuild_flag) or is cancelled. Without this,
        # clicking Regenerate when outputs are newer than inputs silently
        # no-ops in <50ms and looks like the button did nothing — exactly
        # the symptom seen on HomeColab.
        return self._start_group(
            project_id, stage_id.value, [stage_id], resume_from=0, rebuild=True,
        )

    def run_deepening_only(self, project_id: str) -> bool:
        """Run ONLY the Continuous Deepening and Deep Knowledge stages. Useful for retriggers."""
        from .stages import StageId
        stages = [StageId.DEEPENING, StageId.DEEP_KNOWLEDGE]
        return self._start_group(project_id, "deep_enrichment", stages)

    def swap_model(self, project_id: str, group: str) -> dict[str, Any]:
        """Pause the running stage, then resume with fresh LLM config.

        Workers call _get_llm_client_for_task() at stage start, so after
        a pause-resume cycle the new model config is automatically picked up.
        Incremental workers skip already-processed items, so no work is lost.

        Returns dict with swap details, or raises if the group isn't running.
        """
        with self._lock:
            key = (project_id, group)
            run = self._runs.get(key)
            if not run or not run.is_active:
                return {"swapped": False, "reason": "not_running"}
            paused_stage = run.current_stage

        # Pause → flush partial results
        paused = self.system_pause(project_id, group)
        if not paused:
            return {"swapped": False, "reason": "pause_failed"}

        logger.info(
            "Model swap for %s/%s: paused at stage %s, resuming with new config",
            project_id, group, paused_stage,
        )

        # Resume from the same stage — worker re-reads LLM config at start.
        # (Or the group the pipeline continued into, parked, if the paused
        # stage was this group's last; nothing, if nothing was left paused.)
        resumed = self.system_resume(project_id, group)
        return {
            "swapped": resumed,
            "paused_at_stage": paused_stage,
            "resumed": resumed,
        }

    def hot_scope_reload(self, project_id: str) -> dict[str, Any]:
        """Pause the running pipeline, rebuild the trace graph with current
        include/exclude patterns, then resume.

        Called when the user changes Exclude Tree or Include Patterns while
        a pipeline stage (typically Fast Catalogue) is running.  The flow:

        1. Pause the running stage (checkpoint + flush)
        2. Run Stage 1 (TraceBuilder) synchronously with current globs
           — Rebuilds trace_nodes.jsonl with the new file set
           — Fast: Rust parser, 5-30s even for large repos
        3. Resume the paused stage
           — Augmenter re-reads trace_nodes.jsonl (smaller list)
           — Incremental logic skips already-augmented items
           — Newly-excluded files are absent from the list

        Returns dict with reload details.
        """
        # Find which group is running
        with self._lock:
            active_group = None
            active_run = None
            for key, run in self._runs.items():
                if key[0] == project_id and run.is_active:
                    active_group = key[1]
                    active_run = run
                    break

        if not active_run or not active_group:
            logger.info("hot_scope_reload: no active pipeline for %s — patterns saved for next run", project_id)
            return {"reloaded": False, "reason": "not_running"}

        paused_stage = active_run.current_stage
        logger.info(
            "Hot scope reload for %s: pausing %s at stage %s, rebuilding trace graph",
            project_id, active_group, paused_stage,
        )

        # Step 1: Pause the running stage
        paused = self.system_pause(project_id, active_group)
        if not paused:
            return {"reloaded": False, "reason": "pause_failed"}

        # Step 2: Rebuild Stage 1 (structural trace) synchronously
        # This re-reads the current include/exclude globs from project config
        # and produces a new trace_nodes.jsonl with the updated file set.
        try:
            worker = WorkerFactory.create_worker(project_id, StageId.STRUCTURAL)
            from prep.services.build_orchestrator import BuildSlot, BuildType
            # Run the trace worker directly (not via BuildOrchestrator)
            # to keep it synchronous and fast.  BuildSlot requires project_id
            # and build_type; cancel_token auto-inits via default_factory and
            # workers read it via slot.cancel_token.is_cancelled() — leaving
            # it None would crash the worker.
            _inline_slot = BuildSlot(project_id=project_id, build_type=BuildType.TRACE)
            result = worker(_inline_slot, lambda msg, cur, tot: logger.info(
                "Hot scope rebuild: %s (%d/%d)", msg, cur, tot,
            ))
            new_nodes = result.get("nodes", 0)
            logger.info(
                "Hot scope reload: trace rebuilt with %d nodes (was processing %s)",
                new_nodes, paused_stage,
            )
        except Exception as e:
            logger.error("Hot scope reload: trace rebuild failed: %s — resuming with old data", e)
            # Resume anyway — better to continue with stale data than stay paused
            self.system_resume(project_id, active_group)
            return {"reloaded": False, "reason": f"rebuild_failed: {e}"}

        # Step 3: Resume the paused stage (or the group the pipeline
        # continued into, parked, if the paused stage was this group's last)
        resumed = self.system_resume(project_id, active_group)

        return {
            "reloaded": resumed,
            "paused_stage": paused_stage,
            "new_node_count": new_nodes,
            "group": active_group,
        }

    def run_all(self, project_id: str, force_from_start: bool = False) -> bool:
        """Run stages 1-15. True if any group started; see start_pipeline."""
        return self.start_pipeline(project_id, force_from_start=force_from_start).started

    def start_pipeline(
        self, project_id: str, force_from_start: bool = False,
    ) -> PipelineStart:
        """Run stages 1-15 from the first group that has work (the Run button).

        Groups that are up to date are passed over, so a stop after stage 10
        resumes at finalize instead of reporting nothing to do (Phase 145
        M1.5). The returned PipelineStart says why nothing started, for the
        API to report it as itself.
        """
        self._explicit_runs.add(project_id)
        result = self._continue_pipeline(
            project_id, PIPELINE_GROUP_ORDER,
            force_from_start=force_from_start, reason="explicit",
        )
        if not (result.started and result.group == "fast_sync"):
            # Only the fast_sync completion handler reads the flag.
            self._explicit_runs.discard(project_id)
        return result

    def _start_blocker(self, project_id: str) -> PipelineStart | None:
        """Why no group can start for this project right now, or None.

        An active or paused group owns the project's files (F-64), so the
        pipeline waits for it — or for Resume — instead of starting around it.
        Checked before each group so a blocked continuation never runs a
        starter's selfheal pre-flight against files another run owns.
        """
        from prep.services.auto_run import is_project_locked

        with self._lock:
            if project_id in self._rollback_fences:
                return PipelineStart("rollback", None, ROLLBACK_IN_PROGRESS_DETAIL)
            runs = [(key[1], run) for key, run in self._runs.items() if key[0] == project_id]
        # A PAUSED run whose stages all finished is done, not paused — the
        # same reconciliation status() applies. Outside our lock: it takes
        # the run's own lock via transition().
        for _group, run in runs:
            run.reconcile_if_settled()
        for group, run in runs:
            if run.is_active:
                return PipelineStart("running", group)
        for group, run in runs:
            if run.is_paused:
                return PipelineStart("paused", group)
        if is_project_locked(project_id):
            return PipelineStart("refused", detail="This project is archived.")
        return None

    def rebuild_blocker(self, project_id: str, group: str) -> PipelineStart | None:
        """Why a forced rebuild of ``group`` cannot start, or None.

        A forced Fast Sync or Deep rebuild clears the concept/antibody stores
        and build slots and drops the other groups' state machines
        (_wipe_rebuild_caches). Done over a live run, that deleted the run
        out from under its worker and started the rebuild beside it
        (2026-10-16, FINDING_pipeline-stops-at-group-boundaries §8), so an
        active run of any group refuses the rebuild before any of that work.

        A paused run is dropped instead (F-87b): the rebuild redoes its
        stages, so it is a stale card, not a claim on the files. The one
        exception is a paused fast_sync, which _start_group will not
        replace and a Deep rebuild does not redo (F-64) — cancel it to
        start over. A Deep rebuild discards a hydration snapshot of it
        (Phase 118 G3), so that one does not count.
        """
        blocker = self._start_blocker(project_id)
        if blocker is None or blocker.outcome == "refused":
            # The archived case is _check_project_active's to report.
            return None
        if blocker.outcome in ("running", "rollback"):
            return blocker
        with self._lock:
            fast = self._runs.get((project_id, "fast_sync"))
        if fast is not None and fast.is_paused and not (
            group == "deep_enrichment" and self._is_synthetic_paused(fast)
        ):
            return PipelineStart("paused", "fast_sync")
        return None

    def _rebuild_refused(self, project_id: str, group: str) -> bool:
        """Log and report a forced rebuild that rebuild_blocker refuses."""
        blocker = self.rebuild_blocker(project_id, group)
        if blocker is None:
            return False
        logger.warning(
            "[%s] Refusing forced %s rebuild — %s is %s",
            project_id, group, blocker.group, blocker.outcome,
        )
        pfl = self._get_file_logger(project_id)
        if pfl:
            pfl.decision("rebuild_refused", blocker.outcome, {
                "group": group,
                "blocking_group": blocker.group,
            })
        return True

    def _continue_pipeline(
        self,
        project_id: str,
        groups: Iterable[str],
        *,
        force_from_start: bool = False,
        reason: str = "chain",
        rebuild_attempt_id: str | None = None,
    ) -> PipelineStart:
        """Start the first of ``groups`` (in order) that has work.

        The one rule for crossing a group boundary (2026-10-16): a group
        with nothing to do hands on to the next one, and only a real blocker
        stops the pipeline before stage 15. Used by start_pipeline and by
        both completion handlers in _advance_pipeline; before this, three
        paths crossed boundaries with different rules and the pipeline
        stopped after stage 5 or 10 (FINDING_pipeline-stops-at-group-
        boundaries).
        """
        starters = {
            "fast_sync": self.run_fast_sync,
            "deep_enrichment": self.run_deep_enrichment,
            "finalize": self.run_finalize,
        }
        # A refusal recorded by an earlier, unrelated attempt must not be
        # read as this one's. The thread-local attempt ID distinguishes a
        # continuation from a fresh forced start over a paused old attempt.
        self._gate_refusals.pop(project_id, None)
        self._gate_refusal_codes.pop(project_id, None)
        previous_attempt = getattr(self._parking, "rebuild_attempt_id", None)
        self._parking.rebuild_attempt_id = rebuild_attempt_id
        last_group: str | None = None
        try:
            for group in groups:
                # A forced rebuild redoes a paused run's stages, so it drops that
                # run (F-87b) and refuses only a live one; a normal start waits
                # for Resume as well.
                blocker = (
                    self.rebuild_blocker(project_id, group) if force_from_start
                    else self._start_blocker(project_id)
                )
                if blocker is not None:
                    logger.info(
                        "[%s] Pipeline stops before %s: %s %s (reason=%s)",
                        project_id, group, blocker.group or "", blocker.outcome, reason,
                    )
                    return blocker
                if starters[group](project_id, force_from_start=force_from_start):
                    logger.info("[%s] Pipeline continues with %s (reason=%s)", project_id, group, reason)
                    return PipelineStart("started", group)
                refusal = self._gate_refusals.pop(project_id, None)
                refusal_code = self._gate_refusal_codes.pop(project_id, None)
                if refusal:
                    return PipelineStart(
                        "refused", group, refusal,
                        code=refusal_code or "MODEL_LOCALITY_BLOCKED",
                    )
                logger.info("[%s] %s has nothing to do — continuing", project_id, group)
                last_group = group
            blocker = self._start_blocker(project_id)
            return blocker or PipelineStart("up_to_date", last_group)
        finally:
            self._parking.rebuild_attempt_id = previous_attempt

    def _emit_pipeline_status(self, project_id: str) -> None:
        """Emit a pipeline_status SSE event for the given project.

        Used after state machine transitions that don't go through the
        build_orchestrator (e.g. PAUSING→PAUSED) and would otherwise be
        invisible to the frontend until the next poll.
        """
        try:
            from prep.core.events import get_event_bus
            bus = get_event_bus()
            bus.emit("pipeline_status", {
                "project_id": project_id,
                **self.status(project_id),
            })
        except Exception:
            logger.debug("Pipeline status SSE emit failed (non-fatal)", exc_info=True)

    def has_active_run(self, project_id: str) -> bool:
        """Check if a project has any active or paused pipeline runs.

        F-67: PAUSED runs are included because they still own the project's
        files and will resume.  Without this, a graceful shutdown during a
        paused pipeline writes a clean-shutdown marker, causing the startup
        auto-run to skip recovery and lose the paused run's progress.
        """
        with self._lock:
            return any(
                run.is_active or run.is_paused
                for key, run in self._runs.items()
                if key[0] == project_id
            )

    def status_version(self, project_id: str) -> tuple[Any, ...]:
        """A token that changes whenever one of the project's group runs moves.

        Phase 145 M1 follow-up P2: /pipeline/status caches its payload
        (``_cached_status`` in api/routers/pipeline.py) and tags each entry,
        and each in-flight build, with this token read before the build. A
        request whose token differs takes neither, so a snapshot read before a
        run started, advanced, settled or got a verdict is never served after
        it: the dashboard's completion refresh was served the pre-completion
        snapshot (SCORECARD_uat_m1_2026-10-18 D1/D5). It covers the run's
        state, index, timestamps, verdicts, journal run id and error. Progress
        inside a stage does not move it, so polls between transitions still
        hit the cache.

        The last transition's timestamp is part of it: RESUME clears
        finished_at, so pause-then-resume otherwise returns the token from
        before the pause, and a build that read the paused run would be
        served as fresh for the resumed one.

        Lock-free, since it runs on the event loop: a torn read of a run that
        is mid-transition costs one cache miss, never a stale hit, because
        started_at only moves forward. Never raises: if a run cannot be read
        the token is constant, which is the TTL-only cache of before.
        """
        try:
            runs = [(key[1], run) for key, run in list(self._runs.items()) if key[0] == project_id]
            return tuple(sorted(
                (
                    group,
                    run.state.value,
                    run.current_stage_index,
                    run.started_at,
                    run.finished_at,
                    run.history[-1].timestamp if run.history else None,
                    tuple(sorted(dict(run.stage_results).items())),
                    # Set after START, outside the lock (_start_group opens
                    # the journal row once the run is registered), and on a
                    # failure or stop; neither is a transition of its own.
                    run.journal_run_id,
                    run.error,
                )
                for group, run in runs
            ))
        except Exception:
            logger.debug("status_version failed for %s (non-fatal)", project_id, exc_info=True)
            return ("unversioned",)

    def status(self, project_id: str) -> dict[str, Any]:
        """Get pipeline status for a project."""
        from .stages import FINALIZE_STAGES
        finalize_stage_values = {s.value for s in FINALIZE_STAGES}

        with self._lock:
            fast_run = self._runs.get((project_id, "fast_sync"))
            deep_run = self._runs.get((project_id, "deep_enrichment"))
            fin_run = self._runs.get((project_id, "finalize"))

        # Reconcile PAUSED-but-actually-done runs before callers read phase.
        # Done outside our _lock — reconcile_if_settled() takes the run's own
        # lock via transition(). Mirrors the same call in the queue endpoint so
        # both views converge on COMPLETED for settled runs.
        for run in (fast_run, deep_run, fin_run):
            if run is not None:
                run.reconcile_if_settled()

        with self._lock:

            # Phase 105a (C1): Expose solo finalize-stage runs through the
            # `finalize` slot so existing downstream consumers (useEnrichment.ts,
            # SSE pipeline_status events, the Graph Enrichment panel) pick them
            # up unchanged.  run_single_stage() registers runs under the stage
            # value as the group key — e.g. (pid, "atlas") — so they are
            # invisible to the three hardcoded lookups above.
            #
            # Strategy: if the traditional `finalize` group is absent (or
            # inactive), scan all _runs keys for this project that match a
            # finalize-stage value and pick the first active/paused one.
            # Prefer the traditional group run when both coexist (should not
            # happen, but defensive).
            solo_runs: list[Any] = []
            if not (fin_run and (fin_run.is_active or fin_run.is_paused)):
                for (pid, group), run in self._runs.items():
                    if pid == project_id and group in finalize_stage_values:
                        solo_runs.append(run)
                # Use the first active solo run, falling back to paused, then any.
                active_solo = next((r for r in solo_runs if r.is_active), None)
                paused_solo = next((r for r in solo_runs if r.is_paused), None)
                if active_solo or paused_solo:
                    fin_run = active_solo or paused_solo

        # Phase 145 M1 (U1): once both have ended, a finalize stage's verdict
        # is the newest finished run's, the group run's or a solo
        # Regenerate's. An active or paused solo run took the slot above
        # (A6), so this only ever overlays onto the group run.
        finalize_view = fin_run.to_dict() if fin_run else None
        if finalize_view is not None and finalize_view.get("group") == "finalize" and solo_runs:
            finalize_view = _overlay_newer_solo_verdicts(
                finalize_view, [r.to_dict() for r in solo_runs],
            )

        # F-41: walk the 15 stages via lock-free snapshots instead of
        # ``BuildOrchestrator.status()``.  The previous implementation
        # acquired ``BuildOrchestrator._lock`` 15 separate times in this
        # loop — and while each acquisition is individually fast, ANY
        # one of them could block while a worker thread held the lock
        # for a state transition.  With the dashboard polling
        # ``/pipeline/status`` every few seconds AND multiple groups
        # running concurrently, contention was essentially guaranteed,
        # leading to /pipeline/status timeouts and (eventually) full
        # daemon wedge as the status executor pool filled with awaiting
        # callers.
        #
        # ``snapshot()`` does not create slots, so for stages that have
        # never run we synthesize a minimal IDLE entry — equivalent to
        # what ``status()`` would have produced via _get_or_create_slot.
        stage_statuses = {}
        for stage_id in list(StageId):
            bt = STAGE_BUILD_TYPE[stage_id]
            slot = self._orchestrator.snapshot(project_id, bt)
            if slot is None:
                stage_statuses[stage_id.value] = {
                    "project_id": project_id,
                    "build_type": bt.value,
                    "phase": "idle",
                    "started_at": None,
                    "finished_at": None,
                    "error": None,
                    "duration_seconds": None,
                }
            else:
                stage_statuses[stage_id.value] = slot.to_dict()

        # Pick the run_id of the currently-active group so consumers
        # (dashboard, CLI, smoke harness) can bind to a single identifier
        # without having to probe each group's journal_run_id individually.
        active_run_id: Optional[str] = None
        for run in (fast_run, deep_run, fin_run):
            if run is not None and run.is_active and getattr(run, "journal_run_id", None):
                active_run_id = run.journal_run_id
                break

        return {
            "run_id": active_run_id,
            "fast_sync": fast_run.to_dict() if fast_run else None,
            "deep_enrichment": deep_run.to_dict() if deep_run else None,
            "finalize": finalize_view,
            "stages": stage_statuses,
            "any_running": (
                (fast_run.is_active if fast_run else False) or
                (deep_run.is_active if deep_run else False) or
                (fin_run.is_active if fin_run else False)
            ),
            "run_mode": "incremental" if project_id in self._incremental_runs else None,
            # Phase 72 Stage 4: Include stage snapshots for lock-free status reads.
            # Combines snapshots from all group runs (fast_sync + deep_enrichment +
            # finalize + any solo finalize-stage runs).
            "stage_snapshots": {
                **({k: v.to_dict() for k, v in fast_run.get_stage_snapshots().items()} if fast_run else {}),
                **({k: v.to_dict() for k, v in deep_run.get_stage_snapshots().items()} if deep_run else {}),
                **({k: v.to_dict() for k, v in fin_run.get_stage_snapshots().items()} if fin_run else {}),
                # Merge snapshots from all solo runs so stage_snapshots["atlas"] etc.
                # are always populated regardless of which finalize variant is in fin_run.
                **({k: v.to_dict() for r in solo_runs for k, v in r.get_stage_snapshots().items()}),
            },
            **self._get_branch_info(project_id),
        }

    def record_stage_restored(self, project_id: str, stage: StageId) -> bool:
        """Record that the Recover panel restored ``stage`` from a snapshot.

        Phase 145 M1 (review): ``POST /pipeline/stages/{id}/restore`` only
        copies the stage's files, and rows resolve from the stage's verdict
        before its files (REFERENCE §7.1). A failed stage kept rendering
        'error' over the restored output, and kept offering Recover, until
        its group ran again; after a restart the journal served the same
        failure. The stage's verdict becomes ``"restored_from_backup"``
        (REFERENCE §1.1), which the dashboard renders complete:

        - in each ended in-memory run that covers it: the group's slot and,
          for a finalize stage, its solo Regenerate run (keyed by the stage
          id), so ``status()``'s overlay agrees whichever finished last;
        - in the latest journal row of each of those keys, if that row
          finished and its key holds no active or paused run: the rows
          ``last_runs`` serves.

        An active or paused run is left alone; it decides the stage itself.
        Emits ``pipeline_status`` when an in-memory run changed. Returns
        whether any verdict was written. Journal errors are non-fatal.
        """
        from .stages import ENRICH_STAGES, FAST_SYNC_STAGES, FINALIZE_STAGES

        if stage in FAST_SYNC_STAGES:
            keys = ["fast_sync"]
        elif stage in ENRICH_STAGES:
            keys = ["deep_enrichment"]
        elif stage in FINALIZE_STAGES:
            keys = ["finalize", stage.value]
        else:
            return False
        with self._lock:
            runs = {key: self._runs.get((project_id, key)) for key in keys}

        live_changed = False
        for run in runs.values():
            if run is not None and run.record_restored_from_backup(stage.value):
                live_changed = True

        journal_changed = False
        try:
            from prep.services.pipeline_journal import journal

            for key, run in runs.items():
                if run is not None and not run.is_terminal:
                    continue
                entry = journal.get_latest_run(project_id, key)
                if entry is None or entry.status not in ("completed", "failed", "cancelled"):
                    continue
                journal.stage_restored(entry.run_id, stage.value)
                journal_changed = True
        except Exception:
            logger.debug(
                "Journal restore write failed for %s/%s (non-fatal)",
                project_id, stage.value, exc_info=True,
            )

        if live_changed:
            self._emit_pipeline_status(project_id)
        return live_changed or journal_changed

    def cancel_fast_sync(self, project_id: str) -> bool:
        """Cancel the Fast Sync group."""
        return self._cancel_group(project_id, "fast_sync")

    def _get_branch_info(self, project_id: str) -> dict[str, Any]:
        """Get branch-aware backup info for a project (Phase 60B).

        Returns keys to merge into the pipeline status dict:
        - ``branch``: current Git branch (or None if not a Git repo)
        - ``branch_snapshots``: list of available branch snapshots
        - ``branch_state``: last-known branch state from disk

        Results are cached for 30s to avoid spawning ``git rev-parse``
        on every SSE event during an active pipeline run.
        """
        # Check cache (keyed by project_id, 30s TTL)
        cache_key = f"_branch_cache_{project_id}"
        cached = getattr(self, cache_key, None)
        if cached:
            ts, data = cached
            if time.time() - ts < 30:
                return data

        try:
            from datetime import datetime

            from prep.core.project_registry import project_index_dir
            from prep.services.branch_backup_manager import (
                detect_current_branch,
                list_snapshots,
                read_branch_state,
            )
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))

            current_branch = detect_current_branch(project.path)
            snapshots = list_snapshots(idx_dir)
            state = read_branch_state(idx_dir)

            # Only include transition_from if the switch was recent (< 5 min)
            # to avoid the "Restored" badge showing permanently in the UI.
            if state and state.get("transition_from") and state.get("switched_at"):
                try:
                    switched = datetime.fromisoformat(state["switched_at"])
                    age_s = (datetime.now(UTC) - switched).total_seconds()
                    if age_s > 300:  # 5 minutes
                        state = {k: v for k, v in state.items() if k != "transition_from"}
                except Exception:
                    pass

            result = {
                "branch": current_branch,
                "branch_snapshots": snapshots,
                "branch_state": state if state else None,
            }
            setattr(self, cache_key, (time.time(), result))
            return result
        except Exception:
            logger.debug(
                "Branch info unavailable for %s",
                project_id, exc_info=True,
            )
            return {"branch": None, "branch_snapshots": [], "branch_state": None}

    def cancel_deep_enrichment(self, project_id: str) -> bool:
        """Cancel the Deep Enrichment group."""
        return self._cancel_group(project_id, "deep_enrichment")

    def cancel_finalize(self, project_id: str) -> bool:
        """Cancel the Finalize group."""
        return self._cancel_group(project_id, "finalize")

    def cancel_live_runs(
        self, project_id: str, *, revert: bool = True,
        rebuild_attempt_id: str | None = None,
    ) -> bool:
        """Cancel the project's active or paused runs, whichever groups hold
        them (a solo finalize stage's too). True when one was cancelled.
        ``revert=False`` is an infrastructure cancel: no F-84 revert.

        Integration review BACK-1: Stop rebuild and the forced full reset
        cancelled fast_sync, then deep enrichment, then finalize. After a
        restart mid-Rebuild-All only a later group has a run, and fast_sync's
        cancel, finding none, reverted the rebuild and dropped that run with
        its worker still running. Active runs go first, so a rebuild's live
        run is stopped by its own cancel, whose revert retires the paused
        rest (hydration can bring back more than one paused group). The
        order is not what guards the overlay: the revert tells every running
        run's worker to stop before it copies (_cancel_running_runs_for_revert).
        With no live run, a rebuild nothing runs for is still reverted, as
        the old chain's no-run cancels did.
        """
        with self._lock:
            live = [
                (key[1], run) for key, run in self._runs.items()
                if key[0] == project_id and (run.is_active or run.is_paused)
            ]
            if rebuild_attempt_id is not None and any(
                run.rebuild_attempt_id != rebuild_attempt_id for _group, run in live
            ):
                raise RuntimeError(
                    "Rollback refused: a live run has unknown or different attempt ownership"
                )
        if not live:
            if revert:
                self._revert_runless_rebuild(project_id)
            return False
        live.sort(key=lambda entry: not entry[1].is_active)
        cancelled = False
        for group, _run in live:
            cancelled = self._cancel_group(
                project_id, group, revert=revert,
                rebuild_attempt_id=rebuild_attempt_id,
            ) or cancelled
        return cancelled

    def cancel_archeology(self, project_id: str) -> bool:
        """Cancel a running archeology build (Plan 2026-09-08, addendum D2).

        Archeology is a separate build path, not one of the 15-stage pipeline
        groups, so it does not go through ``_cancel_group``.  Instead it
        cancels the ``ARCHEOLOGY`` build slot directly via the build
        orchestrator.  The archeology workers check the cancel token between
        requests (addendum A6) and flush partial results to
        ``trace_subsystem_blueprints.jsonl`` before stopping.
        """
        from prep.services.build_orchestrator import BuildType

        return self._orchestrator.cancel(project_id, BuildType.ARCHEOLOGY)

    def pause_fast_sync(self, project_id: str) -> bool:
        """Pause the Fast Sync group.  The current stage flushes partial
        results and stops.  Resume with ``resume_paused()``."""
        return self._pause_group(project_id, "fast_sync")

    def pause_deep_enrichment(self, project_id: str) -> bool:
        """Pause the Deep Enrichment group."""
        return self._pause_group(project_id, "deep_enrichment")

    def pause_finalize(self, project_id: str) -> bool:
        """Pause the Finalize group."""
        return self._pause_group(project_id, "finalize")

    def pause_outcome(self, project_id: str, group: str) -> dict[str, Any]:
        """What a pause of ``group`` that returned True left behind.

        Phase 145 P1 review: when the flush finished the run's last stage the
        run settles COMPLETED (``_pause_group``), and inside a rebuild the
        next group starts parked instead; the pause route reports that, so
        the dashboard does not mark ``group`` paused over a finished run.
        ``paused_group`` is the project's paused group, if any.

        ``paused`` is True only while ``group``'s run is PAUSED: another
        actor can move it between ``_pause_group``'s return and this read
        (a cancel, a Resume from another tab), and the run can be dropped.
        Before, anything but COMPLETED read as paused, and the dashboard set
        its paused flag over a cancelled or running run (P1 review).
        """
        with self._lock:
            runs = {key[1]: run for key, run in self._runs.items() if key[0] == project_id}
        run = runs.get(group)
        phase = run.state.value if run is not None else None
        paused_group = next(
            (g for g in (group, *PIPELINE_GROUP_ORDER) if g in runs and runs[g].is_paused),
            None,
        )
        return {
            "paused": phase == PipelineState.PAUSED.value,
            "phase": phase,
            "paused_group": paused_group,
        }

    def system_pause(self, project_id: str, group: str) -> bool:
        """Pause ``group`` for a change its stages read, to be resumed with
        ``system_resume`` once the change is in.

        The daemon's own pause-then-resume: ``swap_model`` and the LLM mode
        switch change the LLM config, ``hot_scope_reload`` the trace scope.
        It lands like a user's Pause, except when the flush finished the
        group's last stage: a user's Pause then ends the pipeline there, and
        this one continues it into the next group, parked at its first stage
        until ``system_resume`` (Phase 145 P1 follow-up; ROADMAP §9).
        """
        return self._pause_group(project_id, group, resuming=True)

    def system_resume(self, project_id: str, group: str) -> bool:
        """Resume what ``system_pause(project_id, group)`` left paused:
        ``group``'s run, or, when the pause flush finished ``group``'s last
        stage, the run the pipeline continued into, parked at its first
        stage. False, resuming nothing, when that pause left nothing paused
        (the pipeline had nothing left to run, or stopped before a group
        another actor holds), when the run it left is no longer the
        registered run of its group, PAUSED by that pause (it was resumed,
        cancelled or dropped since, or paused again), or when the resume
        was refused.

        Only the pause's own record counts (P1 follow-up review): another
        group of the project can be paused as well, since hydration brings
        back every group with partial state on disk, and resuming the
        project's first paused group started a run nobody had resumed.
        """
        with self._lock:
            run = self._system_paused.pop((project_id, group), None)
            if (
                run is None
                or self._runs.get((project_id, run.group)) is not run
                or not run.is_paused
            ):
                return False
        return self.resume_paused(project_id, run.group)

    def resume_paused(self, project_id: str, group: str) -> bool:
        """Resume a paused pipeline group from the stage it was paused at.

        Transitions the existing PAUSED state machine to RUNNING via
        Event.RESUME, preserving stage_results and progress.  The
        resumed stage's worker will skip already-processed items
        (incremental).
        """
        # Resume does not pass through _start_group, so it needs its own
        # gate. swap_model() pauses and resumes precisely so workers pick up
        # a changed LLM config, which would otherwise move a restricted
        # project onto a cloud model mid-run.
        if group != "fast_sync" and self._locality_gate_blocks(project_id, group):
            return False
        if group != "fast_sync" and self._budget_blocks_start(project_id, group):
            return False

        with self._lock:
            if project_id in self._rollback_fences:
                logger.info("[%s] Refusing resume of %s: a rebuild rollback is in progress",
                            project_id, group)
                return False
            key = (project_id, group)
            run = self._runs.get(key)
            if not run or not (run.is_paused or (run.is_queued and run.queued_by_hold)):
                return False
            if run.current_stage:
                hold = pipeline_scheduler.hold_refusal(
                    project_id, self._stage_endpoints(
                        run, StageId(run.current_stage),
                        self._resolve_node_for_stage(project_id, StageId(run.current_stage)),
                    ),
                )
                if hold is not None:
                    logger.info(
                        "Resume refused for %s/%s: %s hold on %s remains",
                        project_id, group, hold.reason, hold.endpoint_id,
                    )
                    return False

            # A hold can leave a run QUEUED before a worker starts. An explicit
            # Resume releases that held queue entry only after the hold clears.
            if run.is_queued:
                pipeline_scheduler.release_queued_stage(
                    project_id, StageId(run.current_stage),
                    self._resolve_node_for_stage(project_id, StageId(run.current_stage)),
                )
                event = Event.CAPACITY_AVAILABLE
            else:
                event = Event.RESUME
            if run.rebuild is None:
                run.rebuild = self._rebuild_barrier_up(project_id)
            if not run.transition(event):
                logger.warning(
                    "Resume transition rejected for %s/%s (state=%s)",
                    project_id, group, run.state.value,
                )
                return False
            if event == Event.RESUME and run.journal_run_id:
                try:
                    from prep.services.pipeline_journal import journal
                    journal.run_resumed(run.journal_run_id)
                except Exception:
                    logger.debug("Journal resume write failed", exc_info=True)

        # A successful hold retry has left the pause; later stages wipe normally.
        run.hold_retry_pending = run.pause_origin == "soft_hold"
        run.pause_origin = None
        run.pause_info = {}
        run.queued_by_hold = False
        # User chose to resume — clear the pause-intent marker so a
        # subsequent restart does not re-pause this run.
        try:
            RecoveryManager.clear_user_pause_marker(project_id, group)
        except Exception:
            logger.debug("User pause marker clear failed", exc_info=True)

        # 2026-05-17 regression fix: do NOT forge a reset_barrier on
        # resume. The previous code wrote one so the UI would render
        # "Rebuilding [scope]" — but resume is incremental continuation
        # of paused work, not a rebuild. Users who restart the daemon
        # then see "Rebuilding All" with no idea why (they never clicked
        # rebuild). The auto-clear sentence in the original comment was
        # also misleading: maybe_clear_scoped_barrier only clears when
        # the resumed group's boundary stage completes, so an
        # interrupted resume left the false-rebuild label stuck on.
        # If the user really did force-rebuild before the pause, the
        # original barrier they wrote still exists and we never touched
        # it. Resume just continues; the dashboard's normal stage
        # progress UI is sufficient signal.

        logger.info(
            "Resuming paused run %s/%s from stage %d (%s)",
            project_id, group,
            run.current_stage_index,
            run.current_stage or "?",
        )

        # Phase 145 M1 (review): a run hydrated at startup has no journal
        # row, so none of its verdicts reached the journal and, after a
        # later restart, last_runs served the group's previous row (often a
        # failure over stages this run completed).
        if run.journal_run_id is None:
            self._open_journal_for_resumed_run(run)

        # Re-start the current stage — worker will skip already-done items
        try:
            self._advance_pipeline(run)
        except Exception as exc:
            if run.current_stage:
                self._fail_run(run, StageId(run.current_stage), f"Failed to resume stage: {exc}")
            logger.exception("Pipeline %s/%s failed to resume", project_id, group)
            return False
        return True

    def _open_journal_for_resumed_run(self, run: PipelineGroupStateMachine) -> None:
        """Open a journal row for a resumed run that has none.

        Only a run hydrated at startup (``hydrate_paused_runs_from_disk``)
        reaches Resume without one. Like ``_start_group``'s resume branch,
        the row records the verdicts of the stages before the current one;
        once ``journal_run_id`` is set the usual helpers journal the rest,
        and ``_advance_pipeline`` journals the current stage's start.
        Non-fatal.
        """
        try:
            from prep.services.pipeline_journal import journal

            run_id = journal.start_run(run.project_id, run.group, list(run.stages))
            run.journal_run_id = run_id
            self._record_attempt_run(run)
            writers = {
                "completed": journal.stage_completed,
                "skipped": journal.stage_skipped,
                "restored_from_backup": journal.stage_restored,
            }
            for stage_val in run.stages[:run.current_stage_index]:
                write = writers.get(run.stage_results.get(stage_val, ""))
                if write is not None:
                    write(run_id, stage_val)
        except Exception:
            logger.debug(
                "Journal open for resumed %s/%s failed (non-fatal)",
                run.project_id, run.group, exc_info=True,
            )

    def force_reset_stale_runs(self, project_id: str, max_age_seconds: float = 600) -> list[str]:
        """Force-reset pipeline runs whose current stage worker has crashed.

        Returns list of groups that were reset.  This is a recovery mechanism
        for when a worker finishes but the _on_build_transition callback
        doesn't fire (e.g. due to a crash or race condition).

        IMPORTANT: Only resets if the build slot for the current stage is
        IDLE (worker finished/crashed but callback never fired).  If the
        build slot is actively RUNNING, the pipeline is NOT stuck — the
        worker is just slow.  A 10-hour augmentation pass is normal for
        large repos.
        """
        import time as _time
        reset_groups: list[str] = []
        with self._lock:
            for key, run in list(self._runs.items()):
                if key[0] != project_id:
                    continue
                if not run.is_active:
                    continue

                # Check the ACTUAL build slot for the current stage.
                # If the slot is actively running, the pipeline is NOT stuck.
                current_str = run.current_stage
                if current_str:
                    try:
                        current_stage = StageId(current_str)
                        bt = STAGE_BUILD_TYPE[current_stage]
                        slot = self._orchestrator.status(project_id, bt)
                        if slot.phase in (BuildPhase.RUNNING, BuildPhase.QUEUED):
                            # Worker is actively running — not stuck
                            continue
                    except Exception:
                        pass

                # Build slot is idle/completed/failed but SM thinks we're
                # still running → callback was lost.  Check age.
                elapsed = _time.time() - (run.started_at or 0)
                if elapsed > max_age_seconds:
                    group = key[1]
                    stage = current_str or "?"
                    logger.warning(
                        "Force-resetting stale pipeline %s/%s (stuck at stage %s, "
                        "build slot idle for %.0fs)",
                        project_id, group, stage, elapsed,
                    )
                    # Transition to FAILED so it's a clean terminal state
                    run.transition(Event.STAGE_FAILED,
                                   detail=f"Force-reset: worker crashed (slot idle for {int(elapsed)}s)")
                    if current_stage:
                        self._journal_stage_failed(run, current_stage, run.error or "Force-reset")
                    self._stop_heartbeat_timer(run)
                    self._release_group_models_via_sm(run)
                    self._finalize_run_metadata(run, "failed")
                    reset_groups.append(group)
        if reset_groups:
            # A run reset as failed ends its forced work (BACK-2).
            self._drop_leftover_rebuild_flag(project_id)
        return reset_groups

    def wait_for_rollback_fence(self, project_id: str, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for a rebuild rollback or discard
        holding the project's fence to finish. True when none holds it."""
        deadline = time.monotonic() + timeout
        while self.rollback_in_progress(project_id):
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)
        return True

    def clear_project(self, project_id: str, *, fence_wait: float = 60.0) -> None:
        """Remove all pipeline state for a project.

        A reset admitted while a rebuild rollback restores files waits for
        it (bounded by ``fence_wait``) and then proceeds; one that outlasts
        the wait raises RebuildRollbackInProgress before touching anything
        (review round 3, finding 4)."""
        if not self.wait_for_rollback_fence(project_id, fence_wait):
            raise RebuildRollbackInProgress(
                "A rebuild rollback is in progress for this project; reset it once it has finished",
            )
        # Phase 89 WS4: Cancel running builds before clearing state.
        # This ensures scheduler locks are released (via WS2 cancel fix).
        # Infrastructure-initiated cancel (project teardown), NOT user_action.
        # The UI's repeat-click heuristic only counts cancels that arrive
        # via the HTTP cancel endpoint with reason="user_action".
        #
        # And never through the F-84 revert (integration review BACK-2): the
        # resets that call this wipe the outputs themselves, and a scoped
        # one keeps stages 1-5 or 1-10, which the revert overlaid with the
        # backup's older copies. Every live run is cancelled, finalize's and
        # a solo stage's too, so none is dropped below with its worker on.
        self.cancel_live_runs(project_id, revert=False)
        with self._lock:
            keys = [k for k in self._runs if k[0] == project_id]
            for k in keys:
                del self._runs[k]
        # No run is left for the rebuild flag to belong to.
        self._force_from_start_runs.discard(project_id)
        # Nor for a rebuild attempt: the reset rewrites the outputs it owns
        # (review round 2, finding 4).
        try:
            self.retire_rebuild_attempt(project_id)
        except Exception:
            logger.exception("Retiring the rebuild attempt of %s failed", project_id)
        from prep.services.build_orchestrator import STAGE_BUILD_TYPES
        self._orchestrator.clear_project(project_id, build_types=STAGE_BUILD_TYPES)
        # Clear cached file logger so it doesn't reference stale paths
        self._file_loggers.pop(project_id, None)

    # ── Coverage Gap Detection ─────────────────────────────────


    @staticmethod
    def check_coverage_gap(project_id: str, include_paths: bool = False) -> dict[str, Any]:
        """Delegates to ResumeStrategy.check_coverage_gap."""
        return ResumeStrategy.check_coverage_gap(project_id, include_paths)
    def _maybe_retrigger_for_coverage(
        self, project_id: str, group: str, pfl: Any = None,
    ) -> None:
        """Delegates to ResumeStrategy.maybe_retrigger_for_coverage."""
        def _is_active(pid):
            with self._lock:
                return any(
                    run.is_active or run.is_paused or run.is_queued
                    for key, run in self._runs.items()
                    if key[0] == pid
                )

        ResumeStrategy.maybe_retrigger_for_coverage(
            project_id,
            run_fast_sync_fn=self.run_fast_sync,
            is_any_active_fn=_is_active,
            pfl=pfl,
        )
    def _resolve_node_for_stage(
        self, project_id: str, stage: StageId,
    ) -> str | None:
        """Resolve which compute node handles this stage's model.

        Walks the chain:  stage → model slot → endpoint → provider + model → node_id.
        Returns None for non-LLM stages (Rust, Embedding).
        """
        slot_name = STAGE_MODEL_SLOT.get(stage)
        if not slot_name:
            return None  # Rust / Embedding — no LLM node

        try:
            from prep.services.settings_store import settings
            llm_config = settings.get("llm_config") or {}
        except Exception:
            return None

        # Read the slot config (e.g. llm_config["small_model"])
        slot_key = f"{slot_name}_model"
        slot_config = llm_config.get(slot_key, {})
        endpoint_id = slot_config.get("endpoint_id")
        model = slot_config.get("model", "")

        if not endpoint_id:
            return None  # No endpoint configured — fall back to default node

        # Find the provider for this endpoint
        provider = "ollama"
        for ep in llm_config.get("saved_endpoints", []):
            if ep.get("id") == endpoint_id:
                provider = ep.get("provider", "ollama")
                break

        return pipeline_scheduler.resolve_node_for_model(provider, model, endpoint_id)

    def _resolve_model_for_stage(
        self, project_id: str, stage: StageId,
    ) -> tuple[str | None, str | None]:
        """Return (provider, model) for a stage's configured LLM.

        Used by Phase 91 swarm window to check if the model supports swarm.
        """
        slot_name = STAGE_MODEL_SLOT.get(stage)
        if not slot_name:
            return None, None
        try:
            from prep.services.settings_store import settings
            llm_config = settings.get("llm_config") or {}
        except Exception:
            return None, None
        slot_key = f"{slot_name}_model"
        slot_config = llm_config.get(slot_key, {})
        model = slot_config.get("model", "")
        endpoint_id = slot_config.get("endpoint_id")
        if not endpoint_id:
            return None, None
        provider = "ollama"
        for ep in llm_config.get("saved_endpoints", []):
            if ep.get("id") == endpoint_id:
                provider = ep.get("provider", "ollama")
                break
        return provider, model

    def _is_cloud_node(self, node_id: str | None) -> bool:
        """Check if a node ID refers to a cloud compute node."""
        return node_id is not None and node_id.startswith("cloud:")

    # ── Internal ───────────────────────────────────────────────

    def _selfheal_group(
        self, project_id: str, stages: list, force_from_start: bool = False,
    ) -> dict:
        """Pre-flight selfheal: resurrect missing stage data from backups."""
        pfl = self._get_file_logger(project_id)
        return RecoveryManager.selfheal_group(
            project_id, stages,
            force_from_start=force_from_start,
            pfl=pfl,
        )

    def _detect_resume_point(
        self,
        project_id: str,
        stages: list[StageId],
        skip_mtime_cascade: bool = False,
    ) -> int:
        """Delegates to ResumeStrategy.detect_resume_point."""
        return ResumeStrategy.detect_resume_point(
            project_id, stages, skip_mtime_cascade,
            pfl_fn=self._get_file_logger,
        )

    def _has_stub_extrapolation_risk(
        self,
        project_id: str,
        stages: list[StageId],
        resume_index: int,
    ) -> bool:
        """True if any stage at/past the resume point could be stub-resurrected
        from orphan on-disk data — the exact condition selfheal's orphan rule
        acts on (recovery.py): the stage has a dedicated, non-shared output
        file that exists on disk (>1 KiB) but no provenance manifest.

        This is the downstream-partial guard's real concern.  Stages that
        share their output file with an earlier stage
        (``SHARED_OUTPUT_STAGES``) or declare no data output (rules,
        concepts, audit, antibodies) can never be stub-resurrected from
        orphan data, so their incompleteness carries no
        stub-extrapolation risk.

        Conservative on error: returns True (keep the guard engaged).
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
            store = ManifestStore(idx_dir)

            for stage in stages[resume_index:]:
                if store.provenance_exists(stage):
                    continue
                if stage in SHARED_OUTPUT_STAGES:
                    continue
                output_file = STAGE_OUTPUT_FILE.get(stage)
                if not output_file:
                    continue
                data_path = idx_dir / output_file
                if data_path.is_file() and data_path.stat().st_size > 1024:
                    logger.info(
                        "[%s] Stub-extrapolation risk: stage %s has orphan "
                        "output %s (%d bytes) but no provenance manifest",
                        project_id, stage.value, output_file,
                        data_path.stat().st_size,
                    )
                    return True
            return False
        except Exception:
            logger.debug(
                "Stub-extrapolation risk check failed for %s — "
                "conservatively treating as risky",
                project_id, exc_info=True,
            )
            return True
    @staticmethod
    def _is_fast_sync_auto(project_id: str) -> bool:
        """Whether file changes auto-trigger fast sync.

        Auto-run (config.auto_rebuild.enabled) is the single authority;
        see prep.services.auto_run. Read by the watcher's debounce-fire
        trigger and coverage-check backstop.
        """
        from prep.services.auto_run import is_auto_run_enabled

        return is_auto_run_enabled(project_id)

    @staticmethod
    def _is_deep_enrichment_auto(project_id: str) -> bool:
        """Whether deep enrichment auto-chains after fast sync (auto-run)."""
        from prep.services.auto_run import is_auto_run_enabled

        return is_auto_run_enabled(project_id)

    @staticmethod
    def _finalize_has_incremental_work(project_id: str) -> bool:
        """True if the current changeset has added/modified files that the
        Finalize stages should reprocess even when all 5 finalize manifests
        already look complete.

        Phase 145 (2026-06-15): mirrors the Phase 89 incremental escape hatch
        that ``run_deep_enrichment`` has (orchestrator.py:956). ``is_incremental``
        is already consumed by ``run_deep_enrichment`` before the deep→finalize
        chain fires, so the durable signal here is the changeset itself.
        Loop-safe: the changeset only refreshes on the next structural run, and
        finalize is only triggered by a deep completion (or explicit request),
        so this cannot self-trigger; finalize workers are idempotent via
        ``should_process``.

        2026-10-17: a changeset a full finalize run already processed is not
        work. Nothing recorded that before, so once Run could reach finalize
        (357f9123) every Run re-ran all five finalize stages, LLM calls
        included, for the same changes.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline.changeset import read_changeset
            from prep.services.project_helpers import require_project

            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
            cs = read_changeset(idx_dir)
            if not (cs and (cs.added or cs.modified)):
                return False
            return cs.run_id != _read_finalize_consumed_changeset(idx_dir)
        except Exception:
            return False

    @staticmethod
    def _record_finalize_consumed_changeset(project_id: str) -> None:
        """Mark the current changeset as processed by a full finalize run."""
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline.changeset import read_changeset
            from prep.services.project_helpers import require_project

            idx_dir = Path(project_index_dir(require_project(project_id)))
            cs = read_changeset(idx_dir)
            if cs is None or not cs.run_id:
                return
            path = idx_dir / _FINALIZE_CONSUMED_FILENAME
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"changeset_run_id": cs.run_id}), encoding="utf-8")
            tmp.replace(path)
        except Exception:
            logger.debug(
                "Recording finalize's consumed changeset failed for %s (non-fatal)",
                project_id, exc_info=True,
            )

    @staticmethod
    def _record_rebuild_wiped(project_id: str, keys: tuple[str, ...]) -> None:
        """Stamp ``keys`` (groups, or ``<group>.<stage>``) as wiped now in the
        rebuild wipe marker.

        Merges into the existing marker; a garbled one is replaced.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            idx_dir = Path(project_index_dir(require_project(project_id)))
            marker: dict[str, float] = read_rebuild_wiped_at(idx_dir)
            now = time.time()
            for key in keys:
                marker[key] = now
            path = idx_dir / REBUILD_WIPED_AT_FILENAME
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(marker), encoding="utf-8")
            tmp.replace(path)
        except Exception:
            logger.debug(
                "Recording the rebuild wipe failed for %s (non-fatal)",
                project_id, exc_info=True,
            )

    @staticmethod
    def _is_finalize_auto(project_id: str) -> bool:
        """Whether finalize auto-chains after deep enrichment (auto-run)."""
        from prep.services.auto_run import is_auto_run_enabled

        return is_auto_run_enabled(project_id)

    def _budget_blocks_start(self, project_id: str, group: str) -> bool:
        """Return True if enterprise admin_policy monthly/project budget blocks start."""
        try:
            from pathlib import Path
            from prep.core.budget_enforcement import check_budget
            from prep.services.project_helpers import require_project

            proj = require_project(project_id)
            proj_path = getattr(proj, "path", None)
            if not proj_path:
                return False
            status = check_budget(project_id=project_id, project_root=Path(proj_path))
            if not status.allowed:
                reason = f"Refusing {group}: {status.reason or 'budget policy limit exceeded'}"
                logger.warning(
                    "[%s] Blocking %s start due to budget policy: %s",
                    project_id, group, status.reason,
                )
                self._gate_refusals[project_id] = reason
                self._gate_refusal_codes[project_id] = "BUDGET_EXCEEDED"
                return True
        except Exception:
            pass
        return False

    def _start_group(
        self, project_id: str, group: str, stages: list[StageId],
        chain_deep: bool = False, resume_from: int = 0, *, rebuild: bool = False,
    ) -> bool:
        """Start a group of stages sequentially.

        Returns False if this group OR any other group for the same
        project is already active — groups share files and must not
        run concurrently.

        Uses ``PipelineGroupStateMachine`` with ``ActiveProjectGuard``
        to enforce activity checks and formal state transitions.

        ``rebuild`` marks a forced start (force_from_start): the project
        gets the rebuild flag (``_force_from_start_runs``) as the run
        registers, and a refused start gets none.
        """
        # Choke point for the locality gate. run_deep_enrichment and
        # run_finalize check earlier so they refuse before any setup work,
        # but every other entry reaches a model only through here --
        # run_single_stage (a finalize stage under its own group identity)
        # and run_deepening_only both bypass those two methods. fast_sync is
        # exempt by design: its LLM stages are profile-gated off for
        # system_config scopes and embedding runs locally, so a restricted
        # project can still index and embed its tree.
        if group != "fast_sync" and self._locality_gate_blocks(project_id, group):
            return False
        if group != "fast_sync" and self._budget_blocks_start(project_id, group):
            return False

        with self._lock:
            # Block if this group is already running OR paused. The paused
            # case is critical: hydration on daemon restart rebuilds a
            # PAUSED state machine for whatever the user was working on,
            # and _startup_auto_run runs in parallel with the recovery
            # path. Without including paused here, a fresh state machine
            # would silently overwrite the hydrated pause and the pipeline
            # would auto-resume past the user's stopping point — exactly
            # the "I paused, restarted, and stages got skipped" report.
            # Callers wanting to override (an explicit force-rebuild)
            # must first cancel the paused run; resume_paused() is the
            # supported path for continuing.
            key = (project_id, group)
            if project_id in self._rollback_fences:
                logger.info(
                    "[%s] Not registering %s: a rebuild rollback is in progress",
                    project_id, group,
                )
                return False
            existing = self._runs.get(key)
            if existing and (existing.is_active or existing.is_paused):
                if existing.is_paused:
                    logger.info(
                        "[%s] Skipping %s start — group is PAUSED at stage %s. "
                        "User must click Resume (or Cancel and re-run).",
                        project_id, group, existing.current_stage,
                    )
                return False

            # NOTE: the previous Phase 118 G3 logic auto-discarded
            # "synthetic-paused" snapshots from OTHER groups before the
            # cross-group guard runs. After the always-paused-on-restart
            # rule, hydrated paused runs ARE meaningful user/safety state
            # — auto-discarding them would defeat the explicit-Resume
            # contract. Force-rebuild callers (run_deep_enrichment with
            # force_from_start=True) still pop synthetic snapshots
            # themselves before reaching here, so deliberate overrides
            # still work; this guard simply no longer second-guesses
            # the user's intent.

            # Block if ANY other group for the same project is active or paused.
            # F-64: PAUSED groups still own the project's files and will resume.
            # Starting a concurrent group while another is paused causes both
            # to run simultaneously when the paused group resumes, corrupting
            # shared pipeline state (e.g. knowledge embedding + deep reasoning
            # running at the same time).
            for run_key, run_obj in self._runs.items():
                if run_key[0] == project_id and run_key[1] != group and (run_obj.is_active or run_obj.is_paused):
                    logger.warning(
                        "Cannot start %s/%s — %s is %s for this project",
                        project_id, group, run_key[1], run_obj.state.value,
                    )
                    return False

        scope_owner_disk = self._scope_owner_on_disk(project_id)
        with self._lock:

            # Determine robust UI mode flag
            mode = "initial"
            if resume_from > 0:
                mode = "incremental"
            else:
                try:
                    from pathlib import Path

                    from prep.core.project_registry import project_index_dir
                    from prep.services.pipeline.stages import STAGE_OUTPUT_FILE
                    from prep.services.project_helpers import require_project

                    if stages:
                        proj_idx = Path(project_index_dir(require_project(project_id)))
                        first_stage = stages[0]
                        out_file = STAGE_OUTPUT_FILE.get(first_stage)
                        if out_file:
                            opath = proj_idx / out_file
                            if opath.exists() and opath.stat().st_size > 100:
                                mode = "incremental"
                except Exception:
                    pass

            # Create state machine (or reuse existing for resume)
            sm = PipelineGroupStateMachine(
                project_id=project_id,
                group=group,
                stages=[s.value for s in stages],
                rebuild=rebuild,
            )
            sm.add_guard(self._default_guard)
            sm.current_stage_index = resume_from
            sm.resumed_from = resume_from

            # The registering hold decides against the rollback fence too:
            # a confirmation that took the fence sees this run, or it is
            # refused here.
            if project_id in self._rollback_fences:
                return False

            # Attempt START transition (ActiveProjectGuard may block)
            if not sm.transition(Event.START):
                return False

            self._runs[key] = sm
            # Ownership comes from the start that made the attempt: a forced
            # Fast or Deep start creates or continues it in
            # _wipe_rebuild_caches just before registering, and a chained
            # group carries its attempt ID in. A forced solo Regenerate
            # (group = its stage id) is never a rebuild attempt's run.
            attempt = self._rebuild_attempts.get(project_id)
            if attempt is not None and (
                (rebuild and group in ("fast_sync", "deep_enrichment")) or (
                    project_id in self._force_from_start_runs
                    and getattr(self._parking, "rebuild_attempt_id", None) == attempt.attempt_id
                )
            ):
                sm.rebuild_attempt_id = attempt.attempt_id
            # Review round 3, finding 1: a run outside the attempt is being
            # admitted. Freeze the attempt's stages still "dispatched" (a
            # cancelled worker may still be draining) without recording:
            # nothing written from now on can be attributed to the attempt.
            if sm.rebuild_attempt_id is None:
                sm.scope_owner = self._scope_owner_locked(project_id, scope_owner_disk)
            # The freeze itself takes the attempt's lock, so it runs just
            # after this hold, still before the new run dispatches anything.
            outside_admitted = (
                attempt if attempt is not None and sm.rebuild_attempt_id != attempt.attempt_id
                else None
            )
            if rebuild:
                # In the same hold as the registration (integration review,
                # BACK-2 follow-up): the starters set the flag before their
                # setup, seconds before the run registered on a big repo, and
                # a run that ended in between dropped it as left over
                # (_drop_leftover_rebuild_flag), so the rebuild ran as a
                # plain run; and a start refused here left the flag on the
                # run that blocked it. Nothing reads the flag before the
                # run's first stage.
                self._force_from_start_runs.add(project_id)

        if outside_admitted is not None and outside_admitted.stop_dispatched_stages():
            try:
                from prep.core.project_registry import project_index_dir
                from prep.services.project_helpers import require_project

                outside_admitted.save(Path(project_index_dir(require_project(project_id))))
            except Exception:
                logger.exception("Saving the frozen rebuild attempt of %s failed", project_id)

        # Start pipeline file logger for this run
        pfl = self._get_file_logger(project_id)
        if pfl:
            pfl.start_run(group, [s.value for s in stages], project_id=project_id)

        # Phase 25: persist intent to journal before starting work
        try:
            from prep.services.pipeline_journal import journal
            run_id = journal.start_run(
                project_id, group,
                [s.value for s in stages],
                chain_deep=chain_deep,
            )
            sm.journal_run_id = run_id
            # If resuming, mark already-completed stages
            if resume_from > 0:
                sm.mark_prior_stages_completed(resume_from)
                for stage_val in [s.value for s in stages[:resume_from]]:
                    journal.stage_completed(run_id, stage_val)
                journal.stage_started(run_id, stages[resume_from].value, resume_from)
        except Exception:
            logger.debug("Journal write failed (non-fatal)", exc_info=True)

        self._record_attempt_run(sm)

        # Phase 49: create run metadata
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_metadata import (
                create_run_metadata,
                save_run_metadata,
            )
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            idx_dir = project_index_dir(project)
            run_meta = create_run_metadata(
                run_id=sm.journal_run_id or f"run-{int(time.time())}",
                project_id=project_id,
                group=group,
                stage_ids=[s.value for s in stages],
            )
            self._run_metadata[(project_id, group)] = run_meta
            save_run_metadata(run_meta, idx_dir)
        except Exception:
            logger.debug("Run metadata creation failed (non-fatal)", exc_info=True)

        # Phase 50: Detect new AI tools and regenerate missing rules files.
        # Cheap (~1ms detection + ~5ms writes for missing files only).
        # Catches tool switches (user installed Windsurf since last run).
        try:
            from prep.core.rules_generator import detect_and_regenerate
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            detect_and_regenerate(
                project_id=project_id,
                project_path=Path(project.path),
                project_name=project.name or project_id,
            )
        except Exception:
            logger.debug("detect_and_regenerate failed at pipeline start (non-fatal)", exc_info=True)

        # Phase 60B: Branch-aware backup — detect branch transitions and
        # snapshot/restore pipeline data so LLM reasoning survives branch
        # switches.  Only runs for the first group in a pipeline run
        # (fast_sync) to avoid double-snapshotting when run_all() chains.
        if group == "fast_sync":
            try:
                from prep.core.project_registry import project_index_dir
                from prep.services.branch_backup_manager import check_branch_transition
                from prep.services.project_helpers import require_project
                project = require_project(project_id)
                max_backups = (project.config or {}).get("max_branch_backups", 3)
                transition = check_branch_transition(
                    project_path=project.path,
                    index_dir=Path(project_index_dir(project)),
                    max_backups=max_backups,
                )
                if transition:
                    logger.info(
                        "Branch transition %s → %s for %s "
                        "(snapshot=%s, restored=%s, pruned=%s)",
                        transition["from_branch"], transition["to_branch"],
                        project_id,
                        transition["snapshot_created"],
                        transition["snapshot_restored"],
                        transition.get("pruned_branches", []),
                    )
                    if pfl:
                        pfl.selfheal("branch_transition", (
                            f"Detected branch change: "
                            f"{transition['from_branch']} → {transition['to_branch']}"
                        ), transition)
                    # Invalidate branch info cache so next status()
                    # call reflects the new branch immediately
                    cache_key = f"_branch_cache_{project_id}"
                    if hasattr(self, cache_key):
                        delattr(self, cache_key)
            except Exception:
                logger.debug(
                    "Branch check failed for %s (non-fatal)",
                    project_id, exc_info=True,
                )

        # Phase 145 P1 review: a start that carries a user's Pause over a
        # group boundary (``_parked_starts``) waits for Resume.
        parking = getattr(self, "_parking", None)
        if parking is not None and getattr(parking, "project_id", None) == project_id:
            self._park_started_run(sm)
            return True

        # Another actor (a pause or a cancel) may have ended the run while
        # the journal row, run metadata and rules files were written; it
        # owns the outcome, so nothing is dispatched (P1 review).
        if sm.state != PipelineState.RUNNING:
            self._journal_overtaken_start(sm)
            logger.info(
                "Pipeline %s/%s: not dispatching — the run is already %s",
                project_id, group, sm.state.value,
            )
            return True

        # Start the first (or resumed) stage
        try:
            self._advance_pipeline(sm)
        except Exception as exc:
            if sm.current_stage:
                self._fail_run(sm, StageId(sm.current_stage), f"Failed to start stage: {exc}")
            logger.exception("Pipeline %s/%s failed to start", project_id, group)
            return False
        return True

    @staticmethod
    def _journal_overtaken_start(sm: PipelineGroupStateMachine) -> None:
        """Journal the end of a run another actor stopped while
        ``_start_group`` was still opening its journal row.

        A pause or cancel that lands before ``journal_run_id`` is set has
        no row to record against, so the row stayed ``running`` (its
        heartbeat beating) under a PAUSED or CANCELLED run. Non-fatal.
        """
        if not sm.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal

            if sm.state == PipelineState.PAUSED:
                journal.run_paused(sm.journal_run_id)
            elif sm.state == PipelineState.CANCELLED:
                journal.run_cancelled(sm.journal_run_id)
        except Exception:
            logger.debug("Journal write for an overtaken start failed", exc_info=True)

    @contextmanager
    def _parked_starts(self, project_id: str, park: bool = True) -> Iterator[None]:
        """Within the block, a group started for ``project_id`` on this
        thread lands PAUSED at its first stage instead of running it.

        Phase 145 P1 review: ``_pause_group`` settles a run whose last stage
        finished during the pause flush COMPLETED. When a rebuild barrier
        clears only past that group (Rebuild All's clears at finalize), the
        rebuild must not stop there: nothing would run or be paused, the
        barrier would stay up (the panel keeps its rebuilding row with
        nothing to resume) and a later Run would keep the next group's old
        outputs. So the rebuild continues into its next group as usual,
        with the same start gates, force flag and manifest invalidation,
        but that group waits for Resume, as the user's pause asked.
        """
        if not park:
            yield
            return
        self._parking.project_id = project_id
        try:
            yield
        finally:
            self._parking.project_id = None

    def _park_started_run(self, sm: PipelineGroupStateMachine) -> None:
        """Land a run ``_start_group`` just started PAUSED at its first stage.

        Nothing is dispatched, so nothing holds a build or scheduler slot;
        the pause marker names the stage, so a restart hydrates the run
        there, and ``resume_paused`` starts it.
        """
        project_id, group = sm.project_id, sm.group
        with self._lock:
            parked = (
                sm.transition(Event.PAUSE, detail="parked: the user's pause carried over")
                and sm.transition(Event.STAGE_FLUSHED)
            )
            # Record the park in the same hold, and only on the registered
            # run, as _pause_group records a pause (P1 follow-up review):
            # written after the hold, a cancel or a rebuild's drop (F-87b)
            # could land in between and have its writes overwritten, and a
            # run dropped since _start_group registered it still had its
            # pause recorded, so a restart hydrated it PAUSED.
            recorded = parked and self._runs.get((project_id, group)) is sm
            if recorded:
                try:
                    RecoveryManager.write_user_pause_marker(
                        project_id, group, sm.current_stage, run_id=sm.journal_run_id,
                    )
                except Exception:
                    logger.debug("User pause marker write failed", exc_info=True)
                if sm.journal_run_id:
                    try:
                        from prep.services.pipeline_journal import journal
                        journal.run_paused(sm.journal_run_id)
                    except Exception:
                        logger.debug("Journal pause write failed", exc_info=True)
                # A system pause settling on this thread leaves this run for
                # system_resume (_pause_group), recorded in this hold too: the
                # run is the user's to resume once the hold ends, and a
                # Resume and Pause of it must find the record to spend.
                # Recorded after _finish_completed_run returned, the record
                # then named a run the user had paused, and the system resume
                # undid that pause (P1 follow-up review).
                system_pause_key = getattr(self._parking, "system_pause_key", None)
                if system_pause_key is not None:
                    self._system_paused[system_pause_key] = sm
        if not parked:
            # Another actor moved the run between START and here (a pause,
            # a cancel or a failure during the journal, metadata and rules
            # writes): it owns the outcome, so dispatch nothing. Before,
            # this fell through to _advance_pipeline and started stage 1's
            # worker under PAUSED, or after a cancel's F-84 revert, holding
            # a scheduler slot no listener released (P1 review).
            if sm.state != PipelineState.RUNNING:
                self._journal_overtaken_start(sm)
                logger.info(
                    "Not parking %s/%s: the run is %s",
                    project_id, group, sm.state.value,
                )
                return
            # Never leave a started run with nothing dispatched.
            logger.warning(
                "Could not park %s/%s (state=%s); starting it",
                project_id, group, sm.state.value,
            )
            self._advance_pipeline(sm)
            return
        if not recorded:
            self._close_unrecorded_pause_row(sm)
            logger.info(
                "Not recording the park of %s/%s: the run was dropped",
                project_id, group,
            )
            return
        self._emit_pipeline_status(project_id)
        logger.info(
            "Pipeline %s/%s started paused at stage %s: the pause carried "
            "over the group boundary",
            project_id, group, sm.current_stage or "?",
        )

    def _rebuild_continues_past(self, project_id: str, group: str) -> bool:
        """True when a reset barrier clears only at a group after ``group``
        (Rebuild All's, scope ``all``, clears at finalize)."""
        try:
            from prep.services.pipeline.recovery import _SCOPE_BOUNDARY, read_reset_barrier

            info = read_reset_barrier(project_id)
        except Exception:
            logger.debug("Reset barrier read failed for %s", project_id, exc_info=True)
            return False
        if not info or group not in PIPELINE_GROUP_ORDER:
            return False
        boundary = _SCOPE_BOUNDARY.get(info.get("scope") or "all")
        if boundary not in PIPELINE_GROUP_ORDER:
            return False
        return PIPELINE_GROUP_ORDER.index(boundary) > PIPELINE_GROUP_ORDER.index(group)

    def _finish_completed_run(
        self, run: PipelineGroupStateMachine, continue_pipeline: bool = True,
        park_next: bool = False,
    ) -> None:
        """The completion bookkeeping of a run that just reached COMPLETED
        (``_advance_pipeline``, or ``_pause_group``'s settle): journal, run
        metadata, models, scheduler slot, scoped barrier, and the chain.

        ``continue_pipeline=False`` finishes a group without starting more
        work after it (the next group, deepening or coverage re-triggers):
        ``_pause_group`` passes it when the run's last stage finished during
        a user's pause flush (Phase 145 P1). ``park_next`` makes the next
        group, when one starts, land PAUSED at its first stage
        (``_parked_starts``). With ``continue_pipeline=False`` it still
        starts that group: a rebuild whose barrier clears past this group.
        With ``continue_pipeline`` left on, everything else continues as
        usual: a system pause (``system_pause``) that found the run finished.
        """
        if run.rebuild_attempt_id is not None:
            with self._lock:
                current = self._rebuild_attempts.get(run.project_id)
                superseded = (
                    current is not None
                    and current.attempt_id != run.rebuild_attempt_id
                ) or self._runs.get((run.project_id, run.group)) is not run
            if superseded:
                # Superseded by a newer attempt, or retired before this
                # handler ran (_drop_terminal_attempt_runs). Only the run's
                # own bookkeeping closes; the project- and group-wide steps
                # (scheduler, models, metadata, golden checkpoint, barrier,
                # chain) may belong to a newer run (review round 2, finding 6).
                logger.info(
                    "Completion of superseded or retired rebuild attempt %s for %s/%s: "
                    "closing its own journal row only",
                    run.rebuild_attempt_id, run.project_id, run.group,
                )
                self._stop_heartbeat_timer(run)
                if run.journal_run_id:
                    try:
                        from prep.services.pipeline_journal import journal

                        journal.run_completed(run.journal_run_id)
                    except Exception:
                        logger.exception(
                            "Journal close failed for retired run %s", run.journal_run_id,
                        )
                return
        pfl = self._get_file_logger(run.project_id)
        logger.info(
            "Pipeline %s/%s completed in %.1fs",
            run.project_id, run.group,
            (run.finished_at or 0) - (run.started_at or 0),
        )
        if pfl:
            pfl.end_run("completed")

        # Phase 89: Release scheduler lock on pipeline completion.
        # When all stages are done (including via skip/freshness),
        # release any held lock so queued pipelines can proceed.
        # The release-after-advance block in _on_build_transition()
        # only handles the normal stage completion path — this
        # handles the "all stages done" path (skip, restore, chain).
        if pipeline_scheduler.is_held_by(run.project_id):
            _release_node = getattr(run, '_current_node_id', None)
            # Find the last stage to release (current_stage_index points past end)
            _last_stage_idx = len(run.stages) - 1
            if _last_stage_idx >= 0:
                _last_stage = StageId(run.stages[_last_stage_idx])
                _deferred = pipeline_scheduler.release(
                    run.project_id, _last_stage, _release_node,
                )
                if _deferred:
                    self._resume_queued_pipeline(
                        _deferred.project_id, _deferred.stage,
                    )

        # Phase 61B: Stop heartbeat timer — run is complete
        self._stop_heartbeat_timer(run)
        # VRAM lifecycle: release group models via state machine (falls back to legacy)
        self._release_group_models_via_sm(run)
        # Phase 25: journal — mark run completed + cleanup checkpoint
        self._journal_run_completed(run)
        # Phase 49: finalize run metadata + record in history
        self._finalize_run_metadata(run, "completed")
        # Phase 128: refresh build-success marker for groups that prove
        # deep_enrichment data is healthy. The helper itself is a no-op
        # for fast_sync (which only updates structural, not deep manifests).
        try:
            from prep.services.pipeline.recovery import record_group_completion
            record_group_completion(run.project_id, run.group)
        except Exception:
            logger.debug(
                "build-success marker refresh failed for %s "
                "(non-fatal)",
                run.project_id, exc_info=True,
            )
        # Phase 66: Notify Pi agent that a pipeline group completed.
        # Pi decides whether to run Watchdog/Dispatcher based on its
        # own config and cooldown timers.  Runs in a background thread
        # so it never blocks the pipeline.  Non-fatal.
        try:
            from prep.services.pi_agent import get_pi_agent
            pi = get_pi_agent()
            if pi is not None:
                pi.on_pipeline_complete(run.group)
        except Exception:
            logger.debug("Pi agent notification failed (non-fatal)", exc_info=True)
        # After deep enrichment completes, trigger CodeIndex build so
        # /context search works and file tree status badges update.
        # Note: fast_sync does NOT trigger CodeIndex — it only builds
        # the trace graph.  CodeIndex rebuilds are heavyweight (re-embed
        # all files) and should only happen after deep enrichment or
        # when the user explicitly clicks Rebuild.
        if run.group == "deep_enrichment":
            self._trigger_code_index_build(run.project_id, pfl)
            # Phase 74: Concept seeding now handled by Stage 13 (CONCEPTS) in Finalize group
        # Phase 48 (P48-F5): After deep enrichment completes in auto mode,
        # check if deepening has converged. If not, re-trigger.
        if run.group == "deep_enrichment" and continue_pipeline:
            self._maybe_retrigger_deepening(run.project_id, pfl)

        # Phase 117: Clear barrier if scope="enrichment" (deep_enrichment boundary)
        if run.group == "deep_enrichment":
            try:
                self._complete_rebuild_scope(run)
            except Exception:
                logger.debug(
                    "maybe_clear_scoped_barrier failed (non-fatal) for %s",
                    run.project_id, exc_info=True,
                )

        # Continue to finalize, whoever started this run (2026-10-05,
        # 3596543a; one rule since 2026-10-16). run_finalize's own
        # up-to-date gate still no-ops a genuinely fresh finalize.
        if run.group == "deep_enrichment" and (continue_pipeline or park_next):
            try:
                with self._parked_starts(run.project_id, park=park_next):
                    result = self._continue_pipeline(
                        run.project_id, ("finalize",),
                        reason="deep_completed" if continue_pipeline else "paused",
                        rebuild_attempt_id=run.rebuild_attempt_id,
                    )
                if pfl:
                    pfl.log("deep_knowledge", f"Continue to finalize: {result.outcome}")
            except Exception:
                logger.exception(
                    "Continuing to finalize failed for %s", run.project_id,
                )

        # Log finalize group completion
        if run.group == "finalize":
            logger.info("Finalize complete for %s", run.project_id)
            # Only a run that started at stage 11 put every finalize
            # stage through the current changeset.
            if run.resumed_from == 0:
                self._record_finalize_consumed_changeset(run.project_id)
            # Clear the reset barrier: every stage now has a genuine
            # manifest, so subsequent selfheal runs can safely consider
            # orphan outputs and backup sources again.
            try:
                self._complete_rebuild_scope(run)
            except Exception:
                logger.debug(
                    "maybe_clear_scoped_barrier failed (non-fatal) for %s",
                    run.project_id, exc_info=True,
                )

        # Phase 117: Clear barrier if scope="sync" (fast_sync boundary)
        if run.group == "fast_sync":
            try:
                self._complete_rebuild_scope(run)
            except Exception:
                logger.debug(
                    "maybe_clear_scoped_barrier failed (non-fatal) for %s",
                    run.project_id, exc_info=True,
                )

        # Continue to deep enrichment, then finalize, whoever started
        # this run (2026-10-05, 3596543a). If deep has nothing to do the
        # continuation moves on to finalize instead of stopping after
        # stage 5 (2026-10-16, Gap A). The up-to-date gates in
        # run_deep_enrichment / run_finalize still no-op fresh groups.
        if run.group == "fast_sync":
            should_chain = True
            chain_reason = "chain"
            # An explicit Run (start_pipeline) is not budget-throttled.
            if run.project_id in self._explicit_runs:
                self._explicit_runs.discard(run.project_id)
                chain_reason = "explicit"
            # A pause landed as the last stage finished: stop here, or,
            # inside a rebuild that clears past fast_sync, start deep
            # enrichment parked (park_next).
            if not continue_pipeline:
                should_chain = park_next
                chain_reason = "paused"
            # Phase 26 (S-26.5): Budget throttle — skip chain if budget
            # exhausted. Not for a chain that only parks the next group: it
            # dispatches nothing and spends no tokens, and skipping it left
            # a Rebuild All's barrier up with nothing to resume (P1 review).
            if should_chain and continue_pipeline and chain_reason != "explicit":
                try:
                    from prep.services.pipeline_budget import budget as _budget
                    if not _budget.check_allowed(run.project_id):
                        usage = _budget.get_usage(run.project_id)
                        logger.info(
                            "Budget exhausted for %s — skipping auto-chain "
                            "(used %d/%d tokens, resets in %ds)",
                            run.project_id,
                            usage["tokens_used"], usage["max_tokens"],
                            usage["window_resets_in"],
                        )
                        if pfl:
                            pfl.log("fast_sync", f"Auto-chain SKIPPED: budget exhausted ({usage['tokens_used']}/{usage['max_tokens']} tokens)")
                        should_chain = False
                        chain_reason = "budget_exhausted"
                except Exception:
                    pass  # Budget module unavailable — allow chain

            if should_chain:
                # Phase 72 fix: If fast_sync was incremental (new/stale files),
                # invalidate deep enrichment manifests so run_deep_enrichment()
                # doesn't see "all_complete" and skip.  Without this, new files
                # added during incremental fast_sync are never processed by
                # deep enrichment stages (6-11).
                # Phase 89: Also invalidate for force_from_start (rebuild) —
                # deep enrichment must also rebuild from scratch.
                _should_invalidate = (
                    run.project_id in self._incremental_runs
                    or run.project_id in self._force_from_start_runs
                )
                if _should_invalidate:
                    try:
                        self._invalidate_deep_manifests_for_incremental(
                            run.project_id, pfl,
                        )
                    except Exception:
                        logger.debug(
                            "Deep manifest invalidation failed for %s (non-fatal)",
                            run.project_id, exc_info=True,
                        )

                # Phase 89: Propagate force_from_start to deep enrichment chain
                _chain_force = run.project_id in self._force_from_start_runs

                logger.info(
                    "Continuing after fast sync for %s (reason=%s, force=%s)",
                    run.project_id, chain_reason, _chain_force,
                )
                try:
                    with self._parked_starts(run.project_id, park=park_next):
                        result = self._continue_pipeline(
                            run.project_id, ("deep_enrichment", "finalize"),
                            force_from_start=_chain_force, reason=chain_reason,
                            rebuild_attempt_id=run.rebuild_attempt_id,
                        )
                    if pfl:
                        pfl.log("fast_sync", (
                            f"Continue after fast sync: {result.outcome} "
                            f"{result.group or ''}, reason={chain_reason}"
                        ))
                except Exception as chain_exc:
                    logger.exception(
                        "Failed to continue after fast sync for %s: %s",
                        run.project_id, chain_exc,
                    )
                    if pfl:
                        pfl.log("fast_sync", f"Continue after fast sync FAILED: {chain_exc}")
            else:
                logger.info(
                    "NOT chaining deep enrichment for %s (reason=%s)",
                    run.project_id, chain_reason,
                )

            # Phase 48-F8: After fast_sync completes, schedule a
            # coverage gap check.  If there are still untraced or
            # stale files (e.g. Rust engine missed them, or new files
            # appeared during the run), auto-retrigger fast_sync.
            if continue_pipeline:
                self._maybe_retrigger_for_coverage(
                    run.project_id, "fast_sync", pfl,
                )

        # Integration review BACK-2: forced work ends here unless the
        # pipeline continued (or parked) into another group above, which
        # then holds the flag: a solo Regenerate, finalize at a rebuild's
        # end, or a chain that stopped because the next group had nothing
        # to do. Left set, the flag made any later cancel revert the project
        # to a backup.
        self._drop_leftover_rebuild_flag(run.project_id)

    def _advance_pipeline(self, run: PipelineGroupStateMachine) -> None:
        """Advance to the next stage in the pipeline, or finish."""
        pfl = self._get_file_logger(run.project_id)
        if run.current_stage_index >= len(run.stages):
            # All stages complete — formal transition, from RUNNING (or
            # QUEUED) only. Rejected when another actor ended the run first
            # (a cancel, say): that actor owns the outcome, so none of the
            # completion bookkeeping runs. Before, a rejected ALL_STAGES_DONE
            # still journaled the run completed, finalized its metadata,
            # cleared a scoped barrier and chained (or parked) the next group
            # (P1 review). A pause owns a PAUSING or PAUSED run the same way:
            # _pause_group settles it (settle_pause, _finish_completed_run)
            # with nothing chained, or Resume completes it.
            if not run.transition(
                Event.ALL_STAGES_DONE,
                from_states=(PipelineState.RUNNING, PipelineState.QUEUED),
            ):
                logger.info(
                    "Pipeline %s/%s: not completing — the run is %s",
                    run.project_id, run.group, run.state.value,
                )
                return
            self._finish_completed_run(run)
            return

        # Dispatch only while RUNNING (or QUEUED, being dequeued). A pause,
        # cancel or failure that lands between a caller's transition and
        # this call (START in _start_group, a park that lost to a cancel,
        # a freshness skip's recursive advance under PAUSING) owns the run:
        # dispatching here ran a worker under PAUSED or after a cancel's
        # F-84 revert (Phase 145 P1 review).
        if run.state not in (PipelineState.RUNNING, PipelineState.QUEUED):
            logger.info(
                "Pipeline %s/%s: not dispatching %s — the run is %s",
                run.project_id, run.group, run.current_stage or "?", run.state.value,
            )
            return

        stage_str = run.stages[run.current_stage_index]
        stage = StageId(stage_str)

        # Per-stage disable gate (scrutiny M1, 2026-08-24): project config
        # `disabled_stages` turns a stage off entirely. Checked BEFORE the
        # scheduler acquisition below so disabled stages never consume a
        # compute slot. The skip handler writes a real provenance manifest
        # so detect_resume_point flows past the stage instead of pinning
        # the group at it on every invocation (see T-S1.0 verdict).
        if stage.value in self._disabled_stage_ids(run.project_id):
            self._skip_stage_disabled_by_config(run, stage, pfl)
            return

        build_type = STAGE_BUILD_TYPE[stage]
        queue_type = STAGE_QUEUE_TYPE.get(stage, QueueType.LLM)

        # Phase 45D: Check scheduler capacity before starting the stage.
        # If the compute node is full, park the pipeline in QUEUED state.
        # Phase 56: resolve which compute node this stage's model runs on.
        node_id = self._resolve_node_for_stage(run.project_id, stage)
        hold = pipeline_scheduler.hold_refusal(run.project_id, self._stage_endpoints(run, stage, node_id))
        if hold is not None:
            if run.state == PipelineState.RUNNING and run.pause_origin != "soft_hold":
                logger.warning(
                    "Pipeline %s/%s — stage %s is held on %s; waiting for Resume",
                    run.project_id, run.group, stage.value, hold.endpoint_id,
                )
                return
            run.queued_by_hold = True
            if run.state == PipelineState.RUNNING:
                run.transition(Event.ENQUEUE, detail=f"dispatch held on {hold.endpoint_id}")
            pipeline_scheduler.enqueue(run.project_id, stage, node_id)
            logger.info(
                "Pipeline %s/%s — stage %s held on %s (%s)",
                run.project_id, run.group, stage.value, hold.endpoint_id, hold.reason,
            )
            return

        # Atomic acquire: acquire() checks capacity and grabs the slot
        # in one locked operation, avoiding the TOCTOU race that existed
        # when can_start() and acquire() were called separately.
        if not pipeline_scheduler.acquire(run.project_id, stage, node_id):
            # Phase 118 U4: defensive self-resume check. If acquire fails
            # AND nobody else is contending for this node, the pipeline can
            # silently stall in QUEUED state forever (no other release will
            # ever fire to dequeue us). This was the user-reported "stalled
            # at stage 7" symptom: deepening (or any later stage that
            # routes to a different node than its predecessor) would
            # transition to QUEUED with an empty queue and never recover.
            try:
                sched_status = pipeline_scheduler.status() or {}
                target_node = node_id or "__local__"
                node_loads = (sched_status.get("nodes") or {}).get(target_node) or {}
                holders = node_loads.get("holders") or []
                contending_others = [h for h in holders if isinstance(h, dict) and h.get("project_id") != run.project_id]
                if not contending_others:
                    logger.warning(
                        "Pipeline %s/%s — stage %s acquire failed on %s with no other "
                        "contenders; forcing slot reset to break stall",
                        run.project_id, run.group, stage.value, target_node,
                    )
                    # Force-release any phantom hold this project has on the node,
                    # then retry acquire once before falling back to enqueue.
                    try:
                        pipeline_scheduler.release(run.project_id, stage, node_id)
                    except Exception:
                        pass
                    if pipeline_scheduler.acquire(run.project_id, stage, node_id):
                        run._current_node_id = node_id  # type: ignore[attr-defined]
                        # Continue with normal start path below — fall through
                        # by re-entering the next-stage start logic. Use the
                        # journal recovery path to schedule worker dispatch.
                        logger.info(
                            "Pipeline %s/%s — stage %s recovered slot after force-reset",
                            run.project_id, run.group, stage.value,
                        )
                    else:
                        logger.error(
                            "Pipeline %s/%s — stage %s acquire still failing after "
                            "force-reset; node %s may be misconfigured",
                            run.project_id, run.group, stage.value, target_node,
                        )
            except Exception as exc:
                logger.debug("U4 self-resume probe failed: %s", exc, exc_info=True)
            # If the recovery branch above didn't succeed, fall back to the
            # original enqueue-and-wait behavior so we don't double-acquire.
            if not getattr(run, '_current_node_id', None) == node_id:
                pipeline_scheduler.enqueue(run.project_id, stage, node_id)
                if run.can_transition(Event.ENQUEUE):
                    run.transition(Event.ENQUEUE, detail=f"waiting for compute slot ({stage.value})")
                logger.info(
                    "Pipeline %s/%s — stage %s queued (compute node %s full)",
                    run.project_id, run.group, stage.value, node_id or "__local__",
                )
                if pfl:
                    pfl.log(stage.value, f"Queued — waiting for compute capacity on {node_id or '__local__'}")
                return

        # Stash node_id so _on_build_transition can release on the correct node
        run._current_node_id = node_id  # type: ignore[attr-defined]

        attempt = self._attempt_for_run(run)
        if attempt is not None:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            idx_dir = Path(project_index_dir(require_project(run.project_id)))
            attempt.record_stage_outputs(idx_dir, stage.value)

        # Phase 118 U15: per-stage rebuild wipe. ONLY runs if this
        # project is in a force_from_start rebuild — and only wipes
        # THIS stage's files. Downstream stages keep their prior data
        # intact on disk until each one is itself about to re-run.
        # If the user stops mid-rebuild, all not-yet-run stages still
        # have their prior data — exactly the "no stage should be
        # reset until new data is ready to replace it" semantics the
        # user explicitly asked for.
        if run.project_id in self._force_from_start_runs and not run.hold_retry_pending:
            # Phase 145 M1 (Task 2 follow-up): a forced solo Regenerate is
            # journaled under its stage id (R8) and leaves status() once it
            # ends, so if its worker fails nothing restores the files wiped
            # here and /pipeline/status would serve finalize's older verdict
            # for this stage over them. Stamp first, the same safe direction
            # as _wipe_rebuild_caches. Only this stage: the other finalize
            # verdicts (an unrelated failure included) still describe their
            # outputs. A finalize group run needs no stamp: its own journal
            # row is newer than any wipe it does.
            if run.group == stage.value:
                self._record_rebuild_wiped(run.project_id, (f"finalize.{stage.value}",))
            try:
                pfl_for_wipe = self._get_file_logger(run.project_id)
                self._wipe_stage_files_for_rebuild(
                    run.project_id, stage.value, pfl_for_wipe, attempt=attempt,
                )
            except Exception:
                logger.debug("U15 per-stage wipe failed (non-fatal)", exc_info=True)

        run.hold_retry_pending = False

        # Phase 91: Open swarm window if this is a swarm-eligible stage.
        # This blocks other projects from acquiring slots on this node,
        # letting running stages drain naturally before swarm takes over.
        from .scheduler import SWARM_CAPABLE_STAGES, is_swarm_active_for_stage
        if stage.value in SWARM_CAPABLE_STAGES:
            try:
                _provider, _model = self._resolve_model_for_stage(run.project_id, stage)
                if _provider and _model and is_swarm_active_for_stage(stage.value, _provider, _model):
                    # Phase 127 T3.2: build endpoint_set from coord+worker LLM
                    # clients so the scheduler holds only conflicting projects.
                    # Single-endpoint swarms still pass a 1-element set;
                    # multi-endpoint swarms (coord on OpenRouter + workers on
                    # Ollama Cloud) pass both.  Resolution is best-effort —
                    # fall back to {node_id} when client lookup fails.
                    endpoint_set: set[str] = set()
                    try:
                        from prep.server import _get_llm_client_for_slot
                        for _slot in ("large", "coordinator"):
                            try:
                                _client = _get_llm_client_for_slot(_slot)
                            except Exception:
                                _client = None
                            if _client is None:
                                continue
                            _resolver = getattr(_client, "_resolve_scheduler_node_id", None)
                            if not callable(_resolver):
                                continue
                            try:
                                _ep = _resolver()
                            except Exception:
                                _ep = None
                            if _ep:
                                endpoint_set.add(str(_ep))
                    except Exception:
                        logger.debug(
                            "endpoint_set resolution failed; "
                            "falling back to single-endpoint",
                            exc_info=True,
                        )
                    if not endpoint_set and node_id:
                        endpoint_set = {node_id}
                    opened = pipeline_scheduler.open_swarm_window(
                        run.project_id, stage, node_id,
                        endpoint_set=endpoint_set or None,
                    )
                    if opened:
                        self._start_drain_timer()
                    # If another swarm window is already open, stage runs with
                    # normal (non-swarm) budget — fine
            except Exception:
                logger.debug("swarm window check failed for %s/%s", run.project_id, stage.value, exc_info=True)

        # VRAM lifecycle: only LOCAL LLM stages need model acquire/unload.
        # Cloud endpoints are always ready — no VRAM contention.
        # Embedding stages use NativeEmbedder (ONNX/CoreML/CUDA) — independent.
        # Rust stages are CPU-only — no GPU contention.
        if queue_type == QueueType.LLM and not self._is_cloud_node(node_id):
            task_id = STAGE_TASK_ID.get(stage)
            if task_id:
                try:
                    from prep.core.model_awareness import model_awareness
                    slot = model_awareness.acquire(task_id)
                    if slot is None:
                        logger.warning(
                            "ModelAwareness: no model configured for task %s (stage %s) — "
                            "falling back to legacy VRAM lifecycle",
                            task_id, stage.value,
                        )
                        self._maybe_unload_previous_model(run, stage)
                except Exception as e:
                    logger.warning(
                        "ModelAwareness acquire failed for %s: %s — falling back",
                        task_id, e,
                    )
                    self._maybe_unload_previous_model(run, stage)
            else:
                self._maybe_unload_previous_model(run, stage)
        elif queue_type == QueueType.LLM and self._is_cloud_node(node_id):
            logger.debug(
                "Stage %s uses cloud node %s — skipping VRAM lifecycle",
                stage.value, node_id,
            )
        else:
            logger.debug(
                "Stage %s uses %s queue — skipping VRAM lifecycle",
                stage.value, queue_type.value,
            )

        logger.info(
            "Pipeline %s/%s — starting stage %d/%d: %s",
            run.project_id, run.group,
            run.current_stage_index + 1, len(run.stages),
            stage.value,
        )
        if pfl:
            pfl.stage_start(stage.value, {
                "stage_index": run.current_stage_index,
                "total_stages": len(run.stages),
                "group": run.group,
            })

        # Phase 72 Stage 4: Mark stage as running in snapshot
        run.update_stage_snapshot(stage.value, running=True, exists=True)

        # Phase 70B: Freshness check — skip if outputs already current
        # Placed before heartbeat/journal so skipped stages don't start timers.
        if self._should_skip_stage_freshness(run, stage, pfl):
            return  # stage is already current, don't run it

        # Phase 60B: Backup restore — before rebuilding a stage from scratch,
        # check if a backup snapshot has valid data for this stage.  This
        # prevents re-running expensive LLM stages when good data already
        # exists from a previous run (e.g., branch snapshot, prior build).
        if self._try_restore_stage_from_backup(run, stage, pfl):
            return  # stage data restored from backup, skip running it

        # F-67: Invalidate old manifest BEFORE worker starts.
        # If the daemon crashes mid-stage, the old manifest from a prior
        # run would still exist. On restart, detect_resume_point sees it
        # and thinks the stage completed — losing all incremental progress.
        # By removing the manifest at stage START, a crash leaves no manifest,
        # so detect_resume_point correctly detects the stage as incomplete
        # and resumes from it.
        #
        # Phase 134 simplification: the changeset is now the inter-stage
        # truth, so the manifest is no longer load-bearing for downstream
        # stages. We rename instead of unlink (so resume-point detection sees
        # the absence and marks the stage incomplete), but no longer restore
        # from .f67_pending backup — the changeset from the last successful
        # run is still on disk and downstream stages keep working off it.
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            _proj = require_project(run.project_id)
            _idx_dir = Path(project_index_dir(_proj))
            _manifest_file = STAGE_MANIFEST_FILE.get(stage)
            if _manifest_file:
                _manifest_path = _idx_dir / _manifest_file
                _backup_path = _idx_dir / f"{_manifest_file}.f67_pending"

                if _manifest_path.exists():
                    # Rename instead of unlink — keeps the manifest safe but
                    # signals absence to resume-point detection.
                    if _backup_path.exists():
                        _backup_path.unlink()  # drop any prior backup
                    _manifest_path.rename(_backup_path)
                    logger.info(
                        "Renamed stale manifest %s → %s.f67_pending before starting stage %s",
                        _manifest_file, _manifest_file, stage.value,
                    )
        except Exception:
            logger.debug("manifest invalidation failed (non-fatal)", exc_info=True)

        # Phase 61B: Start heartbeat timer for this stage.
        # Writes to pipeline_run_metadata.json every 60s so the watchdog
        # can distinguish a genuinely running stage from a dead process.
        self._start_heartbeat_timer(run)

        # Phase 25: journal — record stage start
        self._journal_stage_started(run, stage)

        # Phase 25: checkpoint — backup trace files before destructive stages
        self._create_checkpoint_if_needed(run, stage)

        # Phase 60A: integrity guard — snapshot data files before stage runs
        self._integrity_snapshot_before_stage(run, stage)

        # Pass changed_paths to WorkerFactory for incremental structural rebuilds
        if stage == StageId.STRUCTURAL and run.project_id in self._changed_paths:
            WorkerFactory._changed_paths[run.project_id] = self._changed_paths.pop(run.project_id)

        # Pass force_from_start to WorkerFactory so the structural worker
        # emits an all-`added` changeset (Rebuild semantics) instead of
        # diffing against the surviving manifest, which marked everything
        # `unchanged` and made downstream workers skip the rebuild.
        if stage == StageId.STRUCTURAL and run.project_id in self._force_from_start_runs:
            WorkerFactory._force_from_start.add(run.project_id)

        worker = WorkerFactory.create_worker(run.project_id, stage)
        attempt = self._attempt_for_run(run)
        # Bound inside start(), before the worker thread runs: binding after
        # it returned left a window in which a Stop saw an unowned worker.
        attempt_id = attempt.attempt_id if attempt is not None else None
        if attempt_id is not None:
            worker = self._recording_attempt_exit(worker, run.project_id, attempt_id, stage.value)
        started = self._orchestrator.start(
            run.project_id, build_type, worker, attempt_id=attempt_id,
        )

        if not started:
            # A reset, not a stop: the stage re-dispatches on the slot under
            # the scheduler slot, heartbeat timer and journal start it holds
            # already. The marker keeps _on_build_transition from reading
            # the cancel as a user stop (Phase 145 P1). If the retry cannot
            # start either, the RuntimeError fails the stage.
            logger.warning(
                "Stage %s slot already active for %s — force-resetting stuck slot",
                stage.value, run.project_id,
            )
            self._orchestrator.cancel(run.project_id, build_type, reason=_SLOT_RESET_ERROR)
            time.sleep(0.1)
            # The retry gets a fresh token; it belongs to the same attempt.
            started = self._orchestrator.start(
                run.project_id, build_type, worker, attempt_id=attempt_id,
            )
            if not started:
                raise RuntimeError(
                    f"Cannot start stage {stage.value}: build slot {build_type.value} "
                    f"is stuck for project {run.project_id}"
                )

    def _stage_endpoints(
        self, run: PipelineGroupStateMachine, stage: StageId,
        node_id: str | None,
    ) -> tuple[str, ...]:
        """Resolve the stage's dispatch endpoints before acquiring or wiping."""
        if not node_id:
            return ()
        endpoints = {node_id}
        try:
            from .scheduler import is_swarm_active_for_stage
            provider, model = self._resolve_model_for_stage(run.project_id, stage)
            if provider and model and is_swarm_active_for_stage(stage.value, provider, model):
                from prep.server import _get_llm_client_for_slot
                for slot_name in ("large", "coordinator"):
                    try:
                        client = _get_llm_client_for_slot(slot_name)
                        resolver = getattr(client, "_resolve_scheduler_node_id", None)
                        endpoint = resolver() if callable(resolver) else None
                        if endpoint:
                            endpoints.add(str(endpoint))
                    except Exception:
                        logger.debug("Hold endpoint resolution failed for %s", stage.value, exc_info=True)
        except Exception:
            logger.debug("Swarm hold endpoint resolution failed", exc_info=True)
        return tuple(sorted(endpoints))

    def _hold_pause_for_slot(
        self, project_id: str, build_type: BuildType, new_phase: BuildPhase,
    ) -> bool:
        """Record an already-flushed soft-hold as a resumable pause."""
        if new_phase != BuildPhase.FAILED:
            return False
        slot = self._orchestrator.snapshot(project_id, build_type)
        error = getattr(slot, "error", "") or ""
        if "Dispatch paused on soft-hold" not in error or not getattr(slot, "pause_info", None):
            return False
        with self._lock:
            run = next((
                candidate for (key, candidate) in self._runs.items()
                if key[0] == project_id
                and candidate.state == PipelineState.RUNNING
                and candidate.current_stage in STAGE_BUILD_TYPE
                and STAGE_BUILD_TYPE[StageId(candidate.current_stage)] == build_type
            ), None)
            if run is None:
                return True
            stage = StageId(run.current_stage)
            if not run.transition(Event.PAUSE):
                return True
            run.pause_origin = "soft_hold"
            run.hold_retry_pending = True
            run.pause_info = dict(slot.pause_info or {})
            run.transition(Event.STAGE_FLUSHED)
        self._create_checkpoint_if_needed(run, stage)
        try:
            RecoveryManager.write_user_pause_marker(
                project_id, run.group, stage.value,
                origin="soft_hold", run_id=run.journal_run_id,
                pause_info=run.pause_info,
            )
        except Exception:
            logger.debug("Soft-hold pause marker failed", exc_info=True)
        if run.journal_run_id:
            try:
                from prep.services.pipeline_journal import journal
                journal.run_paused(run.journal_run_id)
            except Exception:
                logger.debug("Soft-hold journal pause failed", exc_info=True)
        self._stop_heartbeat_timer(run)
        self._release_group_models_via_sm(run)
        next_entry = None
        if pipeline_scheduler.is_held_by(project_id):
            next_entry = pipeline_scheduler.release(project_id, stage, getattr(run, "_current_node_id", None))
        self._emit_pipeline_status(project_id)
        if next_entry is not None:
            self._resume_queued_pipeline(next_entry.project_id, next_entry.stage)
        return True

    def _on_build_transition(
        self,
        project_id: str,
        build_type: BuildType,
        old_phase: BuildPhase,
        new_phase: BuildPhase,
    ) -> None:
        """Called by BuildOrchestrator when a build slot transitions.

        Advances the pipeline if the completed build matches the current stage.
        Uses state machine events for formal state tracking.
        """
        if self._hold_pause_for_slot(project_id, build_type, new_phase):
            return

        if new_phase not in (BuildPhase.COMPLETED, BuildPhase.FAILED):
            return

        # Phase 72: Minimal lock scope — only lookup and state transition
        # inside the lock. All I/O, scheduler release, and callbacks run
        # outside to prevent deadlocks and status endpoint blocking.
        stage: StageId | None = None
        matching_run: PipelineGroupStateMachine | None = None

        with self._lock:
            for key, run in self._runs.items():
                if run.project_id != project_id:
                    continue
                if not (run.is_active or run.is_paused):
                    continue
                current_str = run.current_stage
                if current_str:
                    current_stage = StageId(current_str)
                    if STAGE_BUILD_TYPE[current_stage] == build_type:
                        matching_run = run
                        stage = current_stage
                        break

        if matching_run is None or stage is None:
            logger.debug(
                "[F-69 DEBUG] _on_build_transition: no matching run for %s/%s (phase=%s). "
                "Active runs: %s",
                project_id, build_type.value, new_phase.value,
                [(k, r.state.value, r.current_stage) for k, r in self._runs.items() if k[0] == project_id],
            )
            return

        if new_phase == BuildPhase.COMPLETED:
            # State transition (SM has its own lock)
            matching_run.transition(Event.STAGE_COMPLETED)
            logger.info(
                "Pipeline %s/%s — stage %s completed",
                project_id, matching_run.group, stage.value,
            )

            # Phase 89: Capture the old node BEFORE advance changes _current_node_id.
            # This is needed for the release-after-advance at the bottom of this method.
            _old_release_node = getattr(matching_run, '_current_node_id', None)

            # --- Post-completion bookkeeping (outside orchestrator lock) ---
            try:
                # Phase 44C: release model via state machine
                completed_task = STAGE_TASK_ID.get(stage)
                if completed_task:
                    try:
                        from prep.core.model_awareness import model_awareness
                        model_awareness.release(completed_task, unload=False)
                    except Exception:
                        logger.debug("ModelAwareness release failed for %s", completed_task, exc_info=True)

                # Fetch build slot for file logger + manifest writer
                slot = self._orchestrator.status(project_id, build_type)

                # Phase 145 M1 (A3): a worker with nothing to do (no LLM, no
                # concepts, atlas already current) returns {"skipped": True}.
                # That is a skip, not a completion: S1, the journal and run
                # metadata say "skipped", as they already do for freshness
                # and config-disabled skips. The run advances as before.
                worker_skip_reason = _worker_skip_reason(slot.result)
                if worker_skip_reason is not None:
                    matching_run.mark_stage_skipped(stage.value)

                pfl = self._get_file_logger(project_id)
                if pfl:
                    pfl.stage_end(stage.value, "completed", data={
                        "result": slot.result,
                        "duration": slot.duration_seconds,
                    })
                    pfl.transition(build_type.value, old_phase.value, new_phase.value,
                                   f"Stage {stage.value} completed")
                # Phase 25: journal
                if worker_skip_reason is not None:
                    self._journal_stage_skipped(matching_run, stage)
                else:
                    self._journal_stage_completed(matching_run, stage)
                # Phase 49: write stage manifest + update run metadata
                # (run metadata records a worker skip as "skipped").
                self._write_stage_manifest_and_update_run(
                    matching_run, stage, slot,
                )
                # Phase 72 Stage 4: Update stage snapshot on completion
                self._update_stage_snapshot_from_slot(matching_run, stage, slot)
                # Phase 50: Atlas/rules generation
                if stage == StageId.STRUCTURAL:
                    # Both rewrite later stages' tracked files before those
                    # stages dispatch: inside a rebuild they are the
                    # attempt's writes, not drift (review round 3, finding 3).
                    with self._attempt_owned_writes(matching_run, ("atlas", "rules")):
                        self._generate_preliminary_atlas_and_rules(project_id)
                    with self._attempt_owned_writes(
                        matching_run, ("inferred_edges", "validation"),
                    ):
                        self._prune_stale_derivative_files(project_id, pfl)
                    # F-67: Skip mtime sync during force_from_start rebuilds.
                    # The sync touches all downstream manifests, making the
                    # freshness check skip them — defeating the rebuild purpose.
                    if project_id not in self._force_from_start_runs:
                        self._sync_downstream_manifest_mtimes(project_id, pfl)
                # Phase 96: Rules regen after ATLAS is now handled by Stage 12 (RULES) in Finalize group
                # elif stage == StageId.ATLAS:
                #     self._regenerate_rules_with_full_atlas(project_id)

                # Phase 70B: Write guard. It may restore the stage's data and
                # reconcile its manifest after the completion above recorded
                # them; record what it leaves, whether it passes or blocks.
                try:
                    self._write_guard_check(matching_run, stage, pfl)
                finally:
                    self._record_attempt_stage_files(matching_run, stage)
                # Phase 60A: integrity guard
                self._integrity_check_after_stage(matching_run, stage, pfl)
            except _WriteGuardBlocked as wgb:
                logger.critical(
                    "WRITE GUARD BLOCKED stage %s for %s: %s",
                    stage.value, project_id, wgb,
                )
                pfl = self._get_file_logger(project_id)
                if pfl:
                    pfl.log(stage.value, f"WRITE GUARD BLOCKED: {wgb}")
                # STAGE_COMPLETED has moved past the guarded stage; fail
                # that stage, not the next one (REFERENCE §6.2).
                matching_run.fail_completed_stage(stage.value, f"WRITE GUARD BLOCKED: {wgb}")
                self._unload_group_models(matching_run)
                # 2026-05-27 (Phase 141): record this run as failed in
                # the journal — do NOT use ``_journal_run_completed``
                # here, which would (a) set status='completed' and
                # (b) promote a golden checkpoint from the corrupted
                # state, exactly the 2026-05-26 incident's
                # double-bookkeeping bug.
                self._journal_run_failed(
                    matching_run, stage, f"WRITE GUARD BLOCKED: {wgb}",
                )
                self._stop_heartbeat_timer(matching_run)
                self._finalize_run_metadata(matching_run, "failed")
                # Phase 89: Release scheduler slot on write guard failure
                _release_node = getattr(matching_run, '_current_node_id', None)
                _deferred = pipeline_scheduler.release(project_id, stage, _release_node)
                if _deferred:
                    self._resume_queued_pipeline(_deferred.project_id, _deferred.stage)
                # A failed run ends its forced work (BACK-2).
                self._drop_leftover_rebuild_flag(project_id)
                return
            except Exception:
                logger.exception(
                    "Post-completion bookkeeping failed for %s/%s stage %s "
                    "(pipeline will still advance)",
                    project_id, matching_run.group, stage.value,
                )

        elif new_phase == BuildPhase.FAILED:
            slot = self._orchestrator.status(project_id, build_type)
            error_msg = f"Stage {stage.value} failed: {slot.error}"

            # Phase 145 P1: _advance_pipeline's stuck-slot reset cancelled
            # the slot to re-dispatch this stage on it at once. That is not
            # a verdict: record nothing, and keep the scheduler slot,
            # heartbeat timer and journal row the retried stage runs under.
            # Before, the cancel's "Cancelled by user" text landed on the
            # user-stop row below, so S1 said user_stopped (rendered idle)
            # while the retried worker ran.
            if slot.error == _SLOT_RESET_ERROR:
                logger.info(
                    "Pipeline %s/%s — stage %s slot force-reset; re-dispatching",
                    project_id, matching_run.group, stage.value,
                )
                return

            if matching_run.state in (PipelineState.PAUSING, PipelineState.PAUSED, PipelineState.QUEUED):
                logger.info(
                    "Pipeline %s/%s — ignoring STAGE_FAILED during %s "
                    "(worker stopped for pause/swap, not a real failure)",
                    project_id, matching_run.group, matching_run.state.value,
                )
                _release_node = getattr(matching_run, '_current_node_id', None)
                next_entry = pipeline_scheduler.release(project_id, stage, _release_node)
                if next_entry:
                    self._resume_queued_pipeline(next_entry.project_id, next_entry.stage)
                return

            # Phase 118 U2: a worker failure should mark the pipeline FAILED,
            # not PAUSED. The original Phase 55 "auto-pause for recovery"
            # pattern conflated three things — transient errors, real errors,
            # and user-initiated cancels — and produced the user-visible
            # symptom of "single project flips to paused while running with
            # nothing else queued." Failures now go straight to FAILED via
            # STAGE_FAILED. Recovery is available via the journal and the
            # explicit /pipeline/resume endpoint when the user wants it.
            #
            # Exception: if the error message indicates user-initiated stop
            # ("Paused by user" / "Cancelled by user"), the slot transitioned
            # to FAILED as part of the cancel/pause flow itself — there's no
            # additional action needed; the state machine has already moved
            # via the explicit endpoint path.
            #
            # Phase 145 M1 (review): a failure that lands while the run is
            # CANCELLING is the stop too. Only a user cancel moves a run
            # there, and a worker can fail between its CANCEL and the slot
            # cancel; (CANCELLING, STAGE_FAILED) has no rule, so S1 would
            # record nothing while the journal said "failed" (served as
            # "user_stopped" once run_cancelled marked the row, A2).
            err_text = (slot.error or "").lower()
            user_initiated = (
                "paused by user" in err_text
                or "cancelled by user" in err_text
                or matching_run.state == PipelineState.CANCELLING
            )
            if user_initiated:
                logger.info(
                    "Pipeline %s/%s — stage %s ended by a user stop (%r); "
                    "no additional state transition (already handled by pause/cancel endpoint)",
                    project_id, matching_run.group, stage.value, slot.error,
                )
                matching_run.mark_user_stopped(stage.value)
            else:
                matching_run.transition(Event.STAGE_FAILED, detail=error_msg)
                logger.error(
                    "Pipeline %s/%s — stage %s failed: %s",
                    project_id, matching_run.group, stage.value, slot.error,
                )

            # Release scheduler slot (outside lock)
            _release_node = getattr(matching_run, '_current_node_id', None)
            next_entry = pipeline_scheduler.release(project_id, stage, _release_node)
            if next_entry:
                self._resume_queued_pipeline(next_entry.project_id, next_entry.stage)

            # Phase 75: ghost guard + queue notification on failure
            try:
                from prep.services.pipeline.ghost_guard import purge_ghost_locks
                purge_ghost_locks()
            except Exception:
                logger.debug("Ghost guard failed during FAILED transition", exc_info=True)
            try:
                from prep.core.events import get_event_bus
                get_event_bus().emit("queue_changed", {
                    "reason": "pipeline_stage_failed",
                    "project_id": project_id,
                })
            except Exception:
                pass

            pfl = self._get_file_logger(project_id)
            if pfl:
                pfl.stage_end(stage.value, "failed", error=slot.error, data={
                    "duration": slot.duration_seconds,
                })
                pfl.end_run("failed", error=slot.error)
            # Phase 145 M1 (A2): a user stop journals the same "user_stopped"
            # verdict live S1 holds. stage_failed would also mark the run
            # failed until _cancel_group's run_cancelled overwrote it, and
            # leave the stage "failed" in the journal for good.
            if user_initiated:
                self._journal_stage_stopped(matching_run, stage)
            else:
                self._journal_stage_failed(matching_run, stage, slot.error or "Unknown error")
                self._finalize_run_metadata(matching_run, "failed")
            self._stop_heartbeat_timer(matching_run)
            self._release_group_models_via_sm(matching_run)
            if not user_initiated:
                # A failed run ends its forced work (BACK-2); a user stop's
                # cancel or pause owns the run and its flag.
                self._drop_leftover_rebuild_flag(project_id)
            return

        # Phase 48-F8: Post-structural sanity check.
        # If the structural stage completed but produced 0 nodes, check
        # whether the project actually has files.  If files exist but 0
        # nodes were produced, something is wrong (Rust engine failure,
        # glob misconfiguration, etc.).  Fail the pipeline early instead
        # of wasting time on 10 downstream stages with empty data.
        _abort = False
        if (
            matching_run
            and matching_run.is_active
            and stage == StageId.STRUCTURAL
            and new_phase == BuildPhase.COMPLETED
        ):
            try:
                slot = self._orchestrator.status(project_id, build_type)
                node_count = (slot.result or {}).get("nodes", -1)
                if node_count == 0:
                    # Quick check: does the project directory have relevant files?
                    from prep.services.project_helpers import require_project
                    _proj = require_project(project_id)
                    _repo = Path(_proj.path)
                    if _repo.is_dir():
                        # Count up to 5 files to confirm the repo isn't empty.
                        # Phase 135.5: use walk_for_source (catalog-backed walker).
                        # The previous inline _EXCL_GLOBS bypassed the catalog; this
                        # migration applies DEFAULT_EXCLUDE_DIR_NAMES automatically.
                        from prep.core.walker import walk_for_source
                        _CODE_GLOBS = [
                            "**/*.py", "**/*.ts", "**/*.tsx", "**/*.js", "**/*.jsx",
                            "**/*.go", "**/*.rs", "**/*.java", "**/*.c", "**/*.cpp",
                            "**/*.h", "**/*.hpp", "**/*.swift", "**/*.md", "**/*.kt",
                            "**/*.cs", "**/*.rb", "**/*.php",
                        ]
                        _entries = walk_for_source(
                            _repo,
                            include_globs=_CODE_GLOBS,
                            max_file_bytes=500_000,
                        )
                        _found = 0
                        for _ in _entries:
                            _found += 1
                            if _found >= 5:
                                break

                        if _found > 0:
                            _abort = True
                            _detail = (
                                f"Structural stage produced 0 nodes but project "
                                f"has files on disk ({_found}+ code files found). "
                                f"Possible causes: Rust engine failure, glob "
                                f"misconfiguration, or permissions issue."
                            )
                            logger.error(
                                "Pipeline %s/%s — %s",
                                project_id, matching_run.group, _detail,
                            )
                            pfl = self._get_file_logger(project_id)
                            if pfl:
                                pfl.log("structural", _detail)
                                pfl.end_run("failed", error=_detail)
                            # Fail structural itself, which STAGE_COMPLETED
                            # has already moved past.
                            matching_run.fail_completed_stage(stage.value, _detail)
                            self._journal_stage_failed(matching_run, stage, _detail)
                            self._stop_heartbeat_timer(matching_run)
                            self._release_group_models_via_sm(matching_run)
                            self._finalize_run_metadata(matching_run, "failed")
            except Exception:
                logger.debug(
                    "Post-structural sanity check failed (non-fatal)",
                    exc_info=True,
                )

        # Phase 94: Release old stage's scheduler slot BEFORE advancing.
        # The Phase 89 pattern (release AFTER advance) caused a self-deadlock
        # when the next stage uses the same compute node as the completed stage:
        # _advance_pipeline() tries to acquire a slot on the same node that the
        # completed stage still holds, fails, and parks the pipeline in QUEUED
        # state permanently.  Releasing first ensures the slot is available for
        # the same pipeline's next stage.
        _deferred_resume = None
        if new_phase == BuildPhase.COMPLETED:
            _deferred_resume = pipeline_scheduler.release(project_id, stage, _old_release_node)

        # Advance outside the lock, and only while RUNNING. Phase 145 P1:
        # PAUSING and CANCELLING are active too, but a stop is in flight;
        # dispatching here started the next stage (or, before PAUSING
        # recorded completions, the same stage again with a fresh unpaused
        # token) under the stop, and the worker could outlive PAUSED. Under
        # PAUSING, STAGE_COMPLETED above has recorded the stage and moved
        # the index; _pause_group (or _cancel_group) settles the run.
        if matching_run and matching_run.state == PipelineState.RUNNING and not _abort:
            try:
                self._advance_pipeline(matching_run)
            except Exception as exc:
                logger.exception(
                    "Pipeline %s/%s — _advance_pipeline failed after stage %s: %s",
                    matching_run.project_id, matching_run.group,
                    stage.value if stage else "?", exc,
                )
                pfl = self._get_file_logger(project_id)
                if pfl:
                    pfl.log(stage.value if stage else "unknown",
                            f"_advance_pipeline failed: {exc}")
                    pfl.end_run("failed", error=str(exc))
                matching_run.transition(
                    Event.STAGE_FAILED,
                    detail=f"Failed to advance after {stage.value if stage else '?'}: {exc}",
                )
                self._journal_stage_failed(
                    matching_run, stage, f"Failed to advance after {stage.value}: {exc}",
                )
                self._stop_heartbeat_timer(matching_run)
                self._release_group_models_via_sm(matching_run)
                self._finalize_run_metadata(matching_run, "failed")
        # A run failed by the sanity check or its advance ends its forced
        # work (BACK-2).
        if matching_run is not None and matching_run.state == PipelineState.FAILED:
            self._drop_leftover_rebuild_flag(project_id)

        # Resume any pipeline that was waiting for the slot we just released.
        # Done after advance so the current pipeline gets first crack at the slot.
        if _deferred_resume:
            self._resume_queued_pipeline(_deferred_resume.project_id, _deferred_resume.stage)
            try:
                from prep.core.events import get_event_bus
                get_event_bus().emit("queue_changed", {
                    "reason": "pipeline_stage_completed",
                    "project_id": project_id,
                })
            except Exception:
                pass

    def _cancel_group(
        self, project_id: str, group: str, *, revert: bool = True,
        rebuild_attempt_id: str | None = None,
    ) -> bool:
        """Cancel a running group using state machine events.

        F-84: If the group being cancelled was a REBUILD (force_from_start),
        restore the project's data files from the most recent pre-rebuild
        backup. Without this, cancelling mid-rebuild leaves the index in a
        torn state (fresh structural + stale deep enrichment). The branch
        snapshot captured at fast_sync start holds the pre-rebuild state.
        ``revert=False`` cancels without it.

        A group with no run is the dashboard dismissing a zombie card: that
        reverts only a rebuild no run is left for (``_revert_runless_rebuild``).
        """
        with self._lock:
            # Read in the hold that finds and cancels the run: a forced start
            # sets the flag in the hold that registers its run, so a read
            # before the lock could miss the flag of the run cancelled here.
            key = (project_id, group)
            run = self._runs.get(key)
            if run is not None and rebuild_attempt_id is not None:
                if run.rebuild_attempt_id != rebuild_attempt_id:
                    raise RuntimeError(
                        "Rollback refused: the live run has unknown or different attempt ownership"
                    )
            was_rebuild = bool(
                run is not None
                and project_id in self._force_from_start_runs
                and group in PIPELINE_GROUP_ORDER
                and self._rebuild_barrier_up(project_id)
            )
            if run:
                current_str = run.current_stage

                # CANCEL from RUNNING → CANCELLING, from PAUSED → CANCELLED directly
                if not run.transition(Event.CANCEL):
                    return False

        if not run:
            if revert:
                self._revert_runless_rebuild(project_id)
            return False

        # Cancel the current stage's build
        if current_str:
            bt = STAGE_BUILD_TYPE[StageId(current_str)]
            self._orchestrator.cancel(project_id, bt)

        # If still in CANCELLING, complete the transition
        if run.state == PipelineState.CANCELLING:
            run.transition(Event.STAGE_STOPPED)

        # Phase 25: journal — record cancellation
        if run.journal_run_id:
            try:
                from prep.services.pipeline_journal import journal
                journal.run_cancelled(run.journal_run_id)
            except Exception:
                logger.debug("Journal cancel write failed", exc_info=True)
        else:
            # Phase 145 P1 review: a run hydrated at startup has no row of
            # its own, so nothing was journaled and the row of the pause it
            # was hydrated from (a park's, or the user's) stayed paused.
            # The U23 backstop rebuilt a marker from it on the next
            # restart, and the cancelled run came back PAUSED (finalize
            # too, since it hydrates on a recorded pause).
            self._close_paused_journal_row(project_id, group, None)

        # Phase 89 WS2: Release scheduler lock so other projects can proceed.
        # The _on_build_transition FAILED handler may also release, so check
        # is_held_by() to prevent double-release.
        if current_str and pipeline_scheduler.is_held_by(project_id):
            stage = StageId(current_str)
            _release_node = getattr(run, '_current_node_id', None)
            next_entry = pipeline_scheduler.release(project_id, stage, _release_node)
            if next_entry:
                self._resume_queued_pipeline(next_entry.project_id, next_entry.stage)

        # F-84: Rebuild revert — restore pre-rebuild snapshot after cancelling.
        # Runs after scheduler release so the restored data isn't clobbered
        # by a queued worker starting immediately.
        if was_rebuild:
            cancelled_attempt_id = run.rebuild_attempt_id
            attempt = self._rebuild_attempts.get(project_id)
            if (
                cancelled_attempt_id is not None
                and attempt is not None
                and attempt.attempt_id != cancelled_attempt_id
            ):
                logger.info(
                    "Keeping newer rebuild attempt %s while old attempt %s is cancelled",
                    attempt.attempt_id, cancelled_attempt_id,
                )
            else:
                self._force_from_start_runs.discard(project_id)
            if cancelled_attempt_id is not None:
                self._drop_terminal_attempt_runs(project_id, cancelled_attempt_id)
            if revert:
                # DEC-8: only the explicit confirmation route restores an
                # attempt manifest. Legacy cancellation never overlays a
                # backup over files another actor may have changed.
                logger.info(
                    "[%s] Rebuild cancelled; attempt-scoped restore awaits confirmation",
                    project_id,
                )

        # Cancel discards the run — clear the user-pause marker so a
        # subsequent restart does not resurrect the cancelled run as
        # paused. An attempt-owned terminal run's retirement already cleared
        # its marker and closed its paused journal row.
        if was_rebuild and run.is_terminal and run.rebuild_attempt_id is not None:
            return True
        try:
            RecoveryManager.clear_user_pause_marker(project_id, group)
        except Exception:
            logger.debug("User pause marker clear failed on cancel", exc_info=True)

        return True

    def _drop_terminal_attempt_runs(self, project_id: str, attempt_id: str) -> None:
        """Retire terminal runs only after their owned cancel has completed."""
        with self._lock:
            stopped = [
                (key, item) for key, item in self._runs.items()
                if key[0] == project_id and item.is_terminal
                and item.rebuild_attempt_id == attempt_id
            ]
            for key, _item in stopped:
                self._runs.pop(key, None)
        for key, item in stopped:
            self._retire_dropped_run(project_id, key[1], item)

    # Phase 118 U15: per-stage file wipe map. The previous
    # `_REBUILD_WIPE_FILES_BY_GROUP` deleted ALL files for an entire
    # group at rebuild start, before ANY stage actually re-ran. Result:
    # the user starts a rebuild, looks at the dashboard, and sees every
    # downstream stage immediately flip to "No run data / Waiting for X"
    # — even though the rebuild has only touched stage 1 so far. The
    # user explicitly objected: "no stage should be reset or unset or
    # even prepared to be replaced UNTIL new data has been rebuilt."
    #
    # The fix maps each stage to ONLY the files it produces. The
    # wipe runs per-stage at run-start (in `_advance_pipeline`), so
    # downstream stages keep their prior data on disk until each one
    # is itself about to be re-run. If the user stops mid-rebuild,
    # the un-wiped stages still have their prior data intact —
    # nothing lost.
    _STAGE_WIPE_FILES: dict[Any, list[str]] = {
        # Fast Sync (stages 1-5). Note: structural is intentionally
        # not wiped — `trace_manifest.json` and `trace_nodes.jsonl`
        # are the structural worker's own atomic-rename outputs.
        # If we wiped them here, the dashboard would briefly see
        # `trace.exists=false` even with our U8 guard.
        # Pipeline-run-metadata is a stage-1 wipe target — it
        # carries stale resume decisions across runs.
        # (filled in below by stage_id; lazy-initialised at first use)
    }

    # F-87 (legacy / kept for diff context): grouped wipe map. Now used
    # only as the source-of-truth for what each stage produces — not
    # for upfront mass wiping. See `_STAGE_WIPE_FILES_BY_STAGE` for the
    # active per-stage breakdown derived from this.
    _REBUILD_WIPE_FILES_BY_GROUP = {
        "fast_sync": [
            # Edge Discovery cache
            "trace_inferred_edges.jsonl",
            "trace_inferred_hashes.json",
            "trace_inferred_manifest.json",
            # Fast Catalogue / Validation output
            "trace_augmented.jsonl",
            "trace_augment_manifest.json",
            "validation_manifest.json",
            # Knowledge Embedding (Fast Sync stage 5)
            "knowledge_documents.json",
            "knowledge_embeddings.npy",
            "knowledge_manifest.json",
        ],
        "deep_enrichment": [
            # Deep Reasoning
            "trace_epistemic.jsonl",
            "trace_epistemic_manifest.json",
            # Group Reasoning
            "trace_group_reasoning.jsonl",
            "group_reasoning_manifest.json",
            # Cluster Synthesis
            "trace_modules.jsonl",
            "trace_modules_manifest.json",
            "trace_cluster_swarm_synthesis.json",
            # Deepening + Deep Knowledge manifests
            "deepening_manifest.json",
            "deep_knowledge_manifest.json",
        ],
        "finalize": [
            # Atlas
            "atlas.json",
            "atlas_prev.json",
            "atlas_manifest.json",
            "atlas_segments_manifest.json",
            "atlas_routing.json",
            "atlas_routing_embeddings.npy",
            "atlas_updated.signal",
            # Rules / Concepts / Audit / Antibodies
            "rules_manifest.json",
            "concepts_manifest.json",
            "audit_manifest.json",
            "antibodies_manifest.json",
        ],
        "global": [
            # Pipeline run metadata (stale resume decisions)
            "pipeline_run_metadata.json",
        ],
    }

    # Group chain order: each rebuild scope wipes its own group PLUS any
    # downstream groups that will re-run via auto-chain. "global" is always
    # wiped. A fast_sync rebuild chains through deep + finalize, so all three
    # group lists get wiped. A deep_enrichment rebuild chains into finalize but
    # leaves fast_sync outputs intact (Stage 5 never runs). A finalize rebuild
    # only wipes finalize.
    _REBUILD_WIPE_CHAIN = ["fast_sync", "deep_enrichment", "finalize"]

    # Phase 118 U15: per-stage file map for deferred wipe. Each stage's
    # files are wiped right before that stage runs, NOT upfront.
    # Derived from _REBUILD_WIPE_FILES_BY_GROUP but split by stage.
    _STAGE_WIPE_FILES_BY_STAGE: dict[str, list[str]] = {
        # Fast Sync
        "structural": [],  # NEVER wipe — atomic-overwrite outputs (see U8 / trace.exists guard)
        "inferred_edges": [
            "trace_inferred_edges.jsonl",
            "trace_inferred_hashes.json",
            "trace_inferred_manifest.json",
        ],
        "catalogue": [
            "trace_augmented.jsonl",
            "trace_augment_manifest.json",
            # Wipe pipeline_run_metadata.json on the FIRST stage that touches
            # incremental state (catalogue), so stale resume decisions don't
            # confuse this rebuild. Stage 1 (structural) is left intact.
            "pipeline_run_metadata.json",
        ],
        "validation": ["validation_manifest.json"],
        "knowledge": [
            "knowledge_documents.json",
            "knowledge_embeddings.npy",
            "knowledge_manifest.json",
        ],
        # Deep Enrichment
        "enrichment": [
            "trace_epistemic.jsonl",
            "trace_epistemic_manifest.json",
        ],
        "group_reasoning": [
            "trace_group_reasoning.jsonl",
            "group_reasoning_manifest.json",
        ],
        "clustering": [
            "trace_modules.jsonl",
            "trace_modules_manifest.json",
            "trace_cluster_swarm_synthesis.json",
        ],
        "deepening": ["deepening_manifest.json"],
        "deep_knowledge": ["deep_knowledge_manifest.json"],
        # Finalize
        "atlas": [
            "atlas.json",
            "atlas_prev.json",
            "atlas_manifest.json",
            "atlas_segments_manifest.json",
            "atlas_routing.json",
            "atlas_routing_embeddings.npy",
            "atlas_updated.signal",
        ],
        "rules": ["rules_manifest.json"],
        "concepts": ["concepts_manifest.json"],
        "audit": ["audit_manifest.json"],
        "antibodies": ["antibodies_manifest.json"],
    }

    def _wipe_stage_files_for_rebuild(
        self,
        project_id: str,
        stage_value: str,
        pfl: Any = None,
        *,
        attempt: Any = None,
    ) -> None:
        """Phase 118 U15: per-stage file wipe at rebuild stage-start.

        Replaces the upfront `_wipe_rebuild_caches` group-wide wipe.
        Called right before each stage's worker dispatches when this
        project is in `_force_from_start_runs`. Wipes ONLY the named
        stage's outputs — downstream stages keep their prior data
        intact until each one is itself about to re-run.

        ``attempt`` is the rebuild attempt that owns the dispatching run
        (``_attempt_for_run``), which records each file's pre-attempt state
        and each deletion. None records nothing: a forced solo Regenerate's
        wipe is not part of any rebuild attempt.

        Idempotent: re-wiping a stage that already has no files is a
        no-op.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
        except Exception:
            return
        files = self._STAGE_WIPE_FILES_BY_STAGE.get(stage_value, [])
        if not files:
            return
        if attempt is not None:
            attempt.record_stage_outputs(idx_dir, stage_value)
        deleted = []
        for fname in files:
            fpath = idx_dir / fname
            if attempt is not None:
                attempt.record(fpath, idx_dir)
                attempt.save(idx_dir)
            if fpath.exists():
                try:
                    fpath.unlink()
                    deleted.append(fname)
                except Exception:
                    pass
                if attempt is not None:
                    attempt.record_deletion(fpath, idx_dir)
                    attempt.save(idx_dir)
        if deleted:
            logger.info(
                "[%s] U15 per-stage wipe (stage=%s): removed %d files",
                project_id, stage_value, len(deleted),
            )
            if pfl:
                pfl.decision("stage_wipe_for_rebuild", "wiped", {
                    "stage": stage_value,
                    "files": deleted,
                })

    def _wipe_files_for_scope(self, scope: str) -> list[str]:
        """Return the list of files to wipe for a rebuild scope.

        Wipes the scope's own group, all downstream groups (which auto-chain
        from it), and global files. Unknown scopes fall back to wiping
        everything for safety.
        """
        chain = self._REBUILD_WIPE_CHAIN
        try:
            idx = chain.index(scope)
        except ValueError:
            idx = 0  # unknown scope — wipe everything
        files: list[str] = list(self._REBUILD_WIPE_FILES_BY_GROUP.get("global", []))
        for g in chain[idx:]:
            files.extend(self._REBUILD_WIPE_FILES_BY_GROUP.get(g, []))
        return files

    def _wipe_rebuild_caches(
        self,
        project_id: str,
        pfl: Any = None,
        scope: str = "fast_sync",
    ) -> bool:
        """Remove worker-level caches at rebuild start (F-87).

        Lets each stage's worker re-run end-to-end instead of short-
        circuiting on content-hash matches. Preserves project config
        (project.json, repo_policy.json) and all backup sources
        (_golden, run checkpoints, branch snapshots).

        ``scope`` gates which groups' outputs get wiped — a
        ``deep_enrichment`` rebuild must leave Stage 5's
        ``trace_augmented.jsonl`` alone because Stage 5 won't run to
        regenerate it. See ``_REBUILD_WIPE_FILES_BY_GROUP``.

        Also clears stale in-memory orchestrator state so the UI doesn't
        show ghost spinners from a paused/cancelled run when a fresh
        rebuild starts (F-87 extension): per-project BuildSlot entries
        and non-fast_sync state machine runs that would survive a
        Rebuild button click otherwise.
        """
        attempt = None
        fresh_attempt = False
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
            from .rebuild_attempt import RebuildAttempt
            continuation_id = getattr(self._parking, "rebuild_attempt_id", None)
            barrier_up = self._rebuild_barrier_up(project_id)
            # Installed under self._lock: a run's scope completion decides
            # against the attempt standing in the same lock (finding 2).
            with self._lock:
                if project_id in self._rollback_fences:
                    # Minor (e): this start passed the fence check, then a
                    # rollback took the fence. Stop before anything
                    # destructive: no attempt, checkpoint or store clear.
                    logger.info(
                        "[%s] Forced setup stopped: a rebuild rollback is in progress",
                        project_id,
                    )
                    return False
                existing = self._rebuild_attempts.get(project_id)
                if (
                    existing is not None
                    and existing.attempt_id == continuation_id
                    and project_id in self._force_from_start_runs
                    and barrier_up
                ):
                    attempt = existing
                else:
                    attempt = RebuildAttempt.create(scope)
                    fresh_attempt = True
                    self._rebuild_attempts[project_id] = attempt
            if fresh_attempt:
                attempt.save(idx_dir)

            # F-87c: A fresh attempt snapshots before its first wipe. A
            # continuation keeps the original checkpoint, never a mid-run one.
            try:
                if fresh_attempt:
                    from prep.services.pipeline_checkpoint import create_checkpoint
                    pre_cp_id = attempt.checkpoint_id
                    cp_path = create_checkpoint(idx_dir, pre_cp_id, "pre_rebuild")
                    if cp_path:
                        logger.info(
                            "[%s] F-87c: pre-rebuild checkpoint saved at %s",
                            project_id, cp_path,
                        )
                        if pfl:
                            pfl.decision("pre_rebuild_checkpoint", "saved", {
                                "path": str(cp_path),
                            })
            except Exception:
                logger.debug(
                    "Pre-rebuild checkpoint failed; rollback will retain the barrier",
                    exc_info=True,
                )

            # Phase 118 U15: REMOVED the upfront group-wide file wipe.
            # Files are now wiped per-stage at stage-start (see
            # _wipe_stage_files_for_rebuild and the call site in
            # _advance_pipeline). This way, downstream stages keep
            # their prior data on disk until each one is itself about
            # to be re-run — fixing the user-reported "all stages flip
            # to no-data the moment rebuild starts" problem.
            #
            # The pre-rebuild checkpoint above is still saved upfront
            # so F-84 cancel-revert always has a safety net.
            logger.info(
                "[%s] U15 rebuild start: per-stage wipe deferred (scope=%s)",
                project_id, scope,
            )
            if pfl:
                pfl.decision("rebuild_cache_wipe", "deferred", {
                    "scope": scope,
                    "policy": "per_stage_at_run_start (Phase 118 U15)",
                })
        except Exception:
            if attempt is not None and self._rebuild_attempts.get(project_id) is attempt:
                self._rebuild_attempts.pop(project_id, None)
            logger.debug("cache wipe failed (non-fatal)", exc_info=True)

        # Phase 145 M1 (Task 2 follow-up): record the wipe before it happens,
        # the safe direction (as Phase 128 drops the success marker first).
        # If the chain stops before finalize runs again, nothing is running
        # and the scoped barrier has cleared, so /pipeline/status would
        # otherwise serve finalize's last journal run over emptied stores.
        self._record_rebuild_wiped(project_id, _REBUILD_WIPED_GROUPS)

        # Clear derived finalize-stage SQLite stores so the rebuild
        # doesn't inherit stale concepts/antibodies. The files wiped
        # above are re-generated by the rebuild run, but the SQLite
        # rows (concepts from stage 13, antibodies from stage 15) would
        # otherwise persist from the prior run. Observations are
        # user-authored and deliberately preserved.
        try:
            from prep.services.concept_store import concept_store
            cleared = concept_store.clear_project(project_id)
            attempt = self._rebuild_attempts.get(project_id)
            if attempt is not None and cleared:
                attempt.mark_store_cleared(
                    "concepts", "concepts: pre-rebuild SQLite rows were not snapshotted",
                )
                attempt.save(idx_dir)
        except Exception:
            logger.debug("concept_store.clear_project failed during rebuild (non-fatal)", exc_info=True)
        try:
            from prep.services.antibody_store import antibody_store
            cleared = antibody_store.clear_project(project_id)
            attempt = self._rebuild_attempts.get(project_id)
            if attempt is not None and cleared:
                attempt.mark_store_cleared(
                    "antibodies", "antibodies: pre-rebuild SQLite rows were not snapshotted",
                )
                attempt.save(idx_dir)
        except Exception:
            logger.debug("antibody_store.clear_project failed during rebuild (non-fatal)", exc_info=True)

        # F-87b: Clear stale BuildOrchestrator slots + other-group state
        # machines so the UI doesn't keep showing a paused stage's spinner
        # from a previous run. fast_sync itself gets a fresh state machine
        # inside _start_group.
        try:
            from prep.services.build_orchestrator import STAGE_BUILD_TYPES
            self._orchestrator.clear_project(project_id, build_types=STAGE_BUILD_TYPES)
        except Exception:
            logger.debug("clear_project on BuildOrchestrator failed (non-fatal)", exc_info=True)
        try:
            with self._lock:
                # Drop deep_enrichment + finalize runs from a prior paused/cancelled
                # state. fast_sync is about to be overwritten in _start_group so
                # leave it alone — removing here would lose the new run's key.
                # Never an active run: rebuild_blocker refuses the rebuild
                # over one, and one that started since must keep its state
                # machine so _start_group's guard sees it.
                doomed = [
                    (k, run) for k, run in self._runs.items()
                    if k[0] == project_id and k[1] != "fast_sync" and not run.is_active
                ]
                for k, _run in doomed:
                    del self._runs[k]
            # Phase 145 P1 review: a dropped run's pause must not outlive
            # it. Its marker and its journal row (paused) would make a
            # restart during this rebuild hydrate it again beside the new
            # run (two paused groups, F-64), and Resume on it would run the
            # group over a half-rebuilt one. Parking made this common: the
            # natural reaction to a parked rebuild is Rebuild All again.
            for k, dropped in doomed:
                self._retire_dropped_run(project_id, k[1], dropped)
        except Exception:
            logger.debug("Stale run cleanup failed (non-fatal)", exc_info=True)

        # F-87b: Emit pipeline_status so the UI sees the cleared state
        # immediately instead of waiting for the next poll.
        try:
            self._emit_pipeline_status(project_id)
        except Exception:
            pass
        return True

    @staticmethod
    def _retire_dropped_run(
        project_id: str, group: str, run: PipelineGroupStateMachine,
    ) -> None:
        """Retire the pause of a run a rebuild drops (F-87b): clear its
        pause marker, and close its journal row as cancelled when it is the
        paused one. Non-fatal."""
        try:
            RecoveryManager.clear_user_pause_marker(project_id, group)
        except Exception:
            logger.debug("User pause marker clear failed", exc_info=True)
        if run.is_paused:
            PipelineOrchestrator._close_paused_journal_row(
                project_id, group, run.journal_run_id,
            )

    @staticmethod
    def _close_paused_journal_row(
        project_id: str, group: str, run_id: str | None,
    ) -> None:
        """Close as cancelled the journal row that records a discarded
        run's pause, so the U23 backstop cannot rebuild a pause marker from
        it on the next restart and hydrate the run PAUSED again.

        ``run_id`` is the run's own row. A run hydrated at startup has none
        (``None``); its group's latest row, if paused, is the one the
        backstop would read. A row that is not paused is left alone.
        Non-fatal."""
        try:
            from prep.services.pipeline_journal import journal

            if run_id is None:
                latest = journal.get_latest_run(project_id, group)
                if latest is not None and latest.status == "paused":
                    run_id = latest.run_id
            if run_id is not None:
                entry = journal.get_run(run_id)
                if entry is not None and entry.status == "paused":
                    journal.run_cancelled(run_id)
        except Exception:
            logger.debug(
                "Journal close for discarded %s/%s failed", project_id, group, exc_info=True,
            )

    @staticmethod
    def _close_unrecorded_pause_row(run: PipelineGroupStateMachine) -> None:
        """Close as cancelled the journal row of a PAUSED run that was
        dropped before its pause (or park) recorded itself.

        P1 follow-up review: such a pause records nothing, so ``run_paused``
        never reached the row, ``_retire_dropped_run`` (F-87b's drop) closes
        only a paused row, and the F-84 revert none: it stayed running, its
        heartbeat thread beating, until a restart's sweep marked it crashed
        and the dashboard offered to resume a run the rebuild had discarded.
        Only a running row is closed here and only a paused one there, so
        whichever of F-87b's drop and the pause comes last, the row is
        closed once. Non-fatal."""
        if not run.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal

            entry = journal.get_run(run.journal_run_id)
            if entry is not None and entry.status == "running":
                journal.run_cancelled(run.journal_run_id)
        except Exception:
            logger.debug(
                "Journal close for dropped %s/%s failed", run.project_id, run.group,
                exc_info=True,
            )

    def _revert_runless_rebuild(self, project_id: str) -> None:
        """F-84 for a rebuild whose cancel finds no run: the dashboard
        dismissing a zombie card, or a restart that hydrated nothing.

        Integration review BACK-1: this reverted whenever the rebuild flag
        was set. After a restart mid-Rebuild-All fast_sync has no run, so
        Stop rebuild's cancel of fast_sync reverted, and the revert dropped
        the live deep enrichment run without cancelling it. BACK-2: the flag
        also outlived a Regenerate or a Rebuild Enrichment, and a later
        cancel overlaid a backup onto the index. Now it reverts only while a
        rebuild is in flight (its barrier is up) and the project has no
        registered run at all, decided under our lock with the flag's
        discard. Otherwise the flag stays for the live run's own cancel,
        which reverts the usual way.
        """
        if project_id not in self._force_from_start_runs:
            return
        if not self._rebuild_barrier_up(project_id):
            return
        with self._lock:
            if project_id not in self._force_from_start_runs:
                return  # another cancel has reverted it
            if any(key[0] == project_id for key in self._runs):
                return
            self._force_from_start_runs.discard(project_id)
        # Outside the lock: confirmation owns restoration, never this legacy
        # no-run cancel (which previously overlaid a whole backup).
        logger.info("[%s] Runless rebuild cancel leaves its attempt manifest for confirmation", project_id)

    def _load_rebuild_attempt(self, project_id: str, idx_dir: Path) -> Any:
        """Return an attempt only when its persisted manifest is readable."""
        from .rebuild_attempt import RebuildAttempt

        persisted = RebuildAttempt.load(idx_dir)
        if persisted is None:
            return None
        current = self._rebuild_attempts.get(project_id)
        return current if current is not None and current.attempt_id == persisted.attempt_id else persisted

    def _record_attempt_run(self, run: PipelineGroupStateMachine) -> None:
        """Persist the journal identity that proves ownership after restart."""
        attempt_id = run.rebuild_attempt_id
        if attempt_id is None or run.journal_run_id is None:
            return
        attempt = self._rebuild_attempts.get(run.project_id)
        if attempt is None or attempt.attempt_id != attempt_id:
            return
        if attempt.bind_run(run.group, run.journal_run_id):
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            attempt.save(Path(project_index_dir(require_project(run.project_id))))

    def _attempt_stage_files(
        self, attempt: Any, stage: str, manifest_filename: str | None = None,
    ) -> set[str]:
        """Every file an attempt tracks for ``stage``: its declared outputs,
        output file and manifest, and its wipe-map files."""
        files = attempt.stage_files(stage)
        files.update(self._STAGE_WIPE_FILES_BY_STAGE.get(stage, []))
        if manifest_filename:
            files.add(manifest_filename)
        return files

    def _record_attempt_stage_files(self, run: PipelineGroupStateMachine, stage: StageId) -> None:
        """Record the current state of a stage's files for its owning attempt."""
        attempt = self._attempt_for_run(run)
        if attempt is None:
            return
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            idx_dir = Path(project_index_dir(require_project(run.project_id)))
            attempt.record_stage_result(idx_dir, self._attempt_stage_files(attempt, stage.value))
            attempt.save(idx_dir)
        except Exception:
            logger.exception(
                "Recording %s's files for rebuild attempt %s failed",
                stage.value, attempt.attempt_id,
            )

    @contextmanager
    def _attempt_owned_writes(
        self, run: PipelineGroupStateMachine, stages: tuple[str, ...],
    ) -> Iterator[None]:
        """Record, around a writer the attempt's own run calls outside any
        stage's worker, the files of ``stages`` it may rewrite: their
        pre-attempt state first (if not yet recorded), then what the writer
        left as the attempt's writes. A run outside an attempt records
        nothing."""
        attempt = self._attempt_for_run(run)
        if attempt is None:
            yield
            return
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project

        idx_dir = Path(project_index_dir(require_project(run.project_id)))
        files: set[str] = set()
        for stage in stages:
            files |= self._attempt_stage_files(attempt, stage)
        for filename in files:
            attempt.record(idx_dir / filename, idx_dir)
        try:
            yield
        finally:
            try:
                attempt.record_stage_result(idx_dir, files)
                attempt.save(idx_dir)
            except Exception:
                logger.exception(
                    "Recording post-flight writes for rebuild attempt %s failed",
                    attempt.attempt_id,
                )

    def _recording_attempt_exit(
        self, worker: Any, project_id: str, attempt_id: str, stage: str,
    ) -> Any:
        """Wrap an attempt-owned stage worker so its own exit is recorded.

        Review round 3, finding 1: an interrupted stage's files belong to
        the attempt only up to the moment the attempt's worker for that
        stage exits. The wrapper's ``finally`` runs on the worker thread as
        the worker function returns or raises (a failure, a cooperative
        cancel after its flush, a pause flush, or completion), before the
        thread ends, so a confirmation that joins the thread has seen it.
        A worker superseded by a stuck-slot retry leaves the stage to the
        retry.
        """
        def attempt_worker(slot: Any, progress_cb: Any) -> Any:
            try:
                return worker(slot, progress_cb)
            finally:
                if getattr(slot, "thread", None) is threading.current_thread():
                    self._record_attempt_stage_exit(project_id, attempt_id, stage)

        return attempt_worker

    def _record_attempt_stage_exit(self, project_id: str, attempt_id: str, stage: str) -> None:
        """Record and freeze ``stage`` for the attempt whose worker exited."""
        with self._lock:
            attempt = self._rebuild_attempts.get(project_id)
        if attempt is None or attempt.attempt_id != attempt_id:
            return
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            idx_dir = Path(project_index_dir(require_project(project_id)))
            if attempt.record_stage_exit(idx_dir, stage, self._attempt_stage_files(attempt, stage)):
                attempt.save(idx_dir)
        except Exception:
            logger.exception(
                "Recording the exit of %s for rebuild attempt %s failed", stage, attempt_id,
            )

    def _in_flight_stage_files(self, project_id: str, attempt: Any) -> frozenset[str]:
        """Files of the attempt's stages whose worker is running now."""
        live_types = {
            slot.build_type for slot in self._orchestrator.all_slots(project_id)
            if slot.thread is not None and slot.thread.is_alive()
            and getattr(slot.cancel_token, "attempt_id", None) == attempt.attempt_id
        }
        files: set[str] = set()
        for stage in attempt.interrupted_stages():
            try:
                build_type = STAGE_BUILD_TYPE[StageId(stage)]
            except (KeyError, ValueError):
                continue
            if build_type in live_types:
                files |= self._attempt_stage_files(attempt, stage)
        return frozenset(files)

    def _attempt_for_run(self, run: PipelineGroupStateMachine) -> Any:
        """Return the attempt only while this registered run still owns it."""
        attempt_id = run.rebuild_attempt_id
        if attempt_id is None:
            return None
        with self._lock:
            attempt = self._rebuild_attempts.get(run.project_id)
            if (
                attempt is None
                or attempt.attempt_id != attempt_id
                or self._runs.get((run.project_id, run.group)) is not run
            ):
                return None
            return attempt

    def _complete_rebuild_scope(self, run: PipelineGroupStateMachine) -> bool:
        """Clear a scope boundary only for the run and manifest that own it.

        A run no attempt owns finishes its barrier's scope as before DEC-8,
        whatever attempt is left over (review round 2, finding 4): an
        unrelated barrier (a reset's) clears at its boundary, and so does a
        rebuild barrier whose scope a plain run has now rebuilt, which also
        retires the attempt (its rollback no longer describes the index).
        An attempt's own run clears only while that attempt is current.
        """
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project
        from prep.services.pipeline.recovery import maybe_clear_scoped_barrier, read_reset_barrier

        attempt_id = run.rebuild_attempt_id
        if attempt_id is None:
            disk = self._scope_owner_on_disk(run.project_id)
            with self._lock:
                # Atomic with attempt installation (_wipe_rebuild_caches takes
                # this lock): the barrier and attempt that stand now must be
                # the ones that stood when this run was admitted. The barrier
                # read and unlink stay inside: a rebuild that reuses this
                # barrier and installs its attempt in between would otherwise
                # lose its barrier.
                info = read_reset_barrier(run.project_id)
                if info is None:
                    return False
                owner = (info.get("written_at"), self._scope_owner_locked(run.project_id, disk)[1])
                if run.scope_owner is None:
                    # Admitted without a record of it: only a barrier no
                    # attempt claims may be cleared.
                    if owner[1] is not None:
                        return False
                elif owner != run.scope_owner:
                    return False
                if not maybe_clear_scoped_barrier(run.project_id, completed_group=run.group):
                    return False
            if info.get("reason") == "rebuild" and owner[1] is not None:
                self.retire_rebuild_attempt(run.project_id, attempt_id=owner[1])
            return True
        with self._lock:
            current = self._rebuild_attempts.get(run.project_id)
            if (
                current is not None and current.attempt_id != attempt_id
            ) or (
                attempt_id is not None
                and self._runs.get((run.project_id, run.group)) is not run
            ):
                return False
        idx_dir = Path(project_index_dir(require_project(run.project_id)))
        persisted = self._load_rebuild_attempt(run.project_id, idx_dir)
        if persisted is not None and persisted.attempt_id != attempt_id:
            return False
        if attempt_id is not None and persisted is None:
            return False
        if not maybe_clear_scoped_barrier(
            run.project_id, completed_group=run.group,
            expected_attempt_id=attempt_id,
        ):
            return False
        if attempt_id is not None:
            return self._finish_rebuild_attempt(run.project_id, attempt_id=attempt_id)
        return True

    def _scope_owner_now(self, project_id: str) -> tuple[float | None, str | None]:
        disk = self._scope_owner_on_disk(project_id)
        with self._lock:
            return self._scope_owner_locked(project_id, disk)

    @staticmethod
    def _scope_owner_on_disk(project_id: str) -> tuple[float | None, str | None]:
        """The reset barrier's written_at and the persisted attempt id: file
        reads, done before taking self._lock (review round 4, item 2)."""
        from prep.core.project_registry import project_index_dir
        from prep.services.pipeline.recovery import read_reset_barrier
        from prep.services.project_helpers import require_project

        from .rebuild_attempt import RebuildAttempt

        try:
            info = read_reset_barrier(project_id)
        except Exception:
            info = None
        try:
            persisted = RebuildAttempt.load(Path(project_index_dir(require_project(project_id))))
        except Exception:
            persisted = None
        return (
            info.get("written_at") if info else None,
            persisted.attempt_id if persisted is not None else None,
        )

    def _scope_owner_locked(
        self, project_id: str, disk: tuple[float | None, str | None],
    ) -> tuple[float | None, str | None]:
        """With ``self._lock`` held: the barrier read beforehand and the
        attempt in memory (else the persisted one). An attempt installed
        after the read is still seen here, since installation takes the
        lock; a barrier rewritten after it only makes a later clear refuse,
        the safe direction."""
        current = self._rebuild_attempts.get(project_id)
        return disk[0], current.attempt_id if current is not None else disk[1]

    def retire_rebuild_attempt(self, project_id: str, *, attempt_id: str | None = None) -> bool:
        """Drop the project's rebuild attempt, in memory and its manifest,
        restoring nothing. With ``attempt_id``, only while that attempt is
        the current one. Used where the attempt's barrier is cleared
        without a rollback: a reset, an explicit barrier clear, a plain
        Stop, a refused forced start, a discard, and startup with no
        rebuild barrier left. True when no matching attempt remains."""
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project

        from .rebuild_attempt import RebuildAttempt

        with self._lock:
            current = self._rebuild_attempts.get(project_id)
            if current is not None and attempt_id in (None, current.attempt_id):
                self._rebuild_attempts.pop(project_id, None)
        idx_dir = Path(project_index_dir(require_project(project_id)))
        manifest = idx_dir / "rebuild_attempt.json"
        if attempt_id is not None:
            persisted = RebuildAttempt.load(idx_dir)
            if persisted is None or persisted.attempt_id != attempt_id:
                # Not this attempt's manifest (a newer one, or unreadable):
                # leave it; the requested attempt is already gone.
                return True
        try:
            manifest.unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not retire the rebuild attempt of %s", project_id)
            return False
        logger.info("[%s] Rebuild attempt retired without a rollback", project_id)
        return True

    def _finish_rebuild_attempt(self, project_id: str, *, attempt_id: str) -> bool:
        """Retire only the matching durable attempt after its scope completes."""
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project

        idx_dir = Path(project_index_dir(require_project(project_id)))
        attempt = self._load_rebuild_attempt(project_id, idx_dir)
        if attempt is None or attempt.attempt_id != attempt_id:
            return False
        with self._lock:
            current = self._rebuild_attempts.get(project_id)
            if current is not None and current.attempt_id == attempt_id:
                self._rebuild_attempts.pop(project_id, None)
        try:
            (idx_dir / "rebuild_attempt.json").unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not retire completed rebuild attempt for %s", project_id)
            return False
        return True

    def rebuild_rollback_preview(self, project_id: str) -> dict[str, Any]:
        """Describe attempt-owned changes without modifying the index."""
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project

        idx_dir = Path(project_index_dir(require_project(project_id)))
        attempt = self._load_rebuild_attempt(project_id, idx_dir)
        if attempt is None:
            return {
                "attempt_id": None, "files": [], "conflicts": [], "missing_evidence": [],
                "missing_checkpoint": True, "rerun_stages": [], "in_flight": [], "to_restore": [],
            }
        return attempt.preview(idx_dir, self._in_flight_stage_files(project_id, attempt))

    def confirm_rebuild_rollback(self, project_id: str, attempt_id: str) -> dict[str, Any]:
        """Cancel and drain only this attempt before restoring its owned files.

        Unknown run or worker ownership is a refusal, never an invitation to
        assign the requested attempt ID. The caller retains the barrier for a
        refusal or incomplete restore so recovery evidence remains available.

        The project's rollback fence is held throughout, from the ownership
        check through the barrier clear and manifest retirement: no run of
        the project is admitted meanwhile, and a second confirmation or
        discard is refused with RebuildRollbackInProgress.
        """
        with self._rollback_fence(project_id):
            return self._confirm_rebuild_rollback(project_id, attempt_id)

    def _confirm_rebuild_rollback(self, project_id: str, attempt_id: str) -> dict[str, Any]:
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project

        idx_dir = Path(project_index_dir(require_project(project_id)))
        attempt = self._load_rebuild_attempt(project_id, idx_dir)
        if attempt is None or attempt.attempt_id != attempt_id:
            raise ValueError("Rebuild attempt is no longer current or its manifest is unreadable")

        with self._lock:
            live = [
                run for key, run in self._runs.items()
                if key[0] == project_id and (run.is_active or run.is_paused)
            ]
        if any(run.rebuild_attempt_id != attempt_id for run in live):
            raise RuntimeError(
                "Rollback refused: a live run has unknown or different attempt ownership"
            )
        slots = list(self._orchestrator.all_slots(project_id))
        workers = [
            slot for slot in slots
            if slot.thread is not None and slot.thread.is_alive()
        ]
        if any(
            getattr(slot.cancel_token, "attempt_id", None) != attempt_id
            for slot in workers
        ):
            raise RuntimeError("Rollback refused: a worker has unknown or different attempt ownership")

        if live or workers:
            # Revalidate in each cancellation under the orchestrator lock: a
            # run registered after the first check must not be adopted here.
            self.cancel_live_runs(
                project_id, revert=False, rebuild_attempt_id=attempt_id,
            )
            deadline = time.monotonic() + self._rollback_drain_timeout
            for slot in workers:
                slot.thread.join(timeout=max(0, deadline - time.monotonic()))
            remaining_workers = [
                slot for slot in self._orchestrator.all_slots(project_id)
                if slot.thread is not None and slot.thread.is_alive()
            ]
            if remaining_workers:
                raise RuntimeError("Rebuild worker is still running; rollback was not applied")
            with self._lock:
                live = [
                    run for key, run in self._runs.items()
                    if key[0] == project_id and (run.is_active or run.is_paused)
                ]
            if live:
                raise RuntimeError("Rebuild run is still active; rollback was not applied")

        current = self._load_rebuild_attempt(project_id, idx_dir)
        if current is None or current.attempt_id != attempt_id:
            raise RuntimeError("Rebuild attempt changed before rollback; no files were restored")
        self._drop_terminal_attempt_runs(project_id, attempt_id)
        # The workers this confirmation cancelled and drained recorded their
        # own exits (_recording_attempt_exit); nothing else is recorded here.
        result = attempt.restore(idx_dir)
        if {"atlas", "rules"}.intersection(attempt.restored_stages(result["restored"])):
            # The atlas signal is never restored (it is untracked): a fresh
            # one tells MCP readers to reload the restored atlas and rules.
            from .post_flight import PostFlightActions

            PostFlightActions.write_atlas_signal(idx_dir)
        result["barrier_cleared"] = False
        if result["complete"]:
            restored = [
                relative for relative, entry in attempt._snapshot()[0].items()
                if entry.get("restored")
            ]
            for stage in attempt.restored_stages(restored):
                try:
                    self.record_stage_restored(project_id, StageId(stage))
                except (ValueError, KeyError):
                    continue
            self._drop_terminal_attempt_runs(project_id, attempt_id)
            # While the manifest still names this attempt: a rebuild admitted
            # once it is retired writes and keeps its own barrier.
            result["barrier_cleared"] = self._clear_attempt_barrier(project_id, attempt_id)
        if not result["barrier_cleared"]:
            # Plan 2.4: the manifest stays for a retry, with this pass's
            # restorations recorded. A retry finds those files already in
            # their pre-attempt state, and the pass that completes marks
            # their stages restored.
            from .rebuild_attempt import RebuildAttempt

            persisted = RebuildAttempt.load(idx_dir)
            if persisted is not None and persisted.attempt_id == attempt_id:
                attempt.save(idx_dir)
            return result
        if not self._finish_rebuild_attempt(project_id, attempt_id=attempt_id):
            raise RebuildAttemptNotRetired(
                "Files were restored and the barrier cleared, but the rebuild attempt "
                "record could not be retired",
                result,
            )
        with self._lock:
            # A newer rebuild admitted meanwhile owns the flag now.
            if project_id not in self._rebuild_attempts:
                self._force_from_start_runs.discard(project_id)
        self._emit_pipeline_status(project_id)
        return result

    def discard_rebuild_attempt(self, project_id: str, attempt_id: str) -> dict[str, Any]:
        """Keep the current data: end the attempt without restoring anything.

        Decision D1, the explicit exit beside Restore (and after an
        incomplete one). Under the rollback fence and only for the current
        attempt: cancels the attempt's own live runs without revert and
        waits (bounded) for its workers, leaves every other run and worker
        alone, clears the barrier while the manifest still names the
        attempt, then retires the attempt. A cleared store's manifest is
        removed (as a restore would) so its stage re-runs; nothing else on
        disk changes.
        """
        with self._rollback_fence(project_id):
            return self._discard_rebuild_attempt(project_id, attempt_id)

    def _discard_rebuild_attempt(self, project_id: str, attempt_id: str) -> dict[str, Any]:
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project

        idx_dir = Path(project_index_dir(require_project(project_id)))
        attempt = self._load_rebuild_attempt(project_id, idx_dir)
        if attempt is None or attempt.attempt_id != attempt_id:
            raise ValueError("Rebuild attempt is no longer current or its manifest is unreadable")

        with self._lock:
            owned = [
                run.group for key, run in self._runs.items()
                if key[0] == project_id and (run.is_active or run.is_paused)
                and run.rebuild_attempt_id == attempt_id
            ]
        for group in owned:
            self._cancel_group(project_id, group, revert=False, rebuild_attempt_id=attempt_id)
        deadline = time.monotonic() + self._rollback_drain_timeout
        for slot in self._orchestrator.all_slots(project_id):
            if (
                slot.thread is not None and slot.thread.is_alive()
                and getattr(slot.cancel_token, "attempt_id", None) == attempt_id
            ):
                slot.thread.join(timeout=max(0, deadline - time.monotonic()))
                if slot.thread.is_alive():
                    # Minor (c): clearing the barrier and the fence now would
                    # let a still-writing worker run unfenced. Refuse as a
                    # confirmation does, keeping the attempt and barrier.
                    raise RuntimeError(
                        "Rebuild worker is still running; the current data was not kept yet",
                    )
        self._raise_if_attempt_replaced(project_id, idx_dir, attempt_id)

        # A cleared store's manifest describes rows that no longer exist:
        # the same rule as a restore removes it, so the stage re-runs.
        _conflicts, _missing, actions, _cp, _in_flight = attempt._restoration_plan(idx_dir)
        for relative in attempt._rerun_manifests():
            if relative in actions and actions[relative] is None:
                try:
                    (idx_dir / relative).unlink()
                except OSError:
                    logger.exception("[%s] Could not remove %s", project_id, relative)
        # Stages an earlier, incomplete confirmation restored are restored.
        files, _evidence, rerun_stages = attempt._snapshot()
        restored = [rel for rel, entry in files.items() if entry.get("restored")]
        for stage in attempt.restored_stages(restored):
            try:
                self.record_stage_restored(project_id, StageId(stage))
            except (ValueError, KeyError):
                continue

        result: dict[str, Any] = {
            "discarded": False,
            "barrier_cleared": self._clear_attempt_barrier(project_id, attempt_id),
            "rerun_stages": sorted(rerun_stages),
        }
        if not result["barrier_cleared"]:
            self._raise_if_attempt_replaced(project_id, idx_dir, attempt_id)
            return result
        if not self._finish_rebuild_attempt(project_id, attempt_id=attempt_id):
            raise RebuildAttemptNotRetired(
                "The barrier was cleared but the rebuild attempt record could not be retired",
                result,
            )
        result["discarded"] = True
        with self._lock:
            if project_id not in self._rebuild_attempts:
                self._force_from_start_runs.discard(project_id)
        self._emit_pipeline_status(project_id)
        return result

    @staticmethod
    def _raise_if_attempt_replaced(project_id: str, idx_dir: Path, attempt_id: str) -> None:
        """Minor (d): a newer attempt (or none) now owns the manifest: the
        requested one is stale, a refusal rather than a server error."""
        from .rebuild_attempt import RebuildAttempt

        current = RebuildAttempt.load(idx_dir)
        if current is None or current.attempt_id != attempt_id:
            raise ValueError(
                "Rebuild attempt is no longer current: a newer rebuild replaced it",
            )

    def _clear_attempt_barrier(self, project_id: str, attempt_id: str) -> bool:
        """Remove the rebuild barrier only while ``attempt_id`` owns it.

        True when no barrier of this attempt remains: removed now, already
        gone, or replaced by another operation's barrier (a reset's, which
        is not this rollback's to clear).
        """
        from prep.services.pipeline.recovery import clear_reset_barrier, read_reset_barrier

        try:
            info = read_reset_barrier(project_id)
            if info is None or info.get("reason") != "rebuild":
                return True
            if clear_reset_barrier(project_id, expected_attempt_id=attempt_id):
                return True
            return read_reset_barrier(project_id) is None
        except Exception:
            logger.exception("Rebuild barrier clear failed for %s", project_id)
            return False

    @staticmethod
    def _rebuild_barrier_up(project_id: str) -> bool:
        """True while a rebuild's reset barrier is up. The rebuild routes
        write reason ``rebuild``; the resets write their own reasons."""
        try:
            from prep.services.pipeline.recovery import read_reset_barrier

            info = read_reset_barrier(project_id)
        except Exception:
            logger.debug("Reset barrier read failed for %s", project_id, exc_info=True)
            return False
        return info is not None and info.get("reason") == "rebuild"

    def _revert_rebuild_to_backup(self, project_id: str) -> None:
        """Restore a project's pipeline data from the most recent backup.

        Called when the user cancels a rebuild (force_from_start) before
        it completed. Uses the pre_rebuild_* checkpoint (created by
        F-87c at rebuild start) if available, otherwise falls back to
        _golden / run checkpoints / branch snapshot. Best-effort — logs
        but doesn't raise.

        F-87d: performs an UNCONDITIONAL overlay of the backup files
        onto the index dir. The older `try_restore_from_backup` helper
        was designed for crash recovery and preserves current files
        that are larger than the backup — which is the wrong behavior
        for cancel-revert, where partial rebuild data is exactly what
        we want to discard.
        """
        pfl = self._get_file_logger(project_id)
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))

            # Pick the best backup source for a hard revert.
            # Priority: pre_rebuild_* (most recent) > _golden > run-* > branch_snapshot.
            best = None
            cp_root = idx_dir / ".checkpoints"
            if cp_root.is_dir():
                # pre_rebuild_* first — reverse-sorted by name picks newest timestamp.
                pre_dirs = sorted(
                    (d for d in cp_root.iterdir()
                     if d.is_dir() and d.name.startswith("pre_rebuild_")),
                    reverse=True,
                )
                if pre_dirs:
                    best = pre_dirs[0]
                elif (cp_root / "_golden").is_dir():
                    best = cp_root / "_golden"
                else:
                    runs = sorted(
                        (d for d in cp_root.iterdir()
                         if d.is_dir() and d.name.startswith("run-")),
                        reverse=True,
                    )
                    if runs:
                        best = runs[0]
            if best is None:
                # Fall back to branch snapshot
                try:
                    from prep.services.branch_backup_manager import (
                        read_branch_state, _sanitize_branch_name, SNAPSHOTS_DIR,
                    )
                    state = read_branch_state(idx_dir)
                    branch = state.get("branch")
                    if branch:
                        sd = idx_dir / SNAPSHOTS_DIR / _sanitize_branch_name(branch)
                        if sd.is_dir():
                            best = sd
                except Exception:
                    pass

            if best is None:
                logger.warning(
                    "[%s] Rebuild revert: no backup source available",
                    project_id,
                )
                if pfl:
                    pfl.log("cancel_revert", "No backup source available")
                return

            # Tell the project's running workers to stop before the backup
            # is copied over the index (integration review BACK-1). The
            # stop is cooperative, so this narrows the overlap and does not
            # close it (_cancel_running_runs_for_revert).
            self._cancel_running_runs_for_revert(project_id)

            import shutil
            restored = []
            for src in best.iterdir():
                if not src.is_file():
                    continue
                dst = idx_dir / src.name
                try:
                    shutil.copy2(str(src), str(dst))
                    restored.append(src.name)
                except Exception:
                    logger.debug("Revert copy failed: %s", src.name, exc_info=True)

            logger.info(
                "[%s] Rebuild revert: restored %d files from %s",
                project_id, len(restored), best.name,
            )
            if pfl:
                pfl.log(
                    "cancel_revert",
                    f"Reverted {len(restored)} files from {best.name}",
                )
        except Exception:
            logger.warning(
                "[%s] Rebuild revert failed (non-fatal) — state left as-is",
                project_id, exc_info=True,
            )

        # F-84: Drop stale state-machine entries so the UI's
        # `deep_enrichment.phase=cancelled` / `paused` cards disappear.
        # Without this the SidebarPipelineQueue keeps showing the
        # cancelled run forever and the GraphEnrichmentPipeline panel
        # keeps the per-stage paused styling. The backup data on disk is
        # now authoritative — the stale state machines have nothing to
        # contribute and would confuse resume detection.
        #
        # Integration review BACK-1: retire what the drop would orphan. A
        # running or queued run was cancelled before the copy, and is here
        # if the restore raised before it; a paused one is retired as
        # F-87b's drop retires one.
        self._cancel_running_runs_for_revert(project_id)
        try:
            with self._lock:
                dropped = [(k, run) for k, run in self._runs.items() if k[0] == project_id]
                for k, _run in dropped:
                    del self._runs[k]
            for k, run in dropped:
                if run.is_paused:
                    self._retire_dropped_run(project_id, k[1], run)
        except Exception:
            logger.debug("Failed to clear stale runs after revert", exc_info=True)

        # F-84: Emit fresh pipeline_status + queue_changed SSE events so the
        # dashboard re-fetches and clears the paused/cancelled UI state.
        try:
            from prep.core.events import get_event_bus
            bus = get_event_bus()
            self._emit_pipeline_status(project_id)
            bus.emit("queue_changed", {"reason": "rebuild_cancelled", "project_id": project_id})
        except Exception:
            logger.debug("SSE emit after revert failed (non-fatal)", exc_info=True)

    def _cancel_running_runs_for_revert(self, project_id: str) -> None:
        """Cancel the project's running or queued runs before the F-84
        revert copies its backup over the index. Non-fatal.

        Integration review BACK-1: the revert drops every run of the
        project, and dropped bare, a running one went on writing into the
        reverted index with the scheduler held; cancelled only after the
        copy, its worker could still write, or finish its stage and have the
        next one dispatched, into the reverted files. Each is cancelled the
        usual way while it is still registered, so its slot's FAILED
        listener finds it: the worker is told to stop and the scheduler
        slot, heartbeat and journal row are released and closed. The caller
        has discarded the rebuild flag, and the cancel passes revert=False
        besides, so it does not revert again. The caller's own run is
        cancelled already, and a pausing or cancelling run is the pause's or
        cancel's in flight to settle (_pause_group handles the drop).

        Nothing here waits for a worker to exit, and a worker flushes its
        partial results on a cancel as on a pause (cancellation.py), so one
        mid-batch, or a pausing run's flush, can still write after the copy,
        as the cancelled caller's own worker can. The window is the worker's
        last batch, no longer the rest of its stage.
        """
        try:
            with self._lock:
                live = [
                    key[1] for key, run in self._runs.items()
                    if key[0] == project_id
                    and run.state in (PipelineState.RUNNING, PipelineState.QUEUED)
                ]
            for group in live:
                self._cancel_group(project_id, group, revert=False)
        except Exception:
            logger.debug("Cancelling live runs before a revert failed", exc_info=True)

    def _pause_group(self, project_id: str, group: str, resuming: bool = False) -> bool:
        """Pause a running group using state machine events.

        RUNNING → PAUSING → PAUSED (proper first-class state).
        The current stage's worker cooperatively flushes partial results
        before stopping.  ``resume_paused()`` restarts from the paused
        stage — incremental workers skip already-done items.

        ``resuming`` marks a system pause (``system_pause``): the caller
        changes something and resumes right after, so a pause that finds the
        run finished continues the pipeline instead of ending it there. It
        records what it left paused for ``system_resume``.

        False when the group was not running, when a cancel or a failure
        ended the run before the pause recorded itself, or when a rebuild's
        drop (F-87b) or a revert (F-84) discarded the run before then.

        **Important**: We wait for the worker to actually finish flushing
        before transitioning to PAUSED.  Without this, the checkpoint
        captures pre-stage files and the worker's flush never completes.
        """
        with self._lock:
            key = (project_id, group)
            run = self._runs.get(key)
            if not run:
                return False

            current_str = run.current_stage

            # RUNNING → PAUSING
            if not run.transition(Event.PAUSE):
                return False
            # A system pause's record of this run is spent: the run ran
            # again since, so it is this pause's now, and a system resume
            # must not undo a user's pause of it.
            for spent in [k for k, r in self._system_paused.items() if r is run]:
                del self._system_paused[spent]
            if resuming:
                # This pause's record replaces an earlier one's, set only when
                # it leaves something paused: below, or by the park of the
                # group it continues into (_park_started_run).
                self._system_paused.pop(key, None)

        # Phase 118 U23: persist the pause marker IMMEDIATELY, before any
        # worker interaction or wait. The original code wrote the marker
        # at the end of the pause flow (after the 30s worker-flush wait
        # and the journal record). If the daemon was restarted during
        # the wait — or the worker completed its current LLM batch and
        # the manifest got written before pause propagated — the marker
        # was never persisted. Recovery then had no record of user
        # intent and the run looked just like an interrupted/cancelled
        # one (also recorded as 'cancelled' in the journal). The user's
        # pause was silently lost on restart. By writing first, we
        # guarantee that even if everything below fails, the next
        # daemon startup will see the marker and hydrate a PAUSED
        # state at the correct stage.
        try:
            RecoveryManager.write_user_pause_marker(project_id, group, current_str)
        except Exception:
            logger.debug("Early user pause marker write failed", exc_info=True)

        # Signal the worker to pause (not cancel)
        slot = None
        if current_str:
            stage = StageId(current_str)
            bt = STAGE_BUILD_TYPE[stage]
            self._orchestrator.pause(project_id, bt)

            # Wait for worker to cooperatively stop (bounded).
            # The worker checks cancel_token between batches, flushes
            # partial results, and raises PipelinePausedError which
            # transitions the slot to inactive.
            import time as _time
            slot = self._orchestrator._slots.get((project_id, bt))
            if slot:
                _slot_was_active = slot.is_active
                _deadline = _time.monotonic() + 30  # 30s max wait
                while slot.is_active and _time.monotonic() < _deadline:
                    _time.sleep(0.5)
                if slot.is_active:
                    logger.warning(
                        "Pause timeout: worker for %s/%s still active after 30s "
                        "— forcing PAUSED transition (data may be partially flushed)",
                        project_id, group,
                    )
                elif _slot_was_active and slot.phase == BuildPhase.COMPLETED:
                    # The worker returned instead of flushing. The slot reads
                    # COMPLETED before its listener (_on_build_transition)
                    # records the stage, so give it a moment to: settled
                    # first, the run would pause at a stage that finished
                    # and Resume would run it again (P1 review). Bounded,
                    # since a listener that finds no matching run never
                    # moves the index.
                    _listener_deadline = _time.monotonic() + 2
                    while (
                        run.state == PipelineState.PAUSING
                        and run.current_stage == current_str
                        and _time.monotonic() < _listener_deadline
                    ):
                        _time.sleep(0.05)

            # Create a file-level checkpoint AFTER worker has flushed
            self._create_checkpoint_if_needed(run, stage)

        # PAUSING settles in one step under the state machine's lock
        # (settle_pause): PAUSED at the current stage, or, when no stage is
        # left, COMPLETED. Rejected when a cancel or a stage failure ended
        # the run during the flush wait.
        #
        # Phase 145 P1: a worker that returned instead of flushing completed
        # its stage under PAUSING; _on_build_transition recorded it and
        # moved the index without dispatching. When that was the run's last
        # stage there is nothing left to pause: finish the run as completed
        # (journal, run metadata, models, scheduler slot), but start nothing
        # after it, since a pause asks for no more work. Settled straight
        # from PAUSING (P1 review): through PAUSED, a status read in between
        # reconciled the PAUSED-but-done run COMPLETED (reconcile_if_settled)
        # without that bookkeeping, and this call then recorded a pause at
        # the last stage. The choice and the transition are one step, so a
        # completion that lands in between can neither leave a PAUSED run
        # whose stages are all done nor let a cancel in the marker and
        # barrier I/O below be journaled completed. Inside a rebuild whose
        # barrier clears past this group, the next group starts parked at
        # its first stage, so the rebuild stays resumable (_parked_starts).
        #
        # A system pause (resuming) asked for no stop, only for a moment to
        # change something: the run completes and continues as it would
        # have without the pause, except that the group it continues into
        # starts parked, so none of its stages runs before the caller's
        # change; system_resume then resumes that group. Ending the pipeline
        # here left their resume nothing to resume (P1 follow-up; ROADMAP §9).
        settled = run.settle_pause()
        if settled == Event.ALL_STAGES_DONE:
            try:
                RecoveryManager.clear_user_pause_marker(project_id, group)
            except Exception:
                logger.debug("User pause marker clear failed", exc_info=True)
            # A system pause records the run its continuation parks under
            # its key, which _park_started_run reads on this thread. None is
            # parked when the pipeline had nothing left to run or stopped
            # before a group another actor holds (a group hydrated paused,
            # say), and then system_resume resumes nothing.
            self._parking.system_pause_key = key if resuming else None
            try:
                self._finish_completed_run(
                    run, continue_pipeline=resuming,
                    park_next=resuming or self._rebuild_continues_past(project_id, group),
                )
            finally:
                self._parking.system_pause_key = None
            self._emit_pipeline_status(project_id)
            logger.info(
                "Pipeline %s/%s: every stage finished during the pause flush "
                "— completed, not paused",
                project_id, group,
            )
            return True
        landed = settled == Event.STAGE_FLUSHED

        # Phase 89 WS3: Release scheduler lock so other projects can run
        # while this pipeline is paused. Resume will re-acquire via
        # _advance_pipeline() → scheduler.acquire().
        if current_str and pipeline_scheduler.is_held_by(project_id):
            stage = StageId(current_str)
            _release_node = getattr(run, '_current_node_id', None)
            next_entry = pipeline_scheduler.release(project_id, stage, _release_node)
            if next_entry:
                self._resume_queued_pipeline(next_entry.project_id, next_entry.stage)

        # The pause did not land, so it must not record one: rewriting the
        # marker and journaling run_paused over the cancel made a restart
        # hydrate the run as paused (found in P1; ROADMAP §9).
        if not landed:
            try:
                RecoveryManager.clear_user_pause_marker(project_id, group)
            except Exception:
                logger.debug("User pause marker clear failed", exc_info=True)
            logger.info(
                "Pipeline %s/%s: pause did not land — the run is %s",
                project_id, group, run.state.value,
            )
            return False

        # The run may have moved past the stage it was paused at (above).
        paused_at = run.current_stage or current_str

        # Record the pause only on a run that is still PAUSED, under the lock
        # _cancel_group transitions under. A Cancel accepted since
        # STAGE_FLUSHED has journaled run_cancelled and cleared the marker,
        # and writing them again made a restart hydrate the cancelled run as
        # paused (P1 follow-up; ROADMAP §9). Either the cancel transitioned
        # first and nothing is written here, or its writes follow these.
        #
        # And only on the registered run: a forced rebuild drops a PAUSED
        # run (F-87b), and a rebuild's revert (F-84) every run of the
        # project, a PAUSING one too, under this lock without moving it out
        # of its state, and a pause recorded after the drop made a restart
        # hydrate the dropped run (P1 follow-up review). Either the drop came
        # first, nothing is written here and the row and the early marker
        # are closed and cleared below, or the drop finds the pause recorded:
        # F-87b's or the revert's then retires it (_retire_dropped_run; the
        # revert retired none until integration review BACK-1).
        with self._lock:
            dropped = self._runs.get(key) is not run
            recorded = run.is_paused and not dropped
            if recorded:
                # Persist the user's pause intent to disk so it survives
                # daemon restart. Without this marker, hydration in auto mode
                # skips creating a PAUSED state machine and the pipeline
                # auto-resumes past the stage the user explicitly stopped on.
                try:
                    RecoveryManager.write_user_pause_marker(
                        project_id, group, paused_at, run_id=run.journal_run_id,
                    )
                except Exception:
                    logger.debug("User pause marker write failed", exc_info=True)

                # Journal: record pause (distinct from cancel — Phase 118 U23)
                if run.journal_run_id:
                    try:
                        from prep.services.pipeline_journal import journal
                        journal.run_paused(run.journal_run_id)
                    except Exception:
                        logger.debug("Journal pause write failed", exc_info=True)
                if resuming:
                    self._system_paused[key] = run
        if not recorded and dropped and run.is_paused:
            # F-87b's drop and the revert's close the row only when it reads
            # paused, which this pause never journaled, so close it here
            # while it is running. Nothing moves a dropped run any further.
            self._close_unrecorded_pause_row(run)
            # And clear the early U23 marker this pause wrote (P1 follow-up
            # review, round 2): F-87b's drop clears the group's marker, but
            # the revert leaves a pausing run to this pause, and a restart
            # hydrated the dropped run PAUSED from it. Not when a newer run
            # of the group, registered since, is pausing or paused: the
            # marker is that run's then (a pausing one writes its early
            # marker right after its PAUSE transition, outside this lock).
            # Checked and cleared in one hold, since that run's pause and
            # park transition under this lock, and its park and its record
            # write the marker in it: a newer run seen running here writes
            # its marker after the clear.
            with self._lock:
                newer = self._runs.get(key)
                if newer is None or newer.state not in (
                    PipelineState.PAUSING, PipelineState.PAUSED,
                ):
                    try:
                        RecoveryManager.clear_user_pause_marker(project_id, group)
                    except Exception:
                        logger.debug("User pause marker clear failed", exc_info=True)
            logger.info(
                "Pipeline %s/%s: the run was dropped before the pause recorded "
                "itself",
                project_id, group,
            )
            return False
        if not recorded:
            logger.info(
                "Pipeline %s/%s: the run left PAUSED before the pause recorded "
                "itself — the run is %s",
                project_id, group, run.state.value,
            )
            return False

        # Emit SSE so the frontend sees the PAUSED state immediately
        # (the build_orchestrator's FAILED event only triggers pipeline_status
        # with phase="pausing" — this emits the final "paused" phase).
        self._emit_pipeline_status(project_id)

        logger.info(
            "Pipeline paused: %s/%s at stage %s (index %d)",
            project_id, group,
            paused_at or "?",
            run.current_stage_index,
        )
        return True

    # ── VRAM Lifecycle ─────────────────────────────────────────────

    def _release_group_models_via_sm(self, run: PipelineGroupStateMachine) -> None:
        """Release all models used by a pipeline group via the state machine.

        Phase 44C: Delegates to ModelAwareness.release_group() which handles
        persistent model preservation and eviction recovery.  Falls back to
        the legacy _unload_group_models() if the state machine fails.
        """
        task_ids = [
            STAGE_TASK_ID[StageId(stage_str)]
            for stage_str in run.stages
            if StageId(stage_str) in STAGE_TASK_ID
        ]
        try:
            from prep.core.model_awareness import model_awareness
            model_awareness.release_group(task_ids, unload=True)
        except Exception as e:
            logger.warning(
                "ModelAwareness release_group failed, falling back to legacy: %s", e
            )
            self._unload_group_models(run)

    def _maybe_unload_previous_model(self, run: PipelineGroupStateMachine, next_stage: StageId) -> None:
        """Unload the previous stage's LLM model if the model identity is changing.

        Phase 44: Tracks by (endpoint_id, model) tuple instead of slot name.
        This works correctly in both structured and mapped assignment modes.

        Prevents two models from occupying VRAM simultaneously.
        Non-fatal: logs warnings on failure but never blocks the pipeline.
        """
        from prep.server import _get_llm_client_for_task, _get_model_identity_for_task

        next_task = STAGE_TASK_ID.get(next_stage)
        next_identity = _get_model_identity_for_task(next_task) if next_task else None

        # Determine the previous stage's model identity
        prev_task: str | None = None
        prev_identity = None
        if run.current_stage_index > 0:
            prev_stage = StageId(run.stages[run.current_stage_index - 1])
            prev_task = STAGE_TASK_ID.get(prev_stage)
            prev_identity = _get_model_identity_for_task(prev_task) if prev_task else None

        # No transition needed if same model or previous had no model
        if prev_identity is None or prev_identity == next_identity:
            return

        # Unload the previous model
        try:
            client = _get_llm_client_for_task(prev_task)
            if client:
                logger.info(
                    "VRAM lifecycle: unloading %s model (%s) before stage %s",
                    prev_task, client.model, next_stage.value,
                )
                client.unload()
        except Exception as e:
            logger.warning("VRAM lifecycle: failed to unload model for task %s: %s", prev_task, e)

    def _unload_group_models(self, run: PipelineGroupStateMachine) -> None:
        """Unload any LLM models used by the completed/failed group.

        Phase 44: Tracks unique (endpoint_id, model) identities across the
        group's stages.  Deduplicates so shared models are only unloaded once.

        Called when a pipeline group finishes to free VRAM for the next
        group or for the user's own work.
        """
        from prep.server import _get_llm_client_for_task, _get_model_identity_for_task

        # Collect unique model identities used by this group
        identities_seen: dict = {}  # identity → task_id (for client resolution)
        for stage_str in run.stages:
            task_id = STAGE_TASK_ID.get(StageId(stage_str))
            if not task_id:
                continue
            identity = _get_model_identity_for_task(task_id)
            if identity and identity not in identities_seen:
                identities_seen[identity] = task_id

        for identity, task_id in identities_seen.items():
            try:
                client = _get_llm_client_for_task(task_id)
                if client:
                    logger.info("VRAM lifecycle: unloading %s model (%s) — group %s finished",
                                task_id, client.model, run.group)
                    client.unload()
            except Exception as e:
                logger.warning("VRAM lifecycle: failed to unload model for task %s after group: %s", task_id, e)

    # ── Phase 61B: Heartbeat Timer ─────────────────────────────────

    _HEARTBEAT_INTERVAL = 60.0  # seconds between heartbeat writes

    def _start_heartbeat_timer(self, run: PipelineGroupStateMachine) -> None:
        """Start a heartbeat timer that writes periodically to metadata.

        Self-cancels when the run is no longer active.  Stashed on the
        state machine so _stop_heartbeat_timer can cancel it.
        """
        # Cancel any existing heartbeat for this run
        self._stop_heartbeat_timer(run)

        import threading

        def _tick():
            if not run.is_active:
                return  # Run completed/failed/paused — stop
            try:
                from prep.core.project_registry import project_index_dir
                from prep.services.pipeline_metadata import update_heartbeat
                from prep.services.project_helpers import require_project
                project = require_project(run.project_id)
                idx_dir = project_index_dir(project)
                update_heartbeat(idx_dir)
                logger.debug(
                    "heartbeat for %s/%s stage %s",
                    run.project_id, run.group,
                    run.current_stage or "?",
                )
            except Exception:
                logger.debug("heartbeat write failed", exc_info=True)

            # Schedule next tick if still active
            if run.is_active:
                timer = threading.Timer(self._HEARTBEAT_INTERVAL, _tick)
                timer.daemon = True
                timer.start()
                run._heartbeat_timer = timer  # type: ignore[attr-defined]

        # First heartbeat immediately, then every _HEARTBEAT_INTERVAL
        timer = threading.Timer(self._HEARTBEAT_INTERVAL, _tick)
        timer.daemon = True
        timer.start()
        run._heartbeat_timer = timer  # type: ignore[attr-defined]

    @staticmethod
    def _stop_heartbeat_timer(run: PipelineGroupStateMachine) -> None:
        """Cancel the heartbeat timer for a run."""
        timer = getattr(run, '_heartbeat_timer', None)
        if timer is not None:
            try:
                timer.cancel()
            except Exception:
                pass
            run._heartbeat_timer = None  # type: ignore[attr-defined]

    # ── Phase 48: Continuous Deepening Re-trigger ──────────────────


    def _maybe_retrigger_deepening(self, project_id: str, pfl: Any = None) -> None:
        """Delegates to PostFlightActions.maybe_retrigger_deepening."""
        PostFlightActions.maybe_retrigger_deepening(
            project_id,
            is_deep_auto_fn=self._is_deep_enrichment_auto,
            run_deepening_fn=self.run_deepening_only,
            pfl=pfl,
        )
    @staticmethod
    def _read_graph_stats_from_manifest(idx_dir) -> dict[str, Any]:
        """Read node/edge counts from trace_manifest.json for rules file stats.

        Delegates to ManifestStore. Non-fatal — returns zeros on any error.
        """
        try:
            store = ManifestStore(Path(idx_dir))
            return store.read_graph_stats()
        except Exception:
            return {"node_count": 0, "edge_count": 0, "coverage_pct": None}

    @staticmethod
    def _write_atlas_signal(idx_dir) -> None:
        """Delegates to PostFlightActions.write_atlas_signal."""
        PostFlightActions.write_atlas_signal(idx_dir)

    def _generate_preliminary_atlas_and_rules(self, project_id: str) -> None:
        """Delegates to PostFlightActions.generate_preliminary_atlas_and_rules."""
        PostFlightActions.generate_preliminary_atlas_and_rules(project_id)
    # Phase 96E: _regenerate_rules_with_full_atlas removed — superseded by
    # the RULES stage (stage 12) in the Finalize group.  The delegate was
    # already commented out at its only call site.
    def _trigger_code_index_build(self, project_id: str, pfl: Any = None) -> None:
        """Delegates to PostFlightActions.trigger_code_index_build."""
        PostFlightActions.trigger_code_index_build(project_id, pfl)
    def _journal_stage_started(self, run: PipelineGroupStateMachine, stage: StageId) -> None:
        if not run.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal
            journal.stage_started(run.journal_run_id, stage.value, run.current_stage_index)
        except Exception:
            logger.debug("Journal stage_started write failed", exc_info=True)

    def _resume_queued_pipeline(self, project_id: str, stage: StageId) -> None:
        """Resume a pipeline that was waiting for compute capacity.

        Called when a scheduler slot frees up and a queued entry is dequeued.
        Finds the matching state machine, transitions it from QUEUED → RUNNING,
        and advances the pipeline.
        """
        from prep.services.pipeline.scheduler import pipeline_scheduler

        # Find the state machine for this project
        matching_sm = None
        with self._lock:
            for key, sm in self._runs.items():
                if key[0] == project_id and sm.is_queued:
                    matching_sm = sm
                    break

        if matching_sm is None:
            # Phase 93: Drop orphaned queue entries instead of re-enqueuing.
            # The old re-enqueue logic created an infinite loop: dequeue →
            # no SM → re-enqueue → dequeue → repeat, blocking all other
            # queued pipelines from ever getting a compute slot.
            # An entry with no state machine is a ghost from a cancelled/
            # completed/recovered run — it will never be resumable.
            logger.warning(
                "Scheduler: dequeued %s/%s but no QUEUED state machine found — "
                "dropping orphaned entry (no state machine to resume)",
                project_id, stage.value,
            )
            try:
                pipeline_scheduler.release(project_id, stage)
            except Exception:
                pass  # Already released or never acquired
            return

        # Transition QUEUED → RUNNING
        if matching_sm.can_transition(Event.CAPACITY_AVAILABLE):
            matching_sm.transition(
                Event.CAPACITY_AVAILABLE,
                detail=f"compute slot available for {stage.value}",
            )
            logger.info(
                "Scheduler: resumed %s/%s from QUEUED → RUNNING",
                project_id, matching_sm.group,
            )

        # Advance the pipeline (will re-attempt the stage that was queued)
        if matching_sm.is_active:
            try:
                self._advance_pipeline(matching_sm)
            except Exception as exc:
                logger.exception(
                    "Scheduler: _advance_pipeline failed for resumed %s: %s — "
                    "re-enqueuing",
                    project_id, exc,
                )
                # Re-enqueue so it can retry when next slot frees
                try:
                    pipeline_scheduler.enqueue(project_id, stage)
                    if matching_sm.can_transition(Event.ENQUEUE):
                        matching_sm.transition(
                            Event.ENQUEUE,
                            detail="re-enqueued after _advance_pipeline failure",
                        )
                except Exception:
                    logger.error(
                        "Scheduler: failed to re-enqueue after advance failure %s/%s",
                        project_id, stage.value,
                    )

    def _journal_stage_completed(self, run: PipelineGroupStateMachine, stage: StageId) -> None:
        if not run.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal
            journal.stage_completed(run.journal_run_id, stage.value)
        except Exception:
            logger.debug("Journal stage_completed write failed", exc_info=True)

    def _journal_stage_skipped(self, run: PipelineGroupStateMachine, stage: StageId) -> None:
        if not run.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal
            journal.stage_skipped(run.journal_run_id, stage.value)
        except Exception:
            logger.debug("Journal stage_skipped write failed", exc_info=True)

    def _journal_stage_failed(self, run: PipelineGroupStateMachine, stage: StageId, error: str) -> None:
        if not run.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal
            journal.stage_failed(run.journal_run_id, stage.value, error)
        except Exception:
            logger.debug("Journal stage_failed write failed", exc_info=True)

    def _journal_stage_stopped(self, run: PipelineGroupStateMachine, stage: StageId) -> None:
        if not run.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal
            journal.stage_stopped(run.journal_run_id, stage.value)
        except Exception:
            logger.debug("Journal stage_stopped write failed", exc_info=True)

    def _fail_run(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        error: str,
    ) -> bool:
        """Close every owner of a run's failure without inventing a verdict."""
        if self._runs.get((run.project_id, run.group)) is not run:
            return False
        if run.state == PipelineState.FAILED:
            return True
        if not run.transition(Event.STAGE_FAILED, detail=error):
            return False
        self._journal_stage_failed(run, stage, error)
        self._stop_heartbeat_timer(run)
        self._release_group_models_via_sm(run)
        if run.current_stage and pipeline_scheduler.is_held_by(run.project_id):
            next_entry = pipeline_scheduler.release(
                run.project_id, StageId(run.current_stage),
                getattr(run, "_current_node_id", None),
            )
            if next_entry:
                self._resume_queued_pipeline(next_entry.project_id, next_entry.stage)
        pfl = self._get_file_logger(run.project_id)
        if pfl:
            pfl.end_run("failed", error=error)
        self._finalize_run_metadata(run, "failed")
        self._drop_leftover_rebuild_flag(run.project_id)
        return True

    def _journal_run_failed(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        error: str,
    ) -> None:
        """Record that a run failed at ``stage`` with ``error``.

        Counterpart to ``_journal_run_completed`` for the
        ``_WriteGuardBlocked`` path.  Critically, this does NOT promote
        a golden checkpoint — the 2026-05-26 incident saw the failure
        path call ``_journal_run_completed`` which both marked status as
        'completed' AND copied corrupted state into ``_golden/``, so
        the next run hit the same corrupted cache.

        The run checkpoint is preserved (not cleaned up) so the user
        can inspect or manually recover.
        """
        if not run.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal
            journal.stage_failed(run.journal_run_id, stage.value, error)
        except Exception:
            logger.debug("Journal stage_failed write failed", exc_info=True)

    def _journal_run_completed(self, run: PipelineGroupStateMachine) -> None:
        if not run.journal_run_id:
            return
        try:
            from prep.services.pipeline_journal import journal
            journal.run_completed(run.journal_run_id)
        except Exception:
            logger.debug("Journal run_completed write failed", exc_info=True)
        # Cleanup this run's checkpoint
        try:
            from prep.services.pipeline_journal import journal as j
            entry = j.get_run(run.journal_run_id)
            if entry and entry.checkpoint_path:
                from prep.services.pipeline_checkpoint import cleanup_checkpoint
                cleanup_checkpoint(entry.checkpoint_path)
        except Exception:
            logger.debug("Checkpoint cleanup failed", exc_info=True)

        # Phase 72D: Golden checkpoint + pruning
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_checkpoint import (
                create_golden_checkpoint,
                prune_old_checkpoints,
            )
            from prep.services.project_helpers import require_project

            project = require_project(run.project_id)
            idx_dir = Path(project_index_dir(project))

            # Create a golden checkpoint after deep_enrichment completes.
            # This is the "known-good" state — the preferred restore target.
            if run.group == "deep_enrichment":
                gp = create_golden_checkpoint(idx_dir)
                if gp:
                    logger.info(
                        "Golden checkpoint created for %s at %s",
                        run.project_id, gp,
                    )

            # Prune old run checkpoints (keep 3 most recent + golden)
            pruned = prune_old_checkpoints(idx_dir, keep=3)
            if pruned:
                logger.info(
                    "Pruned %d old checkpoints for %s",
                    pruned, run.project_id,
                )
        except Exception:
            logger.debug("golden/prune failed (non-fatal)", exc_info=True)

    def _create_checkpoint_if_needed(self, run: PipelineGroupStateMachine, stage: StageId) -> None:
        """Delegates to RecoveryManager.create_checkpoint_if_needed."""
        RecoveryManager.create_checkpoint_if_needed(run, stage)

    # ── Phase 72 Stage 4: Stage Snapshot Updates ─────────────────

    def _update_stage_snapshot_from_slot(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        slot: Any,
    ) -> None:
        """Update the state machine's stage snapshot from a completed build slot.

        Captures progress, quality, and result data so the status endpoint
        can serve this without reading disk.
        """
        try:
            worker_result = getattr(slot, "result", None) or {}
            snapshot_data: dict[str, Any] = {
                "exists": True,
                "running": False,
            }

            # Progress from build slot
            if hasattr(slot, "progress_current"):
                snapshot_data["progress_current"] = slot.progress_current
                snapshot_data["progress_total"] = slot.progress_total
                snapshot_data["progress_baseline"] = getattr(slot, "progress_baseline", 0)

            # Item counts from worker result (PR-Q-fixup-r2 FIXUP-1:
            # bool-guarded; see _copy_safe_worker_result_keys docstring).
            _copy_safe_worker_result_keys(
                snapshot_data, worker_result,
                ("total_items", "processed", "item_count", "nodes", "edges"),
            )

            # Quality from manifest (just written by _write_stage_manifest)
            try:
                ms = self._get_or_create_manifest_store(run.project_id)
                if ms:
                    quality = ms.read_quality(stage)
                    if quality:
                        snapshot_data["item_count"] = quality.get("processed", quality.get("total_items", 0))
                        snapshot_data["total_items"] = quality.get("total_items", 0)
                        snapshot_data["avg_confidence"] = quality.get("avg_confidence", 0.0)
            except Exception:
                pass

            run.update_stage_snapshot(stage.value, **snapshot_data)
        except Exception:
            logger.debug("Stage snapshot update failed for %s (non-fatal)", stage.value, exc_info=True)

    def _get_or_create_manifest_store(self, project_id: str) -> ManifestStore | None:
        """Get a ManifestStore for a project, creating if needed."""
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            return ManifestStore(Path(project_index_dir(project)))
        except Exception:
            return None

    # ── Phase 70B: Freshness Check + Write Guard ─────────────────

    # Stages that keep the trace graph / indexes alive. Profile matrices and
    # the design doc's "never gated" rule both exclude these — disabling one
    # would corrupt downstream stages, so config entries are ignored with a
    # warning instead of being honored.
    _NON_DISABLEABLE_STAGES = frozenset({
        "structural", "validation", "knowledge", "deep_knowledge",
    })

    @staticmethod
    def _disabled_stage_ids(project_id: str) -> set[str]:
        """Validated `disabled_stages` list from project config.

        Unknown stage names and non-disableable core stages are dropped with
        a warning. Absent/invalid config → empty set (byte-identical
        behavior for every existing project).
        """
        try:
            from prep.services.project_helpers import require_project

            project = require_project(project_id)
        except Exception:
            return set()
        pcfg = getattr(project, "config", None) or {}
        if not isinstance(pcfg, dict):
            return set()
        raw = pcfg.get("disabled_stages")
        if not isinstance(raw, list) or not raw:
            return set()
        valid = {s.value for s in StageId}
        out: set[str] = set()
        warned: set[str] = set()
        for entry in raw:
            name = str(entry)
            if name not in valid:
                if name not in warned:
                    logger.warning(
                        "disabled_stages: ignoring unknown stage %r for %s",
                        name, project_id,
                    )
                    warned.add(name)
                continue
            if name in PipelineOrchestrator._NON_DISABLEABLE_STAGES:
                if name not in warned:
                    logger.warning(
                        "disabled_stages: %r is a core graph/embed stage and "
                        "cannot be disabled via config — ignoring for %s",
                        name, project_id,
                    )
                    warned.add(name)
                continue
            out.add(name)
        return out

    def _skip_stage_disabled_by_config(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        pfl: Any = None,
    ) -> None:
        """Skip a stage disabled via project config `disabled_stages`.

        Mirrors the freshness-skip bookkeeping (stage_results marker +
        persisted run-metadata skip + index advance) and additionally writes
        a REAL provenance manifest tagged ``status=disabled_by_config``:

        - ``detect_resume_point`` treats a stage as complete iff
          ``provenance_exists`` — without the manifest, a permanently
          disabled stage would pin its group's resume point at itself and
          re-run every enabled stage after it on each group invocation.
        - Selfheal sees ``already_complete``; the freshness check sees
          provenance and never fires (the stage never dispatches anyway).
        - The manifest must NOT carry ``restored: true`` — that shape is a
          selfheal stub, treated as incomplete during rebuilds
          (resume.py:204-233). The manifest is (re)written on every skip,
          so its finished_at always postdates any active rebuild barrier.

        NOT a failure, NOT pending. Called before scheduler acquisition, so
        there is no slot to release.
        """
        reason = "disabled by project config (disabled_stages)"
        logger.info(
            "Stage %s skipped for %s: %s", stage.value, run.project_id, reason,
        )
        if pfl:
            pfl.log(stage.value, f"SKIPPED (disabled by config): {reason}")
        run.mark_stage_skipped(stage.value, advance=True)
        self._journal_stage_skipped(run, stage)

        try:
            from datetime import datetime

            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project

            project = require_project(run.project_id)
            idx_dir = Path(project_index_dir(project))
            store = ManifestStore(idx_dir)
            now_iso = datetime.now(UTC).isoformat()
            store.write_provenance(stage, {
                "format_version": "2.0",
                "stage_id": stage.value,
                "run_id": run.journal_run_id,
                "project_id": run.project_id,
                "status": "disabled_by_config",
                "disabled_by": "disabled_stages",
                "started_at": now_iso,
                "finished_at": now_iso,
                "elapsed_seconds": 0.0,
            })
        except Exception:
            logger.debug(
                "disabled-stage manifest write failed for %s/%s (non-fatal)",
                run.project_id, stage.value, exc_info=True,
            )

        self._update_run_metadata_for_skip(run, stage, reason)
        # mark_stage_skipped(advance=True) above already moved the index.
        self._advance_pipeline(run)

    def _should_skip_stage_freshness(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        pfl: Any = None,
    ) -> bool:
        """Delegates to ResumeStrategy.should_skip_stage_freshness."""
        is_incremental = run.project_id in self._incremental_runs
        # F-82: Rebuild (force_from_start) must never skip a stage on
        # freshness grounds. The Rebuild button is the only place where
        # we deliberately want to overwrite existing data — each stage
        # must re-run end-to-end and swap its output atomically. Previously
        # freshness-skip fired for any stage whose output mtime was newer
        # than its inputs, causing Edge Discovery / Fast Catalogue /
        # Validation to no-op on rebuild when prior data existed.
        is_rebuild = run.project_id in self._force_from_start_runs
        if is_rebuild:
            if pfl:
                pfl.log(stage.value, "Freshness check bypassed (rebuild / force_from_start)")
            return False
        should_skip, reason = ResumeStrategy.should_skip_stage_freshness(
            run.project_id, stage, is_incremental, pfl,
        )
        if should_skip:
            logger.info("Stage %s skipped for %s: %s", stage.value, run.project_id, reason)
            if pfl:
                pfl.log(stage.value, f"SKIPPED (freshness): {reason}")
            run.mark_stage_skipped(stage.value, advance=True)
            self._journal_stage_skipped(run, stage)

            # Persist the skip to pipeline_run_metadata.json

            # Persist the skip to pipeline_run_metadata.json so the dashboard
            # can distinguish "skipped because already current" from "still
            # running". Without this, the per-stage entry keeps the initial
            # "pending" status from create_run_metadata and the UI renders the
            # stage as stuck ("Iteration 0/?" / "Enriching..."). Mirrors the
            # _update_run_metadata_for_stage call on the normal completion
            # path, but with no manifest write (manifest mtime correctly
            # reflects the prior actual run, not this freshness skip).
            self._update_run_metadata_for_skip(run, stage, reason)

            # Phase 96: Release the scheduler slot acquired for this stage
            # BEFORE advancing.  Without this release, the slot is held
            # forever (no worker was launched, so _on_build_transition will
            # never fire to release it).  This mirrors the release-before-
            # advance pattern from the normal completion path (line ~1967).
            _release_node = getattr(run, '_current_node_id', None)
            if pipeline_scheduler.is_held_by(run.project_id):
                _deferred = pipeline_scheduler.release(
                    run.project_id, stage, _release_node,
                )
                if _deferred:
                    self._resume_queued_pipeline(
                        _deferred.project_id, _deferred.stage,
                    )

            # The locked stage-result write owns the skip's index advance.
            self._advance_pipeline(run)
        return should_skip
    def _compute_allowed_shrink_ratio(
        self,
        idx_dir: Path,
        *,
        stage_id: str | None = None,
        pre_state_dir: Path | None = None,
    ) -> float:
        """Return the fraction of shrinkage the integrity guard should
        tolerate.

        Composition — the largest of:
          - baseline:  _BASELINE_SHRINK_TOLERANCE — covers consolidation
                       stages (clustering, dedup) that legitimately
                       produce slightly fewer records than they read.
          - changeset: deletion_ratio * 1.5 — when the user deletes
                       source files, downstream graph records should
                       shrink proportionally; amplifier accounts for
                       cascading edge removal in the graph.
          - scope:     the share of the *previous* records that belong to
                       files this run no longer walks (2026-09-18).

        The scope term needs ``stage_id`` and ``pre_state_dir`` (the stage
        checkpoint, which holds the only surviving copy of the pre-stage
        data file once the stage has written its output).  Called without
        them — as every pre-existing caller does — the result is exactly
        the historical deletion-driven allowance.

        Capped at 0.95 by the guard itself; 50%+ *unexplained* shrinks
        still block.
        """
        deletion_allowance = self._deletion_shrink_ratio(idx_dir)
        scope_allowance = self._scope_shrink_ratio(idx_dir, stage_id, pre_state_dir)
        return max(deletion_allowance, scope_allowance)

    def _scope_shrink_ratio(
        self,
        idx_dir: Path,
        stage_id: str | None,
        pre_state_dir: Path | None,
    ) -> float:
        """Shrinkage already explained by files leaving the indexed scope.

        Adding an ignore pattern or exclude glob legitimately removes
        every record belonging to the newly-excluded files.  The guard
        compares raw record counts against a baseline captured under the
        *old* scope, so without this term that shrinkage reads as data
        loss and the stage can never commit — it re-runs, gets blocked,
        restores, and reports success forever (the Halbert wedge).

        The in-scope file set is the stage manifest's ``file_hashes``:
        the files the run actually walked.  Records are attributed from
        the checkpoint's pre-stage copy of each JSONL output.

        Where a stage has several JSONL outputs the largest per-file
        ratio is used, because ``should_block_stage_completion`` takes a
        single allowance for the whole stage.  That is deliberate: the
        same scope change drives all of a stage's outputs together (drop
        a test tree and both its nodes *and* its edges go), so the
        node-derived ratio is the right budget for the edge file too.

        Returns 0.0 whenever the answer is unknowable — a missing signal
        must never widen the guard's budget.
        """
        if not stage_id or pre_state_dir is None:
            return 0.0
        try:
            from prep.services.pipeline.stages import stage_manifest_name
            from prep.services.pipeline_integrity import (
                STAGE_DATA_FILES,
                scope_explained_shrink_ratio,
            )

            manifest_path = idx_dir / stage_manifest_name(stage_id)
            if not manifest_path.exists():
                return 0.0
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            in_scope = set(manifest.get("file_hashes") or {})
            if not in_scope:
                return 0.0

            return max(
                (
                    scope_explained_shrink_ratio(pre_state_dir / fname, in_scope)
                    for fname in STAGE_DATA_FILES.get(stage_id, [])
                    if fname.endswith(".jsonl")
                ),
                default=0.0,
            )
        except Exception:
            logger.debug(
                "Scope shrink ratio failed (non-fatal) for stage %s", stage_id,
                exc_info=True,
            )
            return 0.0

    def _stage_checkpoint_dir(self, run: PipelineGroupStateMachine) -> Path | None:
        """Directory holding this run's pre-stage copies of the data files.

        By the time the Write Guard runs, the stage has already written
        its output (temp + rename), so the checkpoint taken before the
        stage started is the only surviving copy of the previous state —
        and therefore the only place shrinkage can be attributed from.
        """
        try:
            from prep.services.pipeline_journal import journal

            if not getattr(run, "journal_run_id", None):
                return None
            entry = journal.get_run(run.journal_run_id)
            if entry and entry.checkpoint_path:
                return Path(entry.checkpoint_path)
        except Exception:
            logger.debug("Checkpoint lookup failed (non-fatal)", exc_info=True)
        return None

    def _deletion_shrink_ratio(self, idx_dir: Path) -> float:
        """Shrinkage explained by source files the user actually deleted."""
        try:
            from prep.services.pipeline.changeset import read_changeset
            cs = read_changeset(idx_dir)
        except Exception:
            return _BASELINE_SHRINK_TOLERANCE
        if cs is None:
            return _BASELINE_SHRINK_TOLERANCE
        deleted_n = len(cs.deleted)
        if deleted_n == 0:
            return _BASELINE_SHRINK_TOLERANCE
        prior_n = len(cs.all_known()) + deleted_n
        if prior_n == 0:
            return _BASELINE_SHRINK_TOLERANCE
        deletion_ratio = deleted_n / prior_n
        return deletion_ratio * 1.5 + _BASELINE_SHRINK_TOLERANCE

    def _try_restore_stage_from_backup(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        pfl: Any = None,
    ) -> bool:
        """Delegates to RecoveryManager.try_restore_stage_from_backup."""
        # F-82: Rebuild must never restore from backup. The Rebuild button
        # is the only path where we intentionally overwrite existing data —
        # each stage must re-run end-to-end. Without this guard, Edge
        # Discovery / Fast Catalogue / Validation silently get restored
        # from _golden or branch snapshot and the rebuild is a no-op for
        # those stages.
        if run.project_id in self._force_from_start_runs:
            if pfl:
                pfl.log(stage.value, "Backup restore skipped (rebuild / force_from_start)")
            return False
        restored = RecoveryManager.try_restore_stage_from_backup(run, stage, pfl)
        if restored:
            # Phase 96: Release the scheduler slot acquired for this stage
            # BEFORE advancing.  Same pattern as freshness skip above —
            # no worker was launched, so the slot must be released manually.
            _release_node = getattr(run, '_current_node_id', None)
            if pipeline_scheduler.is_held_by(run.project_id):
                _deferred = pipeline_scheduler.release(
                    run.project_id, stage, _release_node,
                )
                if _deferred:
                    self._resume_queued_pipeline(
                        _deferred.project_id, _deferred.stage,
                    )
            self._advance_pipeline(run)
        return restored

    # ── Phase 70B: Write Guard ────────────────────────────────────

    def _write_guard_check(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        pfl: Any = None,
    ) -> None:
        """Block pipeline advancement if a stage's output shrank.

        Compares post-stage file state against the pre-flight snapshot.
        Raises _WriteGuardBlocked if data would be lost. The pipeline
        should only grow the graph, never shrink it.

        F-33 / F-51: When the user explicitly triggered a force-from-start
        rebuild (e.g. by clicking Rebuild from the Danger Zone), the write
        guard's "shrinkage = data loss" assumption is wrong: the user
        WANTS to throw away the old data and start fresh, including
        accepting fewer nodes if the parser/scope produces them. We
        log the would-be block but allow it through in that mode.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_integrity import (
                STAGE_DATA_FILES,
                integrity_guard,
            )
            from prep.services.project_helpers import require_project

            project = require_project(run.project_id)
            idx_dir = Path(project_index_dir(project))
            data_files = STAGE_DATA_FILES.get(stage.value, [])

            if not data_files:
                return  # stage has no tracked output files

            post_files = {}
            for fname in data_files:
                fpath = idx_dir / fname
                post_files[fname] = integrity_guard._snapshot_file(fpath)

            # 2026-05-27 (Phase 141): allow shrinkage proportional to
            # the user's own deletions.  If they removed 30% of their
            # source files, downstream trace records SHOULD legitimately
            # shrink by ~30%, and that must not be flagged as a
            # MAJOR_SHRINK incident.  Read the Changeset emitted by
            # stage 1 to derive the deletion ratio; fall through with
            # 0.0 if no changeset (e.g. very first build).
            #
            # 2026-09-18: deletions are not the only legitimate reason a
            # stage shrinks.  Narrowing the indexed scope (a new ignore
            # pattern or exclude glob) removes every record belonging to
            # the newly-excluded files, while the pre-flight baseline was
            # captured under the *old* scope.  Pass the stage and its
            # checkpoint so that shrinkage can be attributed to files
            # that simply left the walk — without this the stage can
            # never commit, and silently re-blocks on every run.
            allowed_shrink = self._compute_allowed_shrink_ratio(
                idx_dir,
                stage_id=stage.value,
                pre_state_dir=self._stage_checkpoint_dir(run),
            )

            blocked, reason = integrity_guard.should_block_stage_completion(
                run.project_id, stage.value, post_files,
                allowed_shrink_ratio=allowed_shrink,
            )

            if blocked:
                # F-33 / F-51: explicit user-triggered rebuild bypasses
                # the shrinkage block.  The Danger Zone "Rebuild" button
                # passes force_from_start=True to run_all() which adds
                # the project_id to _force_from_start_runs for the
                # duration of the run.
                if run.project_id in self._force_from_start_runs:
                    logger.warning(
                        "Write guard: BYPASSED for stage %s/%s — "
                        "force-from-start rebuild allows shrinkage (%s)",
                        stage.value, run.project_id, reason,
                    )
                    if pfl:
                        pfl.log(
                            stage.value,
                            f"Write guard: BYPASSED (force rebuild): {reason}",
                        )
                    return

                # Otherwise, attempt auto-recovery before giving up
                recovered = self._attempt_write_guard_recovery(
                    run, stage, post_files, reason, pfl,
                )
                if not recovered:
                    raise _WriteGuardBlocked(reason)

                # 2026-09-18: recovery restored the previous state, which
                # means this stage did NOT commit its output — the index
                # still holds the older data.  Logging "OK" here told the
                # user a rolled-back stage was clean: Halbert's structural
                # rejection was followed by "Write guard: OK" and then
                # "fast_sync completed in 10.6s", with nothing ingested.
                if pfl:
                    pfl.log(
                        stage.value,
                        f"Write guard: REJECTED — output rolled back, index "
                        f"still holds the previous data ({reason})",
                    )
                return

            if pfl:
                pfl.log(stage.value, "Write guard: OK")
        except _WriteGuardBlocked:
            raise  # re-raise to caller
        except Exception:
            logger.debug(
                "Write guard check failed (non-fatal) for %s/%s",
                run.project_id, stage.value, exc_info=True,
            )

    def _attempt_write_guard_recovery(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        post_files: dict[str, Any],
        reason: str,
        pfl: Any = None,
    ) -> bool:
        """Attempt to recover from a write guard block.

        For deterministic stages (Rust, embedding): log that re-run is safe.
        For LLM stages: try to restore from the Phase 25 checkpoint.

        Returns True if recovery succeeded (pipeline can continue).
        Returns False if recovery failed (pipeline should halt).
        """
        from prep.services.pipeline.stages import STAGE_IS_DETERMINISTIC

        is_deterministic = STAGE_IS_DETERMINISTIC.get(stage, False)

        if is_deterministic:
            # Deterministic stages (Rust, embedding) are cheap to re-run.
            # The write already happened (temp+rename), so we can't undo it
            # inline.  However, we should NOT blindly allow severe shrinkage
            # — the structural stage producing 10% of its previous output
            # means something went wrong (scope change, glob misconfiguration).
            #
            # Phase 60C: Allow minor shrinkage (<10% loss) as normal churn.
            # For severe shrinkage, try checkpoint restore first.
            import re
            # Extract shrinkage percentage from reason string
            pct_match = re.search(r'(\d+)% of original', reason)
            shrink_pct = int(pct_match.group(1)) if pct_match else 0

            if shrink_pct >= 90:
                # Minor loss (>=90% retained) — allow through
                logger.info(
                    "Write guard: deterministic stage %s lost ~%d%% for %s — "
                    "allowing (normal file churn)",
                    stage.value, 100 - shrink_pct, run.project_id,
                )
                if pfl:
                    pfl.log(stage.value, f"Write guard: allowed (minor deterministic loss): {reason}")
                return True

            # Severe shrinkage — try checkpoint restore
            logger.warning(
                "Write guard: deterministic stage %s produced severe shrinkage "
                "for %s (%s) — attempting checkpoint restore",
                stage.value, run.project_id, reason,
            )

        # LLM stage — try checkpoint restore
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_checkpoint import restore_checkpoint
            from prep.services.pipeline_integrity import (
                STAGE_DATA_FILES,
                integrity_guard,
            )
            from prep.services.pipeline_journal import journal
            from prep.services.project_helpers import require_project

            project = require_project(run.project_id)
            idx_dir = Path(project_index_dir(project))

            # Find the checkpoint for this run
            if run.journal_run_id:
                entry = journal.get_run(run.journal_run_id)
                if entry and entry.checkpoint_path:
                    restored = restore_checkpoint(entry.checkpoint_path, idx_dir)
                    if restored > 0:
                        # 2026-05-27: verify the restore actually fixed the
                        # shrunken file before declaring success.  Earlier
                        # behavior accepted ``restored > 0`` blindly — a
                        # silent data-loss multiplier when the shrunken
                        # file was not in ``TRACE_FILES`` (and therefore
                        # not in the checkpoint set).  Re-snapshot the
                        # stage's data files and re-run the same block
                        # check that triggered us: if it still blocks,
                        # the restore was a no-op for the file that
                        # mattered.
                        data_files = STAGE_DATA_FILES.get(stage.value, [])
                        post_restore_files = {
                            fname: integrity_guard._snapshot_file(idx_dir / fname)
                            for fname in data_files
                        }
                        # Use the same deletion-aware allowance as the
                        # original block so the recheck is consistent.
                        allowed_shrink = self._compute_allowed_shrink_ratio(
                            idx_dir,
                            stage_id=stage.value,
                            pre_state_dir=self._stage_checkpoint_dir(run),
                        )
                        still_blocked, post_restore_reason = (
                            integrity_guard.should_block_stage_completion(
                                run.project_id, stage.value, post_restore_files,
                                allowed_shrink_ratio=allowed_shrink,
                            )
                        )
                        if still_blocked:
                            logger.critical(
                                "Write guard: PHANTOM RESTORE for stage %s/%s — "
                                "restore_checkpoint copied %d files but the "
                                "integrity check still blocks after restore. "
                                "Original: %s | Post-restore: %s",
                                stage.value, run.project_id, restored,
                                reason, post_restore_reason,
                            )
                            if pfl:
                                pfl.log(
                                    stage.value,
                                    f"Write guard: PHANTOM RESTORE ({restored} "
                                    f"files copied, still failing: "
                                    f"{post_restore_reason})",
                                )
                            return False
                        logger.warning(
                            "Write guard: RESTORED %d files from checkpoint for "
                            "stage %s/%s (blocked: %s)",
                            restored, stage.value, run.project_id, reason,
                        )
                        if pfl:
                            pfl.log(
                                stage.value,
                                f"Write guard: RESTORED {restored} files from checkpoint ({reason})",
                            )
                        # 2026-06-08 P5: record the rejection so selfheal defers
                        # resurrection. Without this marker, the next selfheal scan
                        # sees the orphan manifest, re-triggers the stage, hits the
                        # same guard rejection, restores the same checkpoint — looping
                        # forever and burning LLM cycles.
                        # 2026-09-18: the data files just reverted, but the
                        # manifest this run wrote is not in the checkpoint
                        # set (F-67 renames it before the checkpoint is
                        # taken).  Left alone it describes a graph that no
                        # longer exists, and downstream stages diff against
                        # it and no-op — which is what made the Halbert
                        # rejection invisible.
                        try:
                            from prep.services.pipeline.recovery import (
                                reconcile_stage_manifest_after_rollback,
                            )
                            reconcile_stage_manifest_after_rollback(idx_dir, stage.value)
                        except Exception:
                            logger.debug("manifest reconcile failed (non-fatal)", exc_info=True)

                        try:
                            from prep.services.pipeline.recovery import record_guard_rejection
                            record_guard_rejection(idx_dir, stage.value, reason)
                        except Exception:
                            logger.debug("record_guard_rejection failed (non-fatal)", exc_info=True)
                        return True

            logger.critical(
                "Write guard: LLM stage %s produced data loss for %s (%s) "
                "and no checkpoint available for recovery",
                stage.value, run.project_id, reason,
            )
            if pfl:
                pfl.log(stage.value, f"Write guard: NO RECOVERY AVAILABLE ({reason})")
            return False
        except Exception as e:
            logger.error(
                "Write guard recovery failed for %s/%s: %s",
                run.project_id, stage.value, e, exc_info=True,
            )
            return False

    # ── Phase 60A: Integrity Guard ────────────────────────────────

    def _integrity_snapshot_before_stage(
        self, run: PipelineGroupStateMachine, stage: StageId,
    ) -> None:
        """Take a pre-flight snapshot of the stage's output files.

        Non-fatal: logged at DEBUG/INFO, never blocks the pipeline.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_integrity import integrity_guard
            from prep.services.project_helpers import require_project
            project = require_project(run.project_id)
            idx_dir = Path(project_index_dir(project))

            is_incremental = run.project_id in self._incremental_runs

            snapshot = integrity_guard.snapshot_before_stage(
                run.project_id, stage.value, idx_dir,
                is_incremental=is_incremental,
            )

            # Log to pipeline file logger for verbose telemetry
            pfl = self._get_file_logger(run.project_id)
            if pfl:
                file_info = {}
                for fname, fs in snapshot.files.items():
                    if fs.exists:
                        file_info[fname] = f"{fs.record_count} records, {fs.size_bytes} bytes"
                    else:
                        file_info[fname] = "absent"
                pfl.log(
                    stage.value,
                    f"Integrity PRE-FLIGHT: {file_info}"
                    + (" [INCREMENTAL]" if is_incremental else " [INITIAL]"),
                )
        except Exception:
            logger.debug(
                "Integrity guard pre-flight failed (non-fatal) for %s/%s",
                run.project_id, stage.value, exc_info=True,
            )

    def _integrity_check_after_stage(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        pfl: Any = None,
    ) -> None:
        """Compare post-flight state against the pre-flight snapshot.

        Non-fatal: logged at INFO/WARNING, never blocks the pipeline.
        Writes detailed verdict to the pipeline file logger for post-hoc
        debugging of data loss issues.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_integrity import integrity_guard
            from prep.services.project_helpers import require_project
            project = require_project(run.project_id)
            idx_dir = Path(project_index_dir(project))

            verdict = integrity_guard.check_after_stage(
                run.project_id, stage.value, idx_dir,
            )

            # Always log to pipeline file logger (verbose telemetry)
            if pfl:
                # Build a readable summary of per-file changes
                summaries = []
                for fname, fv in verdict.file_verdicts.items():
                    summary = fv.get("summary", f"{fname}: {fv.get('direction', '?')}")
                    summaries.append(summary)

                level_tag = verdict.level.upper()
                pfl.log(
                    stage.value,
                    f"Integrity POST-FLIGHT [{level_tag}]: "
                    + " | ".join(summaries),
                )

                # Extra detail for critical/warning verdicts
                if verdict.level in ("critical", "warning"):
                    import json
                    pfl.log(
                        stage.value,
                        f"Integrity DETAIL: {json.dumps(verdict.to_log_dict(), indent=2)}",
                    )
        except Exception:
            logger.debug(
                "Integrity guard post-flight failed (non-fatal) for %s/%s",
                run.project_id, stage.value, exc_info=True,
            )

    # ── Phase 25: Crash Recovery ──────────────────────────────────

    def startup_recovery(self) -> list[Any]:
        """Delegates to RecoveryManager.startup_recovery with orchestrator callbacks."""
        # DEC-8 review round 4, item 1: before anything can be admitted,
        # resumed or dispatched, record what a previous daemon's attempt
        # workers left in stages they never finished.
        self._freeze_interrupted_attempt_stages()
        # Phase 118 U22: re-hydrate force_from_start state from any active
        # reset_barrier. _force_from_start_runs is in-memory only, so it is
        # empty after every daemon restart — even when a rebuild is genuinely
        # in flight. Without this restoration, when the user clicks Resume
        # to continue an interrupted rebuild, fast_sync's completion handler
        # treats the run as a normal incremental run and chains to
        # deep_enrichment WITHOUT force_from_start. Deep stages then skip
        # with stale prior-run manifests instead of re-running, leaving the
        # rebuild silently incomplete.
        try:
            from prep.services.pipeline.recovery import read_reset_barrier
            from prep.services.project_helpers import get_registry
            registry = get_registry()
            for project in registry.list_projects():
                binfo = read_reset_barrier(project.id)
                if (
                    binfo and binfo.get("reason") == "rebuild"
                    and binfo.get("scope") in ("all", "sync", "enrichment")
                ):
                    from prep.core.project_registry import project_index_dir
                    from prep.services.project_helpers import require_project
                    from .rebuild_attempt import RebuildAttempt

                    idx_dir = Path(project_index_dir(require_project(project.id)))
                    attempt = RebuildAttempt.load(idx_dir)
                    expected_scopes = {
                        "all": {"all", "fast_sync", "deep_enrichment"},
                        "sync": {"fast_sync", "sync"},
                        "enrichment": {"deep_enrichment", "enrichment"},
                    }
                    if attempt is None or attempt.scope not in expected_scopes[binfo["scope"]]:
                        logger.warning(
                            "Not re-marking %s as a rebuild: its attempt manifest is "
                            "missing, unreadable, or does not match the barrier scope",
                            project.id,
                        )
                        continue
                    self._rebuild_attempts[project.id] = attempt
                    self._force_from_start_runs.add(project.id)
                    logger.info(
                        "re-marked %s as force_from_start "
                        "(barrier scope=%s) so Resume preserves rebuild semantics",
                        project.id, binfo.get("scope"),
                    )
        except Exception:
            logger.debug("U22 force_from_start rehydration failed", exc_info=True)

        return RecoveryManager.startup_recovery(
            hydrate_fn=self._hydrate_paused_runs_from_disk,
            auto_recover_fn=self._auto_recover_stale_pipelines,
            set_crashed_runs=lambda runs: setattr(self, '_crashed_runs', runs),
            selfheal_fn=lambda: RecoveryManager.startup_selfheal_all(
                get_file_logger_fn=self._get_file_logger,
            ),
        )

    def _freeze_interrupted_attempt_stages(self) -> None:
        """At startup, record and freeze every stage a persisted attempt
        still has "dispatched".

        An attempt worker's exit is recorded only inside a live daemon
        (_recording_attempt_exit). After a crash or a restart mid-stage, the
        stage stayed "dispatched" with its partial output unrecorded, a
        permanent conflict, so the restart broke DEC-8's "same behaviour
        after a restart". The dead worker was the last in-daemon writer of
        those files, and nothing has started since: their current bytes
        are the attempt's last write. Runs once per startup, before the U22
        re-mark, hydration or any auto-recovery. A missing, corrupt or
        untrusted manifest is left to the existing refusal path.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import get_registry, require_project

            from .rebuild_attempt import RebuildAttempt

            projects = get_registry().list_projects()
        except Exception:
            logger.exception("Startup freeze of interrupted rebuild stages failed")
            return
        for project in projects:
            try:
                idx_dir = Path(project_index_dir(require_project(project.id)))
                attempt = RebuildAttempt.load(idx_dir)
                if attempt is None or attempt.checkpoint_untrusted:
                    continue
                frozen = [
                    stage for stage in attempt.interrupted_stages()
                    if attempt.record_stage_exit(
                        idx_dir, stage, self._attempt_stage_files(attempt, stage),
                    )
                ]
                if frozen:
                    attempt.save(idx_dir)
                    logger.info(
                        "[%s] Recorded the interrupted stages %s of rebuild attempt %s at startup",
                        project.id, ", ".join(frozen), attempt.attempt_id,
                    )
            except Exception:
                logger.exception(
                    "Startup freeze of interrupted rebuild stages failed for %s", project.id,
                )

    def _hydrate_paused_runs_from_disk(self) -> None:
        """Delegates to RecoveryManager.hydrate_paused_runs_from_disk."""

        def _detect_resume(pid, stages, skip_mtime=True):
            return self._detect_resume_point(pid, stages, skip_mtime_cascade=skip_mtime)

        def _register_run(pid, group, sm):
            disk = self._scope_owner_on_disk(pid)
            with self._lock:
                if sm.rebuild_attempt_id is None and sm.scope_owner is None:
                    sm.scope_owner = self._scope_owner_locked(pid, disk)
                self._runs[(pid, group)] = sm

        def _is_active(pid):
            with self._lock:
                return any(
                    run.is_active or run.is_paused
                    for key, run in self._runs.items()
                    if key[0] == pid
                )

        def _resolve_rebuild_attempt(pid):
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline.recovery import read_reset_barrier
            from prep.services.project_helpers import require_project

            idx_dir = Path(project_index_dir(require_project(pid)))
            barrier = read_reset_barrier(pid)
            if barrier is None or barrier.get("reason") != "rebuild":
                # No rebuild barrier stands for it: nothing offers its
                # rollback, so it is retired rather than reloaded.
                if (idx_dir / "rebuild_attempt.json").exists():
                    logger.info(
                        "[%s] Retiring a rebuild attempt with no rebuild barrier at startup", pid,
                    )
                    self.retire_rebuild_attempt(pid)
                return None
            attempt = self._load_rebuild_attempt(pid, idx_dir)
            if attempt is not None:
                self._rebuild_attempts[pid] = attempt
            return attempt

        RecoveryManager.hydrate_paused_runs_from_disk(
            detect_resume_fn=_detect_resume,
            register_run_fn=_register_run,
            is_run_active_fn=_is_active,
            default_guard=self._default_guard,
            resolve_rebuild_attempt_fn=_resolve_rebuild_attempt,
        )

    def _auto_recover_stale_pipelines(self) -> None:
        """Delegates to RecoveryManager.auto_recover_stale_pipelines."""

        def _is_active(pid):
            # Paused runs MUST short-circuit auto-recovery. A PAUSED state
            # in `_runs` after hydration represents one of two cases:
            #   (a) the user explicitly paused before shutdown, or
            #   (b) the daemon was killed mid-run and hydration rebuilt the
            #       state from disk artifacts so the user can resume.
            # Either way, auto-recovery must NOT silently clear the pause
            # and start a fresh run on the user's behalf — the user has to
            # click Resume. Without including paused here, the symmetric
            # `is_active` predicate in _hydrate_paused_runs_from_disk
            # (which DOES include paused) was contradicted, and
            # `clear_paused_runs_fn` below would delete the hydrated pause
            # before triggering a fresh deep enrichment — exactly the
            # "I paused, restarted, and it auto-resumed past my stage"
            # bug from real-world reports.
            with self._lock:
                return any(
                    run.is_active or run.is_paused
                    for key, run in self._runs.items()
                    if key[0] == pid
                )

        def _clear_paused(pid):
            with self._lock:
                paused_keys = [
                    key for key, run in self._runs.items()
                    if key[0] == pid and run.is_paused
                ]
                for key in paused_keys:
                    del self._runs[key]
            return paused_keys

        RecoveryManager.auto_recover_stale_pipelines(
            is_deep_auto_fn=self._is_deep_enrichment_auto,
            get_file_logger_fn=self._get_file_logger,
            is_run_active_fn=_is_active,
            clear_paused_runs_fn=_clear_paused,
            run_deep_enrichment_fn=self.run_deep_enrichment,
        )

    def get_crashed_runs(self, project_id: str | None = None) -> list[dict[str, Any]]:
        """Delegates to RecoveryManager.get_crashed_runs."""
        return RecoveryManager.get_crashed_runs(project_id)

    def resume_crashed_run(self, run_id: str) -> bool:
        """Delegates to RecoveryManager.resume_crashed_run."""
        return RecoveryManager.resume_crashed_run(run_id, self._start_group)

    def discard_crashed_run(self, run_id: str) -> bool:
        """Delegates to RecoveryManager.discard_crashed_run."""
        return RecoveryManager.discard_crashed_run(run_id)


    # ── Phase 49: Process Metadata ─────────────────────────────────

    def _write_stage_manifest_and_update_run(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        slot: Any,
    ) -> None:
        """Write an enhanced stage manifest and update the run metadata.

        Called after each stage completes successfully.  Non-fatal — never
        blocks the pipeline if metadata writing fails.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.core.provenance import (
                aggregate_model_breakdown,
                aggregate_quality_metrics,
                compute_throughput,
                get_file_metadata,
            )
            from prep.core.stage_manifest import (
                create_stage_manifest,
            )
            from prep.services.project_helpers import require_project

            project = require_project(run.project_id)
            idx_dir = project_index_dir(project)

            # Create manifest with provenance info
            manifest = create_stage_manifest(
                stage_id=stage.value,
                run_id=run.journal_run_id,
                project_id=run.project_id,
            )

            # Extract worker result from the build slot
            worker_result = getattr(slot, "result", None) or {}
            if isinstance(worker_result, dict):
                # Timing from worker
                timing = worker_result.get("_stage_timing", {})
                if timing:
                    from datetime import datetime
                    started_epoch = timing.get("started_at", 0)
                    if started_epoch:
                        manifest.started_at = datetime.fromtimestamp(
                            started_epoch, tz=UTC
                        ).isoformat()
                    manifest.elapsed_seconds = timing.get("elapsed")
                    manifest.finished_at = datetime.now(UTC).isoformat()

                # H4.4: carry the group-reasoning run report onto the manifest
                # so the stage can say what it did, not just that it finished.
                if stage == StageId.GROUP_REASONING:
                    manifest.group_reasoning = {
                        "total": worker_result.get("total_groups", 0),
                        "analyzed": worker_result.get("analyzed", 0),
                        "reused": worker_result.get("reused", 0),
                        "swarm": bool(worker_result.get("swarm", False)),
                        "synthesised": bool(worker_result.get("synthesised", False)),
                    }

                # Model info from worker
                model_info = worker_result.get("_model_info")
                if model_info:
                    task_id = STAGE_TASK_ID.get(stage)
                    model_info["task_id"] = task_id
                    manifest.model = model_info
                elif stage in (StageId.KNOWLEDGE, StageId.DEEP_KNOWLEDGE):
                    # Phase 55: Inject embedding model info manually
                    # Embeddings don't use the LLM subsystem so they don't produce _model_info.
                    # Use embedding_model (not model) to avoid overwriting KnowledgeIndex's
                    # own manifest.model string that it uses for incremental reuse detection.
                    try:
                        from prep.server import _load_ui_config
                        cfg = _load_ui_config()
                        llm_cfg = cfg.get("llm_config") or {}
                        embed_cfg = llm_cfg.get("embedding") or {}
                        source = embed_cfg.get("source", "")
                        if source == "huggingface":
                            manifest.embedding_model = {
                                "provider": "native",
                                "model_name": "nomic-embed-text-v1.5",
                                "task_id": "knowledge_embedding",
                            }
                        elif source == "endpoint":
                            manifest.embedding_model = {
                                "provider": "ollama",
                                "model_name": embed_cfg.get("model", "nomic-embed-text"),
                                "task_id": "knowledge_embedding",
                            }
                        else:
                            # Auto-detect: check if NativeEmbedder is available
                            # (Phase 139: static — no instance construction).
                            from prep.core import NativeEmbedder
                            if NativeEmbedder.is_available():
                                manifest.embedding_model = {
                                    "provider": "native",
                                    "model_name": "nomic-embed-text-v1.5",
                                    "task_id": "knowledge_embedding",
                                }
                            else:
                                manifest.embedding_model = {
                                    "provider": "ollama",
                                    "model_name": "nomic-embed-text",
                                    "task_id": "knowledge_embedding",
                                }
                    except Exception as e:
                        logger.warning("Failed to inject embedding model info: %s", e)

            # F-66: Persist progress baseline in manifest so 2-tone bars
            # survive page refresh and daemon restart.  The baseline is the
            # count of items that existed before THIS incremental run started.
            if slot and slot.progress_baseline > 0:
                manifest.incremental_baseline = slot.progress_baseline

            # Quality metrics from output file
            from .stages import STAGE_OUTPUT_FILE
            output_file = STAGE_OUTPUT_FILE.get(stage)
            conf_field = STAGE_CONFIDENCE_FIELD.get(stage)
            if output_file and conf_field:
                output_path = idx_dir / output_file
                if output_path.exists():
                    quality = aggregate_quality_metrics(output_path, conf_field)
                    if quality:
                        manifest.quality = quality

                    # §9.3 #32 (PR-Q): override JSONL-derived quality with
                    # worker-provided expected_total / processed_count when
                    # available. See _apply_worker_quality_overrides docstring
                    # for the full motivation. Falls back to JSONL semantics
                    # for workers that haven't migrated.
                    manifest.quality = _apply_worker_quality_overrides(
                        manifest.quality, worker_result,
                    )

                    # Throughput
                    total = (manifest.quality or {}).get("total_items", 0)
                    elapsed = manifest.elapsed_seconds or 0
                    if total > 0 and elapsed > 0:
                        manifest.throughput = compute_throughput(total, elapsed)

                    # Model breakdown (detects mid-stage model swaps)
                    breakdown = aggregate_model_breakdown(
                        output_path,
                        model_field="model",
                        confidence_field=conf_field,
                    )
                    if breakdown and manifest.quality is not None:
                        manifest.quality["model_breakdown"] = breakdown

                    # Output file metadata
                    manifest.output_files = {
                        output_file: get_file_metadata(output_path),
                    }
            elif stage in (StageId.KNOWLEDGE, StageId.DEEP_KNOWLEDGE):
                # F-76: KNOWLEDGE stages have no confidence-annotated output
                # file (they produce an embedding index, not a JSONL). Without
                # a quality block the API can't surface historical completion
                # counts and the UI stays grey after a daemon restart even
                # though knowledge_embeddings.npy is on disk. Synthesize
                # quality from the worker result so that
                # deepening_manifest.json parity is achieved.
                try:
                    total = 0
                    if isinstance(worker_result, dict):
                        total = int(worker_result.get("count", 0) or 0)
                    if total > 0:
                        manifest.quality = {
                            "total_items": total,
                            "processed": total,
                            "skipped": 0,
                            "failed": 0,
                            "success_rate": 1.0,
                        }
                        elapsed = manifest.elapsed_seconds or 0
                        if elapsed > 0:
                            manifest.throughput = compute_throughput(total, elapsed)
                except Exception:
                    logger.debug(
                        "failed to synthesize knowledge quality block for %s (non-fatal)",
                        stage.value, exc_info=True,
                    )

            # Save manifest — Phase 72: use ManifestStore for atomic writes
            manifest_filename = STAGE_MANIFEST_FILE.get(stage, f"{stage.value}_manifest.json")
            store = ManifestStore(Path(idx_dir))
            store.write_provenance(stage, manifest.to_dict())
            attempt = self._attempt_for_run(run)
            if attempt is not None:
                # Every file the stage owns, not only its STAGE_OUTPUT_FILE:
                # an unrecorded rewrite reads as another actor's conflict.
                attempt.record_stage_result(
                    Path(idx_dir), self._attempt_stage_files(attempt, stage.value, manifest_filename),
                )
                attempt.mark_stage_completed(stage.value)
                attempt.save(Path(idx_dir))

            # Update run metadata
            self._update_run_metadata_for_stage(
                run, stage, worker_result, manifest_filename,
            )

        except Exception:
            logger.debug(
                "stage manifest write failed for %s/%s (non-fatal)",
                run.project_id, stage.value, exc_info=True,
            )

    def _update_run_metadata_for_stage(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        worker_result: Any,
        manifest_filename: str,
    ) -> None:
        """Update the in-memory run metadata after a stage's worker returns.

        A worker that reported ``{"skipped": True}`` is recorded as skipped.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_metadata import (
                mark_stage_completed,
                mark_stage_skipped,
                save_run_metadata,
            )
            from prep.services.project_helpers import require_project

            key = (run.project_id, run.group)
            run_meta = self._run_metadata.get(key)
            if not run_meta:
                return

            skip_reason = _worker_skip_reason(worker_result)
            if skip_reason is not None:
                # Phase 145 M1 (A3): the worker ran and reported a skip. Keep
                # what a completion records (elapsed, result keys, manifest)
                # under a "skipped" status, in this one save.
                mark_stage_skipped(
                    run_meta,
                    stage.value,
                    reason=skip_reason,
                    worker_result=worker_result,
                    manifest_file=manifest_filename,
                )
            else:
                mark_stage_completed(
                    run_meta,
                    stage.value,
                    worker_result=worker_result if isinstance(worker_result, dict) else None,
                    manifest_file=manifest_filename,
                )

            project = require_project(run.project_id)
            idx_dir = project_index_dir(project)
            save_run_metadata(run_meta, idx_dir)
        except Exception:
            logger.debug("run metadata update failed (non-fatal)", exc_info=True)

    def _update_run_metadata_for_skip(
        self,
        run: PipelineGroupStateMachine,
        stage: StageId,
        reason: str,
    ) -> None:
        """Mark a freshness- or config-disabled-skipped stage as ``skipped``
        in run metadata.

        Those two skips never launch a worker, so nothing reaches
        ``_update_run_metadata_for_stage``. This helper flushes the same
        on-disk state with a ``"skipped"`` status and the skip's reason
        (from ``ResumeStrategy.should_skip_stage_freshness`` or the
        ``disabled_stages`` config). Without it,
        ``pipeline_run_metadata.json`` keeps the initial ``"pending"`` entry
        forever and the UI renders the skipped stage as still running.

        A worker that runs and reports ``{"skipped": True}`` is handled in
        ``_update_run_metadata_for_stage`` instead (Phase 145 M1, A3), which
        keeps the worker's elapsed time and result.
        """
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_metadata import (
                mark_stage_skipped,
                save_run_metadata,
            )
            from prep.services.project_helpers import require_project

            key = (run.project_id, run.group)
            run_meta = self._run_metadata.get(key)
            if not run_meta:
                return

            mark_stage_skipped(run_meta, stage.value, reason=reason)

            project = require_project(run.project_id)
            idx_dir = project_index_dir(project)
            save_run_metadata(run_meta, idx_dir)
        except Exception:
            logger.debug(
                "Run metadata skip update failed (non-fatal) for %s/%s",
                run.project_id, stage.value, exc_info=True,
            )

    def _finalize_run_metadata(self, run: PipelineGroupStateMachine, status: str) -> None:
        """Finalize run metadata on completion/failure and record in history."""
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.pipeline_metadata import (
                METADATA_FILENAME,
                finalize_run_metadata,
                save_run_metadata,
            )
            from prep.services.project_helpers import require_project

            key = (run.project_id, run.group)
            run_meta = self._run_metadata.get(key)
            if not run_meta:
                return

            project = require_project(run.project_id)
            idx_dir = project_index_dir(project)

            finalize_run_metadata(run_meta, status=status, index_dir=idx_dir)
            save_run_metadata(run_meta, idx_dir)

            # Record in history DB
            try:
                from prep.services.pipeline_history import history
                metadata_file = str(idx_dir / METADATA_FILENAME)
                history.record_run(run_meta, metadata_file=metadata_file)
            except Exception:
                logger.debug("History record failed (non-fatal)", exc_info=True)

            # Clean up in-memory reference
            self._run_metadata.pop(key, None)

        except Exception:
            logger.debug("run metadata finalize failed (non-fatal)", exc_info=True)


# ── SSE Event Bridge ─────────────────────────────────────────────

def _create_sse_bridge(pipeline: PipelineOrchestrator) -> None:
    """Register a BuildOrchestrator listener that emits SSE events
    for pipeline stage transitions.  Called once at module init."""

    def _on_transition(
        project_id: str,
        build_type: BuildType,
        old_phase: BuildPhase,
        new_phase: BuildPhase,
    ) -> None:
        try:
            from prep.core.events import get_event_bus, get_progress_manager

            bus = get_event_bus()
            pm = get_progress_manager()

            # Emit a task-level event for the build type
            task_id = f"pipeline_{build_type.value}_{project_id}"

            if new_phase == BuildPhase.RUNNING:
                bus.emit("task", {
                    "task_id": task_id,
                    "status": "running",
                    "project_id": project_id,
                    "build_type": build_type.value,
                })
            elif new_phase == BuildPhase.COMPLETED:
                bus.emit("task", {
                    "task_id": task_id,
                    "status": "completed",
                    "project_id": project_id,
                    "build_type": build_type.value,
                })
            elif new_phase == BuildPhase.FAILED:
                slot = pipeline._orchestrator.status(project_id, build_type)
                bus.emit("task", {
                    "task_id": task_id,
                    "status": "failed",
                    "project_id": project_id,
                    "build_type": build_type.value,
                    "error": slot.error,
                })

            # Also emit pipeline group-level status
            status = pipeline.status(project_id)
            bus.emit("pipeline_status", {
                "project_id": project_id,
                **status,
            })
        except Exception:
            logger.debug("SSE bridge emit failed (event bus not ready)", exc_info=True)

    pipeline._orchestrator.add_listener(_on_transition)


# ── Module-level singleton ───────────────────────────────────────
pipeline_orchestrator = PipelineOrchestrator()
_create_sse_bridge(pipeline_orchestrator)
