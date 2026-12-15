"""
Prep Pipeline Router — Phase 24 (SM-6) + Phase 25 (Crash Protection) + Phase 76 (Rebuild) + Phase 96 (3×5)
=============================================================================================================

Exposes the 15-stage pipeline orchestrator via HTTP endpoints.

**Endpoints:**
  - POST /projects/{id}/pipeline/fast      — run Fast Sync (stages 1-5)
  - POST /projects/{id}/pipeline/deep      — run Deep Enrichment (stages 6-10)
  - POST /projects/{id}/pipeline/finalize  — run Finalize (stages 11-15)
  - POST /projects/{id}/pipeline/all       — run all stages (fast → deep → finalize)
  - POST /projects/{id}/pipeline/rebuild   — rebuild all stages from scratch (Phase 76)
  - GET  /projects/{id}/pipeline/status    — pipeline status (15-stage, three-group)
  - POST /projects/{id}/pipeline/cancel    — cancel a running group
  - GET  /pipeline/crashed                 — all crashed runs (Phase 25)
  - POST /pipeline/resume                  — resume a crashed run (Phase 25)
  - POST /pipeline/discard                 — discard a crashed run (Phase 25)

**Replaces:**
  The old ``/engine/status`` endpoint (7-stage model) with the new 15-stage,
  three-group model that matches the UI's ``GraphEnrichmentPipeline.tsx``.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import shutil
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeGuard

from fastapi import APIRouter
from pydantic import BaseModel, Field

from prep.api.envelope import ApiException, ok
from prep.core.project_registry import project_index_dir

if TYPE_CHECKING:
    from prep.services.pipeline_journal import JournalEntry

logger = logging.getLogger(__name__)

router = APIRouter(tags=["pipeline"])

# Phase 60D-3: Dedicated thread pool for status endpoints.
# The default thread pool gets exhausted by long-running LLM workers
# (30+ minutes each), leaving no threads for status endpoints.
# This 4-thread pool ensures status & coverage endpoints can always respond.
_status_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="pipeline-status")

# F-57: Per-project result cache for _build_status.
#
# _build_status reads multiple files from disk (trace_nodes.jsonl,
# augmentation manifests, knowledge documents, etc.) on every call.
# When the dashboard toggles between N projects, it fires N parallel
# /pipeline/status requests, each doing its own disk reads. On the
# USB drive the I/O contention with concurrent swarm LLM workers
# saturates the drive and all 4 _status_executor threads block.
#
# Fix: cache the result per project_id with a 2s TTL. The data is
# already somewhat stale (manifests are only written at stage
# transitions), so serving a 2s-stale cache is fine for the dashboard.
import threading as _threading
import time as _time

# (published_at, payload, version, seq). Phase 145 P2: `version` is the
# orchestrator's status_version read before the build and `seq` orders
# builds, so a superseded build that lands late cannot replace a newer entry.
_status_cache: dict[str, tuple[float, dict, Any, int]] = {}
_status_cache_lock = _threading.Lock()
_status_build_seq = itertools.count(1)
_STATUS_CACHE_TTL = 3.0  # seconds (idle)
# Phase 118 G1: when any group is running, the dashboard's poll-driven
# UI lags behind the API by up to one TTL window, producing user-visible
# desyncs (DOM shows "running" while API has moved on, or vice versa).
# Drop the effective TTL to 0.5s during active runs so the dashboard
# converges within a single poll cycle. The 3s idle TTL still protects
# the daemon when nothing is happening.
_STATUS_CACHE_TTL_RUNNING = 0.5
# Per-project in-flight build task.  At most one build per project runs at
# a time; concurrent pollers either await that task or take the stale cache.
#
# 2026-08-26: this replaces a boolean `_status_inflight` flag that was
# cleared in a `finally` on timeout.  Because `run_in_executor` cannot
# interrupt a thread that has already started, a timed-out build kept
# running AND the cleared flag let the next poll submit another one.  Under
# a CPU-bound stage (the augmenter pre-pass held the GIL for ~13 minutes)
# no build finished inside the 2s budget, so the 4-thread executor filled
# with duplicates and the cache never advanced — the dashboard showed a
# 20-minute-old snapshot while the run had moved on two stages.  Holding
# the task (rather than a flag) makes the dedup hold across timeouts, and
# caching from the task itself means a slow build's result still lands.
#
# Phase 145 P2: a build carries the version it read before it ran; a
# request for another version does not take its result. Since the P2 tidy-up
# such a request queues ONE build behind the running one instead of starting
# a second at once, and later requests join that queued build, which reads
# the state only when it starts. So a project has at most one build running
# and one waiting, however many transitions land during a slow build.
_NOT_STARTED = object()


@dataclass
class _StatusBuild:
    seq: int
    #: status_version read when the build started; _NOT_STARTED while queued.
    version: Any
    #: The build this one waits for, if any.
    after: asyncio.Future | None
    task: asyncio.Future | None = None


# The newest build per project: the running one, or the one queued behind it.
_status_tasks: dict[str, _StatusBuild] = {}
_STATUS_STALE_TTL = 30.0  # serve stale cache for up to 30s if a refresh is in-flight
# How long a request waits for a build before serving the stale entry.
_STATUS_BUILD_TIMEOUT = 2.0


def _consume_task_exception(task: asyncio.Future) -> None:
    """Retrieve an orphaned task's exception so asyncio does not warn.

    A build may outlive the poll that started it, so nobody may be awaiting
    it when it fails.  Reading the exception here marks it retrieved without
    hiding it from a caller that IS awaiting the task -- both can read it.
    """
    if not task.cancelled():
        task.exception()


def _release_status_slot(project_id: str, seq: int) -> None:
    """Drop this build's in-flight slot unless a newer build replaced it. Caller holds the lock."""
    held = _status_tasks.get(project_id)
    if held is not None and held.seq == seq:
        del _status_tasks[project_id]


async def _run_and_cache(
    project_id: str, builder: Any, build: _StatusBuild, version_fn: Callable[[], Any],
) -> Any:
    """Await one status build and publish it to the cache.

    Waits first for the build it is queued behind, so a project never has
    two builds on the executor; then reads the version it will be tagged
    with, so an entry is never older than its tag.

    Raises whatever the build raised, after releasing this project's slot.
    The exception has to reach a waiting caller: swallowing it here is what
    turned a 404 for an unknown project into a 200 carrying the endpoint's
    "still building" stub.  An orphaned task's exception is retrieved by
    ``_consume_task_exception`` instead.
    """
    if build.after is not None:
        await asyncio.wait({build.after})
    with _status_cache_lock:
        build.version = version_fn()
    try:
        result = await builder()
    except Exception:
        logger.debug("pipeline status build failed for %s", project_id, exc_info=True)
        with _status_cache_lock:
            _release_status_slot(project_id, build.seq)
        raise
    # Publish before releasing the slot so a poll arriving in between takes
    # the fresh entry instead of starting a duplicate build. A build that
    # started before the cached one (Phase 145 P2) leaves it in place.
    with _status_cache_lock:
        cached = _status_cache.get(project_id)
        if cached is None or cached[3] < build.seq:
            _status_cache[project_id] = (_time.time(), result, build.version, build.seq)
        _release_status_slot(project_id, build.seq)
    return result


async def _cached_status(
    project_id: str,
    builder: Any,
    timeout: float = 2.0,
    ttl: float | None = None,
    version: Any = None,
    version_fn: Callable[[], Any] | None = None,
    on_superseded: Callable[[Any], Any] | None = None,
) -> Any:
    """Stale-while-refresh wrapper around a status builder.

    `builder` is a zero-arg callable returning an awaitable, so the caller
    decides where the work runs (the endpoint hands it to the status
    executor; tests pass a coroutine function).

    Returns the cached payload when it is younger than `ttl`, otherwise
    starts — or joins — the single in-flight build for this project and
    waits up to `timeout` for it.  On timeout the stale entry is returned
    while the build continues in the background; whenever it lands it is
    cached, so the next poll sees fresh data.  Returns None only when
    there is nothing cached and the build did not finish in time.

    Phase 145 P2: `version` is the state the payload must reflect (the
    endpoint passes ``pipeline_orchestrator.status_version``); `version_fn`
    reads it again when a queued build starts (defaults to `version`). An
    entry or running build tagged with another version is neither served
    as fresh nor joined. Such a request queues one build behind the running
    one, or joins the one already queued, so a project never has more than
    one build running and one waiting (the 2026-08-26 freeze, per transition
    instead of per poll).

    The fallbacks (timeout, failed build) still serve the newest entry. One
    built for another version goes through `on_superseded` first; the
    endpoint marks it ``snapshot_superseded`` so the dashboard can drop it.
    The dashboard's own guard only orders views of runs it holds, so a body
    from before a run started (an empty slot) got through unmarked.

    Phase 145 review: a build that finished inside the wait got through the
    same way when the version moved while it ran (the next group STARTed
    after its snapshot). Every body is now compared with the version read
    as it is served, not the one the request arrived with.
    """
    if ttl is None:
        ttl = _STATUS_CACHE_TTL
    current_version = version_fn if version_fn is not None else (lambda: version)

    def _served(payload: Any, tag: Any) -> Any:
        if on_superseded is not None and tag != current_version():
            return on_superseded(payload)
        return payload

    def _fallback(entry: tuple[float, dict, Any, int]) -> Any:
        return _served(entry[1], entry[2])

    with _status_cache_lock:
        cached = _status_cache.get(project_id)
        if (
            cached is not None
            and cached[2] == version
            and (_time.time() - cached[0]) < ttl
        ):
            return cached[1]
        active = _status_tasks.get(project_id)
        if active is not None and (active.task is None or active.task.done()):
            active = None
        task: asyncio.Future[Any]
        # The build whose result this request takes; its tag says what it read.
        held: _StatusBuild
        if active is not None and active.task is not None and (
            active.version is _NOT_STARTED or active.version == version
        ):
            # Same state, or queued and not yet read: it reads after us.
            task = active.task
            held = active
        else:
            build = _StatusBuild(
                seq=next(_status_build_seq),
                version=_NOT_STARTED,
                after=active.task if active is not None else None,
            )
            build.task = asyncio.ensure_future(_run_and_cache(
                project_id, builder, build, current_version,
            ))
            build.task.add_done_callback(_consume_task_exception)
            _status_tasks[project_id] = build
            task = build.task
            held = build

    try:
        result = await asyncio.wait_for(asyncio.shield(task), timeout=timeout)
    except TimeoutError:  # asyncio.TimeoutError is an alias since 3.11
        # Slow, not broken: serve stale if we have it, else let the caller
        # emit its "still building" stub.  The build keeps going and will
        # publish its result for the next poll.
        result = None
    except asyncio.CancelledError:
        raise
    except Exception:
        # The build failed.  Degrading to stale data keeps a dashboard alive
        # through a transient disk error, but only when there IS stale data.
        # With nothing cached the caller must see the real error rather than
        # a fabricated success -- that is how a missing project turned into
        # a 200 announcing a run that did not exist.
        logger.debug("pipeline status build failed for %s", project_id, exc_info=True)
        with _status_cache_lock:
            stale = _status_cache.get(project_id)
        if stale is not None:
            return _fallback(stale)
        raise

    if result is not None:
        # Tagged before its snapshot; a transition since is not in it.
        return _served(result, held.version)

    with _status_cache_lock:
        stale = _status_cache.get(project_id)
    return _fallback(stale) if stale is not None else None


def _mark_superseded(payload: dict[str, Any]) -> dict[str, Any]:
    """A copy of a cached /pipeline/status body, marked as built for an older state.

    Phase 145 P2 tidy-up: served when the build for the current state overran
    the request's wait, or (review) when the state moved while the build ran.
    The endpoint's "still building" stub is marked too. The dashboard drops a
    marked body once it holds a group run, a last run or a zero-output flag
    (enrichmentReducer), and the UAT harness does not score it.
    """
    if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
        return {**payload, "data": {**payload["data"], "snapshot_superseded": True}}
    return payload


def _reset_status_cache_for_tests() -> None:
    """Drop cached payloads and cancel in-flight builds. Test helper only."""
    with _status_cache_lock:
        _status_cache.clear()
        tasks = [
            t for held in _status_tasks.values() for t in (held.task, held.after) if t is not None
        ]
        _status_tasks.clear()
    for t in tasks:
        if not t.done():
            t.cancel()



def _raise_for_unstarted(result: Any) -> None:
    """Report why a whole-pipeline start (Run, Rebuild) did not start.

    ``result`` is a PipelineStart. Before 2026-10-16 every case came back as
    PIPELINE_ALREADY_RUNNING, including "everything is up to date" with
    nothing running (Phase 145 M1.5, evidence E28).
    """
    from prep.services.pipeline.orchestrator import GROUP_LABELS

    label = GROUP_LABELS.get(result.group or "", result.group or "A pipeline group")
    if result.outcome == "rollback":
        _raise_rollback_in_progress(result.detail or None)
    if result.outcome == "refused":
        raw_code = getattr(result, "code", "")
        code = raw_code if isinstance(raw_code, str) and raw_code else (
            "MODEL_LOCALITY_BLOCKED" if result.group else "PROJECT_LOCKED"
        )
        raise ApiException(
            status_code=403,
            code=code,
            message=result.detail or "This project cannot run its pipeline.",
        )
    if result.outcome == "running":
        raise ApiException(
            status_code=409,
            code="PIPELINE_ALREADY_RUNNING",
            message=f"{label} is already running for this project.",
        )
    if result.outcome == "paused":
        raise ApiException(
            status_code=409,
            code="PIPELINE_PAUSED",
            message=f"{label} is paused. Resume it, or cancel it to start over.",
        )
    raise ApiException(
        status_code=409,
        code="PIPELINE_UP_TO_DATE",
        message="Everything is already up to date.",
    )


def _raise_if_rollback_in_progress(project_id: str) -> None:
    """Refuse a start or barrier change while a rebuild rollback holds the
    project's fence (review round 2, finding 3). Checked before the route
    writes or clears a barrier, so a refused request changes nothing."""
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    if pipeline_orchestrator.rollback_in_progress(project_id) is True:
        _raise_rollback_in_progress()


def _raise_rollback_in_progress(message: str | None = None) -> None:
    from prep.services.pipeline.orchestrator import ROLLBACK_IN_PROGRESS_DETAIL

    raise ApiException(
        status_code=409,
        code="REBUILD_ROLLBACK_IN_PROGRESS",
        message=message or ROLLBACK_IN_PROGRESS_DETAIL,
    )


def _retire_rebuild_attempt(project_id: str) -> None:
    """The rebuild barrier was cleared without a rollback: retire the
    attempt it stood for, so it neither lingers nor shadows another
    barrier (review round 2, finding 4). Non-fatal."""
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    try:
        pipeline_orchestrator.retire_rebuild_attempt(project_id)
    except Exception:
        logger.exception("Retiring the rebuild attempt of %s failed", project_id)


def _clear_refused_rebuild_barrier(project_id: str) -> None:
    """A refused forced start leaves the barrier its route wrote, and the
    attempt its setup may have created: clear and retire both."""
    try:
        from prep.services.pipeline.recovery import clear_reset_barrier
        clear_reset_barrier(project_id)
    except Exception:
        logger.debug("Failed to clear refused rebuild barrier", exc_info=True)
        return
    _retire_rebuild_attempt(project_id)


def _raise_if_rebuild_blocked(project_id: str, group: str) -> None:
    """Refuse a forced Fast Sync or Deep rebuild over a live run.

    Checked before the route writes its barrier: write_reset_barrier
    overwrites whatever barrier the running rebuild owns, and the refusal
    path below would then clear it (2026-10-16). The orchestrator applies
    the same check before its own rebuild work; this one reports it.
    """
    from prep.services.pipeline.orchestrator import PipelineStart
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    blocker = pipeline_orchestrator.rebuild_blocker(project_id, group)
    # Anything but a PipelineStart -- a bare test double's auto-created
    # attribute included -- is not a refusal.
    if isinstance(blocker, PipelineStart):
        _raise_for_unstarted(blocker)


def _raise_if_locality_blocked(project_id: str) -> None:
    """Surface a locality or budget gate refusal as itself.

    The orchestrator's run_* methods return False for several unrelated
    reasons -- already running, another group busy, nothing to do -- and the
    routes diagnose which after the fact. A policy refusal must be checked
    first: reported as "up to date, try Force Reset" it sends the operator to
    reset a pipeline that was deliberately stopped.
    """
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    consume_detail = getattr(pipeline_orchestrator, "consume_gate_refusal_detail", None)
    detail = consume_detail(project_id) if callable(consume_detail) else None
    if (
        isinstance(detail, tuple)
        and len(detail) == 2
        and isinstance(detail[0], str)
        and isinstance(detail[1], str)
        and detail[0]
        and detail[1]
    ):
        raise ApiException(
            status_code=403,
            code=detail[0],
            message=detail[1],
        )

    consume = getattr(pipeline_orchestrator, "consume_gate_refusal", None)
    reason = consume(project_id) if consume else None
    # A real reason is a non-empty string. Anything else -- including the
    # auto-created attributes of a bare test double -- is not a refusal.
    if isinstance(reason, str) and reason:
        raise ApiException(
            status_code=403,
            code="MODEL_LOCALITY_BLOCKED",
            message=reason,
        )


# ── Request models ───────────────────────────────────────────────

class FastRequest(BaseModel):
    force_from_start: bool = False


class DeepRequest(BaseModel):
    force_from_start: bool = False


class CancelRequest(BaseModel):
    # Accepts the three traditional groups + any finalize-stage value
    # (atlas, rules, concepts, audit, antibodies) for solo runs.
    group: str = "fast_sync"
    # 2026-06-08: optional reason so the X-button heuristic can
    # distinguish user-initiated cancels from infrastructure-initiated
    # ones (drain timeout, watchdog, stale-run reset). Capped at 64
    # chars — this field gets logged at INFO level.
    reason: str = Field(default="user_action", max_length=64)


class PauseRequest(BaseModel):
    # Accepts the three traditional groups + any finalize-stage value
    # (atlas, rules, concepts, audit, antibodies) for solo runs.
    group: str = "fast_sync"


class ResumeGroupRequest(BaseModel):
    group: str = "fast_sync"  # "fast_sync", "deep_enrichment", or "finalize"


class SwapModelRequest(BaseModel):
    group: str = "deep_enrichment"  # "fast_sync", "deep_enrichment", or "finalize"


class ResumeRequest(BaseModel):
    run_id: str


class DiscardRequest(BaseModel):
    run_id: str


class StageRestoreRequest(BaseModel):
    snapshot_id: str


# ── Endpoints ────────────────────────────────────────────────────

@router.post("/projects/{project_id}/pipeline/fast")
def pipeline_run_fast(
    project_id: str,
    req: FastRequest | None = None,
) -> dict[str, Any]:
    """Run Fast Sync (stages 1-4): Structural → Catalogue → Validation → Knowledge Embedding.

    Phase 117: when ``force_from_start`` is True, writes the rebuild barrier
    with ``scope="sync"`` before dispatch. Otherwise runs incremental resume.
    """
    from prep.services.project_helpers import require_project_writable
    require_project_writable(project_id)
    _raise_if_rollback_in_progress(project_id)

    force = bool(req.force_from_start) if req else False

    if force:
        _raise_if_rebuild_blocked(project_id, "fast_sync")
        try:
            from prep.services.pipeline.recovery import write_reset_barrier
            if not write_reset_barrier(project_id, reason="rebuild", scope="sync"):
                logger.warning(
                    "Fast rebuild: barrier write returned False for %s",
                    project_id,
                )
        except Exception:
            logger.warning(
                "Fast rebuild: barrier write raised for %s",
                project_id,
                exc_info=True,
            )

    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    started = pipeline_orchestrator.run_fast_sync(project_id, force_from_start=force)

    if not started:
        if force:
            # A run that started since the check above owns the barrier now;
            # report it and leave the barrier be.
            _raise_if_rebuild_blocked(project_id, "fast_sync")
            _clear_refused_rebuild_barrier(project_id)
        # Check if we skipped due to incomplete deep enrichment.
        #
        # F-47: a CANCELLED deep_enrichment run still has current_stage set
        # (it's just frozen at wherever it was killed) but is_active=False
        # and phase='cancelled'. Without checking the phase, the gate would
        # report "deep enrichment is still in progress" forever and refuse
        # every subsequent fast_sync until the daemon was restarted. The
        # phase guard treats cancelled / failed / completed as "done with
        # this run, fast_sync may proceed".
        status = pipeline_orchestrator.status(project_id)
        deep_run = status.get("deep_enrichment")
        deep_phase = deep_run.get("phase") if deep_run else None
        deep_finished = deep_phase in ("cancelled", "failed", "completed", None)
        if (
            deep_run
            and not deep_finished
            and (
                deep_run.get("is_active")
                or (deep_run.get("current_stage") and deep_run.get("current_stage") != "deep_knowledge")
            )
        ):
            raise ApiException(
                status_code=409,
                code="PIPELINE_INCOMPLETE",
                message="Deep enrichment is still in progress or paused. Please let the pipeline finish before processing new/stale items.",
            )

        raise ApiException(
            status_code=409,
            code="PIPELINE_UP_TO_DATE",
            message="Fast Sync is already up-to-date (no stale or new files detected) or is already running",
        )

    return ok({"started": True, "group": "fast_sync", "force_from_start": force})


@router.post("/projects/{project_id}/pipeline/deep")
def pipeline_run_deep(
    project_id: str,
    req: DeepRequest | None = None,
) -> dict[str, Any]:
    """Run Deep Enrichment (stages 5-8): Epistemic → Clustering → Deepening → Deep Knowledge.

    Phase 117: when ``force_from_start`` is True, writes the rebuild barrier
    with ``scope="enrichment"`` before dispatch. Otherwise runs incremental resume.
    """
    from prep.services.project_helpers import require_project_writable
    require_project_writable(project_id)
    _raise_if_rollback_in_progress(project_id)

    force = bool(req.force_from_start) if req else False

    if force:
        _raise_if_rebuild_blocked(project_id, "deep_enrichment")
        try:
            from prep.services.pipeline.recovery import write_reset_barrier
            if not write_reset_barrier(project_id, reason="rebuild", scope="enrichment"):
                logger.warning(
                    "Deep rebuild: barrier write returned False for %s",
                    project_id,
                )
        except Exception:
            logger.warning(
                "Deep rebuild: barrier write raised for %s",
                project_id,
                exc_info=True,
            )

    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    started = pipeline_orchestrator.run_deep_enrichment(project_id, force_from_start=force)

    if not started:
        _raise_if_locality_blocked(project_id)
        if force:
            # A run that started since the check above owns the barrier now;
            # report it and leave the barrier be.
            _raise_if_rebuild_blocked(project_id, "deep_enrichment")
            _clear_refused_rebuild_barrier(project_id)
        # Diagnose WHY it didn't start
        status = pipeline_orchestrator.status(project_id)
        deep_run = status.get("deep_enrichment")

        # Case 1: Already running
        if deep_run and deep_run.get("is_active"):
            current = deep_run.get("current_stage", "unknown")
            raise ApiException(
                status_code=409,
                code="PIPELINE_ALREADY_RUNNING",
                message=f"Deep Enrichment is already running (currently at {current})",
            )

        # Case 2: Another group is running
        fast_run = status.get("fast_sync")
        if fast_run and fast_run.get("is_active"):
            raise ApiException(
                status_code=409,
                code="PIPELINE_BUSY",
                message="Cannot start Deep Enrichment — Fast Sync is currently running. Wait for it to finish.",
            )

        # Case 3: All stages detected as complete
        raise ApiException(
            status_code=409,
            code="PIPELINE_UP_TO_DATE",
            message=(
                "Deep Enrichment detected all stages as complete. "
                "If stages appear incomplete in the UI, try 'Force Reset' then 'Run' again."
            ),
        )

    return ok({"started": True, "group": "deep_enrichment", "force_from_start": force})


@router.post("/projects/{project_id}/pipeline/finalize")
def pipeline_run_finalize(project_id: str, force: bool = False) -> dict[str, Any]:
    """Run Finalize group (stages 11-15): Atlas, Rules, Concepts, Audit, Antibodies.

    Phase 105b: ``?force=true`` bypasses the resume-point freshness skip
    so all 5 stages re-run from scratch. Without it, an already-finalized
    project no-ops with 409. The dashboard's manual Run button always
    sends force=true; automated callers can omit for the
    incremental/resume semantic.
    """
    from prep.services.project_helpers import require_project_writable
    require_project_writable(project_id)
    _raise_if_rollback_in_progress(project_id)

    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    started = pipeline_orchestrator.run_finalize(project_id, force_from_start=force)

    if not started:
        _raise_if_locality_blocked(project_id)
        raise ApiException(
            status_code=409,
            code="PIPELINE_UP_TO_DATE",
            message="Finalize is already up-to-date or is already running",
        )

    return ok({"started": True, "group": "finalize"})


@router.post("/projects/{project_id}/pipeline/stages/{stage_id}/run")
def pipeline_run_single_stage(
    project_id: str,
    stage_id: str,
    force: bool = True,
) -> dict[str, Any]:
    """Run a single finalize stage (stages 11-15) through the orchestrator.

    Rejects sync/enrich stages (they must use the group endpoints).
    Returns 409 when another group is active or the orchestrator
    otherwise declines.

    `force` defaults to True: the Regenerate button is the explicit
    user-driven path that replaces stage data (atomic swap at stage end),
    so silently skipping when outputs are fresh would make the button
    feel broken. Callers who want freshness-skip behaviour can pass
    `force=false` explicitly.
    """
    from prep.services.project_helpers import require_project_writable
    require_project_writable(project_id)
    _raise_if_rollback_in_progress(project_id)

    from prep.services.pipeline_orchestrator import (
        FINALIZE_STAGES,
        StageId,
        pipeline_orchestrator,
    )

    # Resolve stage_id string → StageId enum, reject unknowns + non-finalize.
    try:
        sid = StageId(stage_id)
    except ValueError as exc:
        raise ApiException(
            status_code=400,
            code="INVALID_STAGE_ID",
            message=f"Unknown stage_id '{stage_id}'.",
        ) from exc
    if sid not in FINALIZE_STAGES:
        raise ApiException(
            status_code=400,
            code="INVALID_STAGE_ID",
            message=(
                f"Stage '{stage_id}' is not a finalize stage. "
                "Use /pipeline/fast or /pipeline/deep for sync/enrich stages."
            ),
        )

    started = pipeline_orchestrator.run_single_stage(
        project_id, sid, force=force,
    )
    if not started:
        _raise_if_locality_blocked(project_id)
        raise ApiException(
            status_code=409,
            code="PIPELINE_GROUP_ACTIVE",
            message=(
                f"Cannot run '{stage_id}' solo: another pipeline group is "
                "active, the stage is up-to-date, or the project is inactive."
            ),
        )

    return ok({"started": True, "group": sid.value})


@router.post("/projects/{project_id}/pipeline/all")
def pipeline_run_all(project_id: str) -> dict[str, Any]:
    """Run all 15 stages: Sync (1-5) → Enrich (6-10) → Finalize (11-15).

    Starts at the first group with work — a run that stopped after stage
    10 resumes at finalize — and every later group chains from it.
    ``first_group`` names the group that started.
    """
    from prep.services.project_helpers import require_project_writable
    require_project_writable(project_id)
    _raise_if_rollback_in_progress(project_id)

    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    result = pipeline_orchestrator.start_pipeline(project_id)
    if not result.started:
        _raise_for_unstarted(result)

    return ok({"started": True, "group": "all", "first_group": result.group})


@router.post("/projects/{project_id}/pipeline/rebuild")
def pipeline_rebuild(project_id: str) -> dict[str, Any]:
    """Rebuild all pipeline stages from scratch (zero-downtime).

    Each stage rebuilds its output completely, writing to a temp file
    and atomically swapping it into the live index directory.  The
    existing data remains available until the new data is ready.

    Phase 76: This is the non-destructive alternative to Reset Graph +
    re-run.  It does NOT delete anything first — it overwrites in place.
    """
    from prep.services.project_helpers import require_project_writable
    require_project_writable(project_id)
    _raise_if_rollback_in_progress(project_id)

    # Before the barrier, as on the forced Fast Sync and Deep routes: a
    # refused rebuild must not overwrite the barrier a live run owns.
    _raise_if_rebuild_blocked(project_id, "fast_sync")

    # Reset barrier: block selfheal and backup restore for the duration of
    # the rebuild. force_from_start already bypasses most selfheal paths,
    # but the barrier is defense-in-depth and covers any stage that slips
    # through. Cleared when the finalize group completes.
    try:
        from prep.services.pipeline.recovery import write_reset_barrier
        write_reset_barrier(project_id, reason="rebuild", scope="all")
    except Exception:
        pass

    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    result = pipeline_orchestrator.start_pipeline(project_id, force_from_start=True)
    if not result.started:
        # A run that started since the check above owns the barrier now;
        # report it and leave the barrier be. Otherwise the barrier is ours.
        _raise_if_rebuild_blocked(project_id, "fast_sync")
        _clear_refused_rebuild_barrier(project_id)
        _raise_for_unstarted(result)

    return ok({"started": True, "group": "all", "mode": "rebuild"})


# ── Phase 145 v2 M1 Task 2: durable verdicts + same-snapshot zero output ──

_LAST_RUN_GROUPS: tuple[str, ...] = ("fast_sync", "deep_enrichment", "finalize")

# Stages where an empty artifact after a completed run means the stage
# failed silently, mapped to the stage_data key that holds the artifact
# count. Every other stage may legitimately produce nothing (0 inferred
# edges, 0 audit findings, 0 derivable antibodies). REFERENCE §7.3;
# membership is ROADMAP DEC-2.
_ZERO_OUTPUT_DEFECT_COUNT_KEYS: dict[str, str] = {
    "structural": "stats",
    "catalogue": "augmented_nodes",
    "knowledge": "chunks_embedded",
    "enrichment": "enriched_nodes",
    "clustering": "module_count",
    "deep_knowledge": "deep_chunks_embedded",
}


def _journal_row_finished(entry: JournalEntry | None) -> TypeGuard[JournalEntry]:
    return entry is not None and entry.status in ("completed", "failed", "cancelled")


def _wiped_since(wiped_at: dict[str, float], key: str, finished_at: float) -> bool:
    """Whether ``key``'s wipe stamp is at or after ``finished_at``.

    The stamp is written before the wipe, so a run or verdict that finished
    at its stamp finished at or before the wipe: a tie hides it.
    """
    return key in wiped_at and finished_at <= wiped_at[key]


# What KnowledgeIndex.build reads (src/prep/core/knowledge.py). With every
# one missing or empty it can only return status "empty".
_KNOWLEDGE_BUILD_INPUTS: tuple[str, ...] = (
    "trace_augmented.jsonl", "trace_epistemic.jsonl", "trace_modules.jsonl",
)


def _files_missing_or_empty(idx_dir: Path, names: tuple[str, ...]) -> bool:
    for name in names:
        try:
            path = idx_dir / name
            if path.exists() and path.stat().st_size > 0:
                return False
        except OSError:
            return False
    return True


def _has_worker_skip_signature(sid: str, idx_dir: Path) -> bool:
    """Whether ``sid``'s files look like a worker-reported skip: a manifest
    with no ``finished_at`` over a missing or empty output file, or, for
    knowledge and deep_knowledge, nothing on disk to embed.

    A worker skip return other than the knowledge worker's carries no
    ``_stage_timing``, so its manifest gets no ``finished_at``, and the
    skipped worker writes no output; every success return carries the
    timing. The resume detector reads the same signature as "not run"
    (``resume.py``, Phase 118 U10). Only stages with an output file
    (``STAGE_OUTPUT_FILE``) can match it. The output is stat-ed first, so
    the manifest is read only when the output is empty.

    The knowledge stages have no output file, and their worker always
    returns the timing: until the M1 final review an empty build was
    journaled ``"completed"`` with ``finished_at`` set. Theirs is the
    empty-build signature instead: every KnowledgeIndex input missing or
    empty, so the build had nothing to embed. That build is now journaled
    ``"skipped"`` (``no_documents``), so only a legacy row matches.
    """
    from prep.services.pipeline.manifest_store import ManifestStore
    from prep.services.pipeline.stages import STAGE_OUTPUT_FILE, StageId

    try:
        stage = StageId(sid)
    except ValueError:
        return False
    if stage in (StageId.KNOWLEDGE, StageId.DEEP_KNOWLEDGE):
        return _files_missing_or_empty(idx_dir, _KNOWLEDGE_BUILD_INPUTS)
    output_file = STAGE_OUTPUT_FILE.get(stage)
    if not output_file or not _files_missing_or_empty(idx_dir, (output_file,)):
        return False
    manifest = ManifestStore(idx_dir).read_provenance(stage)
    return isinstance(manifest, dict) and not manifest.get("finished_at")


def _journal_row_verdicts(
    entry: JournalEntry, stamp_prefix: str, wiped_at: dict[str, float], idx_dir: Path,
) -> dict[str, str]:
    """A finished journal row's stage verdicts that its wipe stamps leave
    standing, with legacy rows' verdicts mapped.

    ``stamp_prefix`` names the per-stage stamps, ``<stamp_prefix>.<stage>``:
    the row's group, except that a solo Regenerate's row (grouped under its
    stage id) uses ``finalize``, the prefix its forced run stamps.

    Legacy cancels (A2): ``"failed"`` in a ``cancelled`` row is
    ``"user_stopped"``. Legacy worker skips: before A3 a worker-reported
    skip (catalogue, enrichment, clustering and others with no LLM) was
    journaled ``"completed"``, and so was an empty knowledge build until
    the M1 final review, which would paint those rows warning (zero
    output) or complete over nothing until each group ran again. A ``"completed"``
    verdict whose stage has the worker-skip signature on disk
    (``_has_worker_skip_signature``) is served as ``"skipped"``.
    """
    finished_at = entry.finished_at or 0.0
    verdicts = {
        sid: val for sid, val in entry.stage_results.items()
        if not _wiped_since(wiped_at, f"{stamp_prefix}.{sid}", finished_at)
    }
    if entry.status == "cancelled":
        verdicts = {
            sid: "user_stopped" if val == "failed" else val for sid, val in verdicts.items()
        }
    return {
        sid: "skipped"
        if val == "completed" and _has_worker_skip_signature(sid, idx_dir) else val
        for sid, val in verdicts.items()
    }


def _journal_last_runs(
    project_id: str,
    pipeline_state: dict[str, Any],
    barrier_active: bool,
    idx_dir: Path,
) -> dict[str, Any]:
    """The latest journal run per group, if that run finished.

    Only for groups with no in-memory run. A newer paused, crashed or
    running row hides older finished ones; that is accepted (Phase 145 M1
    A12).

    A run that finished before a forced rebuild last wiped its group is
    ``None``: ``<idx>/rebuild_wiped_at.json`` records the wipe, because a
    rebuild whose chain stops early leaves no live run and no barrier over
    the emptied finalize stores. A forced solo Regenerate stamps only its
    stage, as ``<group>.<stage>``; a verdict that finished before its
    stage's stamp is dropped, and an entry that drop leaves empty is
    ``None``. A missing or garbled marker counts as no wipe. The stamp is
    written before the wipe, so finishing at the stamp counts as before it.

    Finalize verdicts are the newest finished run's (U1). A solo
    Regenerate is journaled under its stage id, so ``get_latest_run(pid,
    "finalize")`` never sees it: each finalize stage's own latest row, if
    it finished after the finalize entry, replaces that stage's verdict
    (same wipe and legacy-cancel rules, its own row's). No finalize entry
    means ``None``, solo rows or not. This adds one read per finalize stage,
    only on the idle path.

    All ``None`` while any group runs (A4): a forced Fast rebuild empties
    the concept and antibody stores, and its ``sync`` barrier clears at the
    fast boundary, so an old finalize run would paint those stages complete
    over empty stores for the whole deep phase. Journal verdicts are served
    only while no group runs.

    Under a reset barrier the outputs were wiped, so old verdicts no longer
    describe what is on disk. Only ``failed`` verdicts are kept, so a stuck
    barrier still shows the failure that explains it; an entry with none
    left is ``None`` (A9).

    Legacy rows (A2): before the journal recorded ``user_stopped``, a user
    cancel was journaled as ``failed``. FAILED + CANCEL has no state-machine
    transition, so a ``failed`` verdict in a ``cancelled`` run can only be
    the stop. Before A3, a worker-reported skip was journaled
    ``completed``; one whose stage still has the skip signature on disk is
    served as ``skipped`` (``_journal_row_verdicts``).

    ``status``, ``error`` and ``finished_at`` describe the group's journal
    row as recorded and may refer to a verdict the wipe or barrier filter
    dropped or a newer solo run replaced, so UI code reads only
    ``stage_results``.
    """
    out: dict[str, Any] = dict.fromkeys(_LAST_RUN_GROUPS)
    if pipeline_state.get("any_running"):
        return out
    try:
        from prep.services import pipeline_journal as _pj
        from prep.services.pipeline.orchestrator import read_rebuild_wiped_at
        from prep.services.pipeline.stages import FINALIZE_STAGES

        wiped_at = read_rebuild_wiped_at(idx_dir)
        for group in _LAST_RUN_GROUPS:
            if pipeline_state.get(group) is not None:
                continue
            entry = _pj.journal.get_latest_run(project_id, group)
            if not _journal_row_finished(entry):
                continue
            finished_at = entry.finished_at or 0.0
            if _wiped_since(wiped_at, group, finished_at):
                continue
            stage_results = _journal_row_verdicts(entry, group, wiped_at, idx_dir)
            if group == "finalize":
                for stage in FINALIZE_STAGES:
                    solo = _pj.journal.get_latest_run(project_id, stage.value)
                    if not _journal_row_finished(solo) or (solo.finished_at or 0.0) <= finished_at:
                        continue
                    verdict = _journal_row_verdicts(
                        solo, group, wiped_at, idx_dir,
                    ).get(stage.value)
                    if verdict is not None:
                        stage_results[stage.value] = verdict
            if entry.stage_results and not stage_results:
                continue
            if barrier_active:
                stage_results = {
                    sid: val for sid, val in stage_results.items() if val == "failed"
                }
                if not stage_results:
                    continue
            out[group] = {
                "source": "journal",
                "run_id": entry.run_id,
                "status": entry.status,
                "finished_at": entry.finished_at,
                "stage_results": stage_results,
                "error": entry.error,
            }
    except Exception:
        logger.debug("journal last-run lookup failed for %s", project_id, exc_info=True)
    return out


def _zero_output_stages(
    pipeline_state: dict[str, Any],
    last_runs: dict[str, Any],
    stage_data: dict[str, Any],
    live_count_pending: frozenset[str] = frozenset(),
) -> list[str]:
    """Completed stages whose artifact is empty, where empty is a defect.

    Verdicts come from the live run first, else the journal. Computed
    server-side because SSE delivers group dicts faster than the poll
    delivers counts: a UI pairing a fresh ``completed`` with a pre-run
    count of 0 would flash a warning on every first build.

    ``_build_status`` reads the live verdicts (``pipeline_state``) before
    the artifact counts. That order is what guarantees a fresh
    ``completed`` is never paired with a pre-run count; the worst case is
    an older verdict with a newer count (Phase 145 M1 A5). Journal
    verdicts are looked up after the counts, but only when that early read
    saw no group running (A4), so a journal run is newer than the counts
    only if a whole group run started and finished inside one status build.

    ``live_count_pending``: stages whose count is not on disk yet although
    a live verdict may already say ``completed``. deep_knowledge's count is
    read from its manifest, which the orchestrator writes after
    ``STAGE_COMPLETED`` sets the verdict, so a build inside that window
    would pair the fresh verdict with no count (M1 review). A live verdict
    for such a stage is not judged; a journal verdict still is.
    """
    verdicts: dict[str, str] = {}
    live_verdict: dict[str, bool] = {}
    for group in _LAST_RUN_GROUPS:
        live = pipeline_state.get(group)
        src = live or last_runs.get(group) or {}
        for sid, val in (src.get("stage_results") or {}).items():
            if isinstance(val, str):
                verdicts[sid] = val
                live_verdict[sid] = bool(live)
    out: list[str] = []
    for sid, key in _ZERO_OUTPUT_DEFECT_COUNT_KEYS.items():
        if verdicts.get(sid) not in ("completed", "restored_from_backup"):
            continue
        if sid in live_count_pending and live_verdict.get(sid):
            continue
        info = stage_data.get(sid)
        if not isinstance(info, dict) or key not in info:
            continue
        try:
            if int(info[key] or 0) == 0:
                out.append(sid)
        except (TypeError, ValueError):
            continue
    return out


@router.get("/projects/{project_id}/pipeline/status")
async def pipeline_status(project_id: str) -> dict[str, Any]:
    """Get the full 15-stage pipeline status (three-group model).

    Returns both group-level run status and per-stage build slot status.
    Also includes legacy per-stage data fetched from existing sources
    for backward compatibility with the current UI.

    Phase 60D-3: Runs in a dedicated thread pool to avoid being blocked
    when LLM workers occupy all slots in the default thread pool.
    """
    import asyncio

    def _build_status():
        import json as _json

        from prep.server import _require_project
        from prep.services.build_manager import build_manager

        proj = _require_project(project_id)
        idx_dir = project_index_dir(proj)

        # Pipeline orchestrator group-level status.
        # Phase 145 M1 (A5): read before any artifact count below, so a
        # verdict in this snapshot is never newer than the counts it is
        # paired with (see _zero_output_stages).
        from prep.services.pipeline_orchestrator import pipeline_orchestrator
        pipeline_state = pipeline_orchestrator.status(project_id)

        def _fast_line_count(path) -> int:
            """Count lines in a JSONL file without loading it."""
            if not path.exists():
                return 0
            try:
                with open(path, "rb") as f:
                    return sum(1 for _ in f)
            except Exception:
                return 0

        # 1. Structural trace
        trace_idx = build_manager.get_project_trace_index(proj)
        trace_status = {
            "enabled": bool((proj.config.get("trace") or {}).get("enabled", False)),
            "exists": trace_idx.exists(),
            "building": build_manager.is_project_trace_building(project_id),
            "stats": trace_idx.node_count() if trace_idx.exists() and trace_idx.load() else 0,
        }

        # 2. Inferred Edges (code model)
        inferred_edges_count = 0
        try:
            inferred_path = idx_dir / "trace_inferred_edges.jsonl"
            if inferred_path.exists():
                with open(inferred_path, encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            inferred_edges_count += 1
        except Exception:
            inferred_edges_count = 0
        inferred_edges_status = {
            "enabled": True,
            "exists": inferred_edges_count > 0,
            "edge_count": inferred_edges_count,
        }

        # 3. Fast Catalogue (augmentation) — read directly from file
        # Phase 60D-5: Replaced _augment_status() call to avoid lock contention
        augment_status: dict[str, Any]
        try:
            from prep.server import _project_augment_status
            augment_status = _project_augment_status(proj)
        except Exception:
            augment_status = {"enabled": False, "total_nodes": 0, "augmented_nodes": 0}

        # 4. Validation (pass-through for now)
        validation_status = {
            "enabled": True,
            "inferred_edges": inferred_edges_count,
            "validated_edges": inferred_edges_count,
        }

        # 4 + 8. Knowledge embedding
        know_idx = build_manager.get_project_knowledge_index(proj)
        knowledge_status = know_idx.status()
        is_know_building = build_manager.is_project_knowledge_building(project_id)
        knowledge_status["building"] = is_know_building
        knowledge_status["running"] = is_know_building

        # F-76: If runtime state reports 0 chunks but the manifest records a
        # historical run (daemon just restarted mid-rebuild, KnowledgeIndex
        # hasn't reloaded from disk yet), fall back to the manifest so the UI
        # keeps showing green instead of resetting to grey.
        if knowledge_status.get("chunks_embedded", 0) == 0:
            know_manifest = idx_dir / "knowledge_manifest.json"
            if know_manifest.exists():
                try:
                    km = _json.loads(know_manifest.read_text(encoding="utf-8"))
                    hist_total = int(
                        (km.get("quality") or {}).get("total_items")
                        or km.get("count")
                        or 0
                    )
                    if hist_total > 0:
                        knowledge_status["enabled"] = True
                        knowledge_status["chunks_embedded"] = hist_total
                        knowledge_status["from_manifest"] = True
                except Exception:
                    pass

        # Phase 48 (P48-F4): Create separate deep_knowledge_status.
        # deep_chunks_embedded must reflect ONLY what the deep knowledge
        # stage (10) produced — epistemic + module documents. Previously
        # this was clobbered with knowledge_status["chunks_embedded"]
        # (total of fast + deep) whenever deepening had run, which made
        # stage 10 flip green the moment stage 5 added any fast chunks.
        # KnowledgeIndex.status() already separates them via the
        # deep_chunks_embedded field; just honour that.
        deep_knowledge_status = dict(knowledge_status)
        # Phase 102 fix: fast_sync knowledge's `running`/`building` flag (set
        # from is_project_knowledge_building above) must NOT leak into
        # deep_knowledge — they are distinct stages with independent runtime
        # state. Each stage's own slot_phase and stage_snapshot will
        # repopulate these fields downstream in the slot/snapshot merge
        # loops. Without this reset, the dashboard paints "Deep Knowledge
        # Embedding" as actively running at 0% whenever fast-sync Knowledge
        # is embedding.
        deep_knowledge_status["running"] = False
        deep_knowledge_status["building"] = False
        # The deep_knowledge_manifest is the authoritative signal that
        # this stage has actually completed in the current state.
        # `KnowledgeIndex.status()` derives `deep_chunks_embedded` by
        # counting "epistemic"/"module" typed documents in
        # knowledge_documents.json, which is shared across runs and is
        # NOT wiped by the enrichment reset. So after a reset followed
        # by fast-stage Knowledge rebuild, the old deep-typed docs from
        # a prior session are still in the file — and the raw count
        # would make the dashboard flip stage 10 to green the moment
        # stage 5 finishes, even though no deep_knowledge run has
        # happened in this session.
        #
        # Gate on the manifest: if it doesn't exist for the current
        # run, report deep_chunks_embedded = 0 regardless of what's in
        # knowledge_documents.json. The manifest is wiped by the
        # rebuild wipe map at deep_knowledge stage start AND by the
        # enrichment reset, so its presence/absence cleanly tracks
        # "has this stage completed in the current state."
        dk_manifest = idx_dir / "deep_knowledge_manifest.json"
        # Phase 145 M1 (review): the orchestrator writes this manifest after
        # STAGE_COMPLETED has set deep_knowledge's verdict, so with no
        # manifest the count below is not this run's yet
        # (_zero_output_stages' live_count_pending). Decided here, with the
        # count, so a manifest that lands later in this build cannot pair
        # the fresh verdict with this 0.
        dk_count_pending = not dk_manifest.exists()
        if not dk_count_pending:
            try:
                dm = _json.loads(dk_manifest.read_text(encoding="utf-8"))
                hist_total = int(
                    (dm.get("quality") or {}).get("total_items") or 0
                )
                if hist_total > 0:
                    deep_knowledge_status["deep_chunks_embedded"] = hist_total
                    deep_knowledge_status["from_manifest"] = True
                else:
                    # Manifest exists but reports 0 items — treat as
                    # "stage has run, no work was needed" (preserves the
                    # legitimate zero-result completion case).
                    deep_knowledge_status["deep_chunks_embedded"] = int(
                        knowledge_status.get("deep_chunks_embedded", 0) or 0
                    )
            except Exception:
                deep_knowledge_status["deep_chunks_embedded"] = int(
                    knowledge_status.get("deep_chunks_embedded", 0) or 0
                )
        else:
            # No manifest = stage has not completed in this state.
            # Lingering "deep"-typed documents from a prior session
            # must not surface as completion of this stage.
            deep_knowledge_status["deep_chunks_embedded"] = 0

        # 5. Epistemic enrichment — read directly from files
        # Phase 60D-5: Inline read avoids pipeline_orchestrator.status() lock
        epistemic_path = idx_dir / "trace_epistemic.jsonl"
        enriched_count = _fast_line_count(epistemic_path)
        # total_nodes counts every node in the graph (file + symbol + section
        # + external_module). total_file_nodes must be only kind:file — those
        # are the only entities epistemic enrichment ever produces. Using the
        # unfiltered jsonl line count for total_file_nodes was the bug behind
        # nonsense ratios like "24/311 nodes enriched" in the Graph Scope
        # panel: 311 was every node, but the numerator only counts files.
        # trace_manifest.json["file_hashes"] is the canonical, durable source
        # (one entry per parsed file = one kind:file node); it's resilient to
        # JSON whitespace, unlike grepping the jsonl for '"kind":"file"'.
        total_nodes_all = _fast_line_count(idx_dir / "trace_nodes.jsonl")
        total_file_nodes = total_nodes_all
        trace_manifest_path = idx_dir / "trace_manifest.json"
        if trace_manifest_path.exists():
            try:
                tm = _json.loads(trace_manifest_path.read_text(encoding="utf-8"))
                file_hashes = tm.get("file_hashes") or {}
                if file_hashes:
                    total_file_nodes = len(file_hashes)
            except Exception:
                pass
        epistemic_status: dict[str, Any] = {
            "enabled": enriched_count > 0,
            "enriched_nodes": enriched_count,
            "total_file_nodes": total_file_nodes,
            "total_nodes": total_nodes_all,
            "avg_confidence": 0.0,
            "running": False,
        }
        # Try to get confidence from manifest
        ep_manifest = idx_dir / "trace_epistemic_manifest.json"
        if ep_manifest.exists():
            try:
                data = _json.loads(ep_manifest.read_text(encoding="utf-8"))
                quality = data.get("quality", {})
                if quality.get("processed", 0) > 0:
                    epistemic_status["enriched_nodes"] = quality["processed"]
                epistemic_status["avg_confidence"] = quality.get("avg_confidence", 0.0)
                # F-76: Surface incremental_baseline so the two-tone progress
                # bar renders correctly after a daemon restart or page refresh
                # (live slot progress_baseline is gone by then).
                inc_base = data.get("incremental_baseline")
                if isinstance(inc_base, int) and inc_base > 0:
                    epistemic_status["incremental_baseline"] = inc_base
            except Exception:
                pass

        # 6. Cluster synthesis — read directly from files
        modules_path = idx_dir / "trace_modules.jsonl"
        modules_count = _fast_line_count(modules_path)
        cluster_status: dict[str, Any] = {
            "enabled": modules_count > 0,
            "module_count": modules_count,
            "total_files_clustered": modules_count,
            "running": False,
        }

        # 7. Deepening — read directly from files. The previous variable
        # `deep_has_run` was removed when deep_knowledge_status was
        # simplified; reconstruct the same gate locally so we don't read
        # stale manifest data when neither deep stage has produced output.
        deep_has_run = enriched_count > 0 and modules_count > 0
        deepening_status: dict[str, Any] = {"running": False, "total_scored": 0}
        if deep_has_run:
            deepening_manifest = idx_dir / "deepening_manifest.json"
            if deepening_manifest.exists():
                try:
                    data = _json.loads(deepening_manifest.read_text(encoding="utf-8"))
                    quality = data.get("quality", {})
                    total_items = quality.get("total_items", 0)
                    processed = quality.get("processed", 0)
                    deepening_status["total_scored"] = total_items
                    deepening_status["settled_count"] = processed
                    deepening_status["avg_score"] = quality.get("avg_confidence", 0.0)
                    # Phase 72: Compute settled_ratio for the UI's computeDeepeningState
                    deepening_status["settled_ratio"] = (
                        processed / total_items if total_items > 0 else 0.0
                    )
                except Exception:
                    pass

        atlas_status: dict[str, Any]
        try:
            from prep.core.atlas import CodebaseAtlas
            atlas = CodebaseAtlas(idx_dir)
            doc = atlas.load()
            if doc is None:
                atlas_status = {
                    "exists": False,
                    "mode": None,
                    "model": None,
                    "generated_at": None,
                    "file_count": 0,
                    "module_count": 0,
                    "char_count": 0,
                    "stale": True,
                    "segmented": False,
                    "routing": atlas.has_routing(),
                }
            else:
                atlas_status = {
                    "exists": True,
                    "mode": doc.mode,
                    "model": doc.model,
                    "generated_at": doc.generated_at,
                    "file_count": doc.file_count,
                    "module_count": doc.module_count,
                    "char_count": doc.char_count,
                    "stale": atlas.is_stale(),
                    "segmented": atlas.has_segments(),
                    "routing": atlas.has_routing(),
                }
        except Exception:
            atlas_status = {
                "exists": False,
                "mode": None,
                "model": None,
                "generated_at": None,
                "file_count": 0,
                "module_count": 0,
                "char_count": 0,
                "stale": True,
                "segmented": False,
                "routing": False,
            }

        # Rules status — driven by rules_manifest.json (the authoritative
        # stage provenance), not AGENTS.md existence. AGENTS.md is a
        # user-facing file that persists across scoped resets by design
        # (it may be hand-edited and is often committed to git), so using
        # it as the completion signal makes the rules stage appear green
        # after Reset Finalize / Reset Enrichment. The manifest tracks
        # whether the stage actually ran.
        rules_status: dict[str, Any] = {"generated": False, "stale": False}
        try:
            from pathlib import Path as _Path
            manifest_exists = (idx_dir / "rules_manifest.json").is_file()
            agents_md_exists = (_Path(proj.path) / "AGENTS.md").exists()
            rules_status["generated"] = manifest_exists
            rules_status["agents_md_exists"] = agents_md_exists
        except Exception:
            pass

        # Concepts status
        # Gate `seeded` on the stage's own concepts_manifest.json, NOT on
        # whether the concept store has any rows. The system_concept_seeder
        # writes baseline concepts at project creation (independent of the
        # pipeline), so a brand new project has count > 0 from those system
        # rows alone — that should not flip the Concept Seeding stage to
        # complete. The manifest is the authoritative "this stage ran in
        # the current state" signal; it's wiped by both the rebuild map
        # and the finalize/full reset.
        concepts_status: dict[str, Any] = {"seeded": False, "count": 0}
        try:
            from prep.services.concept_store import concept_store
            cstats = concept_store.get_stats(project_id)
            concepts_manifest_path = idx_dir / "concepts_manifest.json"
            concepts_status = {
                "seeded": concepts_manifest_path.exists(),
                "count": int(cstats.get("total") or 0),
            }
        except Exception:
            pass

        # Audit status — stage completion is signalled by audit_manifest.json
        # (written at idx_dir top level by the orchestrator). Finding count
        # comes from audit/findings.json when the structural audit produced
        # any; absence of findings.json with the manifest present means the
        # stage ran and found nothing, not that it never ran.
        audit_status: dict[str, Any] = {"exists": False, "finding_count": 0}
        try:
            manifest_path = idx_dir / "audit_manifest.json"
            if manifest_path.exists():
                finding_count = 0
                findings_path = idx_dir / "audit" / "findings.json"
                if findings_path.exists():
                    try:
                        adata = _json.loads(findings_path.read_text())
                        finding_count = int(
                            adata.get("finding_count")
                            or len(adata.get("findings", []))
                        )
                    except Exception:
                        finding_count = 0
                audit_status = {"exists": True, "finding_count": finding_count}
        except Exception:
            pass

        # Antibodies status
        # Gate on antibodies_manifest.json for the same reason as concepts:
        # the antibody_store may carry rows derived in a prior session.
        # Without the manifest gate, count > 0 would flip the Immune
        # System stage to complete on a fresh post-reset project.
        antibodies_status: dict[str, Any] = {"count": 0}
        try:
            from prep.services.antibody_store import antibody_store
            ab_list = antibody_store.list_antibodies(project_id)
            antibodies_manifest_path = idx_dir / "antibodies_manifest.json"
            antibodies_status = {
                "count": len(ab_list) if antibodies_manifest_path.exists() else 0,
            }
        except Exception:
            pass

        # Merge live build-slot progress into each stage's data so the UI
        # can show progress bars that update during long-running stages.
        slot_stages = pipeline_state.get("stages") or {}
        # Group reasoning status
        group_reasoning_status: dict[str, Any] = {"enabled": False, "group_count": 0, "analyzed": 0}
        try:
            gr_path = idx_dir / "trace_group_reasoning.jsonl"
            if gr_path.exists():
                gr_count = 0
                with open(gr_path, encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            gr_count += 1
                group_reasoning_status = {"enabled": True, "group_count": gr_count, "analyzed": gr_count}
        except Exception:
            pass

        stage_data = {
            "structural": trace_status,
            "inferred_edges": inferred_edges_status,
            "catalogue": augment_status,
            "validation": validation_status,
            "knowledge": knowledge_status,
            "enrichment": epistemic_status,
            "group_reasoning": group_reasoning_status,
            "clustering": cluster_status,
            "atlas": atlas_status,
            "deepening": deepening_status,
            "deep_knowledge": deep_knowledge_status,  # Separate status with deep_chunks_embedded field
            "rules": rules_status,
            "concepts": concepts_status,
            "audit": audit_status,
            "antibodies": antibodies_status,
        }
        for stage_key, slot_info in slot_stages.items():
            if stage_key in stage_data and isinstance(slot_info, dict):
                slot_progress = slot_info.get("progress")
                if slot_progress:
                    stage_data[stage_key]["slot_progress"] = slot_progress
                    # Flatten into top-level keys so the UI can read progress_current/progress_total directly
                    stage_data[stage_key]["progress_current"] = slot_progress.get("current", 0)
                    stage_data[stage_key]["progress_total"] = slot_progress.get("total", 0)
                    stage_data[stage_key]["progress_baseline"] = slot_progress.get("baseline", 0)
                if slot_info.get("phase"):
                    stage_data[stage_key]["slot_phase"] = slot_info["phase"]

        # Phase 72 Stage 4: Merge stage snapshots from state machine.
        # Snapshots provide live data during active runs (updated by workers).
        # When a snapshot has data, it takes precedence for running/progress fields
        # since it's fresher than the disk reads above.
        stage_snapshots = pipeline_state.get("stage_snapshots") or {}
        for snap_key, snap_data in stage_snapshots.items():
            if snap_key in stage_data and isinstance(snap_data, dict):
                # Only merge running/progress fields from snapshots
                if snap_data.get("running"):
                    stage_data[snap_key]["running"] = True
                for k in ("progress_current", "progress_total", "progress_baseline"):
                    if snap_data.get(k, 0) > 0:
                        stage_data[snap_key][k] = snap_data[k]
                # Merge item counts if snapshot has them (from completion)
                if snap_data.get("item_count", 0) > 0:
                    stage_data[snap_key]["snapshot_item_count"] = snap_data["item_count"]
                if snap_data.get("avg_confidence", 0) > 0:
                    stage_data[snap_key]["snapshot_avg_confidence"] = snap_data["avg_confidence"]

        # F-66: Read incremental_baseline from manifests for completed stages.
        # When the page refreshes, the in-memory slot progress (with baseline)
        # is gone. The manifest persists the baseline so 2-tone bars survive.
        from prep.services.pipeline.stages import STAGE_MANIFEST_FILE as _SMF
        from prep.services.pipeline.stages import StageId as _StageId
        _stage_id_values = {s.value for s in _StageId}
        for stage_key, stage_info in stage_data.items():
            if not isinstance(stage_info, dict):
                continue
            if stage_info.get("progress_baseline", 0) > 0:
                continue  # Already have baseline from live slot progress
            if stage_key not in _stage_id_values:
                continue
            manifest_file = _SMF.get(_StageId(stage_key))
            if not manifest_file:
                continue
            mpath = idx_dir / manifest_file
            if mpath.exists():
                try:
                    mdata = _json.loads(mpath.read_text(encoding="utf-8"))
                    baseline = mdata.get("incremental_baseline", 0)
                    if baseline and baseline > 0:
                        stage_info["progress_baseline"] = baseline
                        sp = stage_info.get("slot_progress")
                        if sp and isinstance(sp, dict):
                            sp["baseline"] = baseline
                except Exception:
                    pass

        # Phase 25: include crashed runs so the UI can show recovery banner
        crashed_runs = pipeline_orchestrator.get_crashed_runs(project_id)

        # Phase 45D: include scheduler status so the UI can show queue state
        scheduler_data = None
        try:
            from prep.services.pipeline.scheduler import pipeline_scheduler
            scheduler_data = pipeline_scheduler.status()
        except Exception:
            pass

        # Phase 66: Pi agent status
        agent_data = None
        try:
            from prep.services.agent_gate import get_agent_gate
            from prep.services.pi_agent import get_pi_agent
            pi = get_pi_agent()
            gate = get_agent_gate()
            agent_data = {
                **(pi.status() if pi else {"enabled": False}),
                "gate": gate.status(),
            }
        except Exception:
            pass

        from prep.services.pipeline.recovery import read_reset_barrier
        barrier_info = read_reset_barrier(project_id)
        barrier_payload = {
            "active": barrier_info is not None,
            "age_seconds": barrier_info["age_seconds"] if barrier_info else None,
            "reason": barrier_info["reason"] if barrier_info else None,
            "scope": barrier_info["scope"] if barrier_info else None,
            "written_at": barrier_info["written_at"] if barrier_info else None,
        }

        last_runs = _journal_last_runs(
            project_id, pipeline_state,
            barrier_active=barrier_info is not None, idx_dir=idx_dir,
        )
        zero_output_stages = _zero_output_stages(
            pipeline_state, last_runs, stage_data,
            live_count_pending=frozenset({"deep_knowledge"}) if dk_count_pending else frozenset(),
        )

        # Phase 117: attach provenance to each stage entry
        from prep.services.pipeline_provenance import compute_stage_provenance
        for stage_id, stage_info in stage_data.items():
            if not isinstance(stage_info, dict):
                continue
            try:
                stage_info["provenance"] = compute_stage_provenance(project_id, stage_id)
            except Exception:
                stage_info["provenance"] = {
                    "state": "missing",
                    "manifest_model": None,
                    "current_config_model": None,
                    "chip_text": None,
                    "rebuild_scope": None,
                }

        # ── Archeology snapshot status (Plan 2026-09-08, addendum D6) ──
        # File-derived, no in-memory state. Reads the four archeology output
        # files directly so a daemon restart loses nothing.
        archeology_status: dict[str, Any] = {
            "enabled": False,
            "snapshot_complete": False,
            "cluster_count": 0,
            "clusters": [],
            "protocol_count": 0,
            "reflexion": None,
            "manifest": None,
            "stale": False,
        }
        arch_manifest_path = idx_dir / "trace_archeology_manifest.json"
        arch_blueprints_path = idx_dir / "trace_subsystem_blueprints.jsonl"
        arch_protocols_path = idx_dir / "trace_protocols.jsonl"
        arch_reflexion_path = idx_dir / "reflexion_audit.json"

        if arch_manifest_path.exists():
            try:
                arch_manifest = _json.loads(arch_manifest_path.read_text(encoding="utf-8"))
                archeology_status["enabled"] = True
                archeology_status["manifest"] = arch_manifest
                archeology_status["snapshot_complete"] = bool(
                    arch_manifest.get("finished")
                )
                # Staleness (addendum C3): the archeology manifest records
                # ``trace_files_hash`` — a stable hash of the trace
                # manifest's ``file_hashes`` dict it was built from.
                # Recompute the same hash from the current trace manifest;
                # any changed/added/removed file makes the snapshot stale.
                arch_trace_hash = arch_manifest.get("trace_files_hash")
                if arch_trace_hash:
                    from prep.core.archeology.clustering import compute_trace_files_hash

                    current_hash = compute_trace_files_hash(idx_dir)
                    if current_hash is not None and current_hash != arch_trace_hash:
                        archeology_status["stale"] = True
            except Exception:
                pass

        # Per-cluster state from the blueprint jsonl
        if arch_blueprints_path.exists():
            try:
                clusters: list[dict[str, Any]] = []
                with open(arch_blueprints_path, encoding="utf-8") as f:
                    for line in f:
                        if not line.strip():
                            continue
                        entry = _json.loads(line)
                        cluster_id = entry.get("cluster_id", "")
                        clusters.append({
                            "cluster_id": cluster_id,
                            "name": entry.get("name") or entry.get("cluster_name", ""),
                            "state": entry.get("state", "complete"),
                            "tokens_in": entry.get("tokens_in", 0),
                            "tokens_out": entry.get("tokens_out", 0),
                            "transitions_found": len(entry.get("state_machine", [])),
                            "workarounds_found": len(entry.get("workarounds", [])),
                        })
                archeology_status["cluster_count"] = len(clusters)
                archeology_status["clusters"] = clusters
            except Exception:
                pass

        # Protocol count
        if arch_protocols_path.exists():
            try:
                proto_count = 0
                with open(arch_protocols_path, encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            proto_count += 1
                archeology_status["protocol_count"] = proto_count
            except Exception:
                pass

        # Reflexion convergence figure
        if arch_reflexion_path.exists():
            try:
                reflexion = _json.loads(arch_reflexion_path.read_text(encoding="utf-8"))
                archeology_status["reflexion"] = {
                    "convergences": reflexion.get("convergences", 0),
                    "divergences": reflexion.get("divergences", 0),
                    "absences": reflexion.get("absences", 0),
                    "convergence_rate": reflexion.get("convergence_rate", 0.0),
                }
            except Exception:
                pass

        return ok({
            "fast_sync": pipeline_state.get("fast_sync"),
            "deep_enrichment": pipeline_state.get("deep_enrichment"),
            "finalize": pipeline_state.get("finalize"),
            "stages": stage_data,
            "any_running": pipeline_state.get("any_running", False),
            "crashed_runs": crashed_runs,
            "scheduler": scheduler_data,
            "agent": agent_data,
            "barrier": barrier_payload,
            "last_runs": last_runs,
            "zero_output_stages": zero_output_stages,
            "archeology": archeology_status,
        })

    # F-57: stale-while-refresh cache with per-project dedup.
    #
    # _build_status reads multiple files from disk. When the dashboard
    # toggles between N projects while swarm workers are doing heavy I/O,
    # all 4 _status_executor threads block on disk reads and the daemon
    # appears hung.  `_cached_status` owns the policy:
    #   1. Cache younger than the TTL is returned instantly.
    #   2. Otherwise start — or join — the single in-flight build.
    #   3. F-70: wait at most 2s, then serve stale.  The build is NOT
    #      abandoned; whenever it lands it publishes to the cache, so the
    #      next poll gets fresh data even when every build overruns 2s.
    #
    # Phase 118 G1: if the last result showed any group running, use the
    # shorter running-TTL so the dashboard converges within one poll cycle.
    with _status_cache_lock:
        cached = _status_cache.get(project_id)
    running = False
    if cached is not None:
        payload = cached[1]
        running = bool(
            isinstance(payload, dict)
            and isinstance(payload.get("data"), dict)
            and payload["data"].get("any_running")
        )
    effective_ttl = _STATUS_CACHE_TTL_RUNNING if running else _STATUS_CACHE_TTL

    # Phase 145 M1 follow-up P2: read before the build starts, so an entry
    # is never older than its tag. A payload built before a group run
    # started, advanced or settled is not served after it, whatever the TTL.
    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    version = pipeline_orchestrator.status_version(project_id)

    loop = asyncio.get_running_loop()
    result = await _cached_status(
        project_id,
        lambda: loop.run_in_executor(_status_executor, _build_status),
        timeout=_STATUS_BUILD_TIMEOUT,
        ttl=effective_ttl,
        version=version,
        version_fn=lambda: pipeline_orchestrator.status_version(project_id),
        on_superseded=_mark_superseded,
    )
    if result is not None:
        return result

    # Nothing cached and the first build did not finish in time — return a
    # minimal stub so the dashboard doesn't crash. The build is still
    # running and the next poll will pick up its result.
    #
    # Phase 145 review: marked like a superseded body. It reflects no state,
    # and unmarked it wiped every slot, last_runs and zero_output_stages on a
    # dashboard that held them; one that holds nothing still applies it.
    return _mark_superseded(ok({
        "fast_sync": None,
        "deep_enrichment": None,
        "finalize": None,
        "stages": {},
        "any_running": True,  # assume running if we can't tell
        "crashed_runs": [],
    }))


class RebuildStopRequest(BaseModel):
    preview: bool = False
    confirm_attempt_id: str | None = None
    # Decision D1: keep the current data, ending this attempt without
    # restoring anything.
    discard_attempt_id: str | None = None


@router.post("/projects/{project_id}/pipeline/cancel")
def pipeline_cancel(project_id: str, req: CancelRequest) -> dict[str, Any]:
    """Cancel a running pipeline group OR build task.

    The queue panel surfaces both orchestrator runs and ProgressManager
    tasks as queue items, and the X button hits this endpoint with the
    item's `group`. Orchestrator groups (fast_sync, deep_enrichment,
    finalize, solo finalize stages) route to the orchestrator. Anything
    else is treated as a ProgressManager task type (index_build,
    trace_build, knowledge_build, delta_build) and dispatched via
    `request_cancel`. The build worker's progress callback checks the
    cancel event at the next file boundary and raises BuildCancelledError
    to unwind cleanly.
    """
    from prep.server import _require_project
    _require_project(project_id)

    logger.info(
        "Pipeline cancel requested for %s/%s (reason=%s)",
        project_id, req.group, req.reason,
    )

    from prep.services.pipeline_orchestrator import FINALIZE_STAGES, pipeline_orchestrator

    # Phase 105a (C2): Solo finalize-stage runs register under the stage's own
    # value as the group key (e.g. "atlas", "concepts"). Extend the allowed set
    # beyond the three canonical group names so cancel reaches those runs.
    _solo_finalize_values = {s.value for s in FINALIZE_STAGES}

    if req.group == "fast_sync":
        cancelled = pipeline_orchestrator.cancel_fast_sync(project_id)
    elif req.group == "deep_enrichment":
        cancelled = pipeline_orchestrator.cancel_deep_enrichment(project_id)
    elif req.group == "finalize":
        cancelled = pipeline_orchestrator.cancel_finalize(project_id)
    elif req.group == "archeology":
        cancelled = pipeline_orchestrator.cancel_archeology(project_id)
    elif req.group in _solo_finalize_values:
        # Solo run — delegate to the internal group cancel using the raw stage name.
        cancelled = pipeline_orchestrator._cancel_group(project_id, req.group)
    else:
        # ProgressManager task (index_build, trace_build, knowledge_build,
        # delta_build, or any future build type that calls start_task).
        from prep.core.events import get_progress_manager
        delivered = get_progress_manager().request_cancel(project_id, task_type=req.group)
        cancelled = bool(delivered)

    if not cancelled:
        raise ApiException(
            status_code=409,
            code="NOT_RUNNING",
            message=f"{req.group} is not currently running",
        )

    return ok({"cancelled": True, "group": req.group})


@router.post("/projects/{project_id}/pipeline/rebuild/stop")
def pipeline_rebuild_stop(project_id: str, req: RebuildStopRequest | None = None) -> dict[str, Any]:
    """Stop a rebuild: preview, restore (DEC-8), keep current data, or plain.

    One request body field selects the mode:

    - ``preview``: describe the current rebuild attempt's restoration
      (files, conflicts, missing evidence, rerun_stages). Read-only.
    - ``confirm_attempt_id``: restore that attempt's files under the
      rollback fence (``confirm_rebuild_rollback``). An incomplete result
      is 409 REBUILD_ROLLBACK_INCOMPLETE and keeps the attempt and barrier.
    - ``discard_attempt_id`` (decision D1): keep the current data. Cancels
      the attempt's own runs, restores nothing, clears the barrier and
      retires the attempt (``discard_rebuild_attempt``).
    - none (plain Stop, for a rebuild with no attempt): cancels the
      project's live runs without any restore, clears the barrier and
      retires any attempt. Idempotent when no rebuild is active.

    Every mode but preview answers 409 REBUILD_ROLLBACK_IN_PROGRESS while
    another rollback or discard holds the project's fence.
    """
    from prep.services.project_helpers import require_project_writable
    require_project_writable(project_id)

    from prep.services.pipeline import recovery
    from prep.services.pipeline.orchestrator import (
        RebuildAttemptNotRetired,
        RebuildRollbackInProgress,
    )
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    if req is not None and req.confirm_attempt_id:
        try:
            result = pipeline_orchestrator.confirm_rebuild_rollback(project_id, req.confirm_attempt_id)
        except RebuildRollbackInProgress as exc:
            _raise_rollback_in_progress(str(exc))
        except RebuildAttemptNotRetired as exc:
            raise ApiException(
                status_code=500, code="REBUILD_ATTEMPT_NOT_RETIRED", message=str(exc),
                details={"rollback": exc.result},
            ) from exc
        except (ValueError, RuntimeError) as exc:
            raise ApiException(status_code=409, code="REBUILD_ROLLBACK_REFUSED", message=str(exc)) from exc
        except OSError as exc:
            # File copies report their own failures; this is the manifest or
            # an index read failing. The attempt and barrier are left as they
            # were found or as the last successful step left them.
            raise ApiException(
                status_code=500, code="REBUILD_ROLLBACK_IO_ERROR",
                message=f"The rollback could not read or write the index: {exc}",
            ) from exc
        if not result.get("complete", False):
            raise ApiException(
                status_code=409,
                code="REBUILD_ROLLBACK_INCOMPLETE",
                message="Some files were preserved because rollback evidence is incomplete",
                details={"rollback": result},
            )
        # The orchestrator clears the barrier while the attempt still owns
        # it; a barrier up now may be a newer rebuild's, never this route's.
        if not result.get("barrier_cleared", False):
            raise ApiException(
                status_code=500,
                code="REBUILD_STOP_INCOMPLETE",
                message=(
                    "Files were restored, but the rebuild barrier could not be removed; "
                    "the attempt was kept so the rollback can be retried"
                ),
                details={"rollback": result},
            )
        return ok({"stopped": True, "rollback": result})

    if req is not None and req.discard_attempt_id:
        try:
            discarded = pipeline_orchestrator.discard_rebuild_attempt(
                project_id, req.discard_attempt_id,
            )
        except RebuildRollbackInProgress as exc:
            _raise_rollback_in_progress(str(exc))
        except RebuildAttemptNotRetired as exc:
            raise ApiException(
                status_code=500, code="REBUILD_ATTEMPT_NOT_RETIRED", message=str(exc),
                details={"discard": exc.result},
            ) from exc
        except (ValueError, RuntimeError) as exc:
            raise ApiException(status_code=409, code="REBUILD_ROLLBACK_REFUSED", message=str(exc)) from exc
        except OSError as exc:
            raise ApiException(
                status_code=500, code="REBUILD_ROLLBACK_IO_ERROR",
                message=f"The rebuild attempt could not be read or retired: {exc}",
            ) from exc
        if not discarded.get("barrier_cleared", False):
            raise ApiException(
                status_code=500, code="REBUILD_STOP_INCOMPLETE",
                message="The rebuild barrier could not be removed; the attempt was kept",
                details={"discard": discarded},
            )
        try:
            from prep.services.embedder_factory import close_shared_embedders
            close_shared_embedders(active_project_id=project_id)
        except Exception:
            logger.debug("rebuild/stop: close_shared_embedders failed (non-fatal)", exc_info=True)
        return ok({"stopped": True, **discarded})

    if req is not None and req.preview:
        return ok(pipeline_orchestrator.rebuild_rollback_preview(project_id))

    _raise_if_rollback_in_progress(project_id)
    info = recovery.read_reset_barrier(project_id)
    was_active = info is not None and info.get("reason") == "rebuild"

    cancelled = False
    cancel_error: str | None = None
    if was_active:
        try:
            # Whichever group holds the rebuild's live run, for every scope.
            # The fast_sync-first chain cancelled fast_sync first, which has
            # no run after a restart mid-Rebuild-All, and that cancel's
            # revert dropped the live deep run uncancelled (integration
            # review BACK-1).
            cancelled = pipeline_orchestrator.cancel_live_runs(project_id)
        except Exception as exc:
            cancel_error = str(exc) or type(exc).__name__
            logger.exception("rebuild/stop: cancel failed for %s", project_id)

    clear_error: str | None = None
    try:
        if not recovery.clear_reset_barrier(project_id) and recovery.read_reset_barrier(project_id) is not None:
            clear_error = "Reset barrier could not be removed"
            logger.error("rebuild/stop: barrier clear failed for %s", project_id)
    except Exception as exc:
        clear_error = str(exc) or type(exc).__name__
        logger.exception("rebuild/stop: barrier clear failed for %s", project_id)
    if clear_error is None:
        _retire_rebuild_attempt(project_id)

    # Phase 139 Q8: drop the shared embedder so the next run gets a
    # fresh ONNX session. Cold-start cost (~3-6s on first re-embed) is
    # acceptable — users hit "stop" precisely when they want a clean
    # slate. Per RESEARCH.md §1.1 this does not deterministically
    # reclaim CoreML memory, but it does drop the Python ref.
    released = 0
    try:
        from prep.services.embedder_factory import close_shared_embedders
        released = close_shared_embedders(active_project_id=project_id)
    except Exception:
        logger.debug("rebuild/stop: close_shared_embedders failed (non-fatal)", exc_info=True)

    if cancel_error or clear_error:
        raise ApiException(
            status_code=500,
            code="REBUILD_STOP_INCOMPLETE",
            message="; ".join(filter(None, [cancel_error, clear_error])),
        )

    return ok({
        "stopped": True,
        "was_active": was_active,
        "cancelled": cancelled,
        "embedders_released": released,
    })


@router.post("/projects/{project_id}/pipeline/pause")
def pipeline_pause(project_id: str, req: PauseRequest) -> dict[str, Any]:
    """Pause a running pipeline group.

    The current stage flushes partial results to disk before stopping.
    Resume with POST /projects/{project_id}/pipeline/resume.
    """
    from prep.server import _require_project
    _require_project(project_id)

    from prep.services.pipeline_orchestrator import FINALIZE_STAGES, pipeline_orchestrator

    # Phase 105a (C2): Solo finalize-stage runs register under the stage's own
    # value as the group key (e.g. "atlas", "concepts"). Extend the allowed set
    # beyond the three canonical group names so pause reaches those runs.
    _solo_finalize_values = {s.value for s in FINALIZE_STAGES}

    if req.group == "fast_sync":
        paused = pipeline_orchestrator.pause_fast_sync(project_id)
    elif req.group == "deep_enrichment":
        paused = pipeline_orchestrator.pause_deep_enrichment(project_id)
    elif req.group == "finalize":
        paused = pipeline_orchestrator.pause_finalize(project_id)
    elif req.group in _solo_finalize_values:
        # Solo run — delegate to the internal group pause using the raw stage name.
        paused = pipeline_orchestrator._pause_group(project_id, req.group)
    else:
        raise ApiException(
            status_code=400,
            code="INVALID_GROUP",
            message=(
                f"Unknown group: {req.group}. Must be 'fast_sync', 'deep_enrichment', "
                f"'finalize', or a finalize stage name ({', '.join(sorted(_solo_finalize_values))})."
            ),
        )

    if not paused:
        raise ApiException(
            status_code=409,
            code="NOT_RUNNING",
            message=f"{req.group} is not currently running",
        )

    # Phase 145 P1 review: the route waits out the worker flush, and a stage
    # that finished during it can settle the run COMPLETED (in a rebuild,
    # with the next group parked). `paused` is False then, so the dashboard
    # does not mark the group paused over a finished run; `paused_group`
    # names the group that is paused, if any.
    outcome = pipeline_orchestrator.pause_outcome(project_id, req.group)
    return ok({"group": req.group, **outcome, "groups": _group_runs(project_id)})


def _group_runs(project_id: str) -> dict[str, Any]:
    """The project's three S1 group runs, as /pipeline/status serves them.

    Phase 145 P1 review (second round): the pause and resume routes answer
    with them, read after the action, so the dashboard's optimistic paused
    flags carry the runs' ``transition_seq``: a poll body read before the
    action is then older than what the dashboard holds and is dropped,
    instead of setting the paused flag back over a resumed run.
    """
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    status = pipeline_orchestrator.status(project_id)
    return {group: status.get(group) for group in _LAST_RUN_GROUPS}


@router.post("/projects/{project_id}/pipeline/resume")
def pipeline_resume_group(project_id: str, req: ResumeGroupRequest) -> dict[str, Any]:
    """Resume a paused pipeline group from where it left off.

    Incremental stages skip already-processed items, so resuming
    effectively continues from the exact point of the pause.
    """
    from prep.server import _require_project
    _require_project(project_id)
    _raise_if_rollback_in_progress(project_id)

    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    resumed = pipeline_orchestrator.resume_paused(project_id, req.group)
    if not resumed:
        _raise_if_locality_blocked(project_id)
        raise ApiException(
            status_code=409,
            code="NOT_PAUSED",
            message=f"{req.group} is not in a paused state",
        )

    return ok({"resumed": True, "group": req.group, "groups": _group_runs(project_id)})


@router.post("/projects/{project_id}/pipeline/swap-model")
def pipeline_swap_model(project_id: str, req: SwapModelRequest) -> dict[str, Any]:
    """Swap the LLM model mid-pipeline without losing progress.

    Pauses the current stage (flushing partial results), then immediately
    resumes.  The resumed stage re-reads LLM config, picking up any model
    or endpoint changes the user just made.  Incremental workers skip
    already-processed items, so no work is lost.
    """
    from prep.server import _require_project
    _require_project(project_id)

    if req.group not in ("fast_sync", "deep_enrichment", "finalize"):
        raise ApiException(
            status_code=400,
            code="INVALID_GROUP",
            message=f"Unknown group: {req.group}. Must be 'fast_sync', 'deep_enrichment', or 'finalize'.",
        )

    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    result = pipeline_orchestrator.swap_model(project_id, req.group)

    if not result.get("swapped"):
        reason = result.get("reason", "unknown")
        raise ApiException(
            status_code=409,
            code="SWAP_FAILED",
            message=f"Could not swap model for {req.group}: {reason}",
        )

    return ok(result)


@router.post("/projects/{project_id}/pipeline/force-reset")
def pipeline_force_reset(project_id: str) -> dict[str, Any]:
    """Force-reset any pipeline runs stuck in 'running' for >10 minutes.

    This is a recovery mechanism for when a worker finishes but the
    completion callback doesn't fire.  Safe to call anytime — no-ops
    if nothing is stuck.
    """
    from prep.server import _require_project
    _require_project(project_id)
    _raise_if_rollback_in_progress(project_id)

    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    reset = pipeline_orchestrator.force_reset_stale_runs(project_id)

    return ok({"reset_groups": reset, "count": len(reset)})


@router.delete("/projects/{project_id}/pipeline/reset-barrier")
def clear_pipeline_reset_barrier(project_id: str) -> dict[str, Any]:
    """Manually clear the reset barrier.

    Intended for cases where a rebuild was interrupted before finalize
    completed, leaving a barrier that silently blocks selfheal and
    per-stage restore. Safe no-op when no barrier is active.
    """
    from prep.services.pipeline.recovery import (
        clear_reset_barrier,
        read_reset_barrier,
    )

    _raise_if_rollback_in_progress(project_id)
    barrier = read_reset_barrier(project_id)
    previous_reason = barrier["reason"] if barrier else None
    cleared = clear_reset_barrier(project_id)
    if read_reset_barrier(project_id) is None:
        _retire_rebuild_attempt(project_id)
    # Invalidate the /pipeline/status cache so the next poll reflects the
    # cleared barrier immediately instead of serving a stale cached entry
    # (TTL 3s is long enough for a user to click Clear and see nothing
    # change, which looks broken).
    with _status_cache_lock:
        _status_cache.pop(project_id, None)
    return ok({"cleared": cleared, "previous_reason": previous_reason})


# ── Phase 25: Crash Protection Endpoints ──────────────────────────────────

@router.get("/pipeline/crashed")
def pipeline_crashed_runs(project_id: str | None = None) -> dict[str, Any]:
    """Get all crashed pipeline runs, optionally filtered by project.

    Returns a list of crashed runs with enough info for the UI to
    offer Resume / Discard buttons.
    """
    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    runs = pipeline_orchestrator.get_crashed_runs(project_id)
    return ok({"crashed_runs": runs, "count": len(runs)})


@router.post("/pipeline/resume")
def pipeline_resume(req: ResumeRequest) -> dict[str, Any]:
    """Resume a crashed pipeline run from where it left off."""
    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    resumed = pipeline_orchestrator.resume_crashed_run(req.run_id)
    if not resumed:
        raise ApiException(
            status_code=404,
            code="RUN_NOT_FOUND",
            message=f"No crashed run found with ID: {req.run_id}",
        )
    return ok({"resumed": True, "run_id": req.run_id})


@router.post("/pipeline/discard")
def pipeline_discard(req: DiscardRequest) -> dict[str, Any]:
    """Discard a crashed pipeline run without resuming."""
    from prep.services.pipeline_orchestrator import pipeline_orchestrator
    discarded = pipeline_orchestrator.discard_crashed_run(req.run_id)
    if not discarded:
        raise ApiException(
            status_code=404,
            code="RUN_NOT_FOUND",
            message=f"No crashed run found with ID: {req.run_id}",
        )
    return ok({"discarded": True, "run_id": req.run_id})


# ── Phase 26: Budget Usage Endpoint ──────────────────────────────

@router.get("/projects/{project_id}/pipeline/budget")
def pipeline_budget_usage(project_id: str) -> dict[str, Any]:
    """Get current token budget usage for a project's deep enrichment."""
    from prep.server import _require_project
    _require_project(project_id)

    try:
        from prep.services.pipeline_budget import budget
        usage = budget.get_usage(project_id)
    except Exception:
        usage = {
            "tokens_used": 0,
            "max_tokens": 0,
            "window_minutes": 5,
            "remaining": -1,
            "window_resets_in": 0,
        }
    return ok(usage)


# ── Phase 114: Pipeline Health Endpoint ──────────────────────────────

@router.get("/projects/{project_id}/pipeline/health")
def pipeline_health(project_id: str) -> dict[str, Any]:
    """Aggregated health report: barrier + stages + journal + warnings."""
    from prep.services.pipeline.health import collect_pipeline_health
    from prep.services.project_helpers import require_project
    from prep.core.project_registry import project_index_dir

    project = require_project(project_id)
    idx_dir = project_index_dir(project)
    return ok(collect_pipeline_health(project_id, idx_dir))


# ── Phase 114: Stage Backups Endpoint ────────────────────────────────

@router.get("/projects/{project_id}/pipeline/stages/{stage_id}/backups")
async def list_stage_backups(project_id: str, stage_id: str) -> dict[str, Any]:
    """List stable backups (golden + branch snapshots) for one stage.

    Run checkpoints are ephemeral (pruned to 3) and intentionally excluded
    from the Recover picker — users should only restore from backups that
    are stable across restarts.

    snapshot_id is the literal string "golden" for the single golden
    backup (at .checkpoints/_golden/), otherwise the branch snapshot's
    dir_name. Task 6 /pipeline/stages/{stage_id}/restore uses this to
    distinguish backup kinds.
    """
    from datetime import datetime
    from prep.services.branch_backup_manager import list_snapshots
    from prep.services.pipeline.stages import StageId, stage_manifest_name
    from prep.services.project_helpers import require_project
    from prep.core.project_registry import project_index_dir

    # 404 on unknown stage id.
    try:
        StageId(stage_id)
    except ValueError:
        raise ApiException(status_code=404, code="NOT_FOUND", message=f"unknown stage: {stage_id}")

    project = require_project(project_id)
    idx_dir = project_index_dir(project)
    manifest = stage_manifest_name(stage_id)
    backups: list[dict] = []

    # Golden (at most one)
    golden_manifest = idx_dir / ".checkpoints" / "_golden" / manifest
    if golden_manifest.is_file():
        stat = golden_manifest.stat()
        backups.append({
            "snapshot_id": "golden",
            "kind": "golden",
            "branch": None,
            "created_at": stat.st_mtime,
            "size_bytes": stat.st_size,
            "file_count": 1,
            "record_count": None,
        })

    # Branch snapshots
    for snap in list_snapshots(idx_dir):
        dir_name = snap.get("dir_name") or ""
        snap_manifest = idx_dir / ".branch_snapshots" / dir_name / manifest
        if not snap_manifest.is_file():
            continue
        # Convert ISO created_at → epoch float; fall back to manifest mtime.
        created_at_raw = snap.get("created_at")
        if isinstance(created_at_raw, str):
            try:
                created_at = datetime.fromisoformat(created_at_raw).timestamp()
            except ValueError:
                created_at = snap_manifest.stat().st_mtime
        elif isinstance(created_at_raw, (int, float)):
            created_at = float(created_at_raw)
        else:
            created_at = snap_manifest.stat().st_mtime

        backups.append({
            "snapshot_id": dir_name,
            "kind": "branch",
            "branch": snap.get("branch"),
            "created_at": created_at,
            "size_bytes": snap.get("size_bytes") or snap_manifest.stat().st_size,
            "file_count": snap.get("file_count") or 1,
            "record_count": None,
        })

    return ok({"stage_id": stage_id, "backups": backups})


# ── Phase 114: Stage Restore Endpoint ────────────────────────────────

@router.post("/projects/{project_id}/pipeline/stages/{stage_id}/restore")
async def restore_stage_from_snapshot(
    project_id: str,
    stage_id: str,
    req: StageRestoreRequest,
) -> dict[str, Any]:
    """Restore a single stage's manifest + outputs from a named snapshot.

    Allowed snapshot_id values:
      - "golden" : .checkpoints/_golden/
      - "<branch_dir_name>" : .branch_snapshots/<branch_dir_name>/

    Copies only the stage-owned files (manifest + the optional output file
    listed in STAGE_OUTPUT_FILE); does NOT touch other stages. The reset
    barrier is NOT consulted — the assumption is that the user is
    deliberately overriding a broken/stub state via the Recover UI.

    The stage's verdict becomes ``"restored_from_backup"`` in the ended
    run that holds it and in its journal row
    (``PipelineOrchestrator.record_stage_restored``).
    """
    from prep.services.pipeline.stages import StageId, STAGE_OUTPUT_FILE, stage_manifest_name
    from prep.services.project_helpers import require_project

    # 404 on unknown stage id.
    try:
        sid = StageId(stage_id)
    except ValueError:
        raise ApiException(status_code=404, code="NOT_FOUND", message=f"unknown stage: {stage_id}")

    project = require_project(project_id)
    idx_dir = project_index_dir(project)
    # A stage restore copies files: never under a rebuild rollback's restore.
    _raise_if_rollback_in_progress(project_id)

    # Resolve source dir (golden sentinel vs. branch dir_name).
    if req.snapshot_id == "golden":
        src_root = idx_dir / ".checkpoints" / "_golden"
        src_dir = src_root
    else:
        src_root = idx_dir / ".branch_snapshots"
        src_dir = src_root / req.snapshot_id

    # SECURITY: snapshot_id is user input joined into a filesystem path.
    # Block path traversal (e.g. "../.checkpoints/_golden") by requiring
    # the resolved source dir to live under its expected parent root.
    try:
        resolved_src = src_dir.resolve()
        resolved_root = src_root.resolve()
        if req.snapshot_id != "golden" and not resolved_src.is_relative_to(resolved_root):
            raise ValueError("path escapes snapshot root")
    except (OSError, ValueError):
        raise ApiException(
            status_code=400,
            code="INVALID_PATH",
            message=f"invalid snapshot_id: {req.snapshot_id}",
            hint="snapshot_id must be 'golden' or a branch snapshot dir name (no path separators).",
        )

    if not src_dir.is_dir():
        raise ApiException(
            status_code=404,
            code="NOT_FOUND",
            message=f"snapshot not found: {req.snapshot_id}",
        )

    # Stage-owned files: manifest always included; add output file if present.
    manifest = stage_manifest_name(stage_id)
    output_file = STAGE_OUTPUT_FILE.get(sid)
    files: list[str] = [manifest]
    if output_file and output_file not in files:
        files.append(output_file)

    # At least the manifest must be present in the source.
    if not (src_dir / manifest).is_file():
        raise ApiException(
            status_code=404,
            code="NOT_FOUND",
            message=f"snapshot {req.snapshot_id!r} has no data for stage {stage_id!r}",
        )

    restored_files: list[str] = []
    for f in files:
        src = src_dir / f
        if src.is_file():
            dst = idx_dir / f
            shutil.copy2(src, dst)
            restored_files.append(f)

    # Phase 145 M1 (review): the stage's verdict says "restored_from_backup"
    # from now on, live and in the journal, or a failed verdict keeps the
    # row red over the restored files (record_stage_restored). The status
    # cache is dropped so the panel's refresh right after this sees it.
    try:
        from prep.services.pipeline_orchestrator import pipeline_orchestrator
        pipeline_orchestrator.record_stage_restored(project_id, sid)
    except Exception:
        logger.debug(
            "recording the restore verdict failed for %s/%s (non-fatal)",
            project_id, stage_id, exc_info=True,
        )
    with _status_cache_lock:
        _status_cache.pop(project_id, None)

    return ok({
        "restored": True,
        "stage_id": stage_id,
        "snapshot_id": req.snapshot_id,
        "files_restored": restored_files,
    })
