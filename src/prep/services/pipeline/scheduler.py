"""
Pipeline Scheduler — Phase 45D
================================

Manages concurrent pipeline runs across multiple projects, respecting
per-node concurrency limits and queue types.

Key concepts:
  - Each LLM stage competes for slots on a compute node
  - Embedding stages (NativeEmbedder) run independently — no slot needed
  - Rust stages are CPU-only — always allowed
  - When a node is full, the pipeline enters QUEUED state
  - When a slot frees up, the next queued pipeline resumes

Usage:
    from prep.services.pipeline.scheduler import pipeline_scheduler
    
    # Before starting an LLM stage:
    if pipeline_scheduler.can_start(project_id, stage):
        pipeline_scheduler.acquire(project_id, stage)
        # ... run the stage ...
    else:
        pipeline_scheduler.enqueue(project_id, stage)
    
    # After a stage completes:
    pipeline_scheduler.release(project_id, stage)
    next_waiting = pipeline_scheduler.dequeue_next()
"""

from __future__ import annotations

import hashlib
import logging
import math
import threading
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, Dict, Iterable, List, Literal, Mapping, Optional, Set, Tuple

# Priority levels for the star system (three-tier)
PriorityLevel = Literal["none", "boost", "exclusive"]

from .stages import QueueType, STAGE_QUEUE_TYPE, StageId
from prep.services.pipeline import ollama_probe
from prep.services.pipeline.concurrency_store import (
    ADAPTIVE_ALGO_VERSION,
    concurrency_store,
)
from prep.services.pipeline.discovery import SaturationHint, predict_saturation
from prep.services.pipeline.holds import HoldEntry, HoldKey, HoldReason
from prep.services.pipeline.provider_profile import (
    ProviderProfile,
    default_cloud_profile,
    resolve_provider_profile,
)

logger = logging.getLogger(__name__)

# Stages that can use swarm orchestration (coordinator → fan-out → synthesis).
# Shared constant — imported by queue.py and llm.py routers to avoid duplication.
# Phase 96F: concepts and audit join the swarm-capable set so the
# orchestrator opens a swarm window for them.  Their workers route
# internally to a SwarmOrchestrator-based path when the model supports
# swarm and there is enough work to fan out, falling back to sequential
# otherwise.
SWARM_CAPABLE_STAGES: frozenset = frozenset({
    "group_reasoning", "clustering", "atlas",
    "concepts", "audit",
})


def is_swarm_active_for_stage(stage: str, provider: str, model: str) -> bool:
    """Check if a stage would use swarm orchestration with the given model.

    Mirrors the decision in GroupReasoningEngine.run(), ClusterSynthesizer,
    and AtlasGenerator — minus the min_groups check (not available at query time).

    Phase 91: Returns False on low-resource systems (capacity ≤ 3) because
    swarm coordination overhead isn't worth it with so few workers.
    """
    if stage not in SWARM_CAPABLE_STAGES:
        return False
    try:
        # Phase 91: Low-resource guardrail — disable swarm when capacity ≤ 3.
        # Only applies when nodes are actually configured (capacity > 0).
        # At startup or in tests, nodes may not exist yet — allow swarm.
        node_capacity = pipeline_scheduler._get_max_dynamic_capacity()
        if 0 < node_capacity <= 3:
            return False
        from prep.core.swarm_registry import get_swarm_tier
        from prep.services.settings_store import settings
        tier = get_swarm_tier(provider, model)
        return tier.can_coordinate and bool(settings.get("swarm_enabled", True))
    except Exception:
        return False


# What one finished request tells the scheduler about its endpoint.
#
#   success       the provider answered.
#   rate_limited  the provider refused because of a limit: HTTP 429, or a
#                 402 / 503 / 529 that says when to come back. The only
#                 outcome a capacity ceiling can be learned from.
#   transient     the request failed for a reason that says nothing about
#                 our concurrency: a timeout, a 408, a 5xx without a retry
#                 hint. Pauses growth; never lowers the limit.
#   neutral       the request was refused for what it was (400, 401, 403,
#                 404, a 402 that is about money). Neither a success nor
#                 congestion.
#
# ``prep.core.cloud_retry.response_outcome`` maps an HTTP response to one.
OUTCOME_SUCCESS = "success"
OUTCOME_RATE_LIMITED = "rate_limited"
OUTCOME_TRANSIENT = "transient"
OUTCOME_NEUTRAL = "neutral"


def endpoint_fingerprint(endpoint: Mapping[str, Any]) -> str:
    """Identify the account an endpoint's learned capacity belongs to.

    Capacity learned from one provider, host or API key says nothing about
    another, so a change in any of the three resets what was learned. The
    key is hashed: the fingerprint is kept on the slot and compared, never
    shown.
    """
    parts = (
        str(endpoint.get("provider") or "ollama").strip().lower(),
        str(endpoint.get("base_url") or endpoint.get("url") or "").strip().rstrip("/"),
        str(endpoint.get("api_key") or ""),
    )
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()[:16]


@dataclass
class _ModelTokenBucket:
    """Per-model 2D input-token concurrency and 60s input-TPM bucket on an adaptive slot."""

    max_concurrent_input_tokens: Optional[int] = None
    input_tpm_limit: Optional[int] = None
    in_flight_input_tokens: int = 0
    token_leases: Dict[int, int] = field(default_factory=dict)
    input_tpm_window: Deque[Tuple[float, int, int]] = field(default_factory=deque)


@dataclass
class ComputeSlot:
    """Tracks current load on a compute node."""
    node_id: str
    max_concurrent: int
    active_stages: Dict[str, str] = field(default_factory=dict)  # project_id -> stage_id

    # Latency-Aware AIMD (Phase 82 / 96B):
    # `current_limit` is the dynamically-adjustable cap used by AIMD.  It is
    # initialized to `max_concurrent` so a configured node starts at its full
    # capacity.  Backoffs shrink it, successful runs grow it back toward the
    # configured max.  The pre-Phase-96 default of `5` capped providers that
    # don't emit rate-limit headers (e.g. Ollama) at 5 forever.
    current_limit: int = 0  # sentinel — replaced in __post_init__
    # F-28: floor for AIMD multiplicative decrease.  Cloud nodes set this
    # to 3 so swarm fan-out (which needs ≥3 workers) keeps working even
    # after a single slow LLM call triggers backoff.  Local nodes default
    # to 1 since they're often single-GPU and can legitimately need to
    # serialize.
    min_limit: int = 1
    mode: Literal["jumpstart", "congestion_avoidance"] = "congestion_avoidance"
    success_streak: int = 0
    _last_backoff_time: float = 0.0
    # F-28: idle recovery — last time the slot's current_limit was
    # incremented by the recovery path (vs. by an LLM success).  Reset
    # whenever a backoff fires.  Used to gate recovery to ≥30s cadence.
    _last_recovery_time: float = 0.0
    # Phase 119: demand-gating for recovery. Stamped by acquire_request
    # when a waiter observes the gate is binding (in_flight >= limit).
    # _maybe_demand_recover() only grows current_limit if now < this stamp.
    _gate_binding_until: float = 0.0
    # Phase 119: discovered ceiling lock (mirrors ConcurrencyStore record).
    # Read by _maybe_demand_recover() to clamp growth at the locked ceiling.
    # Task 4 will add the writer (on backoff edge) and broaden enforcement
    # into the AIMD additive-increase / jumpstart paths. Until then this
    # field is declared but only enforced via demand-gated recovery.
    discovered_ceiling: Optional[int] = None
    ceiling_locked_until: float = 0.0
    # Phase 153: how this slot's capacity is decided, from the endpoint's
    # provider profile (prep.services.pipeline.provider_profile), cached
    # here by configure_node so no hot path reads settings.
    #
    #   "fixed_plan"  Ollama Cloud. The user's max_concurrent is the
    #                 ceiling; no response moves it.
    #   "adaptive"    every other cloud endpoint. current_limit is
    #                 discovered from demand and rejections, under
    #                 max_concurrent when the user set one (0 = Auto).
    #   "local"       a local server's slot, or its cloud: twin.
    #   None          a slot nobody configured from an endpoint (built by
    #                 hand, or by _get_slot for an unknown node id). Runs
    #                 the pre-Phase-153 AIMD, with a stated max_concurrent
    #                 as its capacity.
    capacity_model: str | None = None
    # The saved endpoint's provider id, for callers that know a provider
    # but not an endpoint (the prefix fallbacks).
    provider: str | None = None
    # endpoint_fingerprint() of the endpoint this slot was configured from.
    config_fingerprint: str | None = None
    # True once a response carried a recognised rate-limit header family.
    saw_predictive_headers: bool = False
    # The endpoint no longer has a slot of this class (its URL moved it
    # between cloud and local). Kept only until its holders let go.
    retired: bool = False

    # ── Adaptive discovery state (capacity_model == "adaptive") ──
    # Requests blocked at the gate right now: the only demand signal.
    waiting_requests: int = 0
    # Highest in_flight_requests since the limit last grew.
    peak_in_flight: int = 0
    _hydrated_from_store: bool = False
    _model_seed_applied: bool = False
    # No growth before this time: set by any failure.
    _growth_paused_until: float = 0.0
    # Rejections that confirmed discovered_ceiling since it was learned;
    # each one doubles the next hold.
    ceiling_confirmations: int = 0
    # Endpoint-wide rate-limit pacing deadline (wall clock matching _now()).
    pacing_until: float = 0.0
    # Total completions since the last adjustment, used to converge an
    # oversized hydrated limit down to ceil(1.25 * peak_in_flight).
    _round_completions: int = 0

    # ── Phase 155A/E: Two-dimensional token gate & input-TPM pacer ──
    in_flight_input_tokens: int = 0
    max_concurrent_input_tokens: Optional[int] = None
    input_tpm_limit: Optional[int] = None
    _token_leases: Dict[int, int] = field(default_factory=dict)
    _input_tpm_window: Deque[Tuple[float, int, int]] = field(default_factory=deque)
    _model_buckets: Dict[str, _ModelTokenBucket] = field(default_factory=dict)
    _stamp_to_model: Dict[int, str] = field(default_factory=dict)
    _last_active_model: str = ""

    # Phase 82 follow-up: per-request gate. `in_flight_requests` counts
    # LLM calls currently in flight against this slot. `_cond` is the
    # Condition new requests wait on when in_flight_requests >= current_limit.
    # Both are seeded lazily by PipelineScheduler.acquire_request — doing
    # it in __post_init__ creates a Condition per slot even when the gate
    # is never used (cheap but surprises tests that snapshot the slot).
    in_flight_requests: int = 0
    _cond: Any = None  # threading.Condition, lazy-initialized
    # Per-acquire monotonic counter for token stamping; stale tokens get
    # rejected by release_request via the _live_tokens set.
    _request_stamp_seq: int = 0
    _live_tokens: Set[int] = field(default_factory=set)
    # Phase 119 Task 15: ring buffer of recent AIMD events for the
    # dashboard "Concurrency Health" weather-report panel.  Each entry
    # is a dict with keys ts/node_id/before/after/reason/in_flight/mode.
    # In-memory only — does not survive daemon restart.
    _history: Deque[dict] = field(default_factory=lambda: deque(maxlen=50))

    def __post_init__(self):
        # Phase 82: cloud slots seed at jumpstart=5 per the Latency-Aware
        # Discovery spec. Local slots seed at max_concurrent — the VRAM
        # ceiling is known a priori and doesn't need discovery.
        is_cloud = self.node_id.startswith("cloud:")
        if self.current_limit <= 0:
            self.current_limit = 5 if is_cloud else max(1, self.max_concurrent)
        elif not is_cloud and self.current_limit > self.max_concurrent:
            self.current_limit = max(1, self.max_concurrent)
        if (
            is_cloud
            and self.capacity_model == "adaptive"
            and 0 < self.max_concurrent < self.current_limit
        ):
            # A user ceiling bounds the limit itself, not only what is
            # handed out: nothing may be learned or persisted above it.
            self.current_limit = self.max_concurrent
        if is_cloud and self.mode not in ("jumpstart", "congestion_avoidance"):
            self.mode = "jumpstart"
        if self.min_limit < 1:
            self.min_limit = 1
        if self.min_limit > self.max_concurrent and not is_cloud:
            self.min_limit = self.max_concurrent

    @property
    def current_load(self) -> int:
        return len(self.active_stages)

    @property
    def dynamic_capacity(self) -> int:
        """How many requests, or stages, this slot admits at once.

        Local slots: ``min(max_concurrent, current_limit)``. VRAM is a
        real ceiling and AIMD works under it.

        Adaptive cloud slots: ``current_limit``, under ``max_concurrent``
        when the user set a ceiling (``0`` is Auto). A Custom ceiling
        really backs off under itself.

        Every other cloud slot: ``max_concurrent``. For Ollama Cloud the
        plan the user picked is the answer: a chain of 503s from the local
        proxy must not drag a stated 10 down to 3 between stages (observed
        2026-05-17), and Ollama's own FIFO queue is the backpressure. A
        slot whose model is not known yet (Phase 136 Part 14: configured
        before settings finished loading) also honours the stated cap
        rather than sitting on the seed of 5.
        """
        if not self.node_id.startswith("cloud:"):
            return min(self.max_concurrent, self.current_limit)
        if self.capacity_model == "adaptive":
            if self.max_concurrent > 0:
                return max(1, min(self.max_concurrent, self.current_limit))
            return max(1, self.current_limit)
        if self.capacity_model == "local":
            if self.max_concurrent > 0:
                return min(max(1, self.max_concurrent), max(1, self.current_limit))
            return max(1, self.current_limit)
        if self.max_concurrent > 0:
            return max(1, self.max_concurrent)
        return max(1, self.current_limit)

    @property
    def has_capacity(self) -> bool:
        return self.current_load < self.dynamic_capacity

    def acquire(self, project_id: str, stage_id: str) -> bool:
        """Try to acquire a slot. Returns True if successful."""
        if not self.has_capacity:
            return False
        self.active_stages[project_id] = stage_id
        return True

    def release(self, project_id: str, expected_stage: str | None = None) -> bool:
        """Release a slot. Returns True if it was held.

        Phase 89: When ``expected_stage`` is provided, only releases if
        the stored stage matches. This prevents a release for a completed
        stage from accidentally removing a newer stage's lock when
        ``active_stages`` was overwritten by ``acquire()`` during a
        same-node transition.
        """
        if expected_stage is not None:
            current = self.active_stages.get(project_id)
            if current != expected_stage:
                return False  # Stage was overwritten by advance — don't release
        return self.active_stages.pop(project_id, None) is not None


@dataclass(frozen=True)
class HoldRefusal:
    """A scheduler hold prevents acquisition on a required endpoint."""
    endpoint_id: str
    reason: HoldReason


@dataclass
class QueueEntry:
    """A pipeline waiting for a compute slot."""
    project_id: str
    stage: StageId
    enqueued_at: float = field(default_factory=time.time)


def _derive_node_state(
    *,
    discovered_ceiling: Optional[int],
    ceiling_locked_until: float,
    last_backoff_time: float,
    backoff_cooldown_s: float,
) -> str:
    """Derive a presentation-layer state for a compute slot.

    Phase 119 — replaces the misleading raw-number triplet in the UI.

    Returns one of: ``probing``, ``locked``, ``backing_off``, ``recovering``.
    """
    now = time.time()
    if now - last_backoff_time < backoff_cooldown_s:
        return "backing_off"
    if discovered_ceiling is not None:
        if now < ceiling_locked_until:
            return "locked"
        return "recovering"
    return "probing"


class PipelineScheduler:
    """Manages compute slot allocation across multiple project pipelines.

    Thread-safe. Uses a simple FIFO queue per compute node.
    """

    # Dedicated embedding slot — separate from LLM nodes
    _EMBEDDING_NODE_ID = "__embedding__"

    def __init__(self) -> None:
        # F-74: MUST be RLock (reentrant), not Lock.
        # _broadcast_capacity_change() acquires self._lock internally
        # but is called from methods that already hold it (e.g. release(),
        # acquire()). With a non-reentrant Lock, this self-deadlocks.
        # This was the ROOT CAUSE of the "cloud model daemon hang" —
        # every LLM stage that completed tried to release its scheduler
        # slot, which called _broadcast_capacity_change, which deadlocked.
        self._lock = threading.RLock()
        # node_id -> ComputeSlot
        self._slots: Dict[str, ComputeSlot] = {}
        # node_id -> FIFO queue of waiting pipelines
        self._queues: Dict[str, Deque[QueueEntry]] = {}
        # Default node for when compute nodes aren't configured
        self._default_node_id = "__local__"
        self._default_max_concurrent = 1
        # Track which embedder is active (for OllamaEmbedder detection)
        self._embedding_uses_llm = False
        # Dedicated embedding concurrency (default: 1 = sequential)
        self._embedding_max_concurrent = 1
        self._init_embedding_slot()
        # Phase 72B: Multi-project priority support.
        # Maps project_id → PriorityLevel for ALL starred projects.
        # Previously only tracked a single project, causing starvation
        # when multiple projects were starred.
        self._priority_projects: Dict[str, PriorityLevel] = {}

        # Phase 127: soft-hold primitive.  Workers poll is_held() before
        # each LLM dispatch.  Holds are set by exclusive priority or
        # swarm window opens, cleared on lift/close.  Per (project,
        # endpoint) granularity so a project blocked on Ollama Cloud
        # can still serve requests on, say, OpenRouter.
        self._holds: Dict[HoldKey, HoldEntry] = {}

        # Phase 91: Swarm window — temporary exclusive-like mode for
        # swarm-capable stages that need all resources for fan-out.
        self._swarm_window: Optional[Dict[str, Any]] = None
        # How long draining stages have before force-cancel (seconds).
        self._drain_timeout_seconds: int = 600  # 10 minutes

        # Phase 91: Capacity change event bus — batch engines subscribe
        # to get notified when their worker budget changes.
        self._capacity_listeners: Dict[str, Callable[[int], None]] = {}
        self._last_broadcast_times: Dict[str, float] = {}  # per-node debounce

    # ── Configuration ─────────────────────────────────────────────

    def configure_node(
        self,
        node_id: str,
        max_concurrent: int,
        *,
        profile: ProviderProfile | None = None,
        provider: str | None = None,
        fingerprint: str | None = None,
    ) -> None:
        """Register or update a compute node's concurrency limit.

        ``max_concurrent`` means different things by capacity model:

        * local slot: the hardware (VRAM) ceiling, always enforced.
        * fixed-plan cloud slot (Ollama Cloud): the plan the user picked.
          ``current_limit`` snaps to it and no response moves capacity.
        * adaptive cloud slot: the user's ceiling, or ``0`` for Auto.
          Reconfiguring keeps what was learned, clamped under a ceiling,
          and starts over only when the answer can no longer be trusted:
          the user moved from a ceiling to Auto, or the provider, URL or
          API key changed (``fingerprint``).

        ``profile``, ``provider`` and ``fingerprint`` come from the saved
        endpoint. Callers that have it pass them; otherwise the endpoint
        is looked up from settings by the node id. A ``cloud:`` node with
        no saved endpoint is adaptive.
        """
        is_cloud = node_id.startswith("cloud:")
        if profile is None:
            # Settings I/O, so before the lock.
            profile, looked_up_provider, looked_up_fp = self._profile_for_node(node_id)
            provider = provider or looked_up_provider
            fingerprint = fingerprint or looked_up_fp
        # A local: slot is hardware-bound whatever the endpoint is.
        model = profile.capacity_model if is_cloud else "local"
        adaptive = model == "adaptive"
        fixed_plan = model == "fixed_plan"
        new_max = max(0, max_concurrent) if adaptive else max(1, max_concurrent)
        store_ops: list[tuple[Any, ...]] = []
        with self._lock:
            if node_id in self._slots:
                slot = self._slots[node_id]
                prior_model = slot.capacity_model
                prior_max = slot.max_concurrent
                prior_fingerprint = slot.config_fingerprint
                slot.max_concurrent = new_max
                slot.capacity_model = model
                slot.retired = False
                if provider:
                    slot.provider = provider
                if fingerprint:
                    slot.config_fingerprint = fingerprint
                if not is_cloud:
                    if slot.current_limit > new_max:
                        # Local slots: VRAM ceiling is a real constraint — clamp.
                        slot.current_limit = new_max
                    elif slot.current_limit < new_max:
                        # Local slots: user raised the ceiling — grow immediately
                        # and wake any threads blocked at the gate.
                        slot.current_limit = new_max
                        self._wake_slot_waiters(slot)
                elif prior_model is not None and prior_model != model:
                    # The endpoint behind this node became a different kind
                    # of thing (its provider or URL changed). Nothing the
                    # slot learned applies to it.
                    self._reseed_slot(slot, "config_reset", store_ops)
                elif fixed_plan:
                    # Phase A 8: the user's plan tier IS the ceiling. When
                    # they pick a new tier, snap current_limit to it and
                    # clear any stale lock.
                    if (
                        slot.current_limit != new_max
                        or slot.discovered_ceiling is not None
                    ):
                        before = slot.current_limit
                        slot.current_limit = new_max
                        slot.discovered_ceiling = None
                        slot.ceiling_locked_until = 0.0
                        slot.mode = "congestion_avoidance"
                        slot.success_streak = 0
                        store_ops.append(("clear", node_id))
                        self._record_history(slot, before, new_max, "user_tier_set")
                        self._wake_slot_waiters(slot)
                        logger.info(
                            "Scheduler: %s fixed plan; snapped "
                            "current_limit %d -> %d on user tier change "
                            "(cleared lock)",
                            node_id, before, new_max,
                        )
                elif adaptive:
                    slot.min_limit = self._compute_min_limit(node_id, new_max, model)
                    identity_changed = bool(
                        fingerprint
                        and prior_fingerprint
                        and fingerprint != prior_fingerprint
                    )
                    explicit_to_auto = prior_max > 0 and new_max == 0
                    if identity_changed or explicit_to_auto:
                        self._reseed_slot(
                            slot,
                            "config_reset" if identity_changed else "auto_transition",
                            store_ops,
                        )
                    elif new_max > 0 and slot.current_limit > new_max:
                        # A new, lower ceiling. Keep what was learned,
                        # under it.
                        before = slot.current_limit
                        slot.current_limit = new_max
                        if slot.discovered_ceiling is not None:
                            slot.discovered_ceiling = min(
                                slot.discovered_ceiling, new_max,
                            )
                        store_ops.append(("save", node_id))
                        self._record_history(slot, before, new_max, "user_ceiling")
                # Any other cloud slot (a local server's cloud twin):
                # nothing to do, as before Phase 153.
            else:
                if fixed_plan:
                    # Nothing to discover: seed straight at the plan.
                    seed = max(1, new_max)
                    mode: Literal["jumpstart", "congestion_avoidance"] = (
                        "congestion_avoidance"
                    )
                elif adaptive:
                    seed = self._adaptive_initial_limit(new_max)
                    mode = "jumpstart"
                else:
                    seed = 5 if is_cloud else new_max
                    mode = "jumpstart" if is_cloud else "congestion_avoidance"
                discovered_ceiling: Optional[int] = None
                ceiling_locked_until: float = 0.0
                record = None
                hydrated = False
                if is_cloud:
                    try:
                        record = concurrency_store().load_full(node_id, "__default__")
                    except Exception as exc:  # pragma: no cover — best-effort
                        logger.debug(
                            "concurrency_store.load_full failed for %s: %s",
                            node_id, exc,
                        )
                        record = None
                    if record is not None and fixed_plan:
                        # The plan is authoritative. A persisted ceiling
                        # can only be a leftover; discard it.
                        logger.info(
                            "Scheduler: %s is a fixed-plan provider; "
                            "discarding persisted ceiling=%d (user's "
                            "max_concurrent=%d is authoritative)",
                            node_id, record["ceiling"], new_max,
                        )
                        store_ops.append(("clear", node_id))
                    elif record is not None and adaptive:
                        if int(record.get("algo_version", 0)) != ADAPTIVE_ALGO_VERSION:
                            # Pre-Phase-153 (or round-1) records lack the
                            # current algorithm version and may carry an
                            # unbounded limit from single-flight traffic.
                            logger.info(
                                "Scheduler: ignoring legacy ceiling=%d for %s "
                                "(algo_version=%s != %d); starting fresh",
                                record["ceiling"], node_id,
                                record.get("algo_version", 0),
                                ADAPTIVE_ALGO_VERSION,
                            )
                            store_ops.append(("clear", node_id))
                        else:
                            floor = self._compute_min_limit(node_id, new_max, model)
                            seed = max(floor, int(record["ceiling"]))
                            if new_max > 0:
                                seed = min(seed, new_max)
                            mode = "congestion_avoidance"
                            now = self._now()
                            if record["locked_until"] > now:
                                discovered_ceiling = seed
                                ceiling_locked_until = min(
                                    record["locked_until"],
                                    now + self._CEILING_HOLD_MAX_S,
                                )
                            hydrated = True
                            logger.info(
                                "Scheduler: hydrated %s at %d (held=%s)",
                                node_id, seed, discovered_ceiling is not None,
                            )
                    elif record is not None:
                        seed = record["ceiling"]
                        mode = "congestion_avoidance"
                        hydrated = True
                        # Phase 119: hydrate lock state when persisted.
                        if record["locked_until"] > 0:
                            discovered_ceiling = record["ceiling"]
                            ceiling_locked_until = record["locked_until"]
                            logger.info(
                                "Scheduler: restored locked ceiling %d for %s "
                                "until %.0f",
                                record["ceiling"], node_id, record["locked_until"],
                            )
                        else:
                            logger.info(
                                "Scheduler: hydrated unlocked ceiling %d for %s",
                                record["ceiling"], node_id,
                            )
                if is_cloud and record is None and node_id == "cloud:default_ollama":
                    # Phase 119: probe Ollama instead of the static 5 seed.
                    try:
                        from prep.services.settings_store import settings as _s
                        llm_config = _s.get("llm_config") or {}
                        host = ""
                        for ep in llm_config.get("saved_endpoints", []):
                            if ep.get("id") == "default_ollama":
                                host = ep.get("base_url") or "http://localhost:11434"
                                break
                        host = host or "http://localhost:11434"
                        probed = ollama_probe.probe_ollama_concurrency(host)
                        if probed > 0:
                            seed = probed
                            logger.info(
                                "Scheduler: Ollama probe seeded %s at %d "
                                "(host=%s)",
                                node_id, probed, host,
                            )
                    except Exception as exc:
                        logger.debug("Ollama probe error for seed: %s", exc)
                self._slots[node_id] = ComputeSlot(
                    node_id=node_id,
                    max_concurrent=new_max,
                    current_limit=seed,
                    min_limit=self._compute_min_limit(node_id, new_max, model),
                    mode=mode,
                    discovered_ceiling=discovered_ceiling,
                    ceiling_locked_until=ceiling_locked_until,
                    capacity_model=model,
                    provider=provider,
                    config_fingerprint=fingerprint,
                    _hydrated_from_store=hydrated,
                )
                self._queues[node_id] = deque()
                # Phase 119 Task 15: log hydration as a history event so the
                # weather-report panel shows where a re-seeded ceiling came
                # from.  ``record is not None`` means we restored from
                # ConcurrencyStore — distinguish that from a fresh jumpstart.
                if is_cloud and hydrated:
                    self._record_history(
                        self._slots[node_id], 0, seed, "hydrate",
                    )
        self._flush_store_ops(store_ops)
        logger.debug(
            "Scheduler: node %s configured with max_concurrent=%d (%s)",
            node_id, max_concurrent, model,
        )

    def _find_endpoint(self, endpoint_id: str | None) -> dict[str, Any] | None:
        """The saved endpoint with this id, or None. Reads settings."""
        if not endpoint_id:
            return None
        try:
            from prep.services.settings_store import settings
            llm_config = settings.get("llm_config") or {}
            for ep in llm_config.get("saved_endpoints", []) or []:
                if isinstance(ep, dict) and ep.get("id") == endpoint_id:
                    return ep
        except Exception:
            logger.debug("Scheduler: endpoint lookup failed", exc_info=True)
        return None

    def _profile_for_node(
        self, node_id: str,
    ) -> tuple[ProviderProfile, str | None, str | None]:
        """Resolve ``(profile, provider id, fingerprint)`` for a node id.

        Reads settings, so never call it with ``self._lock`` held on a hot
        path; ``configure_node`` caches the answer on the slot. A ``cloud:``
        node with no saved endpoint is adaptive; any other unknown node is
        local.
        """
        is_cloud = node_id.startswith("cloud:")
        prefix, _, endpoint_id = node_id.partition(":")
        endpoint = (
            self._find_endpoint(endpoint_id) if prefix in ("cloud", "local") else None
        )
        if endpoint is not None:
            return (
                resolve_provider_profile(endpoint, slot_is_cloud=is_cloud),
                str(endpoint.get("provider") or "ollama").strip().lower(),
                endpoint_fingerprint(endpoint),
            )
        if is_cloud:
            logger.warning(
                "Scheduler: no saved endpoint matches %s; treating it as an "
                "adaptive cloud endpoint",
                node_id,
            )
            return default_cloud_profile(), None, None
        return ProviderProfile(node_id, False, "local", node_id), None, None

    def slot_capacity_model(self, node_id: str | None) -> str | None:
        """The capacity model cached on a node's slot, or None."""
        if not node_id:
            return None
        with self._lock:
            slot = self._slots.get(node_id)
            return slot.capacity_model if slot is not None else None

    def _retire_node(self, node_id: str) -> None:
        """Take a node out of service once nothing holds it.

        Used when an endpoint's URL moves it between cloud and local and it
        no longer has a slot of this class. An idle slot is removed at
        once. A busy one is flagged, stops being offered to anyone new, and
        goes when its last stage releases or at the next sync.
        """
        with self._lock:
            slot = self._slots.get(node_id)
            if slot is None:
                return
            slot.retired = True
            self._wake_slot_waiters(slot)
            self._drop_if_retired_and_idle(slot)

    def _drop_if_retired_and_idle(self, slot: ComputeSlot) -> None:
        """Caller MUST hold ``self._lock``."""
        if not slot.retired:
            return
        if slot.active_stages or slot.in_flight_requests > 0:
            return
        if self._queues.get(slot.node_id):
            return
        self._slots.pop(slot.node_id, None)
        self._queues.pop(slot.node_id, None)
        logger.info("Scheduler: retired node %s", slot.node_id)

    def remove_node(self, node_id: str) -> None:
        """Remove a compute node, waking any waiters blocked at its gate."""
        with self._lock:
            slot = self._slots.pop(node_id, None)
            self._queues.pop(node_id, None)
            if slot is not None:
                slot.retired = True
                self._wake_slot_waiters(slot)

    def set_default_concurrency(self, max_concurrent: int) -> None:
        """Set the default concurrency for the local node."""
        self._default_max_concurrent = max(1, max_concurrent)
        self.configure_node(self._default_node_id, self._default_max_concurrent)

    def set_embedding_uses_llm(self, uses_llm: bool) -> None:
        """Set whether embedding stages compete for LLM slots (OllamaEmbedder)."""
        self._embedding_uses_llm = uses_llm

    def _init_embedding_slot(self) -> None:
        """Create the dedicated embedding slot."""
        self._slots[self._EMBEDDING_NODE_ID] = ComputeSlot(
            node_id=self._EMBEDDING_NODE_ID,
            max_concurrent=self._embedding_max_concurrent,
        )
        self._queues[self._EMBEDDING_NODE_ID] = deque()

    def configure_embedding_concurrency(self, max_concurrent: int) -> None:
        """Set how many embedding stages can run simultaneously.

        Called automatically by ``load_from_settings()`` based on
        detected system memory.  Default is 1 (safe for all machines).
        """
        with self._lock:
            self._embedding_max_concurrent = max(1, max_concurrent)
            if self._EMBEDDING_NODE_ID in self._slots:
                slot = self._slots[self._EMBEDDING_NODE_ID]
                slot.max_concurrent = self._embedding_max_concurrent
                # Phase 96B: grow AIMD current_limit to match new max
                if slot.current_limit < self._embedding_max_concurrent:
                    slot.current_limit = self._embedding_max_concurrent
                    self._wake_slot_waiters(slot)
            else:
                self._init_embedding_slot()
        logger.info(
            "Scheduler: embedding concurrency set to %d",
            self._embedding_max_concurrent,
        )

    def set_priority(
        self,
        project_id: Optional[str],
        level: PriorityLevel = "boost",
    ) -> None:
        """Add, update, or remove priority for a project.

        Phase 72B: Now supports multiple concurrent priority projects.

        Levels:
          ``none``      — remove this project from the priority set.
          ``boost``     — queue-jump + proportional share of cloud budget.
          ``exclusive`` — queue-jump + FULL cloud budget; other projects'
                          LLM stages are queued until exclusive finishes.

        Multiple projects can hold ``boost`` simultaneously.  Only one
        project can hold ``exclusive`` — setting exclusive on a new project
        demotes all existing exclusive projects to ``boost``.

        Passing ``project_id=None`` with ``level='none'`` clears ALL priorities.
        """
        with self._lock:
            if project_id is None and level == "none":
                # Clear all priorities
                if self._priority_projects:
                    logger.info("Scheduler: clearing all priorities (%d projects)",
                                len(self._priority_projects))
                self._priority_projects.clear()
                # Phase 127: clear every exclusive-reason hold across all
                # setters when priorities are bulk-cleared.
                # Bulk-clear: drop set_by_project filter since all
                # projects' priorities are being wiped.
                to_clear = [
                    k for k, v in self._holds.items()
                    if v.reason == "exclusive"
                ]
                for k in to_clear:
                    del self._holds[k]
                # Phase 127 sub-phase 5: persist outside lock at function exit.
                self.persist_priority_state()
                return

            if project_id is None:
                return  # Nothing to do

            if level == "none":
                old = self._priority_projects.pop(project_id, None)
                if old:
                    logger.info("Scheduler: removed priority for %s (was %s)",
                                project_id, old)
                # Phase 127: when clearing exclusive, drop all holds this
                # project stamped with reason="exclusive".  Filter on
                # reason to avoid clobbering swarm holds set by the same
                # project (matches the close_swarm_window pattern).
                if old == "exclusive":
                    self._clear_holds_set_by_with_reason(project_id, "exclusive")
                # Phase 127 sub-phase 5: persist on per-project clear too.
                self.persist_priority_state()
                return

            # If setting exclusive, demote any existing exclusive projects to boost
            if level == "exclusive":
                for pid, plevel in list(self._priority_projects.items()):
                    if plevel == "exclusive" and pid != project_id:
                        self._priority_projects[pid] = "boost"
                        logger.info(
                            "Scheduler: demoting %s from exclusive → boost "
                            "(new exclusive: %s)", pid, project_id,
                        )
                        # Phase 127: demoted project should release its
                        # exclusive holds — it is no longer exclusive.
                        self._clear_holds_set_by_with_reason(pid, "exclusive")

            old_level = self._priority_projects.get(project_id)
            self._priority_projects[project_id] = level
            broadcast_reason: Optional[str] = None
            if old_level != level:
                logger.info("Scheduler: priority %s → %s (%s)",
                            project_id, level,
                            f"was {old_level}" if old_level else "new")
                # Phase 91: Broadcast capacity changes for exclusive transitions
                if level == "exclusive":
                    broadcast_reason = "exclusive_start"
                elif old_level == "exclusive":
                    broadcast_reason = "exclusive_end"

            # Phase 127: when entering exclusive, stamp soft-holds on every
            # OTHER active project on every non-embedding node.  Re-stamp
            # is idempotent (set_by_project is always us, reason is always
            # "exclusive").  Embedding is local-only; never held.
            if level == "exclusive":
                # Clear any stale exclusive holds we previously set (e.g.
                # from a prior exclusive window) so the new set is canonical.
                self._clear_holds_set_by_with_reason(project_id, "exclusive")
                for nid, slot in self._slots.items():
                    if nid == self._EMBEDDING_NODE_ID:
                        continue  # embedding is local + cheap; don't hold
                    for other_pid in slot.active_stages:
                        if other_pid != project_id:
                            self._holds[
                                HoldKey(project_id=other_pid, endpoint_id=nid)
                            ] = HoldEntry(
                                reason="exclusive",
                                set_by_project=project_id,
                            )

            # Phase 127: when leaving exclusive (e.g. exclusive → boost),
            # release the holds this project stamped.  Use the same
            # set_by_project + reason filter as close_swarm_window to
            # avoid clobbering swarm holds.
            if old_level == "exclusive" and level != "exclusive":
                self._clear_holds_set_by_with_reason(project_id, "exclusive")

        # Phase 127 sub-phase 5: persist priority levels so they survive
        # daemon restart.  Called outside the lock — settings_store has
        # its own internal lock and writes via a SQLite transaction.
        self.persist_priority_state()

        # Broadcast outside lock
        if broadcast_reason:
            for nid in list(self._slots.keys()):
                if nid != self._EMBEDDING_NODE_ID:
                    self._broadcast_capacity_change(nid, broadcast_reason)

    def clear_all_priorities(self) -> None:
        """Remove all project priorities."""
        self.set_priority(None, "none")

    # ── Phase 127 sub-phase 5: priority durability ────────────────

    _PRIORITY_STATE_KEY = "scheduler_priority_state"

    def persist_priority_state(self) -> None:
        """Phase 127: save priority levels so they survive daemon restart.

        In-memory state (swarm window, queue, holds) is intentionally
        NOT persisted — it is recomputed from priority + active
        pipelines on restart per Phase 127 spec section 12.

        Best-effort: if the settings store is not initialized (e.g.
        early test setup), this silently no-ops rather than crashing
        the caller.
        """
        with self._lock:
            data = {"priority_projects": dict(self._priority_projects)}
        try:
            from prep.services.settings_store import settings
            settings.set(self._PRIORITY_STATE_KEY, data)
        except Exception as exc:  # pragma: no cover — best-effort
            logger.debug(
                "persist_priority_state: settings store unavailable: %s", exc,
            )

    def load_priority_state(self) -> None:
        """Phase 127: restore priority levels on daemon start.

        Replaces the in-memory ``_priority_projects`` dict with the
        persisted snapshot.  Holds and swarm windows are NOT restored
        — they are derived state and will be re-stamped by the next
        ``set_priority`` / ``open_swarm_window`` call after live
        pipelines reattach.
        """
        try:
            from prep.services.settings_store import settings
            data = settings.get(self._PRIORITY_STATE_KEY)
        except Exception as exc:  # pragma: no cover — best-effort
            logger.debug(
                "load_priority_state: settings store unavailable: %s", exc,
            )
            return
        loaded = (data or {}).get("priority_projects", {}) if isinstance(
            data, dict
        ) else {}
        # Validate that loaded levels are PriorityLevel-compatible.
        valid = {"none", "boost", "exclusive"}
        clean: Dict[str, PriorityLevel] = {}
        for pid, lvl in (loaded or {}).items():
            if isinstance(pid, str) and lvl in valid and lvl != "none":
                clean[pid] = lvl  # type: ignore[assignment]
        with self._lock:
            self._priority_projects = clean
        if clean:
            logger.info(
                "Scheduler: restored %d priority project(s) from settings store",
                len(clean),
            )

    # ── Phase 127: Soft-hold primitive ─────────────────────────────

    def set_hold(
        self,
        project_id: str,
        endpoint_id: str,
        *,
        reason: HoldReason,
        set_by_project: str,
    ) -> None:
        """Mark (project_id, endpoint_id) as soft-held.

        Workers polling ``is_held(project_id, endpoint_id)`` will pause
        new LLM dispatches.  In-flight calls run to completion.

        Re-setting an existing hold replaces ownership: the new
        ``set_by_project`` overwrites the prior setter, and
        ``held_since`` resets to ``time.time()``.  This means a
        subsequent ``clear_holds_set_by(prior_setter)`` will NOT clear
        this entry.  Sub-phase 2 callers (open_swarm_window,
        set_priority(exclusive)) are coordinated via the same lock so
        contention is rare in practice.
        """
        with self._lock:
            key = HoldKey(project_id=project_id, endpoint_id=endpoint_id)
            self._holds[key] = HoldEntry(
                reason=reason, set_by_project=set_by_project,
            )

    def clear_hold(self, project_id: str, endpoint_id: str) -> None:
        """Clear a single (project, endpoint) hold.  No-op if not held."""
        with self._lock:
            self._holds.pop(
                HoldKey(project_id=project_id, endpoint_id=endpoint_id),
                None,
            )

    def clear_holds_set_by(self, set_by_project: str) -> None:
        """Clear all holds that ``set_by_project`` triggered.

        Used by ``close_swarm_window`` and ``set_priority(P, "none")``
        to release everything in one call.
        """
        with self._lock:
            to_remove = [
                k for k, v in self._holds.items()
                if v.set_by_project == set_by_project
            ]
            for k in to_remove:
                del self._holds[k]

    def _clear_holds_set_by_with_reason(
        self, set_by_project: str, reason: HoldReason,
    ) -> None:
        """Clear holds where (set_by_project, reason) both match.

        Caller must hold self._lock.

        Used by set_priority and close_swarm_window so that clearing
        exclusive holds does not clobber swarm holds (and vice versa)
        when the same project happens to set both kinds.
        """
        to_clear = [
            k for k, v in self._holds.items()
            if v.set_by_project == set_by_project and v.reason == reason
        ]
        for k in to_clear:
            del self._holds[k]

    def hold_refusal(
        self, project_id: str, endpoint_ids: Iterable[str],
    ) -> Optional[HoldRefusal]:
        """Return a blocking hold from the endpoints a stage may use."""
        with self._lock:
            for endpoint_id in endpoint_ids:
                entry = self._holds.get(HoldKey(project_id, endpoint_id))
                if entry is not None:
                    return HoldRefusal(endpoint_id, entry.reason)
        return None

    def is_held(self, project_id: str, endpoint_id: str) -> bool:
        """Return True if (project_id, endpoint_id) currently has a hold."""
        with self._lock:
            return HoldKey(project_id, endpoint_id) in self._holds

    def list_holds(self) -> List[Dict[str, Any]]:
        """Snapshot all active holds for diagnostics / API surface."""
        with self._lock:
            return [
                {"project_id": k.project_id, "endpoint_id": k.endpoint_id, **v.to_dict()}
                for k, v in self._holds.items()
            ]

    def sweep_stale_holds(self, grace_s: float = 300.0) -> List[str]:
        """Clear orphan holds whose backing state is gone and whose age
        exceeds drain_timeout + grace.

        A non-"manual" hold is considered orphan when its provenance no
        longer exists:

          - ``reason="exclusive"`` — set_by_project is not currently in
            exclusive mode (the canonical clear path set_priority(P,"none")
            never ran).
          - ``reason="swarm"`` — no swarm window is owned by set_by_project
            (close_swarm_window() never ran).
          - ``reason="manual"`` — reserved for tests / admin tooling;
            never auto-cleared by this sweep.

        The age guard (drain_timeout + grace) is the safety net: the
        natural clear path runs immediately on close_swarm_window /
        set_priority(none), so by the time a hold is older than this
        threshold and still unbacked, the clear path has either failed
        to run or been bypassed by a bug.

        Returns a list of cleared hold identifiers in the form
        ``"<project_id>@<endpoint_id>(<reason>)"`` for logging.
        """
        cutoff = self._drain_timeout_seconds + grace_s
        now = time.time()
        cleared: List[str] = []
        with self._lock:
            for key, entry in list(self._holds.items()):
                if entry.reason == "manual":
                    continue
                if now - entry.held_since < cutoff:
                    continue
                if self._hold_has_backing_state(entry):
                    continue
                cleared.append(
                    f"{key.project_id}@{key.endpoint_id}({entry.reason})"
                )
                del self._holds[key]
        if cleared:
            logger.warning(
                "Scheduler: swept %d stale hold(s) (>%ds old, no backing state): %s",
                len(cleared), int(cutoff), ", ".join(cleared),
            )
        return cleared

    def _hold_has_backing_state(self, entry: HoldEntry) -> bool:
        """Return True if ``entry``'s provenance still exists.

        Caller must hold ``self._lock``.  Sweep predicate split out so
        the orphan rule stays in one place and tests can target it.
        """
        if entry.reason == "exclusive":
            return self._priority_projects.get(entry.set_by_project) == "exclusive"
        if entry.reason == "swarm":
            return (
                self._swarm_window is not None
                and self._swarm_window.get("project_id") == entry.set_by_project
            )
        # "manual" — caller filters these out; defensive default = backed.
        return True

    def record_throughput(
        self,
        node_id: str,
        queue_time_ms: float = 0.0,
        rate_limit_remaining: Optional[int] = None,
        is_429_or_timeout: bool = False,
        saturation_hint: Optional[SaturationHint] = None,
        *,
        outcome: str | None = None,
    ) -> None:
        """Tell the scheduler how one LLM request on ``node_id`` ended.

        ``outcome`` is one of the ``OUTCOME_*`` values. A caller that only
        knows success or failure passes ``is_429_or_timeout``; on an
        adaptive slot a bare ``True`` is read as ``transient``, because a
        failure of unknown kind is no evidence about the provider's limit.

        ``saturation_hint`` is the optional reading of the response's
        rate-limit headers; a high score holds growth back before a
        rejection does.
        """
        changed = False
        store_ops: list[tuple[Any, ...]] = []
        with self._lock:
            if node_id not in self._slots:
                return
            slot = self._slots[node_id]
            old_limit = slot.current_limit
            self._record_throughput_for_slot(
                slot, queue_time_ms, rate_limit_remaining,
                is_429_or_timeout, saturation_hint,
                outcome=outcome, _store_ops=store_ops,
            )
            changed = slot.current_limit != old_limit
        # The lock above covers the in-memory update only. Persisting what
        # an adaptive slot learned is SQLite I/O and happens here, after it.
        self._flush_store_ops(store_ops)
        # Phase 91: Broadcast capacity change if AIMD adjusted the limit
        if changed:
            self._broadcast_capacity_change(node_id, "aimd_adjust")

    def record_throughput_for_provider(
        self,
        provider: str,
        model: str,
        queue_time_ms: float = 0.0,
        rate_limit_remaining: Optional[int] = None,
        is_429_or_timeout: bool = False,
        headers: Optional[Mapping[str, str]] = None,
        status: Optional[int] = None,
        node_id: Optional[str] = None,
        outcome: str | None = None,
    ) -> None:
        """Helper for LLMClient: route one request's outcome to its slot(s).

        An adaptive endpoint is reported to its own node, ``node_id``, and
        nowhere else: what OpenRouter does says nothing about any other
        endpoint.

        Every other caller (Ollama, a local server, or a client with no
        resolved node) reports the way it did before Phase 153: to every
        slot of its class, ``cloud:`` for a cloud-proxied Ollama model and
        ``local:`` otherwise. Adaptive slots are left out of that fan-out.
        """
        if node_id and self.slot_capacity_model(node_id) == "adaptive":
            # Header parsing is pure and cheap; done outside the lock.
            hint: SaturationHint | None = None
            if headers is not None:
                try:
                    hint = predict_saturation(provider, headers, status or 200)
                except Exception as exc:  # pragma: no cover — defensive
                    logger.debug("predict_saturation(%s) failed: %s", provider, exc)
                    hint = None
            if outcome is None:
                if not is_429_or_timeout:
                    outcome = OUTCOME_SUCCESS
                elif status == 429:
                    outcome = OUTCOME_RATE_LIMITED
                else:
                    outcome = OUTCOME_TRANSIENT
            self.record_throughput(
                node_id, queue_time_ms=queue_time_ms,
                rate_limit_remaining=rate_limit_remaining,
                is_429_or_timeout=is_429_or_timeout,
                saturation_hint=hint, outcome=outcome,
            )
            return

        if outcome is not None:
            if outcome == OUTCOME_NEUTRAL:
                return
            is_429_or_timeout = outcome in (OUTCOME_RATE_LIMITED, OUTCOME_TRANSIENT)

        is_cloud = resolve_provider_profile({"provider": provider}).is_cloud
        if not is_cloud and model:
            try:
                from prep.core.batch_profiles import is_cloud_model_via_ollama
                if is_cloud_model_via_ollama(provider, model):
                    is_cloud = True
            except ImportError:
                pass
        prefix = "cloud:" if is_cloud else "local:"

        # F-74 made this acquisition non-blocking because a blocking one
        # deadlocked against _broadcast_capacity_change under a plain
        # Lock. The lock has been an RLock since, the broadcast below runs
        # after it is released, and a skipped update here loses the very
        # rejection the slot needs to hear about, so take it.
        changed_nodes: List[str] = []
        with self._lock:
            for nid, slot in self._slots.items():
                if not nid.startswith(prefix):
                    continue
                if slot.capacity_model == "adaptive" or slot.retired:
                    continue
                old_limit = slot.current_limit
                self._record_throughput_for_slot(
                    slot, queue_time_ms, rate_limit_remaining,
                    is_429_or_timeout, None,
                )
                if slot.current_limit != old_limit:
                    changed_nodes.append(nid)
        # Phase 91: Broadcast capacity changes
        for nid in changed_nodes:
            self._broadcast_capacity_change(nid, "aimd_adjust")

    # Phase 119 Phase B saturation thresholds. score>=_SAT_HARD switches a
    # jumpstart slot to congestion_avoidance immediately (don't double).
    # score>=_SAT_SOFT skips the additive +1 this cycle. Suggested_max is
    # always treated as an additional UPPER bound on growth, never below
    # the slot's existing current_limit unless mode is congestion_avoidance.
    _SAT_HARD = 0.9
    _SAT_SOFT = 0.7

    def _record_throughput_for_slot(
        self,
        slot: ComputeSlot,
        queue_time_ms: float = 0.0,
        rate_limit_remaining: Optional[int] = None,
        is_429_or_timeout: bool = False,
        saturation_hint: Optional[SaturationHint] = None,
        *,
        outcome: str | None = None,
        _store_ops: list[tuple[Any, ...]] | None = None,
    ) -> None:
        """Apply one request's outcome to one slot. Caller holds the lock.

        An adaptive slot runs the Phase 153 discovery rules
        (``_record_adaptive``). Every other slot runs the AIMD it ran
        before (``_record_legacy_for_slot``).

        ``rate_limit_remaining`` is accepted and ignored by both. It is a
        count of requests left in a time window, not a number of
        simultaneous requests, and it once rewrote ``max_concurrent``.

        ``_store_ops`` collects persistence to run after the lock is
        released. Without it (a direct call) the adaptive path persists
        before returning.
        """
        _ = rate_limit_remaining
        if slot.capacity_model == "adaptive":
            if outcome is None:
                outcome = OUTCOME_TRANSIENT if is_429_or_timeout else OUTCOME_SUCCESS
            ops: list[tuple[Any, ...]] = [] if _store_ops is None else _store_ops
            self._record_adaptive(slot, outcome, saturation_hint, ops)
            if _store_ops is None:
                self._flush_store_ops(ops)
            return
        if outcome is not None:
            if outcome == OUTCOME_NEUTRAL:
                return
            is_429_or_timeout = outcome in (OUTCOME_RATE_LIMITED, OUTCOME_TRANSIENT)
        self._record_legacy_for_slot(
            slot, queue_time_ms, is_429_or_timeout, saturation_hint,
        )

    def _record_legacy_for_slot(
        self,
        slot: ComputeSlot,
        queue_time_ms: float = 0.0,
        is_429_or_timeout: bool = False,
        saturation_hint: SaturationHint | None = None,
    ) -> None:
        """The pre-Phase-153 AIMD step, for every slot that is not adaptive.

        Local slots, Ollama Cloud's fixed-plan slot, a local server's
        cloud twin and slots nobody configured from an endpoint run this
        unchanged, so Ollama behaves as it did.

        Signal model (Phase 82 follow-up, research-driven):
        - MD (backoff) fires on explicit failure signals only: 429, 5xx, timeout,
          connection error. This matches AWS adaptive-retry and the consensus
          from Netflix concurrency-limits / Envoy adaptive_concurrency that
          wall-clock latency thresholds are unreliable for heterogeneous LLM
          traffic (response length varies 10-1000x).
        - Ollama's `total_duration - (eval + prompt_eval + load)` gap was
          previously used as a latency signal but it measures unaccounted
          inference overhead, not queue time (Ollama issue #10860). Still
          passed through for observability / future tokens-per-second EWMA
          work, but no longer triggers MD.
        queue_time_ms is retained in the signature for logging and to leave
        the telemetry path open for per-token work-normalized signals.

        Phase 119 Phase B: ``saturation_hint`` carries a normalized 0..1
        prediction from a response-header parser. When the score is
        high (>=_SAT_HARD) we treat it as a soft-fail: jumpstart slots
        switch to congestion_avoidance immediately (no doubling). When
        moderately high (>=_SAT_SOFT) we skip the +1 cycle. When the
        adapter has a request-count opinion (``suggested_max``), it
        becomes an additional UPPER bound on growth.
        """
        # Step 2: Congestion detection — rejection-primary (429/5xx/timeout).
        # 2026-05-17 — a fixed-plan slot (Ollama Cloud) skips MD. A chain
        # of 503s from the local Ollama proxy (bursty cloud relay) drove
        # `current_limit` from 10 → 3 mid-session and silently overrode
        # the user's stated cap. The local daemon's FIFO queue is the
        # real backpressure (OLLAMA_MAX_QUEUE=512 default; 503 only on
        # actual queue overflow, which would be a separate signal).
        # We still bump `_last_backoff_time` for cooldown bookkeeping
        # so telemetry and the demand-recovery cadence remain coherent.
        if is_429_or_timeout and slot.capacity_model == "fixed_plan":
            slot._last_backoff_time = time.time()
            slot._last_recovery_time = slot._last_backoff_time
            logger.info(
                "Scheduler: %s rejected request but the plan is fixed — "
                "skipping MD; user's max_concurrent=%d remains authoritative.",
                slot.node_id, slot.max_concurrent,
            )
            return
        if is_429_or_timeout:
            now = time.time()
            # Cooldown so we don't back off 10 times for a single congested batch
            if now - slot._last_backoff_time > 2.0:
                old_mode = slot.mode

                # Multiplicative Decrease: 20% cut (was 50% halving).
                # Halving on a single 5xx from a local Ollama proxy
                # (502/503 under bursty cloud-relay load) is far too
                # punishing — observed 10→5 cuts that took 5+ minutes
                # of additive_increase (1/step at 6-10s cadence) to
                # recover from a single transient blip.  20% drops to
                # 8/10 and recovers in ~30s, which actually matches
                # the typical 5xx-to-success transition window.
                #
                # Still floored at slot.min_limit (F-28) and never above
                # in_flight_requests (so we don't keep allowing more
                # than were actually outstanding at the failure).
                in_flight = slot.in_flight_requests
                soft_md = max(1, int(slot.current_limit * 0.8))
                new_limit = max(slot.min_limit, min(soft_md, in_flight))

                if slot.current_limit > new_limit:
                    logger.warning(
                        "Scheduler: Node %s rejected request (429/5xx/timeout). "
                        "Backing off limit %d -> %d (floor=%d, observed queue_ms=%.1f)",
                        slot.node_id,
                        slot.current_limit, new_limit, slot.min_limit, queue_time_ms,
                    )
                    before_backoff = slot.current_limit
                    slot.current_limit = new_limit
                    self._persist_cloud_ceiling(slot)
                    self._record_history(slot, before_backoff, new_limit, "backoff")
                slot._last_backoff_time = now
                # Reset recovery clock — idle recovery shouldn't fire
                # immediately after a fresh backoff.
                slot._last_recovery_time = now
                # Phase 119: only mode==congestion_avoidance is a confirmed edge.
                # A fixed-plan slot returned above and never gets here.
                if old_mode == "congestion_avoidance":
                    self._record_ceiling_edge(slot, now)
                    # Record the lock as its own event so the timeline shows
                    # "backoff → edge_lock" pairs when a real ceiling is found.
                    self._record_history(
                        slot, slot.current_limit, slot.current_limit, "edge_lock",
                    )
                slot.mode = "congestion_avoidance"
                slot.success_streak = 0
        else:
            # Step 3: Additive Increase or Jumpstart (no congestion detected).
            # Phase 82 completion: cloud slots are unbounded — the ceiling is
            # discovered via congestion signals, not configured. Local slots
            # still respect max_concurrent (VRAM).
            slot.success_streak += 1

            is_cloud = slot.node_id.startswith("cloud:")

            # Phase 119 Phase B: hard saturation predicted by header parser.
            # Treat as a soft-fail signal — jumpstart should not double now.
            # We do NOT cut current_limit (no headers said "you 429ed"); we
            # just stop growing aggressively. The demand-gate / locked
            # ceiling logic below handles the rest.
            if (
                saturation_hint is not None
                and saturation_hint.score >= self._SAT_HARD
                and slot.mode == "jumpstart"
            ):
                logger.info(
                    "Scheduler: Node %s saturation_hint score=%.2f hard threshold "
                    "— switching jumpstart→congestion_avoidance (reason=%s)",
                    slot.node_id, saturation_hint.score, saturation_hint.reason,
                )
                slot.mode = "congestion_avoidance"
                self._record_history(
                    slot, slot.current_limit, slot.current_limit,
                    "saturation_hint_hard",
                )

            batch_size = max(1, slot.current_limit)
            if slot.success_streak >= batch_size:
                slot.success_streak = 0
                allow_increase = is_cloud or slot.current_limit < slot.max_concurrent
                # Phase 119: locked ceiling blocks growth above the discovered point
                # until TTL passes. After TTL, one cautious +1 probe is allowed.
                if (
                    is_cloud
                    and slot.discovered_ceiling is not None
                    and slot.current_limit >= slot.discovered_ceiling
                    and time.time() < slot.ceiling_locked_until
                ):
                    allow_increase = False
                # Phase 119 amendment: demand-gate the upward path too.
                # The user observed jumpstart 5→40 while in-flight peaked at 7
                # — Phase 82 doubled on success batches alone, regardless of
                # actual gate utilization. Apply the same demand-gating rule
                # we use for recovery: cloud growth requires that the gate
                # was binding (in_flight >= dynamic_capacity) within the
                # last _DEMAND_WINDOW_S seconds. Local slots are VRAM-bounded
                # with a known hard ceiling — demand-gating adds no value there.
                if is_cloud and time.time() >= slot._gate_binding_until:
                    allow_increase = False

                # Phase 119 Phase B: soft saturation skips the +1 increase
                # this cycle. Hard saturation (already mode-flipped above)
                # also lands here as a no-grow event.
                if (
                    saturation_hint is not None
                    and saturation_hint.score >= self._SAT_SOFT
                ):
                    if allow_increase:
                        logger.info(
                            "Scheduler: Node %s saturation_hint score=%.2f soft "
                            "threshold — skipping growth this cycle (reason=%s)",
                            slot.node_id, saturation_hint.score,
                            saturation_hint.reason,
                        )
                    allow_increase = False

                if allow_increase:
                    # Phase 119 Phase B: ``suggested_max`` is an additional
                    # UPPER bound on growth (never overrides upward — Phase
                    # A's ``max_concurrent`` clamp via ``dynamic_capacity``
                    # remains the OUTER ceiling).
                    suggested_max: Optional[int] = None
                    if (
                        saturation_hint is not None
                        and saturation_hint.suggested_max is not None
                    ):
                        suggested_max = saturation_hint.suggested_max

                    if slot.mode == "jumpstart":
                        new_limit = slot.current_limit * 2
                        if not is_cloud:
                            new_limit = min(slot.max_concurrent, new_limit)
                        elif slot.discovered_ceiling is not None and time.time() < slot.ceiling_locked_until:
                            new_limit = min(slot.discovered_ceiling, new_limit)
                        if suggested_max is not None:
                            new_limit = min(new_limit, suggested_max)
                        # Never go below current_limit via suggested_max
                        # (we are on the success path; no MD here).
                        new_limit = max(new_limit, slot.current_limit)
                        logger.info(
                            "Scheduler: Node %s jumpstart %d -> %d",
                            slot.node_id, slot.current_limit, new_limit,
                        )
                        before_grow = slot.current_limit
                        slot.current_limit = new_limit
                        self._persist_cloud_ceiling(slot)
                        if new_limit != before_grow:
                            self._record_history(slot, before_grow, new_limit, "jumpstart")
                        self._wake_slot_waiters(slot)
                    else:
                        new_limit = slot.current_limit + 1
                        if not is_cloud:
                            new_limit = min(slot.max_concurrent, new_limit)
                        elif slot.discovered_ceiling is not None and time.time() < slot.ceiling_locked_until:
                            new_limit = min(slot.discovered_ceiling, new_limit)
                        if suggested_max is not None:
                            new_limit = min(new_limit, suggested_max)
                        new_limit = max(new_limit, slot.current_limit)
                        logger.info(
                            "Scheduler: Node %s additive increase %d -> %d (mode=%s, max=%d, floor=%d)",
                            slot.node_id, slot.current_limit, new_limit,
                            slot.mode, slot.max_concurrent, slot.min_limit,
                        )
                        before_grow = slot.current_limit
                        slot.current_limit = new_limit
                        self._persist_cloud_ceiling(slot)
                        if new_limit != before_grow:
                            self._record_history(
                                slot, before_grow, new_limit, "additive_increase",
                            )
                        self._wake_slot_waiters(slot)

    # ── Phase 153: adaptive discovery ─────────────────────────────
    #
    # One strategy for every cloud endpoint that rejects over-limit
    # requests. None of these numbers is a belief about any provider's
    # capacity: they shape how fast the limit moves, never where it ends.

    # Where discovery starts with nothing learned (the Phase 82 seed).
    _ADAPTIVE_INITIAL_LIMIT = 5
    # F-28: swarm fan-out needs three workers, so neither a decrease nor
    # a learned ceiling goes below this (or below a smaller user ceiling).
    _SWARM_FLOOR = 3
    # One growth step adds 1/8 of the limit, at least 1, and takes a full
    # round of ``current_limit`` successes with requests waiting. Slow on
    # purpose: providers punish fast ramps (Anthropic acceleration limits,
    # OpenAI slow_down, DashScope burst limits) and a failed probe still
    # spends quota. 5 -> 40 takes 20 rounds, some 337 requests.
    _GROWTH_DIVISOR = 8
    # The limit never exceeds this multiple of the highest in-flight count
    # seen since it last grew: capacity follows load that was really there.
    _DEMAND_HEADROOM = 1.25
    # A rejection with fewer than this share of the limit in flight says
    # nothing about the limit. The provider has taken twice as many at
    # once before, so it is refusing for another reason: a per-minute or
    # token budget, or spend.
    _EVIDENCE_UTILIZATION = 0.5
    # A decrease takes this share off the in-flight count at rejection.
    _DECREASE_DIVISOR = 5
    # One congested burst is one decrease.
    _DECREASE_DEBOUNCE_S = 2.0
    # No growth for this long after any failure.
    _GROWTH_PAUSE_S = 30.0
    # A learned ceiling is held this long, then probed again under demand.
    # Each rejection that confirms it doubles the hold, up to the maximum,
    # so one event never holds for more than a minute.
    _CEILING_HOLD_S = 60.0
    _CEILING_HOLD_MAX_S = 1800.0
    _MAX_CEILING_CONFIRMATIONS = 16
    _MAX_HOLD_EXPONENT = 10

    def _now(self) -> float:
        """Wall clock for the adaptive rules; tests replace it."""
        return time.time()

    def _adaptive_initial_limit(self, max_concurrent: int) -> int:
        if max_concurrent > 0:
            return max_concurrent
        return self._ADAPTIVE_INITIAL_LIMIT

    def pace_slot(self, node_id: str, delay_s: float) -> None:
        """Pace new adaptive admissions on ``node_id`` for ``delay_s`` seconds."""
        if delay_s <= 0:
            return
        with self._lock:
            slot = self._slots.get(node_id)
            if slot is None or slot.capacity_model != "adaptive":
                return
            capped = min(float(delay_s), self._CEILING_HOLD_MAX_S)
            until = self._now() + capped
            if until > slot.pacing_until:
                slot.pacing_until = until

    def _seed_adaptive_initial_limit_locked(
        self,
        slot: ComputeSlot,
        initial_limit: Optional[int],
    ) -> bool:
        """Apply a one-time catalog discovery seed to a fresh adaptive cloud slot."""
        if initial_limit is None or int(initial_limit) <= 0:
            return False
        if (
            slot.capacity_model != "adaptive"
            or slot.max_concurrent > 0
            or slot._hydrated_from_store
            or slot._model_seed_applied
            or slot.discovered_ceiling is not None
            or slot.mode != "jumpstart"
            or slot._round_completions > 0
            or slot.success_streak > 0
            or slot._last_backoff_time > 0.0
        ):
            return False
        before = slot.current_limit
        seeded = max(slot.min_limit, int(initial_limit))
        slot.current_limit = seeded
        slot._model_seed_applied = True
        if seeded != before:
            self._record_history(slot, before, seeded, "catalog_seed")
            self._wake_slot_waiters(slot)
        return True

    def seed_adaptive_initial_limit(
        self,
        node_id: str,
        initial_limit: Optional[int],
    ) -> bool:
        """Seed a fresh Auto adaptive slot's starting concurrency from a catalog hint.

        Never overrides user ceilings (``max_concurrent > 0``), hydrated store
        records, or already-running/backed-off discovery state, and never sets
        ``discovered_ceiling`` or acts as an upper cap.
        """
        if initial_limit is None or int(initial_limit) <= 0:
            return False
        with self._lock:
            slot = self._slots.get(node_id)
            if slot is None:
                return False
            return self._seed_adaptive_initial_limit_locked(slot, initial_limit)

    def configure_node_token_limits(
        self,
        node_id: str,
        *,
        max_concurrent_input_tokens: Optional[int] = None,
        input_tpm_limit: Optional[int] = None,
        max_concurrent_requests: Optional[int] = None,
        model: Optional[str] = None,
        overwrite: bool = False,
    ) -> None:
        """Set or initialize 2D input-token concurrency and 60s input-TPM limits.

        When ``model`` is supplied, token limits are stored in a per-model
        bucket on the endpoint slot so concurrent models do not overwrite each
        other's limits or TPM windows. ``max_concurrent_requests`` is treated
        solely as a one-time adaptive discovery seed, never a ceiling.
        """
        with self._lock:
            slot = self._slots.get(node_id)
            if slot is None or slot.capacity_model != "adaptive":
                return
            if max_concurrent_requests is not None:
                self._seed_adaptive_initial_limit_locked(slot, max_concurrent_requests)
            model_key = (model or "").strip()
            if model_key:
                bucket = slot._model_buckets.setdefault(model_key, _ModelTokenBucket())
                if max_concurrent_input_tokens is not None:
                    if overwrite or bucket.max_concurrent_input_tokens is None:
                        bucket.max_concurrent_input_tokens = max(1, int(max_concurrent_input_tokens))
                elif overwrite:
                    bucket.max_concurrent_input_tokens = None
                if input_tpm_limit is not None:
                    if overwrite or bucket.input_tpm_limit is None:
                        bucket.input_tpm_limit = max(1, int(input_tpm_limit))
                elif overwrite:
                    bucket.input_tpm_limit = None
            else:
                if max_concurrent_input_tokens is not None:
                    if overwrite or slot.max_concurrent_input_tokens is None:
                        slot.max_concurrent_input_tokens = max(1, int(max_concurrent_input_tokens))
                elif overwrite:
                    slot.max_concurrent_input_tokens = None
                if input_tpm_limit is not None:
                    if overwrite or slot.input_tpm_limit is None:
                        slot.input_tpm_limit = max(1, int(input_tpm_limit))
                elif overwrite:
                    slot.input_tpm_limit = None
            self._wake_slot_waiters(slot)

    @staticmethod
    def _prune_bucket_tpm_window(
        window: Deque[Tuple[float, int, int]],
        now: float,
    ) -> int:
        cutoff = now - 60.0
        while window and window[0][0] <= cutoff:
            window.popleft()
        return sum(entry[2] for entry in window)

    @classmethod
    def _prune_tpm_window(cls, slot: ComputeSlot, now: float) -> int:
        return cls._prune_bucket_tpm_window(slot._input_tpm_window, now)

    @staticmethod
    def _sync_slot_in_flight_tokens(slot: ComputeSlot) -> None:
        total = sum(slot._token_leases.values()) + sum(
            b.in_flight_input_tokens for b in slot._model_buckets.values()
        )
        slot.in_flight_input_tokens = max(0, total)

    def reconcile_input_tokens(
        self,
        token: Optional[Tuple[str, int]],
        actual_prompt_tokens: int,
    ) -> None:
        """Reconcile estimated input tokens with actual ``usage.prompt_tokens``."""
        if token is None:
            return
        node_id, stamp = token
        actual = max(0, int(actual_prompt_tokens))
        with self._lock:
            slot = self._slots.get(node_id)
            if slot is None:
                return
            model_key = slot._stamp_to_model.get(stamp, "")
            bucket = slot._model_buckets.get(model_key) if model_key else None
            if bucket is not None:
                if stamp in slot._live_tokens:
                    old_est = bucket.token_leases.get(stamp, 0)
                    bucket.token_leases[stamp] = actual
                    bucket.in_flight_input_tokens = max(
                        0, bucket.in_flight_input_tokens - old_est + actual,
                    )
                for idx, (ts, entry_stamp, _toks) in enumerate(bucket.input_tpm_window):
                    if entry_stamp == stamp:
                        bucket.input_tpm_window[idx] = (ts, entry_stamp, actual)
                        break
            else:
                if stamp in slot._live_tokens:
                    old_est = slot._token_leases.get(stamp, 0)
                    slot._token_leases[stamp] = actual
                    slot.in_flight_input_tokens = max(
                        0, slot.in_flight_input_tokens - old_est + actual,
                    )
                for idx, (ts, entry_stamp, _toks) in enumerate(slot._input_tpm_window):
                    if entry_stamp == stamp:
                        slot._input_tpm_window[idx] = (ts, entry_stamp, actual)
                        break
            self._sync_slot_in_flight_tokens(slot)
            self._wake_slot_waiters(slot)

    def _record_adaptive(
        self,
        slot: ComputeSlot,
        outcome: str,
        hint: SaturationHint | None,
        store_ops: list[tuple[Any, ...]],
    ) -> None:
        """Apply one outcome to an adaptive slot. Caller holds the lock."""
        if hint is not None and getattr(hint, "family", None):
            slot.saw_predictive_headers = True
        now = self._now()
        if outcome == OUTCOME_NEUTRAL:
            return
        if outcome == OUTCOME_RATE_LIMITED:
            self._adaptive_rate_limited(slot, now, store_ops)
        elif outcome == OUTCOME_TRANSIENT:
            self._adaptive_pause_growth(slot, now)
        else:
            self._adaptive_success(slot, hint, now, store_ops)

    def _adaptive_pause_growth(self, slot: ComputeSlot, now: float) -> None:
        """A failure that says nothing about the limit: hold growth, keep
        the limit, learn no ceiling."""
        if now >= slot._growth_paused_until:
            self._record_history(
                slot, slot.current_limit, slot.current_limit, "growth_paused",
            )
        slot._growth_paused_until = now + self._GROWTH_PAUSE_S
        slot.success_streak = 0

    def _adaptive_rate_limited(
        self,
        slot: ComputeSlot,
        now: float,
        store_ops: list[tuple[Any, ...]],
    ) -> None:
        """The provider refused a request because of a limit."""
        limit = slot.current_limit
        # The refused request still holds its lease, so it is counted.
        in_flight = max(1, slot.in_flight_requests)
        self._adaptive_pause_growth(slot, now)
        slot.mode = "congestion_avoidance"
        slot._round_completions = 0
        if now - slot._last_backoff_time <= self._DECREASE_DEBOUNCE_S:
            return
        if in_flight < limit * self._EVIDENCE_UTILIZATION:
            # With in-flight well below the limit, bring the limit down to
            # what was actually in flight (down to min_limit).
            learned = max(slot.min_limit, min(limit - 1, in_flight))
        else:
            at_rejection = min(in_flight, limit)
            learned = at_rejection - max(1, at_rejection // self._DECREASE_DIVISOR)
            learned = max(slot.min_limit, learned)
        if slot.max_concurrent > 0:
            learned = min(learned, slot.max_concurrent)
        slot.ceiling_confirmations = min(
            self._MAX_CEILING_CONFIRMATIONS,
            slot.ceiling_confirmations + 1 if slot.discovered_ceiling is not None else 1,
        )
        exp = min(slot.ceiling_confirmations - 1, self._MAX_HOLD_EXPONENT)
        hold = min(
            self._CEILING_HOLD_MAX_S,
            self._CEILING_HOLD_S * (2 ** exp),
        )
        slot.discovered_ceiling = learned
        slot.ceiling_locked_until = now + hold
        slot._last_backoff_time = now
        slot._last_recovery_time = now
        if learned < limit:
            logger.warning(
                "Scheduler: %s rate-limited with %d in flight. Limit %d -> %d "
                "(floor=%d), held %.0fs",
                slot.node_id, in_flight, limit, learned, slot.min_limit, hold,
            )
            slot.current_limit = learned
            self._record_history(slot, limit, learned, "backoff")
        self._record_history(slot, learned, learned, "edge_lock")
        store_ops.append(("save", slot.node_id))

    def _adaptive_success(
        self,
        slot: ComputeSlot,
        hint: SaturationHint | None,
        now: float,
        store_ops: list[tuple[Any, ...]],
    ) -> None:
        """A request succeeded. Grow under real demand, or converge an
        oversized limit down to demonstrated load after a full round."""
        slot._round_completions += 1
        grew = False
        if (
            now >= slot._growth_paused_until
            and slot.waiting_requests > 0
        ):
            if hint is not None and hint.score >= self._SAT_SOFT:
                if hint.score >= self._SAT_HARD and slot.mode == "jumpstart":
                    slot.mode = "congestion_avoidance"
                    self._record_history(
                        slot, slot.current_limit, slot.current_limit,
                        "saturation_hint_hard",
                    )
                slot.success_streak = 0
            else:
                slot.success_streak += 1
                if slot.success_streak >= max(1, slot.current_limit):
                    slot.success_streak = 0
                    limit = slot.current_limit
                    held = (
                        slot.discovered_ceiling is not None
                        and now < slot.ceiling_locked_until
                    )
                    target = limit + max(1, limit // self._GROWTH_DIVISOR)
                    target = min(target, math.ceil(slot.peak_in_flight * self._DEMAND_HEADROOM))
                    if slot.max_concurrent > 0:
                        target = min(target, slot.max_concurrent)
                    if held:
                        target = min(target, slot.discovered_ceiling or target)
                    if hint is not None and hint.suggested_max is not None:
                        target = min(target, hint.suggested_max)
                    if target > limit:
                        reason = "additive_increase"
                        if slot.discovered_ceiling is not None and not held:
                            if limit > slot.discovered_ceiling:
                                slot.discovered_ceiling = None
                                slot.ceiling_locked_until = 0.0
                                slot.ceiling_confirmations = 0
                            else:
                                reason = "demand_recovery"
                        logger.info(
                            "Scheduler: %s %s %d -> %d (peak in flight %d, waiting %d)",
                            slot.node_id, reason, limit, target,
                            slot.peak_in_flight, slot.waiting_requests,
                        )
                        slot.current_limit = target
                        slot.peak_in_flight = slot.in_flight_requests
                        slot._round_completions = 0
                        slot._last_recovery_time = now
                        self._record_history(slot, limit, target, reason)
                        store_ops.append(("save", slot.node_id))
                        self._wake_slot_waiters(slot)
                        grew = True

        converge_round = max(
            1,
            min(slot.current_limit, max(slot.peak_in_flight * 2, 20)),
        )
        if not grew and slot._round_completions >= converge_round:
            slot._round_completions = 0
            if slot.max_concurrent == 0 and slot.peak_in_flight > 0:
                demand_cap = max(
                    self._ADAPTIVE_INITIAL_LIMIT,
                    math.ceil(slot.peak_in_flight * self._DEMAND_HEADROOM),
                )
                if slot.current_limit > demand_cap:
                    before = slot.current_limit
                    slot.current_limit = max(slot.min_limit, demand_cap)
                    if slot.discovered_ceiling is not None:
                        slot.discovered_ceiling = min(
                            slot.discovered_ceiling, slot.current_limit,
                        )
                    slot.success_streak = 0
                    slot.peak_in_flight = slot.in_flight_requests
                    logger.info(
                        "Scheduler: %s demand_converge %d -> %d (peak in flight %d)",
                        slot.node_id, before, slot.current_limit,
                        slot.peak_in_flight,
                    )
                    self._record_history(
                        slot, before, slot.current_limit, "demand_converge",
                    )
                    store_ops.append(("save", slot.node_id))

    def _reseed_slot(
        self,
        slot: ComputeSlot,
        reason: str,
        store_ops: list[tuple[Any, ...]],
    ) -> None:
        """Forget what a cloud slot learned and start it as if new.

        Caller holds the lock and has already set ``max_concurrent`` and
        ``capacity_model``.
        """
        before = slot.current_limit
        slot.min_limit = self._compute_min_limit(
            slot.node_id, slot.max_concurrent, slot.capacity_model,
        )
        if slot.capacity_model == "fixed_plan":
            slot.current_limit = max(1, slot.max_concurrent)
            slot.mode = "congestion_avoidance"
        elif slot.capacity_model == "adaptive":
            slot.current_limit = self._adaptive_initial_limit(slot.max_concurrent)
            slot.mode = "jumpstart"
        else:
            slot.current_limit = 5
            slot.mode = "jumpstart"
        slot._hydrated_from_store = False
        slot._model_seed_applied = False
        slot.success_streak = 0
        slot._round_completions = 0
        slot.discovered_ceiling = None
        slot.ceiling_locked_until = 0.0
        slot.ceiling_confirmations = 0
        slot.pacing_until = 0.0
        slot.peak_in_flight = slot.in_flight_requests
        slot.saw_predictive_headers = False
        slot._growth_paused_until = 0.0
        slot._last_backoff_time = 0.0
        slot._last_recovery_time = 0.0
        slot._gate_binding_until = 0.0
        store_ops.append(("clear", slot.node_id))
        self._record_history(slot, before, slot.current_limit, reason)
        self._wake_slot_waiters(slot)
        logger.info(
            "Scheduler: %s reset (%s): limit %d -> %d",
            slot.node_id, reason, before, slot.current_limit,
        )

    def reset_learned_state(self, node_id: str, reason: str = "reset") -> bool:
        """Start a cloud node's discovery over. Returns False if unknown.

        The reset button and the settings-change paths use this. A
        fixed-plan slot goes back to its plan, an adaptive one to the
        start of discovery (under its ceiling, if it has one).
        """
        store_ops: list[tuple[Any, ...]] = []
        with self._lock:
            slot = self._slots.get(node_id)
            if slot is None or not node_id.startswith("cloud:"):
                return False
            self._reseed_slot(slot, reason, store_ops)
        self._flush_store_ops(store_ops)
        return True

    def _flush_store_ops(self, store_ops: list[tuple[Any, ...]]) -> None:
        """Run deferred ConcurrencyStore writes. Call WITHOUT the lock.

        ``("save", node_id)`` writes the slot's state as it is now, not as
        it was when the op was queued, so two flushes racing each other
        both write something current.
        """
        seen: set[tuple[Any, ...]] = set()
        for op in store_ops:
            if op in seen:
                continue
            seen.add(op)
            kind, node_id = op[0], op[1]
            try:
                if kind == "clear":
                    concurrency_store().clear(node_id, "__default__")
                    continue
                with self._lock:
                    slot = self._slots.get(node_id)
                    if slot is None:
                        continue
                    ceiling = max(1, slot.current_limit)
                    locked_until = slot.ceiling_locked_until
                    held = slot.discovered_ceiling is not None and locked_until > 0
                    algo_version = (
                        ADAPTIVE_ALGO_VERSION
                        if slot.capacity_model == "adaptive"
                        else 0
                    )
                if held:
                    concurrency_store().save_edge(
                        node_id, "__default__",
                        ceiling=ceiling,
                        locked_until=locked_until,
                        edge_observed_at=min(self._now(), locked_until),
                        algo_version=algo_version,
                    )
                else:
                    concurrency_store().save_edge(
                        node_id, "__default__",
                        ceiling=ceiling, locked_until=0.0, edge_observed_at=0.0,
                        algo_version=algo_version,
                    )
            except Exception as exc:  # pragma: no cover — best-effort
                logger.debug(
                    "concurrency_store %s failed for %s: %s", kind, node_id, exc,
                )
        store_ops.clear()

    def get_priority(self, project_id: str) -> PriorityLevel:
        """Get the priority level for a specific project."""
        return self._priority_projects.get(project_id, "none")

    @property
    def priority_project_id(self) -> Optional[str]:
        """Backward-compat: return first exclusive project, or first boosted."""
        for pid, level in self._priority_projects.items():
            if level == "exclusive":
                return pid
        for pid, level in self._priority_projects.items():
            if level == "boost":
                return pid
        return None

    @property
    def priority_level(self) -> PriorityLevel:
        """Backward-compat: return the highest priority level currently set."""
        if any(l == "exclusive" for l in self._priority_projects.values()):
            return "exclusive"
        if any(l == "boost" for l in self._priority_projects.values()):
            return "boost"
        return "none"

    @property
    def priority_projects(self) -> Dict[str, PriorityLevel]:
        """Return a snapshot of all priority projects."""
        return dict(self._priority_projects)

    # ── Slot management ───────────────────────────────────────────

    def _get_slot(self, node_id: Optional[str] = None) -> ComputeSlot:
        """Get or create a compute slot for a node.

        A ``cloud:`` node first seen here (nobody configured it) gets its
        capacity model from its saved endpoint like any other, so no
        endpoint is left on the pre-Phase-153 AIMD by an accident of
        ordering. That is one settings read, once per unknown node.
        """
        nid = node_id or self._default_node_id
        if nid not in self._slots:
            max_c = self._default_max_concurrent
            model: str | None = None
            provider: str | None = None
            fingerprint: str | None = None
            if nid.startswith("cloud:"):
                profile, provider, fingerprint = self._profile_for_node(nid)
                model = profile.capacity_model
            self._slots[nid] = ComputeSlot(
                node_id=nid,
                max_concurrent=max_c,
                min_limit=self._compute_min_limit(nid, max_c, model),
                capacity_model=model,
                provider=provider,
                config_fingerprint=fingerprint,
            )
            self._queues[nid] = deque()
        return self._slots[nid]

    def _record_history(
        self,
        slot: ComputeSlot,
        before: int,
        after: int,
        reason: str,
    ) -> None:
        """Phase 119 Task 15: append an AIMD event to the per-slot ring buffer.

        Caller MUST hold ``self._lock``. Used by the dashboard
        "Concurrency Health" weather report (GET /compute/concurrency/history).

        ``reason`` is one of: ``demand_recovery``, ``additive_increase``,
        ``jumpstart``, ``backoff``, ``hydrate``, ``edge_lock``.
        """
        try:
            slot._history.append({
                "ts": time.time(),
                "node_id": slot.node_id,
                "before": int(before),
                "after": int(after),
                "reason": reason,
                "in_flight": int(slot.in_flight_requests),
                "mode": slot.mode,
            })
        except Exception as exc:  # pragma: no cover — telemetry is best-effort
            logger.debug("scheduler._record_history failed: %s", exc)

    def _persist_cloud_ceiling(self, slot: ComputeSlot) -> None:
        """Phase 82: write a legacy cloud slot's limit to ConcurrencyStore.

        Only the pre-Phase-153 AIMD calls this; an adaptive slot persists
        through ``_flush_store_ops`` after the lock is released.

        No-op for local slots (their ceiling is a known VRAM constraint)
        and for a fixed-plan slot (Phase A 8: persisting a limit there
        would turn a transient 429 into a restart-surviving lock that
        overrides the user's plan).
        """
        if not slot.node_id.startswith("cloud:"):
            return
        if slot.capacity_model == "fixed_plan":
            return
        try:
            concurrency_store().save(
                slot.node_id, "__default__", ceiling=slot.current_limit,
            )
        except Exception as exc:  # pragma: no cover — persistence is best-effort
            logger.debug(
                "concurrency_store.save failed for %s: %s",
                slot.node_id, exc,
            )

    def _record_ceiling_edge(self, slot: ComputeSlot, now: float) -> None:
        """Persist a discovered ceiling with TTL after a confirmed edge.

        Pre-Phase-153 AIMD only (an adaptive slot learns ceilings in
        ``_adaptive_rate_limited`` and holds them for minutes, not a day).

        Phase 119: only called from the backoff path when ``mode`` is
        already ``congestion_avoidance`` — i.e., a real edge, not
        jumpstart exploration. Caller MUST hold ``self._lock``.

        Phase A 8: skipped for a fixed-plan slot, where the user's
        ``max_concurrent`` is authoritative.
        """
        if not slot.node_id.startswith("cloud:"):
            return
        if slot.capacity_model == "fixed_plan":
            logger.info(
                "Scheduler: %s is a fixed-plan provider; skipping edge-lock "
                "(user-picked max_concurrent=%d is authoritative)",
                slot.node_id, slot.max_concurrent,
            )
            return
        try:
            from prep.services.settings_store import settings as _settings
            ttl = float(_settings.get("concurrency_lock_ttl_s") or self._DEFAULT_LOCK_TTL_S)
        except Exception:
            ttl = self._DEFAULT_LOCK_TTL_S

        slot.discovered_ceiling = slot.current_limit
        slot.ceiling_locked_until = now + ttl
        try:
            concurrency_store().save_edge(
                slot.node_id, "__default__",
                ceiling=slot.current_limit,
                locked_until=slot.ceiling_locked_until,
                edge_observed_at=now,
            )
        except Exception as exc:  # pragma: no cover — best-effort
            logger.debug(
                "concurrency_store.save_edge failed for %s: %s",
                slot.node_id, exc,
            )

    def _compute_min_limit(
        self,
        node_id: str,
        max_concurrent: int,
        capacity_model: str | None = None,
    ) -> int:
        """F-28: per-node floor for decreases.

        Cloud nodes get a floor of 3 (or max_concurrent if smaller) so
        a single slow LLM call cannot collapse the swarm budget below
        the SwarmOrchestrator min_workers threshold and force fallback
        to non-swarm execution.  Local nodes stay at 1 since they are
        often single-GPU and can legitimately need to serialize.

        An adaptive slot on Auto (``max_concurrent == 0``) has no stated
        maximum to be smaller than the floor, so its floor is the floor.
        """
        if not node_id.startswith("cloud:"):
            return 1
        if capacity_model == "adaptive":
            return 1
        return min(self._SWARM_FLOOR, max(1, max_concurrent))

    # F-28: idle recovery cadence and cooldown after a backoff before
    # recovery is allowed to fire.
    _IDLE_RECOVERY_INTERVAL_S = 30.0
    _BACKOFF_COOLDOWN_S = 30.0
    # Phase 119 demand window: when acquire_request observes the gate
    # binding, the next 60 s allow recovery to fire.
    _DEMAND_WINDOW_S = 60.0
    # Phase 119: how long the pre-Phase-153 AIMD locks a discovered
    # ceiling. 24 h is the project default; can be overridden via
    # settings("concurrency_lock_ttl_s"). Adaptive slots do not use it.
    _DEFAULT_LOCK_TTL_S = 24 * 3600

    def _maybe_demand_recover(self, slot: ComputeSlot) -> None:
        """Grow ``slot.current_limit`` by 1 if recent demand justifies it.

        Caller MUST hold ``self._lock``.

        Pre-Phase-153 AIMD only. An adaptive slot has one way up, a full
        round of successes with requests waiting (``_adaptive_success``),
        which is also how it recovers after a learned ceiling's hold; a
        second path keyed on a 60-second "was binding" stamp is what let
        the limit run ahead of real load.

        Phase 119 supersedes Phase 96 F-28's idle recovery: the original
        version grew on every acquire() call regardless of demand, which
        produced an unbounded random walk on cloud slots. The new
        version requires that ``acquire_request`` recently observed the
        gate as binding (``slot._gate_binding_until`` > now) before
        growing.

        Local slots cap at ``max_concurrent`` (VRAM is a real ceiling).
        Cloud slots cap at ``discovered_ceiling`` when locked.
        """
        if slot.capacity_model == "adaptive":
            return
        is_cloud = slot.node_id.startswith("cloud:")

        # Cap check — local has VRAM; cloud has the optional locked ceiling.
        if not is_cloud and slot.current_limit >= slot.max_concurrent:
            return
        if is_cloud and slot.discovered_ceiling is not None:
            if slot.current_limit >= slot.discovered_ceiling:
                return

        now = time.time()
        if now - slot._last_backoff_time < self._BACKOFF_COOLDOWN_S:
            return
        if now - slot._last_recovery_time < self._IDLE_RECOVERY_INTERVAL_S:
            return

        # Phase 119 demand gate — must have been binding within the window.
        if now >= slot._gate_binding_until:
            return

        if is_cloud:
            new_limit = slot.current_limit + 1
            if slot.discovered_ceiling is not None:
                new_limit = min(new_limit, slot.discovered_ceiling)
        else:
            new_limit = min(slot.max_concurrent, slot.current_limit + 1)

        if new_limit > slot.current_limit:
            logger.info(
                "Scheduler: Node %s demand-gated recovery %d -> %d "
                "(max=%d, floor=%d, ceiling=%s)",
                slot.node_id, slot.current_limit, new_limit,
                slot.max_concurrent, slot.min_limit,
                slot.discovered_ceiling,
            )
            before_recover = slot.current_limit
            slot.current_limit = new_limit
            slot._last_recovery_time = now
            self._persist_cloud_ceiling(slot)
            self._record_history(slot, before_recover, new_limit, "demand_recovery")
            self._wake_slot_waiters(slot)

    # ── Per-request gate (Phase 82 follow-up) ─────────────────────

    def _slot_condition(self, slot: ComputeSlot) -> threading.Condition:
        """Lazily attach a Condition to the slot, reusing the scheduler's lock.

        Caller MUST hold ``self._lock``. The Condition wraps ``self._lock``
        (which is an RLock) so ``wait()`` releases the scheduler lock while
        suspended, and reacquires it on wake. Reusing the scheduler lock
        keeps ``current_limit`` reads consistent across waiters.
        """
        if slot._cond is None:
            slot._cond = threading.Condition(self._lock)
        return slot._cond

    def _wake_slot_waiters(self, slot: ComputeSlot) -> None:
        """Notify every thread blocked on slot's per-request gate.

        Call this after ``current_limit`` grows (idle recovery, AIMD
        additive increase, jumpstart doubling) so waiters re-check the
        predicate instead of sleeping until their 120s timeout.
        Caller MUST hold ``self._lock``.
        """
        if slot._cond is not None:
            slot._cond.notify_all()

    # How often a gate waiter that can be aborted re-checks its abort.
    _GATE_ABORT_POLL_S = 0.5

    def acquire_request(
        self,
        node_id: str,
        timeout: float | None = 120.0,
        *,
        abort: Callable[[], bool] | None = None,
        estimated_input_tokens: int = 0,
        model: Optional[str] = None,
    ) -> Optional[Tuple[str, int]]:
        """Acquire one in-flight request slot on ``node_id``.

        Blocks up to ``timeout`` seconds (``None``: as long as it takes)
        waiting for ``in_flight_requests < dynamic_capacity`` and, on adaptive
        slots with token limits configured (per-model when ``model`` is
        configured, else slot-level), ``in_flight_input_tokens`` and 60-second
        ``input_tpm_limit``. Returns an opaque token ``(node_id, stamp)`` that
        must be passed to ``release_request``.

        Returns ``None`` on timeout, if the node doesn't exist or has been
        retired, or when ``abort`` (checked while waiting) returns True.
        """
        est = max(0, int(estimated_input_tokens))
        model_key = (model or "").strip()
        deadline = (
            None if timeout is None else time.monotonic() + max(0.0, timeout)
        )
        with self._lock:
            slot = self._slots.get(node_id)
            if slot is None or slot.retired:
                return None
            if abort is not None and abort():
                return None
            cond = self._slot_condition(slot)

            def _bucket() -> Optional[_ModelTokenBucket]:
                if model_key and model_key in slot._model_buckets:
                    return slot._model_buckets[model_key]
                return None

            def _is_paced() -> bool:
                return (
                    slot.capacity_model == "adaptive"
                    and self._now() < slot.pacing_until
                )

            def _token_conc_blocked() -> bool:
                if slot.capacity_model != "adaptive" or est <= 0:
                    return False
                bucket = _bucket()
                if bucket is not None:
                    return (
                        bucket.max_concurrent_input_tokens is not None
                        and len(bucket.token_leases) > 0
                        and (bucket.in_flight_input_tokens + est) > bucket.max_concurrent_input_tokens
                    )
                return (
                    slot.max_concurrent_input_tokens is not None
                    and slot.in_flight_requests > 0
                    and (slot.in_flight_input_tokens + est) > slot.max_concurrent_input_tokens
                )

            def _active_tpm_window() -> Optional[Deque[Tuple[float, int, int]]]:
                bucket = _bucket()
                return bucket.input_tpm_window if bucket is not None else slot._input_tpm_window

            def _tpm_blocked() -> bool:
                if slot.capacity_model != "adaptive" or est <= 0:
                    return False
                bucket = _bucket()
                if bucket is not None:
                    if bucket.input_tpm_limit is None:
                        return False
                    used = self._prune_bucket_tpm_window(bucket.input_tpm_window, self._now())
                    return used > 0 and (used + est) > bucket.input_tpm_limit
                if slot.input_tpm_limit is None:
                    return False
                used = self._prune_tpm_window(slot, self._now())
                return used > 0 and (used + est) > slot.input_tpm_limit

            def _blocked() -> bool:
                return (
                    slot.in_flight_requests >= slot.dynamic_capacity
                    or _is_paced()
                    or _token_conc_blocked()
                    or _tpm_blocked()
                )

            if _blocked():
                capacity_blocked = slot.in_flight_requests >= slot.dynamic_capacity
                if capacity_blocked:
                    # Phase 119: stamp gate-binding observations so the legacy
                    # demand-gated recovery can fire later.
                    slot._gate_binding_until = time.time() + self._DEMAND_WINDOW_S
                    # Phase 153: this request is demand the limit is holding
                    # back, for as long as it waits and no longer.
                    slot.waiting_requests += 1
                try:
                    while _blocked():
                        if slot.retired:
                            return None
                        if abort is not None and abort():
                            return None
                        if not capacity_blocked and slot.in_flight_requests >= slot.dynamic_capacity:
                            capacity_blocked = True
                            slot._gate_binding_until = time.time() + self._DEMAND_WINDOW_S
                            slot.waiting_requests += 1
                        wait_s: float | None = None
                        if deadline is not None:
                            wait_s = deadline - time.monotonic()
                            if wait_s <= 0:
                                return None
                        if _is_paced():
                            pace_rem = max(0.001, slot.pacing_until - self._now())
                            wait_s = pace_rem if wait_s is None else min(wait_s, pace_rem)
                        tpm_win = _active_tpm_window()
                        if _tpm_blocked() and tpm_win:
                            tpm_rem = max(0.001, (tpm_win[0][0] + 60.0) - self._now())
                            wait_s = tpm_rem if wait_s is None else min(wait_s, tpm_rem)
                        if abort is not None:
                            wait_s = (
                                self._GATE_ABORT_POLL_S if wait_s is None
                                else min(wait_s, self._GATE_ABORT_POLL_S)
                            )
                        cond.wait(timeout=wait_s)
                    if slot.retired:
                        return None
                    # A waiter woken by a release takes the lease only if
                    # it was not told to stop while it waited.
                    if abort is not None and abort():
                        return None
                finally:
                    if capacity_blocked:
                        slot.waiting_requests -= 1

            now = self._now()
            slot.in_flight_requests += 1
            if slot.in_flight_requests > slot.peak_in_flight:
                slot.peak_in_flight = slot.in_flight_requests
            slot._request_stamp_seq += 1
            stamp = slot._request_stamp_seq
            slot._live_tokens.add(stamp)
            bucket = _bucket()
            if bucket is not None:
                slot._stamp_to_model[stamp] = model_key
                slot._last_active_model = model_key
                bucket.token_leases[stamp] = est
                bucket.in_flight_input_tokens += est
                if est > 0 and slot.capacity_model == "adaptive" and bucket.input_tpm_limit is not None:
                    self._prune_bucket_tpm_window(bucket.input_tpm_window, now)
                    bucket.input_tpm_window.append((now, stamp, est))
            else:
                slot._stamp_to_model[stamp] = ""
                slot._token_leases[stamp] = est
                if est > 0 and slot.capacity_model == "adaptive" and slot.input_tpm_limit is not None:
                    self._prune_tpm_window(slot, now)
                    slot._input_tpm_window.append((now, stamp, est))
            self._sync_slot_in_flight_tokens(slot)
            return (node_id, stamp)

    def release_request(
        self,
        token: Optional[Tuple[str, int]],
        *,
        refund_tpm: bool = False,
    ) -> None:
        """Release a previously-acquired request slot.

        Safe to call with ``None`` (no-op) or a stale token (no-op — won't
        drive ``in_flight_requests`` negative or wake extra waiters).
        When ``refund_tpm`` is True (on an HTTP 429 retry before re-acquiring),
        the rejected attempt's entry is removed from the active TPM window so
        rate-limit retries do not double-charge TPM.
        """
        if token is None:
            return
        node_id, stamp = token
        with self._lock:
            slot = self._slots.get(node_id)
            if slot is None:
                return
            if stamp not in slot._live_tokens:
                return
            slot._live_tokens.discard(stamp)
            model_key = slot._stamp_to_model.pop(stamp, "")
            bucket = slot._model_buckets.get(model_key) if model_key else None
            if bucket is not None:
                reserved = bucket.token_leases.pop(stamp, 0)
                bucket.in_flight_input_tokens = max(0, bucket.in_flight_input_tokens - reserved)
                if refund_tpm and bucket.input_tpm_window:
                    for idx, entry in enumerate(bucket.input_tpm_window):
                        if entry[1] == stamp:
                            del bucket.input_tpm_window[idx]
                            break
            else:
                slot._token_leases.pop(stamp, 0)
                if refund_tpm and slot._input_tpm_window:
                    for idx, entry in enumerate(slot._input_tpm_window):
                        if entry[1] == stamp:
                            del slot._input_tpm_window[idx]
                            break
            self._sync_slot_in_flight_tokens(slot)
            if slot.in_flight_requests > 0:
                slot.in_flight_requests -= 1
            cond = self._slot_condition(slot)
            cond.notify_all()
            self._drop_if_retired_and_idle(slot)

    @contextmanager
    def acquire_request_ctx(
        self,
        node_id: str,
        timeout: float | None = 120.0,
        *,
        abort: Callable[[], bool] | None = None,
        estimated_input_tokens: int = 0,
        model: Optional[str] = None,
    ):
        """Context-manager wrapper around acquire_request / release_request.

        Yields the token (or ``None`` on timeout). Always releases, even
        on exception.
        """
        token = self.acquire_request(
            node_id,
            timeout=timeout,
            abort=abort,
            estimated_input_tokens=estimated_input_tokens,
            model=model,
        )
        try:
            yield token
        finally:
            self.release_request(token)

    def _get_queue(self, node_id: Optional[str] = None) -> Deque[QueueEntry]:
        """Get or create a queue for a node."""
        nid = node_id or self._default_node_id
        if nid not in self._queues:
            self._queues[nid] = deque()
        return self._queues[nid]

    def dequeue_next(self, node_id: Optional[str] = None) -> Optional[QueueEntry]:
        """Pop the highest-priority next queue entry for ``node_id``.

        Phase 127: boost-weighted FIFO.  Boost projects skip ahead of
        normal projects.  Within a tier, FIFO order is preserved by
        ``enqueued_at``.  Exclusive doesn't sort separately because
        exclusive projects rarely enter the queue (they hold the slot
        directly), but if one does, it's treated as the same tier as
        boost for ordering purposes.

        Skips entries whose project is currently blocked by an open
        swarm window — those wait until the window closes.  This
        preserves the Phase 91 swarm-gate semantics that release()
        previously enforced inline.
        """
        with self._lock:
            return self._dequeue_next_locked(node_id)

    def _dequeue_next_locked(self, node_id: Optional[str] = None) -> Optional[QueueEntry]:
        """Internal: caller must hold self._lock.

        Same behavior as dequeue_next but without re-acquiring the lock.
        Used from release() which already holds the lock.
        """
        queue = self._queues.get(node_id) if node_id else self._get_queue()
        if not queue:
            return None
        # Build candidate list excluding swarm-blocked projects.
        # Iterate by index so we can `del queue[idx]` in place.
        candidates: List[Tuple[int, QueueEntry, str]] = []
        for i, e in enumerate(queue):
            if node_id and self._is_blocked_by_swarm(e.project_id, node_id):
                continue  # swarm-gate blocks this candidate
            if self.hold_refusal(e.project_id, (node_id or self._default_node_id,)):
                continue  # Keep held entries for a later eligible release.
            level = self._priority_projects.get(e.project_id, "none")
            candidates.append((i, e, level))
        if not candidates:
            return None
        # Pick the highest-priority candidate.  Boost+exclusive tier
        # beats normal; FIFO within a tier.
        best_idx, best_entry, best_level = candidates[0]
        for i, e, level in candidates[1:]:
            best_is_boost = best_level in ("boost", "exclusive")
            e_is_boost = level in ("boost", "exclusive")
            if e_is_boost and not best_is_boost:
                best_idx, best_entry, best_level = i, e, level
            elif e_is_boost == best_is_boost and e.enqueued_at < best_entry.enqueued_at:
                best_idx, best_entry, best_level = i, e, level
        del queue[best_idx]
        return best_entry

    def _get_max_dynamic_capacity(self) -> int:
        """Return the highest dynamic_capacity across all LLM nodes.

        Used by is_swarm_active_for_stage() for the low-resource check.
        """
        with self._lock:
            best = 0
            for nid, slot in self._slots.items():
                if nid == self._EMBEDDING_NODE_ID:
                    continue
                if slot.dynamic_capacity > best:
                    best = slot.dynamic_capacity
            return best

    def _needs_slot(self, stage: StageId) -> bool:
        """Check if a stage needs a compute slot."""
        queue_type = STAGE_QUEUE_TYPE.get(stage, QueueType.LLM)
        if queue_type == QueueType.RUST:
            return False
        # Embedding stages always need the embedding slot.
        # If OllamaEmbedder is active, they ALSO need an LLM slot
        # (handled by _resolve_node_for_stage).
        return True  # LLM or EMBEDDING

    def _resolve_node_for_stage(
        self, stage: StageId, node_id: Optional[str] = None,
    ) -> str:
        """Determine the correct compute node for a stage.

        Embedding stages use the dedicated ``__embedding__`` node.
        LLM/Rust stages use the caller-supplied or default node.
        """
        queue_type = STAGE_QUEUE_TYPE.get(stage, QueueType.LLM)
        if queue_type == QueueType.EMBEDDING and not self._embedding_uses_llm:
            return self._EMBEDDING_NODE_ID
        return node_id or self._default_node_id

    # ── Phase 91: Swarm Window Lifecycle ─────────────────────────

    def open_swarm_window(
        self,
        project_id: str,
        stage: "StageId",
        node_id: Optional[str] = None,
        *,
        endpoint_set: Optional[Set[str]] = None,
    ) -> bool:
        """Open an exclusive swarm window for a project's stage.

        Blocks all OTHER projects from acquiring new slots on the same
        node. Already-running stages on other projects continue until
        they finish naturally (drain) or hit the drain timeout.

        Phase 127: ``endpoint_set`` (optional) names every endpoint the
        swarm will hit (e.g. coordinator on OpenRouter + workers on
        Ollama Cloud).  Holds are stamped on drain targets only for
        endpoints in the set.  Projects on disjoint endpoints proceed
        normally.  When omitted, the set defaults to ``{resolved}`` for
        backward compatibility with single-endpoint callers.

        Returns True if the window was opened, False if a swarm
        window is already open.
        """
        resolved = self._resolve_node_for_stage(stage, node_id)
        # Phase 127: endpoint set defaults to just the resolved node
        # for backward compat.  Multi-endpoint swarms pass the full set.
        eps: Set[str] = set(endpoint_set) if endpoint_set else {resolved}
        with self._lock:
            # Already open
            if self._swarm_window is not None:
                logger.warning(
                    "Scheduler: swarm window already open for %s, rejecting %s",
                    self._swarm_window["project_id"], project_id,
                )
                return False

            # Phase 127: identify drain targets per-endpoint and stamp
            # soft-holds on each (pid, ep) pair so workers stop
            # dispatching new LLM calls and let in-flight finish
            # naturally.  Cleared on close_swarm_window via
            # _clear_holds_set_by_with_reason(owner, "swarm").
            drain_targets: Dict[str, float] = {}
            now = time.time()
            for ep in eps:
                slot = self._get_slot(ep)
                for pid in slot.active_stages:
                    if pid == project_id:
                        continue
                    drain_targets[pid] = now
                    self._holds[HoldKey(project_id=pid, endpoint_id=ep)] = HoldEntry(
                        reason="swarm",
                        set_by_project=project_id,
                    )

            self._swarm_window = {
                "project_id": project_id,
                "stage": stage,
                "node_id": resolved,
                "endpoint_set": eps,
                "started_at": now,
                "drain_targets": drain_targets,
            }
            logger.info(
                "Scheduler: ⚡ swarm window OPENED for %s/%s on %s "
                "(eps=%s, %d drain targets: %s)",
                project_id, stage.value if hasattr(stage, 'value') else stage,
                resolved, sorted(eps), len(drain_targets),
                ", ".join(drain_targets.keys()) or "none",
            )
        # C2 fix: Broadcast outside lock so other projects learn their budget dropped
        for ep in eps:
            self._broadcast_capacity_change(ep, "swarm_start")
        return True

    def close_swarm_window(self) -> None:
        """Close the active swarm window."""
        with self._lock:
            if self._swarm_window is None:
                return
            window = self._swarm_window
            self._swarm_window = None
            # Phase 127: clear all holds this swarm set on drain targets.
            # The (set_by_project, reason="swarm") filter clears all
            # endpoint stamps the owner placed, regardless of which
            # endpoints were in endpoint_set — no per-ep iteration needed.
            owner = window.get("project_id") if window else None
            if owner:
                self._clear_holds_set_by_with_reason(owner, "swarm")
            logger.info(
                "Scheduler: ⚡ swarm window CLOSED for %s/%s",
                window["project_id"],
                window["stage"].value if hasattr(window["stage"], 'value') else window["stage"],
            )
        # Broadcast outside lock to avoid deadlock with listener callbacks.
        # Phase 127: broadcast across every endpoint the window held so
        # capacity listeners on each one re-evaluate.
        eps_for_broadcast = window.get("endpoint_set") or {window["node_id"]}
        for ep in eps_for_broadcast:
            self._broadcast_capacity_change(ep, "swarm_end")

    def is_swarm_window_active(self) -> bool:
        """Check if a swarm window is currently open."""
        return self._swarm_window is not None

    def is_my_swarm_window(
        self,
        project_id: str,
        stage: Any = None,
    ) -> bool:
        """Return True iff the active swarm window is owned by
        ``(project_id, stage)``.

        Phase 136 Part 13: gate for stage workers to consult BEFORE
        launching a SwarmOrchestrator.  When the scheduler's single
        window is held by a *different* (project, stage), the would-be
        swarmer must fall back to non-swarm dispatch — otherwise two
        SwarmOrchestrators race for the same endpoint, defeating the
        capacity reservation that swarm was designed to provide.

        ``stage`` may be a ``StageId`` enum value or the raw string;
        ``None`` matches any stage for the given project."""
        with self._lock:
            window = self._swarm_window
            if window is None:
                return False
            if window.get("project_id") != project_id:
                return False
            if stage is None:
                return True
            stage_str = stage.value if hasattr(stage, "value") else str(stage)
            window_stage = window.get("stage")
            window_stage_str = (
                window_stage.value if hasattr(window_stage, "value") else str(window_stage)
            )
            return stage_str == window_stage_str

    def get_swarm_window(self) -> Optional[Dict[str, Any]]:
        """Return a snapshot of the current swarm window state, or None.

        Returns a shallow copy to prevent callers from mutating internal state.
        """
        with self._lock:
            w = self._swarm_window
            if w is None:
                return None
            snapshot: Dict[str, Any] = {
                **w,
                "drain_targets": dict(w.get("drain_targets", {})),
            }
            # Phase 127: defensively copy endpoint_set so callers can't
            # mutate the live window state.
            if "endpoint_set" in snapshot:
                snapshot["endpoint_set"] = set(snapshot["endpoint_set"])
            return snapshot

    def check_drain_timeouts(self) -> List[str]:
        """Check if any drain targets have exceeded the timeout.

        Returns list of project_ids that should be force-cancelled.
        Called periodically by the orchestrator.
        """
        with self._lock:
            if self._swarm_window is None:
                return []
            now = time.time()
            timed_out: List[str] = []
            drain_targets = self._swarm_window.get("drain_targets", {})
            for pid, started_at in list(drain_targets.items()):
                if now - started_at > self._drain_timeout_seconds:
                    timed_out.append(pid)
                    # Remove from drain targets so we don't re-report
                    del drain_targets[pid]
            if timed_out:
                logger.warning(
                    "Scheduler: drain timeout — %d project(s) exceeded %ds: %s",
                    len(timed_out), self._drain_timeout_seconds,
                    ", ".join(timed_out),
                )
            return timed_out

    def _is_blocked_by_swarm(self, project_id: str, node_id: str) -> bool:
        """Check if a project is blocked from acquiring by an active swarm window.

        Callers must hold ``self._lock``. Captures the window reference
        defensively to avoid TOCTOU races if called without the lock.

        Phase 127 T3.2: consults ``endpoint_set`` so multi-endpoint swarms
        (coord on OpenRouter + workers on Ollama Cloud) block new
        acquisitions on every endpoint they use.  Falls back to
        ``{window["node_id"]}`` when the field is missing for backward
        compatibility with legacy single-endpoint windows.
        """
        window = self._swarm_window
        if window is None:
            return False
        if window["project_id"] == project_id:
            return False
        eps = window.get("endpoint_set") or {window["node_id"]}
        return node_id in eps

    # ── Phase 91: Capacity Change Event Bus ──────────────────────

    def on_capacity_change(
        self,
        project_id: str,
        node_id: str,
        callback: Callable[[int], None],
    ) -> Callable[[], None]:
        """Register a listener for capacity changes on a node.

        The callback receives the new worker budget (int) whenever
        resource allocation changes (swarm, exclusive, AIMD, etc.).

        Returns a cleanup function that unregisters the listener.
        """
        key = f"{project_id}:{node_id}"
        with self._lock:
            self._capacity_listeners[key] = callback
        logger.debug("Scheduler: capacity listener registered for %s", key)

        def cleanup():
            with self._lock:
                self._capacity_listeners.pop(key, None)

        return cleanup

    def _broadcast_capacity_change(self, node_id: str, reason: str) -> None:
        """Notify all listeners on a node that their budget may have changed.

        Debounced: won't fire more than once per second per node.
        Callbacks are collected under the lock but invoked OUTSIDE it
        to prevent deadlocks if a callback re-enters the scheduler.
        """
        now = time.time()
        # I4: Per-node debounce instead of global
        last = self._last_broadcast_times.get(node_id, 0.0)
        if now - last < 1.0:
            return
        self._last_broadcast_times[node_id] = now

        # Collect (key, callback, budget) under lock
        to_notify: List[Tuple[str, Callable[[int], None], int]] = []
        with self._lock:
            slot = self._get_slot(node_id)
            for pid in list(slot.active_stages.keys()):
                key = f"{pid}:{node_id}"
                cb = self._capacity_listeners.get(key)
                if cb:
                    budget = self._weighted_share(slot, pid)
                    to_notify.append((key, cb, budget))

        # Invoke outside lock (C1 fix: prevents deadlock)
        for key, cb, budget in to_notify:
            try:
                cb(budget)
            except Exception:
                logger.debug(
                    "Scheduler: capacity listener error for %s",
                    key, exc_info=True,
                )

        logger.info(
            "Scheduler: capacity broadcast on %s (reason=%s, %d listeners)",
            node_id, reason, len(to_notify),
        )

    # ── Public API ────────────────────────────────────────────────

    def can_start(
        self,
        project_id: str,
        stage: StageId,
        node_id: Optional[str] = None,
    ) -> bool:
        """Check if a stage can start given current compute load.

        Returns True if:
          - Stage doesn't need a slot (Rust)
          - The compute node has available capacity
          - No exclusive project is occupying the node (unless we ARE
            the exclusive project)
        """
        if not self._needs_slot(stage):
            return True
        resolved = self._resolve_node_for_stage(stage, node_id)
        if self.hold_refusal(project_id, (resolved,)) is not None:
            return False
        with self._lock:
            slot = self._get_slot(resolved)
            if not slot.has_capacity:
                return False
            # Phase 91: Swarm gate (highest priority)
            if self._is_blocked_by_swarm(project_id, resolved):
                return False
            # Exclusive gate: if another project holds exclusive priority
            # and is active on this node, queue us instead of starting.
            for exc_pid, exc_level in self._priority_projects.items():
                if (
                    exc_level == "exclusive"
                    and exc_pid != project_id
                    and exc_pid in slot.active_stages
                ):
                    return False
            return True

    def acquire(
        self,
        project_id: str,
        stage: StageId,
        node_id: Optional[str] = None,
    ) -> bool:
        """Acquire a compute slot for a stage.

        Returns True if the slot was acquired. False if the node is full
        or a swarm window / exclusive-priority project is blocking.
        Caller should enqueue the pipeline if this returns False.

        Phase 91: Tier hierarchy — Swarm > Exclusive > Boost > Normal.
        """
        if not self._needs_slot(stage):
            return True  # No slot needed
        resolved = self._resolve_node_for_stage(stage, node_id)
        with self._lock:
            if self.hold_refusal(project_id, (resolved,)) is not None:
                return False
            slot = self._get_slot(resolved)
            # Phase 119: demand-gated recovery — if no backoff has fired
            # in the last 30s, the recovery interval has elapsed, AND
            # acquire_request recently observed the gate as binding,
            # grow current_limit by 1.  This piggybacks on natural
            # pipeline activity instead of needing a separate ticker
            # thread, and avoids the unbounded random walk that the
            # F-28 idle-recovery version produced on cloud slots.
            self._maybe_demand_recover(slot)
            # Phase 91: Swarm gate (highest priority) — blocks all other
            # projects from acquiring on the swarm node.
            if self._is_blocked_by_swarm(project_id, resolved):
                # Phase 136 Part 13 Gap #2: stamp a soft-hold so any
                # in-flight worker for this project also pauses its
                # LLM dispatches.  Pre-Phase-136 the swarm window only
                # held projects that were active at OPEN time (a
                # snapshot of `slot.active_stages`).  A project that
                # arrived AFTER the window opened got `acquire` → False
                # at the stage level but its in-flight workers (and
                # any worker that goes through `acquire_request`
                # without a stage-level check) could still dispatch
                # against the held endpoint.  Stamping the hold here
                # ensures arrival is symmetric with the open-time
                # snapshot.
                owner = self._swarm_window.get("project_id") if self._swarm_window else None
                if owner and owner != project_id:
                    self._holds[
                        HoldKey(project_id=project_id, endpoint_id=resolved)
                    ] = HoldEntry(reason="swarm", set_by_project=owner)
                return False
            # Exclusive gate: if another project holds exclusive priority
            # and is active on this node, block.
            for exc_pid, exc_level in self._priority_projects.items():
                if (
                    exc_level == "exclusive"
                    and exc_pid != project_id
                    and exc_pid in slot.active_stages
                ):
                    return False
            ok = slot.acquire(project_id, stage.value)
            if ok:
                logger.info(
                    "Scheduler: %s acquired slot on %s for %s (%d/%d dynamic cap)",
                    project_id, slot.node_id, stage.value,
                    slot.current_load, slot.dynamic_capacity,
                )
            return ok

    def release(
        self,
        project_id: str,
        stage: StageId,
        node_id: Optional[str] = None,
    ) -> Optional[QueueEntry]:
        """Release a compute slot and return the next queued entry (if any).

        Returns a QueueEntry if there's a waiting pipeline that should be
        resumed, or None if the queue is empty.
        """
        if not self._needs_slot(stage):
            return None  # Nothing to release
        resolved = self._resolve_node_for_stage(stage, node_id)
        _close_swarm = False
        with self._lock:
            slot = self._get_slot(resolved)
            # Phase 89: Pass stage value so ComputeSlot.release() can verify
            # the stored stage matches. Prevents releasing a newer stage's
            # lock after a same-node advance overwrote active_stages.
            released = slot.release(project_id, expected_stage=stage.value)
            if released:
                logger.info(
                    "Scheduler: %s released slot on %s for %s (%d/%d dynamic cap)",
                    project_id, slot.node_id, stage.value,
                    slot.current_load, slot.dynamic_capacity,
                )
                # Phase 91: If the swarm window owner is releasing, close
                # the window.  This broadcasts capacity changes to other
                # waiting projects (Phase 127 removed the cooldown — queue
                # ordering handles anti-thrash now).
                _close_swarm = False
                if self._swarm_window and self._swarm_window["project_id"] == project_id:
                    _close_swarm = True
                # Remove from swarm drain targets if present
                elif self._swarm_window and project_id in self._swarm_window.get("drain_targets", {}):
                    del self._swarm_window["drain_targets"][project_id]
                    logger.info(
                        "Scheduler: %s drained naturally (swarm window for %s)",
                        project_id, self._swarm_window["project_id"],
                    )
                # Phase 91: Unregister capacity listener
                key = f"{project_id}:{resolved}"
                self._capacity_listeners.pop(key, None)

            # Check if there's a queued pipeline waiting for this node.
            # Phase 127: route through boost-weighted FIFO so priority
            # is honored and the swarm-gate is applied uniformly.  The
            # _locked variant is used because we already hold self._lock.
            result: Optional[QueueEntry] = None
            if slot.has_capacity:
                result = self._dequeue_next_locked(resolved)
                if result is not None:
                    logger.info(
                        "Scheduler: dequeued %s for %s (boost-weighted FIFO, waited %.1fs)",
                        result.project_id, result.stage.value,
                        time.time() - result.enqueued_at,
                    )
            self._drop_if_retired_and_idle(slot)

        # Phase 91: Close swarm window outside lock (triggers broadcast)
        if _close_swarm:
            self.close_swarm_window()
        return result

    def enqueue(
        self,
        project_id: str,
        stage: StageId,
        node_id: Optional[str] = None,
    ) -> None:
        """Add a pipeline to the wait queue for a compute node."""
        resolved = self._resolve_node_for_stage(stage, node_id)
        with self._lock:
            queue = self._get_queue(resolved)
            # Don't double-enqueue the same project+stage combination.
            # Previous check only compared project_id, which silently
            # dropped a second stage for the same project and allowed
            # duplicate entries when the same stage was enqueued twice.
            for entry in queue:
                if entry.project_id == project_id and entry.stage == stage:
                    logger.debug(
                        "Scheduler: %s/%s already queued on %s",
                        project_id, stage.value, resolved,
                    )
                    return
            entry = QueueEntry(project_id=project_id, stage=stage)
            # Priority projects (boost or exclusive) go to front of queue
            project_priority = self._priority_projects.get(project_id)
            if project_priority and project_priority != "none":
                queue.appendleft(entry)
                logger.info(
                    "Scheduler: ⭐ %s (%s) priority-queued on %s for %s (position 1)",
                    project_id, project_priority,
                    resolved, stage.value,
                )
            else:
                queue.append(entry)
                logger.info(
                    "Scheduler: %s queued on %s for %s (position %d)",
                    project_id, resolved,
                    stage.value, len(queue),
                )

    def release_queued_stage(self, project_id: str, stage: StageId, node_id: Optional[str] = None) -> bool:
        """Remove only this run's queue entry after an explicit unblocked resume."""
        resolved = self._resolve_node_for_stage(stage, node_id)
        with self._lock:
            queue = self._get_queue(resolved)
            for index, entry in enumerate(queue):
                if entry.project_id == project_id and entry.stage == stage:
                    del queue[index]
                    return True
        return False

    def cancel(self, project_id: str) -> None:
        """Remove a project from all queues (e.g., user cancelled the pipeline)."""
        with self._lock:
            for node_id, queue in self._queues.items():
                before = len(queue)
                self._queues[node_id] = deque(
                    e for e in queue if e.project_id != project_id
                )
                if len(self._queues[node_id]) < before:
                    logger.info("Scheduler: cancelled %s from queue %s", project_id, node_id)
            # Also release any held slots
            for slot in self._slots.values():
                slot.release(project_id)

    def clean_locks(self, project_id: Optional[str] = None) -> None:
        """Forcefully purge active tasks to self-heal from ghost locks."""
        with self._lock:
            for nid, slot in self._slots.items():
                if project_id:
                    if project_id in slot.active_stages:
                        logger.warning("Scheduler: forcefully clearing ghost lock %s from node %s", project_id, nid)
                        slot.active_stages.pop(project_id)
                else:
                    if slot.active_stages:
                        logger.warning("Scheduler: forcefully clearing ALL ghost locks from node %s", nid)
                        slot.active_stages.clear()
            # Phase 91: Clear stale swarm window
            if self._swarm_window:
                if project_id and self._swarm_window["project_id"] == project_id:
                    logger.warning("Scheduler: clearing ghost swarm window for %s", project_id)
                    self._swarm_window = None
                elif not project_id:
                    logger.warning("Scheduler: clearing ghost swarm window (full purge)")
                    self._swarm_window = None

    def is_held_by(self, project_id: str) -> bool:
        """Check if a project currently holds any scheduler slot."""
        with self._lock:
            for slot in self._slots.values():
                if project_id in slot.active_stages:
                    return True
            return False

    # ── Node resolution (Phase 56) ─────────────────────────────────

    def resolve_node_for_model(
        self, provider: str, model: str, endpoint_id: str,
    ) -> str:
        """Determine which compute node a model runs on.

        The saved endpoint's provider profile decides. An adaptive cloud
        endpoint (OpenAI, Anthropic, OpenRouter, any public
        OpenAI-compatible host) has only ``cloud:<endpoint_id>``. Ollama
        and the local servers have both slots, and
        ``is_cloud_model_via_ollama()`` says whether this model is
        cloud-proxied (kimi, gemini) or runs on local hardware.

        A caller with no saved endpoint is classified by ``provider``
        alone, which for an OpenAI-compatible endpoint means local.
        """
        endpoint = self._find_endpoint(endpoint_id)
        profile = resolve_provider_profile(
            endpoint if endpoint is not None else {"provider": provider},
        )
        if profile.cloud_only:
            node = f"cloud:{endpoint_id}"
            logger.info(
                "Node resolution: %s/%s → %s (%s)",
                provider, model, node, profile.label,
            )
            return node

        # Ollama / LM Studio: check if this model is cloud-proxied
        try:
            from prep.core.batch_profiles import is_cloud_model_via_ollama
            if is_cloud_model_via_ollama(provider, model):
                node = f"cloud:{endpoint_id}"
                logger.info(
                    "Node resolution: %s/%s → %s (cloud-proxied via Ollama)",
                    provider, model, node,
                )
                return node
        except ImportError:
            pass

        node = f"local:{endpoint_id}"
        logger.info(
            "Node resolution: %s/%s → %s (local VRAM-constrained)",
            provider, model, node,
        )
        return node

    def _slots_for_provider(
        self, provider: str, model: str | None,
    ) -> list[tuple[str, ComputeSlot]]:
        """The slots a caller that knows only ``(provider, model)`` means.

        Caller MUST hold ``self._lock``. Used by the budget fallbacks when
        the project has not acquired a node yet and no endpoint id was
        given.

        The class comes from the provider's profile, or for Ollama from
        whether the model is cloud-proxied. Slots configured from an
        endpoint of this provider are preferred over every slot of the
        class, so an OpenRouter call is not handed a local Ollama slot's
        budget. A provider whose class depends on its URL
        (``openai-compatible``) is found by provider on either side.
        """
        key = (provider or "").strip().lower()
        is_cloud = resolve_provider_profile({"provider": key}).is_cloud
        if not is_cloud and model:
            try:
                from prep.core.batch_profiles import is_cloud_model_via_ollama
                if is_cloud_model_via_ollama(key, model):
                    is_cloud = True
            except ImportError:
                pass
        prefix = "cloud:" if is_cloud else "local:"
        live = [
            (nid, slot) for nid, slot in self._slots.items()
            if nid != self._EMBEDDING_NODE_ID and not slot.retired
        ]
        of_provider = [(nid, slot) for nid, slot in live if slot.provider == key]
        in_class = [(nid, slot) for nid, slot in of_provider if nid.startswith(prefix)]
        if in_class:
            return in_class
        if of_provider:
            return of_provider
        return [(nid, slot) for nid, slot in live if nid.startswith(prefix)]

    def _slot_for_endpoint(
        self, endpoint_id: str | None,
    ) -> ComputeSlot | None:
        """The slot of an adaptive cloud endpoint named by the caller.

        Caller MUST hold ``self._lock``; no settings are read. Returns
        None for an endpoint that is not adaptive (Ollama, a local
        server): those are found by provider, as they always were.
        """
        if not isinstance(endpoint_id, str) or not endpoint_id:
            return None
        slot = self._slots.get(f"cloud:{endpoint_id}")
        if slot is not None and slot.capacity_model == "adaptive":
            return slot
        return None

    # ── Batch concurrency budget (Phase 56B / 72B weighted) ────────

    def _weighted_share(
        self, slot: ComputeSlot, project_id: Optional[str],
    ) -> int:
        """Compute weighted fair-share budget for a project on a slot.

        Phase 72B weighted model:
          - Exclusive ⭐ gets the FULL budget — all other projects wait.
          - Boost ⭐ projects get 2× weight; normal projects get 1× weight.
          - Budget is divided proportionally, with remainders going to
            priority projects first.

        Examples (10 concurrency, 4 active):
          - 2 boost + 2 normal → weights = 2+2+1+1 = 6
            → boost: floor(10×2/6) = 3, normal: floor(10×1/6) = 1
            → total = 3+3+1+1 = 8, remainder 2 → boost gets 4+3+1+1 = 9, last 1 to normal
          - 0 boost + 4 normal → equal split: 10÷4 = 2 each, remainder 2 to first

        Examples (6 concurrency, 4 active):
          - 2 boost + 2 normal → weights = 6
            → boost: floor(6×2/6) = 2, normal: floor(6×1/6) = 1
            → total = 2+2+1+1 = 6 ✓

        Returns at least 1.
        """
        # Phase 96B: Use the full dynamic_capacity — no N-1 headroom reservation.
        # The earlier N-1 reservation for "interactive queries" was over-cautious
        # and halved concurrency in small-capacity cases (max=3 → budget=2).
        # The AIMD congestion control already handles overload via backoff, so
        # we don't need a static headroom reservation on top of it.
        full_budget = max(1, slot.dynamic_capacity)
        active_count = max(1, slot.current_load)

        proj_level = self._priority_projects.get(project_id, "none") if project_id else "none"

        # Exclusive gets everything
        if proj_level == "exclusive":
            return full_budget

        # Single project gets everything
        if active_count == 1:
            return full_budget

        # Phase 91: Low-resource guardrail — with ≤3 capacity, boost
        # weighting is meaningless (difference between 2 and 1 worker).
        # Just split equally. Exclusive still works above.
        if slot.dynamic_capacity <= 3:
            return max(1, full_budget // active_count)

        # Count how many active projects are boosted vs normal
        num_boost = 0
        num_normal = 0
        for pid in slot.active_stages:
            if self._priority_projects.get(pid, "none") in ("boost", "exclusive"):
                num_boost += 1
            else:
                num_normal += 1

        # If no boost projects, equal split
        if num_boost == 0:
            share = max(1, full_budget // active_count)
            return share

        # Weighted split: boost gets 2× weight, normal gets 1×
        total_weight = (2 * num_boost) + (1 * num_normal)
        if total_weight <= 0:
            return max(1, full_budget // active_count)

        is_boost = proj_level == "boost"
        weight = 2 if is_boost else 1
        share = max(1, (full_budget * weight) // total_weight)

        # Distribute remainder to boost projects
        allocated = (
            (full_budget * 2 // total_weight) * num_boost
            + (full_budget * 1 // total_weight) * num_normal
        )
        remainder = full_budget - allocated
        if remainder > 0 and is_boost:
            # Spread remainder across boost projects
            extra = max(0, remainder // num_boost)
            share += extra

        return max(1, share)

    def available_batch_workers(
        self, node_id: Optional[str] = None, *, project_id: Optional[str] = None,
    ) -> int:
        """How many concurrent batch API calls a project can use on a node.

        Phase 72B: Uses weighted fair-share.  Boost ⭐ projects get 2×
        the workers of non-priority projects.  Exclusive ⭐ gets the
        full budget.  Returns at least 1.
        """
        with self._lock:
            nid = node_id or self._default_node_id
            if nid not in self._slots:
                return 1
            slot = self._slots[nid]
            return self._weighted_share(slot, project_id)

    def available_batch_workers_for_provider(
        self, provider: str, model: str | None = None,
        *, project_id: Optional[str] = None,
        endpoint_id: str | None = None,
    ) -> Optional[int]:
        """Auto-discover the batch worker budget for a provider.

        **Phase 72 fix**: First checks which node the ``project_id``
        has *actually* acquired (by scanning ``active_stages``), and
        returns the budget for that exact node.  This eliminates the
        prefix-guessing path that could silently downgrade a cloud
        model to local concurrency (= 1) when the model name didn't
        match ``is_cloud_model_via_ollama()`` heuristics.

        Falls back to prefix-based discovery only when the project
        isn't found in any active slot (e.g. pipeline hasn't called
        ``acquire()`` yet).

        If ``project_id`` matches the priority ⭐ project, returns the
        full node capacity instead of the shared budget.

        This enables ``get_batch_concurrency()`` to work without
        callers explicitly passing ``node_id``.
        """
        with self._lock:
            if not self._slots:
                return None

            proj_level = self._priority_projects.get(project_id, "none") if project_id else "none"

            # ── Fast path: find the exact node this project acquired ──
            if project_id:
                for nid, slot in self._slots.items():
                    if project_id not in slot.active_stages:
                        continue
                    # Found! Use weighted share on THIS node.
                    return self._weighted_share(slot, project_id)

            # ── Known endpoint: its own slot, nobody else's ───────────
            exact = self._slot_for_endpoint(endpoint_id)
            if exact is not None:
                if proj_level == "exclusive" or exact.current_load == 0:
                    return max(1, exact.dynamic_capacity)
                return self._weighted_share(exact, project_id)

            # ── Fallback: discovery by provider ───────────────────────
            # Used when project_id is unknown or hasn't acquired yet and
            # the caller gave no endpoint.
            candidates = self._slots_for_provider(provider, model)

            # Find all matching nodes that have active work
            budget = None
            for _nid, slot in candidates:
                if proj_level == "exclusive":
                    # Phase 96B: no N-1 headroom
                    cap = max(1, slot.dynamic_capacity)
                    if budget is None or cap < budget:
                        budget = cap
                    continue
                if slot.current_load == 0:
                    continue  # No work on this node
                node_budget = self._weighted_share(slot, project_id)
                if budget is None or node_budget < budget:
                    budget = node_budget

            # If no active nodes found, check if any matching nodes exist
            # and return their full capacity (happens when pipeline
            # hasn't called acquire yet but batch is about to start)
            if budget is None:
                for _nid, slot in candidates:
                    # Phase 96B: no N-1 headroom
                    cap = max(1, slot.dynamic_capacity)
                    if budget is None or cap < budget:
                        budget = cap

            return budget

    def full_budget_for_swarm(
        self, provider: str, model: str | None = None,
        *, project_id: str | None = None,
        endpoint_id: str | None = None,
    ) -> int | None:
        """Return the FULL undivided concurrency budget for swarm stages.

        Phase 79: Swarm orchestration (coordinator → fan-out → synthesis)
        benefits from maximum parallelism.  This method bypasses the
        weighted fair-share division that ``available_batch_workers*``
        applies, returning ``slot.max_concurrent`` directly.

        The stage still occupies its scheduler slot and waits its turn
        in the queue — only the *concurrency division* is bypassed,
        not the *scheduling*.

        Falls back to the same node discovery as
        ``available_batch_workers_for_provider``.  Returns None if no
        matching node is found.

        Phase 91: Returns None if budget < 3 (min_workers gate).
        Swarm-capable stages need at least 3 workers for fan-out
        synthesis to be worthwhile. Caller should fall back to
        non-swarm sequential mode.
        """
        with self._lock:
            if not self._slots:
                return None

            # Fast path: find the exact node this project acquired
            if project_id:
                for nid, slot in self._slots.items():
                    if project_id in slot.active_stages:
                        # Phase 96B: no N-1 headroom — use full dynamic_capacity
                        budget = max(1, slot.dynamic_capacity)
                        # Phase 91: min_workers gate
                        if budget < 3:
                            logger.info(
                                "[Swarm] Budget %d < min_workers 3 for %s on %s — "
                                "falling back to non-swarm mode",
                                budget, project_id, nid,
                            )
                            return None
                        logger.info(
                            "[Swarm] Full budget for project %s on node %s: %d (bypassing fair-share)",
                            project_id, nid, budget,
                        )
                        return budget

            # Known endpoint, or failing that discovery by provider (same
            # as available_batch_workers_for_provider).
            exact = self._slot_for_endpoint(endpoint_id)
            candidates = (
                [(exact.node_id, exact)] if exact is not None
                else self._slots_for_provider(provider, model)
            )
            for nid, slot in candidates:
                # Phase 96B: no N-1 headroom
                budget = max(1, slot.dynamic_capacity)
                # Phase 91: min_workers gate
                if budget < 3:
                    logger.info(
                        "[Swarm] Budget %d < min_workers 3 for %s on %s — "
                        "falling back to non-swarm mode",
                        budget, provider, nid,
                    )
                    return None
                logger.info(
                    "[Swarm] Full budget for %s on node %s: %d",
                    provider, nid, budget,
                )
                return budget

            return None

    def max_llm_budget(self) -> int:
        """Max ``dynamic_capacity`` across non-embedding LLM slots.

        Phase 82 completion (2026-04-20): used by
        ``prep.core.llm_client._get_llm_concurrency`` to scale per-stage
        ``ThreadPoolExecutor`` sizing with the AIMD-discovered budget —
        the same signal ``get_batch_concurrency`` and
        ``full_budget_for_swarm`` consume.

        Returns 1 when no LLM slots exist yet (e.g. daemon startup before
        ``configure_node`` runs). The embedding slot is excluded because
        its capacity is memory-driven, not AIMD-driven.
        """
        with self._lock:
            budget = 1
            for nid, slot in self._slots.items():
                if nid == "__embedding__":
                    continue
                if slot.dynamic_capacity > budget:
                    budget = slot.dynamic_capacity
            return budget

    def concurrent_workers_for_project(
        self, project_id: str, stage: Optional[str] = None,
    ) -> Tuple[int, Optional[str]]:
        """Return (concurrent_worker_count, node_id) for a project.

        Used by the AI Gateway UI to display how many parallel LLM
        calls a stage is making.  Returns (1, None) if the project
        isn't found in any active slot.

        Phase 82: When ``stage`` is a swarm-capable stage and the
        model supports swarm, returns the full undivided budget
        instead of the weighted fair-share.

        Phase 119+ alignment: returns ``slot.dynamic_capacity`` (no
        N-1 reservation), matching ``full_budget_for_swarm`` which is
        what the orchestrator actually uses to size the worker pool.
        The earlier ``-1`` reserved a coord-call slot on the worker
        node, but Phase 119 separated coord onto its own endpoint
        (``cloud:ep_{coord_endpoint_id}``); reserving on the worker
        node is now wasted budget AND makes the UI report 9× when
        workers actually run at 10×.
        """
        with self._lock:
            for nid, slot in self._slots.items():
                if project_id not in slot.active_stages:
                    continue
                # Phase 82: Check if this is an active swarm stage
                if stage and stage in SWARM_CAPABLE_STAGES:
                    try:
                        from prep.services.pipeline._model_resolution import resolve_model_for_stage
                        resolved = resolve_model_for_stage(project_id, stage)
                        if resolved and is_swarm_active_for_stage(stage, *resolved):
                            # Phase 119+: full budget, not N-1 — see docstring.
                            return max(1, slot.dynamic_capacity), nid
                    except Exception:
                        pass  # Fall through to weighted share
                return self._weighted_share(slot, project_id), nid
        return 1, None

    def status(self) -> Dict:
        """Return scheduler status for diagnostics/UI."""
        with self._lock:
            nodes = {}
            for nid, slot in self._slots.items():
                queue = self._queues.get(nid, deque())
                now = self._now()
                max_conc_toks = slot.max_concurrent_input_tokens
                tpm_lim = slot.input_tpm_limit
                tpm_used = self._prune_tpm_window(slot, now)
                in_flight_toks = slot.in_flight_input_tokens
                if max_conc_toks is None and tpm_lim is None and slot._model_buckets:
                    limited = [
                        (name, b) for name, b in slot._model_buckets.items()
                        if b.max_concurrent_input_tokens is not None or b.input_tpm_limit is not None
                    ]
                    chosen_bucket = None
                    if slot._last_active_model and slot._last_active_model in slot._model_buckets:
                        cand_b = slot._model_buckets[slot._last_active_model]
                        if cand_b.max_concurrent_input_tokens is not None or cand_b.input_tpm_limit is not None:
                            chosen_bucket = cand_b
                    if chosen_bucket is None and limited:
                        active_limited = [b for _n, b in limited if b.in_flight_input_tokens > 0]
                        chosen_bucket = active_limited[0] if active_limited else limited[0][1]
                    if chosen_bucket is not None:
                        max_conc_toks = chosen_bucket.max_concurrent_input_tokens
                        tpm_lim = chosen_bucket.input_tpm_limit
                        tpm_used = self._prune_bucket_tpm_window(chosen_bucket.input_tpm_window, now)
                        in_flight_toks = chosen_bucket.in_flight_input_tokens
                nodes[nid] = {
                    "max_concurrent": slot.max_concurrent,
                    "dynamic_capacity": slot.dynamic_capacity,
                    "current_load": slot.current_load,
                    "aimd_mode": slot.mode,
                    "current_limit": slot.current_limit,
                    "in_flight_requests": slot.in_flight_requests,
                    "in_flight_input_tokens": in_flight_toks,
                    "max_concurrent_input_tokens": max_conc_toks,
                    "input_tpm_used_60s": tpm_used,
                    "input_tpm_limit": tpm_lim,
                    "discovered_ceiling": slot.discovered_ceiling,
                    "locked_until": slot.ceiling_locked_until or None,
                    "capacity_model": slot.capacity_model,
                    "waiting_requests": slot.waiting_requests,
                    "saw_predictive_headers": slot.saw_predictive_headers,
                    "state": _derive_node_state(
                        discovered_ceiling=slot.discovered_ceiling,
                        ceiling_locked_until=slot.ceiling_locked_until,
                        last_backoff_time=slot._last_backoff_time,
                        backoff_cooldown_s=self._BACKOFF_COOLDOWN_S,
                    ),
                    "active": dict(slot.active_stages),
                    "queued": [
                        {
                            "project_id": e.project_id,
                            "stage": e.stage.value,
                            "waiting_seconds": round(time.time() - e.enqueued_at, 1),
                        }
                        for e in queue
                    ],
                }
            # Phase 72B: Report all priority projects, with backward-compat fields
            priority = {
                "project_id": self.priority_project_id,  # backward compat
                "level": self.priority_level,             # backward compat
                "projects": dict(self._priority_projects),
            }
            # Phase 91: Swarm window state
            swarm: Optional[Dict[str, Any]] = None
            if self._swarm_window:
                w = self._swarm_window
                now = time.time()
                swarm = {
                    "project_id": w["project_id"],
                    "stage": w["stage"].value if hasattr(w["stage"], 'value') else str(w["stage"]),
                    "node_id": w["node_id"],
                    # Phase 127: surface endpoint_set so multi-endpoint
                    # swarms are visible in /compute/scheduler.
                    "endpoint_set": sorted(w.get("endpoint_set") or {w["node_id"]}),
                    "elapsed_seconds": round(now - w["started_at"], 1),
                    "drain_targets": {
                        pid: round(now - started, 1)
                        for pid, started in w.get("drain_targets", {}).items()
                    },
                }
            return {
                "nodes": nodes,
                "priority": priority,
                "swarm_window": swarm,
                "drain_timeout_seconds": self._drain_timeout_seconds,
            }

    def _configure_endpoint(self, ep: Mapping[str, Any]) -> int:
        """Configure the scheduler node(s) of one saved endpoint.

        Returns how many nodes were configured. Every path that applies
        settings to the scheduler goes through here (startup, a config
        save, ``/compute/sync``), so they cannot disagree about which
        slots an endpoint has or when learned state is reset.

        An adaptive cloud endpoint has one node, ``cloud:<id>``, with the
        saved ``cloud_concurrency`` as the user's ceiling (``0`` = Auto;
        no migration: an explicit value stays a ceiling). Every other
        endpoint keeps ``local:<id>`` and ``cloud:<id>`` as it always has.

        When an edit moves the endpoint between those two shapes, the
        slot it no longer has is retired.
        """
        ep_id = ep.get("id")
        if not ep_id:
            return 0
        profile = resolve_provider_profile(ep)
        provider = str(ep.get("provider") or "ollama").strip().lower()
        fingerprint = endpoint_fingerprint(ep)
        local_c = max(1, int(ep.get("local_concurrency", 1)))
        cloud_c = max(0, int(ep.get("cloud_concurrency", 1)))

        if profile.cloud_only:
            self._retire_node(f"local:{ep_id}")
            self.configure_node(
                f"cloud:{ep_id}", cloud_c,
                profile=profile, provider=provider, fingerprint=fingerprint,
            )
            return 1

        # Ollama / LM Studio / a local OpenAI-compatible server: a local
        # node, and a cloud node for cloud-proxied models. Default the
        # cloud node to 3 if not explicitly set.
        self.configure_node(
            f"local:{ep_id}", local_c,
            profile=resolve_provider_profile(ep, slot_is_cloud=False),
            provider=provider, fingerprint=fingerprint,
        )
        self.configure_node(
            f"cloud:{ep_id}", cloud_c if cloud_c > 0 else 3,
            profile=resolve_provider_profile(ep, slot_is_cloud=True),
            provider=provider, fingerprint=fingerprint,
        )
        return 2

    def sync_endpoint_concurrency(
        self, previous_llm_config: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Live-sync endpoint concurrency from settings into the scheduler.

        Phase 72: Called whenever LLM config is saved (e.g. user edits
        endpoint concurrency in the UI).  Unlike ``load_from_settings()``,
        this only updates existing node concurrency limits — it doesn't
        rebuild priority, embedding, or legacy fallback config.

        This enables changing concurrency from 3→10 without restarting.

        ``previous_llm_config`` is accepted for callers that still pass
        it and is not used: each slot remembers the endpoint it was
        configured from, so a change is seen whichever path saved it.
        """
        _ = previous_llm_config
        try:
            from prep.services.settings_store import settings
            llm_config = settings.get("llm_config") or {}
        except Exception:
            return

        endpoints = llm_config.get("saved_endpoints", [])
        if not endpoints:
            return

        updated = 0
        for ep in endpoints:
            if self._configure_endpoint(ep):
                updated += 1

        if updated > 0:
            logger.info(
                "Scheduler: live-synced concurrency for %d endpoint(s)",
                updated,
            )

    def load_from_settings(self) -> None:
        """Load compute node configuration from the settings store.

        Phase 56: Auto-creates per-endpoint compute nodes from each
        saved endpoint's ``local_concurrency`` / ``cloud_concurrency``
        fields.  Falls back to legacy ``compute_nodes[]`` or the
        single ``llm_concurrency`` default.
        """
        try:
            from prep.services.settings_store import settings
            llm_config = settings.get("llm_config") or {}

            # Phase 56: endpoint-aware nodes from saved endpoints
            endpoints = llm_config.get("saved_endpoints", [])
            created = 0
            for ep in endpoints:
                created += self._configure_endpoint(ep)

            # Legacy fallback: explicit compute_nodes[] array
            nodes = llm_config.get("compute_nodes", [])

            if created > 0:
                logger.info(
                    "Scheduler: created %d compute node(s) from %d endpoint(s)",
                    created, len(endpoints),
                )
            elif nodes:
                for node in nodes:
                    self.configure_node(
                        node_id=node["id"],
                        max_concurrent=node.get("max_concurrent", 1),
                    )
                logger.info(
                    "Scheduler: loaded %d compute node(s) from settings",
                    len(nodes),
                )
            else:
                # Final fallback: single default node
                pipeline_cfg = settings.get("pipeline_config") or {}
                concurrency = max(1, int(
                    pipeline_cfg.get("llm_concurrency_fast",
                    pipeline_cfg.get("llm_concurrency", 1))
                ))
                self.set_default_concurrency(concurrency)

            # ── Auto-detect embedding concurrency from system memory ──
            try:
                from prep.core.context_config import detect_system_memory_gb
                mem_gb = detect_system_memory_gb()
                if mem_gb >= 65:
                    embed_concurrent = 2
                else:
                    embed_concurrent = 1  # Safe for all machines
                self.configure_embedding_concurrency(embed_concurrent)
                logger.info(
                    "Scheduler: detected %.0f GB RAM → embedding concurrency = %d",
                    mem_gb, embed_concurrent,
                )
            except Exception:
                self.configure_embedding_concurrency(1)
                logger.debug("Scheduler: memory detection failed, embedding concurrency = 1")

            # ── Restore saved priority from project configs ───────────
            # Phase 72B: Restore ALL starred projects, not just the first one.
            # The old `break` caused only one project to get priority on restart.
            #
            # Phase 96 follow-up: Only restore priority for ACTIVE projects.
            # An inactive project's exclusive flag was leaking through restart
            # and silently affecting active projects' acquisition behavior
            # (the holder isn't running anything, but its presence in
            # _priority_projects skews wave calculations and makes the user
            # think exclusive is "stuck on").
            try:
                from prep.core.project_registry import ProjectRegistry
                registry = ProjectRegistry()
                restored_count = 0
                skipped_inactive = 0
                for proj in registry.list_projects():
                    pcfg = proj.config if isinstance(proj.config, dict) else {}
                    level = pcfg.get("priority_level")
                    if not level and pcfg.get("is_starred"):
                        level = "boost"
                    if level and level != "none":
                        # Skip if the project is marked inactive — its
                        # priority shouldn't affect anyone else.
                        if pcfg.get("active") is False:
                            skipped_inactive += 1
                            continue
                        self.set_priority(proj.id, level)
                        restored_count += 1
                if restored_count > 0:
                    logger.info(
                        "Scheduler: restored priority for %d project(s): %s",
                        restored_count,
                        ", ".join(f"{pid}={lvl}" for pid, lvl in self._priority_projects.items()),
                    )
                if skipped_inactive > 0:
                    logger.info(
                        "Scheduler: skipped %d inactive project(s) during "
                        "priority restore (their priority is preserved in "
                        "config and will reapply on activation)",
                        skipped_inactive,
                    )
            except Exception:
                logger.debug("Scheduler: could not restore priority from project configs", exc_info=True)

        except Exception:
            logger.debug("Scheduler: failed to load settings (using defaults)", exc_info=True)
            self.set_default_concurrency(1)


# ── Module-level singleton ───────────────────────────────────────
pipeline_scheduler = PipelineScheduler()
