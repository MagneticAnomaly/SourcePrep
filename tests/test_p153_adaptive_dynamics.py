"""Phase 153 (B): how an adaptive cloud slot's limit moves.

One strategy for every cloud endpoint that is not Ollama Cloud. These tests
pin the rules the review found broken in the draft:

* finding 1 — the limit grows only while requests really wait at the gate,
  and never past a small multiple of the in-flight count actually seen;
* finding 2 — one failure, judged against what was in flight, never pins
  the limit or locks it for hours;
* finding 4 — a 4xx that is not a rate limit is neither success nor
  congestion;
* finding 5 — a Custom ceiling on any adaptive endpoint really backs off
  under itself;
* finding 13 — a Custom ceiling bounds ``current_limit`` and what is
  persisted, not only what is handed out.

Nothing here mocks the scheduler: a real ``PipelineScheduler``, real
``ComputeSlot`` and the real request gate, with endpoints saved to the real
settings store. Only the HTTP layer is fake.
"""
from __future__ import annotations

import math
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

import pytest
import requests

from prep.core.llm_client import LLMClient
from prep.services.pipeline import scheduler as sched_mod
from prep.services.pipeline.concurrency_store import (
    ADAPTIVE_ALGO_VERSION,
    concurrency_store,
)
from prep.services.pipeline.discovery import SaturationHint
from prep.services.pipeline.scheduler import ComputeSlot, PipelineScheduler

# The outcome vocabulary is a wire contract between the HTTP layer and the
# scheduler, so it is spelled out here rather than imported: a renamed
# constant must not silently rename the contract.
OUTCOME_SUCCESS = "success"
OUTCOME_RATE_LIMITED = "rate_limited"
OUTCOME_TRANSIENT = "transient"
OUTCOME_NEUTRAL = "neutral"

ROUTER = {"id": "router", "provider": "openai-compatible",
          "url": "https://openrouter.ai/api/v1", "cloud_concurrency": 0}
OPENAI = {"id": "oai", "provider": "openai", "url": "https://api.openai.com/v1",
          "cloud_concurrency": 0}
GEMINI = {"id": "gem", "provider": "google",
          "url": "https://generativelanguage.googleapis.com", "cloud_concurrency": 0}
KIMI = {"id": "kimi", "provider": "openai-compatible",
        "url": "https://api.moonshot.ai/v1", "cloud_concurrency": 0}

ADAPTIVE_ENDPOINTS = [ROUTER, OPENAI, GEMINI, KIMI]


class Clock:
    """The scheduler's clock for the adaptive rules, advanced by hand."""

    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Demand:
    """Real requests at the real gate: leases in flight, threads waiting."""

    def __init__(self, sched: PipelineScheduler, node_id: str) -> None:
        self.sched = sched
        self.node_id = node_id
        self.slot = sched._slots[node_id]
        self.tokens: list[Any] = []
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()

    def hold(self, count: int) -> "Demand":
        for _ in range(count):
            token = self.sched.acquire_request(self.node_id, timeout=1.0)
            assert token is not None, "gate refused a lease the test expected"
            self.tokens.append(token)
        return self

    def fill(self) -> "Demand":
        """Hold every lease the slot will give."""
        return self.hold(self.slot.dynamic_capacity - self.slot.in_flight_requests)

    def wait(self, count: int = 1) -> "Demand":
        """Block ``count`` more threads at the gate."""
        expected = self.slot.waiting_requests + count

        def _waiter() -> None:
            token = self.sched.acquire_request(
                self.node_id, timeout=None, abort=self._stop.is_set,
            )
            if token is not None:
                self._stop.wait(30)
                self.sched.release_request(token)

        for _ in range(count):
            thread = threading.Thread(target=_waiter, daemon=True)
            thread.start()
            self._threads.append(thread)
        deadline = time.monotonic() + 5
        while self.slot.waiting_requests < expected:
            assert time.monotonic() < deadline, "waiters never reached the gate"
            time.sleep(0.005)
        return self

    def admitted(self) -> "Demand":
        """Wait until every waiter has been let through the gate."""
        deadline = time.monotonic() + 5
        while self.slot.waiting_requests > 0:
            assert time.monotonic() < deadline, "waiters were never admitted"
            time.sleep(0.005)
        return self

    def release(self, count: Optional[int] = None) -> "Demand":
        for _ in range(len(self.tokens) if count is None else count):
            self.sched.release_request(self.tokens.pop())
        return self

    def close(self) -> None:
        self._stop.set()
        self.release()
        for thread in self._threads:
            thread.join(timeout=5)
            assert not thread.is_alive()


@pytest.fixture
def adaptive(saved_endpoints):
    """Build a scheduler with one adaptive endpoint; returns a factory."""
    opened: list[Demand] = []

    def _make(endpoint: dict) -> tuple[PipelineScheduler, ComputeSlot, Clock, Demand]:
        saved_endpoints([endpoint])
        sched = PipelineScheduler()
        clock = Clock()
        sched._now = clock  # type: ignore[method-assign]
        sched.sync_endpoint_concurrency()
        node_id = f"cloud:{endpoint['id']}"
        slot = sched._slots[node_id]
        demand = Demand(sched, node_id)
        opened.append(demand)
        return sched, slot, clock, demand

    yield _make
    for demand in opened:
        demand.close()


def _round(sched: PipelineScheduler, slot: ComputeSlot, count: Optional[int] = None) -> None:
    """Report one full round of successes (``current_limit`` of them)."""
    for _ in range(slot.current_limit if count is None else count):
        sched.record_throughput(slot.node_id, outcome=OUTCOME_SUCCESS)


# ── A fresh slot ────────────────────────────────────────────────────


@pytest.mark.parametrize("endpoint", ADAPTIVE_ENDPOINTS, ids=lambda e: e["id"])
def test_auto_starts_at_the_initial_limit_for_every_adaptive_endpoint(
    adaptive, endpoint,
) -> None:
    _sched, slot, _clock, _demand = adaptive(endpoint)
    assert slot.capacity_model == "adaptive"
    assert slot.max_concurrent == 0
    assert (slot.current_limit, slot.dynamic_capacity) == (5, 5)
    assert slot.min_limit == 1
    assert slot.discovered_ceiling is None


@pytest.mark.parametrize("ceiling,expected", [(1, 1), (2, 2), (4, 4), (5, 5), (8, 8), (40, 40)])
def test_custom_ceiling_bounds_the_starting_limit(adaptive, ceiling, expected) -> None:
    _sched, slot, _clock, _demand = adaptive(dict(ROUTER, cloud_concurrency=ceiling))
    assert slot.max_concurrent == ceiling
    assert slot.current_limit == expected
    assert slot.dynamic_capacity == expected
    assert slot.min_limit == 1


# ── Finding 1: growth follows real demand ───────────────────────────


def test_success_without_waiters_never_grows(adaptive) -> None:
    """A slot working flat out with nobody queued behind it has all the
    capacity it can use."""
    sched, slot, _clock, demand = adaptive(ROUTER)
    demand.fill()
    for _ in range(500):
        sched.record_throughput(slot.node_id, outcome=OUTCOME_SUCCESS)
    assert slot.current_limit == 5


def test_one_binding_moment_then_single_flight_does_not_grow(adaptive) -> None:
    """Finding 1 (reviewer probe M3): one moment with a waiter, then 700
    one-at-a-time successes, grew the draft's limit from 5 to 640."""
    sched, slot, _clock, demand = adaptive(ROUTER)
    demand.fill()
    assert sched.acquire_request(slot.node_id, timeout=0.01) is None  # the binding moment
    demand.release(4)                                                # now one in flight
    for _ in range(700):
        sched.record_throughput(slot.node_id, outcome=OUTCOME_SUCCESS)
    assert slot.current_limit == 5
    assert slot.dynamic_capacity == 5


def test_a_round_of_successes_with_a_waiter_grows_one_step(adaptive) -> None:
    sched, slot, _clock, demand = adaptive(ROUTER)
    demand.fill().wait(1)
    _round(sched, slot, 4)
    assert slot.current_limit == 5, "a partial round is not a step"
    _round(sched, slot, 1)
    assert slot.current_limit == 6
    reasons = [ev["reason"] for ev in slot._history]
    assert reasons[-1] == "additive_increase"


def test_growth_is_slow(adaptive) -> None:
    """One step is an eighth of the limit (at least 1) per full round: no
    doubling. From 5, forty rounds of sustained demand reach the
    neighbourhood of 100, not 5 * 2**40."""
    sched, slot, _clock, demand = adaptive(ROUTER)
    seen = [slot.current_limit]
    for _ in range(12):
        demand.fill().wait(1)
        _round(sched, slot)
        seen.append(slot.current_limit)
        demand.close()
        demand._stop.clear()
        demand._threads.clear()
    steps = [after - before for before, after in zip(seen, seen[1:], strict=False)]
    assert all(
        step == max(1, limit // 8) for step, limit in zip(steps, seen, strict=False)
    ), seen
    assert seen == [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18]


def test_growth_never_passes_a_small_multiple_of_peak_in_flight(adaptive) -> None:
    """The second half of finding 1: even with a waiter, the limit cannot
    run ahead of load that was really there. A state the gate cannot
    produce (a big limit, little ever in flight) still may not grow."""
    sched, slot, _clock, demand = adaptive(ROUTER)
    slot.current_limit = 40
    slot.peak_in_flight = 4
    slot.waiting_requests = 1          # claimed demand, no load behind it
    _round(sched, slot)
    # Must never grow past headroom and converges downward toward max(5, ceil(4*1.25)) == 5.
    assert slot.current_limit == 5
    slot.waiting_requests = 0


def test_auto_never_exceeds_demonstrated_load_under_random_traffic(adaptive) -> None:
    """Acceptance: whatever the order of arrivals, completions and
    outcomes, the limit stays within the headroom of the most requests
    ever in flight, and never under the floor."""
    sched, slot, clock, _demand = adaptive(ROUTER)
    rng = random.Random(153)
    node = slot.node_id
    held: list[Any] = []
    peak_ever = 0
    for _ in range(4000):
        clock.advance(rng.choice([0.0, 0.5, 5.0, 40.0]))
        action = rng.random()
        if action < 0.45:
            token = sched.acquire_request(node, timeout=0)
            if token is not None:
                held.append(token)
        elif action < 0.8 and held:
            outcome = rng.choices(
                [OUTCOME_SUCCESS, OUTCOME_RATE_LIMITED, OUTCOME_TRANSIENT, OUTCOME_NEUTRAL],
                weights=[90, 3, 4, 3],
            )[0]
            # A caller blocked behind a full gate is demand.
            slot.waiting_requests = 1 if slot.in_flight_requests >= slot.dynamic_capacity else 0
            sched.record_throughput(node, outcome=outcome)
            slot.waiting_requests = 0
            sched.release_request(held.pop(rng.randrange(len(held))))
        peak_ever = max(peak_ever, slot.in_flight_requests)
        assert slot.current_limit >= slot.min_limit
        assert slot.current_limit <= max(5, math.ceil(peak_ever * 1.25)), (
            slot.current_limit, peak_ever,
        )
    assert peak_ever > 5, "the walk never loaded the slot; the bound was not exercised"
    for token in held:
        sched.release_request(token)


def test_oversubscribed_pool_discovers_and_capacity_sized_pool_does_not(adaptive) -> None:
    """Reviewer probe P6, end to end through the real gate. A pool no wider
    than the gate never queues at it, so there is nothing to discover; a
    wider one does, and what it discovers stays within the load it showed."""
    sched, slot, _clock, _demand = adaptive(ROUTER)
    node = slot.node_id
    peak = {"n": 0}

    def one_call(_: int) -> None:
        with sched.acquire_request_ctx(node, timeout=10) as token:
            assert token is not None
            peak["n"] = max(peak["n"], slot.in_flight_requests)
            time.sleep(0.002)
            sched.record_throughput(node, outcome=OUTCOME_SUCCESS)

    with ThreadPoolExecutor(max_workers=slot.dynamic_capacity) as pool:
        list(pool.map(one_call, range(300)))
    assert slot.current_limit == 5

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(one_call, range(600)))
    assert 5 < slot.current_limit <= 12
    assert slot.current_limit <= math.ceil(peak["n"] * 1.25)


# ── Finding 2: one failure never pins or locks ──────────────────────


@pytest.mark.parametrize("outcome", [OUTCOME_TRANSIENT, OUTCOME_NEUTRAL])
def test_one_failure_with_one_request_in_flight_changes_nothing(
    adaptive, outcome,
) -> None:
    """Transient or neutral failures never pin or lower the adaptive limit."""
    sched, slot, clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    slot.mode = "congestion_avoidance"
    demand.hold(1)

    sched.record_throughput(slot.node_id, outcome=outcome)

    assert slot.current_limit == 40
    assert slot.dynamic_capacity == 40
    assert slot.discovered_ceiling is None
    assert slot.ceiling_locked_until == 0.0
    assert concurrency_store().load_full(slot.node_id, "__default__") is None
    # And a restart comes back to the same place, unlocked.
    restarted = PipelineScheduler()
    restarted.configure_node(slot.node_id, 0)
    assert restarted._slots[slot.node_id].discovered_ceiling is None
    assert clock.now == clock.now  # no time passed: nothing was waited out


def test_rate_limit_with_one_in_flight_drops_to_one(adaptive) -> None:
    """Blocker 1: a real 429 with 1 in flight under an oversized limit
    drops the limit to 1 rather than staying stuck above real capacity."""
    sched, slot, clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    slot.mode = "congestion_avoidance"
    demand.hold(1)

    sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)

    assert slot.current_limit == 1
    assert slot.dynamic_capacity == 1
    assert slot.discovered_ceiling == 1
    assert slot.ceiling_locked_until >= clock.now + 60.0


def test_legacy_boolean_failure_is_read_as_transient(adaptive) -> None:
    """A caller that only says "it failed" cannot teach a ceiling."""
    sched, slot, _clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    demand.hold(40)
    sched.record_throughput(slot.node_id, is_429_or_timeout=True)
    assert slot.current_limit == 40
    assert slot.discovered_ceiling is None


@pytest.mark.parametrize("in_flight", [20, 30, 40])
def test_transient_failure_under_full_load_pauses_growth_only(adaptive, in_flight) -> None:
    """A 5xx or a timeout is the provider's trouble or the network's. It
    stops growth for a while; it never lowers the limit or sets a ceiling."""
    sched, slot, clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    demand.hold(in_flight)
    sched.record_throughput(slot.node_id, outcome=OUTCOME_TRANSIENT)
    assert slot.current_limit == 40
    assert slot.discovered_ceiling is None
    assert slot._growth_paused_until == pytest.approx(clock.now + 30.0)


def test_growth_resumes_after_the_pause(adaptive) -> None:
    sched, slot, clock, demand = adaptive(ROUTER)
    demand.fill().wait(1)
    sched.record_throughput(slot.node_id, outcome=OUTCOME_TRANSIENT)
    _round(sched, slot)
    assert slot.current_limit == 5, "no growth while paused"
    clock.advance(31)
    _round(sched, slot)
    assert slot.current_limit == 6


def test_rate_limit_at_the_limit_learns_a_ceiling_from_in_flight(adaptive) -> None:
    sched, slot, clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    slot.peak_in_flight = 40
    demand.hold(40)

    sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)

    assert slot.current_limit == 32          # 40 in flight, a fifth off
    assert slot.discovered_ceiling == 32
    assert slot.ceiling_locked_until == pytest.approx(clock.now + 60.0)
    assert [ev["reason"] for ev in slot._history][-2:] == ["backoff", "edge_lock"]
    assert concurrency_store().load(slot.node_id, "__default__") == 32


def test_rate_limit_is_sized_from_in_flight_not_from_the_limit(adaptive) -> None:
    sched, slot, _clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    demand.hold(24)                          # over half the limit: evidence
    sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
    assert slot.current_limit == 20          # 24 - 24 // 5


@pytest.mark.parametrize("limit,in_flight", [(40, 1), (40, 19), (12, 5), (6, 2)])
def test_rate_limit_below_half_limit_lowers_to_in_flight(adaptive, limit, in_flight) -> None:
    sched, slot, clock, demand = adaptive(OPENAI)
    slot.current_limit = limit
    demand.hold(in_flight)
    sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
    assert slot.current_limit == in_flight
    assert slot.discovered_ceiling == in_flight
    assert slot._growth_paused_until == pytest.approx(clock.now + 30.0)


def test_adaptive_learned_ceiling_reaches_one(adaptive) -> None:
    """Blocker 1: adaptive endpoints can learn a ceiling down to 1."""
    sched, slot, clock, demand = adaptive(ROUTER)
    demand.fill()
    for _ in range(10):
        clock.advance(3)
        sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
        demand.release().fill()
    assert slot.current_limit == 1
    assert slot.discovered_ceiling == 1
    assert slot.dynamic_capacity == 1


def test_one_congested_burst_is_one_decrease(adaptive) -> None:
    sched, slot, _clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    demand.hold(40)
    for _ in range(15):                      # fifteen 429s in the same instant
        sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
    assert slot.current_limit == 32
    assert slot.ceiling_confirmations == 1


def test_a_single_event_is_held_for_a_minute_and_then_recovers_under_demand(
    adaptive,
) -> None:
    """Reviewer probe P3, second half: with the draft's lock, fifty
    successes under demand did not grow the limit back. Recovery is
    demand-gated and it happens."""
    sched, slot, clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    demand.hold(40)
    sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
    assert slot.current_limit == 32
    demand.release(8).wait(1)                # 32 in flight, one waiting

    clock.advance(31)                        # pause over, ceiling still held
    _round(sched, slot)
    assert slot.current_limit == 32, "held at the ceiling for its first minute"

    clock.advance(30)                        # 61 s after the event
    _round(sched, slot)
    assert slot.current_limit == 36
    assert slot._history[-1]["reason"] == "demand_recovery"
    assert slot.discovered_ceiling == 32, "still on probation above it"

    # The waiter is let in; the stage fills the rest of the new room and
    # queues again.
    demand.admitted().hold(3).wait(1)
    _round(sched, slot)
    assert slot.current_limit == 40
    assert slot.discovered_ceiling is None, "a clean round above it clears it"
    assert slot.ceiling_confirmations == 0


def test_recovery_needs_demand(adaptive) -> None:
    sched, slot, clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    demand.hold(40)
    sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
    demand.release(8)
    clock.advance(3600)
    _round(sched, slot, 500)                 # successes, nobody waiting
    assert slot.current_limit == 32


def test_each_confirmation_doubles_the_hold_up_to_a_maximum(adaptive) -> None:
    sched, slot, clock, demand = adaptive(OPENAI)
    slot.current_limit = 40
    holds = []
    for _ in range(8):
        demand.release().fill()
        sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
        holds.append(slot.ceiling_locked_until - clock.now)
        clock.advance(5)
    assert holds == [60.0, 120.0, 240.0, 480.0, 960.0, 1800.0, 1800.0, 1800.0]
    assert max(holds) <= 30 * 60, "never hours"


# ── Finding 4: other 4xx are neutral ────────────────────────────────


class _Resp:
    def __init__(self, status: int, headers: Optional[dict[str, str]] = None) -> None:
        self.status_code = status
        self.headers = headers or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_non_rate_limit_4xx_does_not_grow_the_limit(adaptive, monkeypatch, status) -> None:
    """Reviewer probe P2: forty 401s in a busy stage walked the draft's
    Auto limit from 5 to 20, because a non-retryable error was reported as
    a success."""
    sched, slot, _clock, demand = adaptive(ROUTER)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    client = LLMClient(provider="openai-compatible", model="m",
                       endpoint_url=ROUTER["url"], endpoint_id="router")
    demand.fill().wait(1)                    # a busy stage: real demand
    for _ in range(40):
        with pytest.raises(requests.HTTPError):
            client._cloud_request_with_retries(lambda: _Resp(status))
    assert slot.current_limit == 5
    assert slot.success_streak == 0
    assert slot._growth_paused_until == 0.0, "nor is it congestion"


def test_402_about_money_is_neutral_and_402_with_retry_after_is_a_rate_limit(
    adaptive, monkeypatch,
) -> None:
    sched, slot, _clock, demand = adaptive(ROUTER)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    client = LLMClient(provider="openai-compatible", model="m",
                       endpoint_url=ROUTER["url"], endpoint_id="router")
    demand.fill()
    with pytest.raises(requests.HTTPError):
        client._cloud_request_with_retries(lambda: _Resp(402))
    assert (slot.current_limit, slot.discovered_ceiling) == (5, None)

    from prep.core.cloud_retry import CloudRetryPolicy
    monkeypatch.setattr(CloudRetryPolicy, "sleep", lambda self, delay, abort=None: True)
    with pytest.raises(requests.HTTPError):
        client._cloud_request_with_retries(lambda: _Resp(402, {"Retry-After": "1"}))
    assert slot.current_limit == 4
    assert slot.discovered_ceiling == 4


# ── Findings 5 and 13: a Custom ceiling ─────────────────────────────


@pytest.mark.parametrize("endpoint", [ROUTER, OPENAI, GEMINI], ids=lambda e: e["id"])
def test_custom_ceiling_backs_off_under_itself(adaptive, endpoint) -> None:
    """Reviewer probe P4: on an OpenAI-compatible endpoint with Custom 20
    the draft lowered ``current_limit`` on 429s and went on handing out
    20. Capacity is min(custom, current_limit) for every adaptive endpoint."""
    sched, slot, _clock, demand = adaptive(dict(endpoint, cloud_concurrency=20))
    slot.current_limit = 20
    demand.hold(20)
    sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
    assert slot.current_limit == 16
    assert slot.dynamic_capacity == 16
    assert sched.available_batch_workers(slot.node_id) == 16


def test_custom_ceiling_is_never_exceeded_by_growth(adaptive) -> None:
    """Minor 5 + finding 13: Custom 8 starts at 8, never grows past 8,
    and after backing off and recovering it grows back up to 8 and persists 8."""
    sched, slot, _clock, demand = adaptive(dict(OPENAI, cloud_concurrency=8))
    assert slot.current_limit == 8
    slot.current_limit = 5
    for _ in range(12):
        demand.release().fill().wait(1)
        _round(sched, slot)
        demand.close()
        demand._stop.clear()
        demand._threads.clear()
        assert slot.current_limit <= 8
        assert slot.dynamic_capacity <= 8
        persisted = concurrency_store().load(slot.node_id, "__default__")
        assert persisted is None or persisted <= 8
    assert slot.current_limit == 8
    assert concurrency_store().load(slot.node_id, "__default__") == 8


@pytest.mark.parametrize("ceiling", [1, 2, 3, 8, 17])
def test_custom_ceiling_holds_under_random_traffic(adaptive, ceiling) -> None:
    """Acceptance: Custom N is never exceeded in ``current_limit``, in
    capacity or in what is persisted, through growth, backoff, recovery,
    reconfiguration and a restart."""
    sched, slot, clock, _demand = adaptive(dict(ROUTER, cloud_concurrency=ceiling))
    rng = random.Random(ceiling)
    node = slot.node_id
    held: list[Any] = []
    for step in range(1500):
        clock.advance(rng.choice([0.0, 1.0, 35.0, 70.0]))
        action = rng.random()
        if action < 0.5:
            token = sched.acquire_request(node, timeout=0)
            if token is not None:
                held.append(token)
        elif held:
            slot.waiting_requests = 1 if slot.in_flight_requests >= slot.dynamic_capacity else 0
            sched.record_throughput(node, outcome=rng.choices(
                [OUTCOME_SUCCESS, OUTCOME_RATE_LIMITED, OUTCOME_TRANSIENT],
                weights=[92, 4, 4],
            )[0])
            slot.waiting_requests = 0
            sched.release_request(held.pop())
        if step % 200 == 0:
            sched.sync_endpoint_concurrency()
        assert 1 <= slot.current_limit <= ceiling
        assert slot.dynamic_capacity <= ceiling
        assert slot.in_flight_requests <= ceiling
        persisted = concurrency_store().load(node, "__default__")
        assert persisted is None or persisted <= ceiling
    for token in held:
        sched.release_request(token)
    restarted = PipelineScheduler()
    restarted.sync_endpoint_concurrency()
    assert restarted._slots[node].current_limit <= ceiling


def test_lowering_the_ceiling_clamps_what_was_learned(adaptive, saved_endpoints) -> None:
    sched, slot, _clock, _demand = adaptive(dict(ROUTER, cloud_concurrency=40))
    slot.current_limit = 30
    saved_endpoints([dict(ROUTER, cloud_concurrency=12)])
    sched.sync_endpoint_concurrency()
    assert slot.current_limit == 12
    assert concurrency_store().load(slot.node_id, "__default__") == 12
    assert slot._history[-1]["reason"] == "user_ceiling"


def test_raising_the_ceiling_keeps_what_was_learned(adaptive, saved_endpoints) -> None:
    sched, slot, _clock, _demand = adaptive(dict(ROUTER, cloud_concurrency=8))
    slot.current_limit = 7
    saved_endpoints([dict(ROUTER, cloud_concurrency=40)])
    sched.sync_endpoint_concurrency()
    assert (slot.max_concurrent, slot.current_limit) == (40, 7)


# ── Restart ─────────────────────────────────────────────────────────


def test_restart_resumes_from_what_was_learned(adaptive) -> None:
    sched, slot, _clock, demand = adaptive(ROUTER)
    demand.fill().wait(1)
    _round(sched, slot)
    assert slot.current_limit == 6
    restarted = PipelineScheduler()
    restarted.sync_endpoint_concurrency()
    fresh = restarted._slots[slot.node_id]
    assert fresh.current_limit == 6
    assert fresh.mode == "congestion_avoidance"
    assert fresh.discovered_ceiling is None


def test_a_24_hour_lock_from_before_is_cut_to_the_longest_hold(saved_endpoints) -> None:
    """Records written with the current adaptive version have 24-hour holds
    clamped to 1800 s, while allowing floor=1."""
    now = time.time()
    concurrency_store().save_edge(
        "cloud:oai", "__default__", ceiling=1,
        locked_until=now + 24 * 3600, edge_observed_at=now,
        algo_version=ADAPTIVE_ALGO_VERSION,
    )
    saved_endpoints([OPENAI])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    slot = sched._slots["cloud:oai"]
    assert slot.current_limit == 1
    assert slot.discovered_ceiling == 1
    assert slot.ceiling_locked_until <= now + 1800 + 5


def test_legacy_unversioned_record_is_ignored_on_hydration(saved_endpoints) -> None:
    """Blocker 2: pre-153 persisted ceilings (algo_version=0) like 320 are
    ignored on adaptive Auto and cleared from the store."""
    concurrency_store().save("cloud:oai", "__default__", ceiling=320, algo_version=0)
    saved_endpoints([OPENAI])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    slot = sched._slots["cloud:oai"]
    assert slot.current_limit == 5
    assert concurrency_store().load_full("cloud:oai", "__default__") is None


def test_hydration_respects_a_custom_ceiling(saved_endpoints) -> None:
    concurrency_store().save(
        "cloud:oai", "__default__", ceiling=40, algo_version=ADAPTIVE_ALGO_VERSION,
    )
    saved_endpoints([dict(OPENAI, cloud_concurrency=8)])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    assert sched._slots["cloud:oai"].current_limit == 8


# ── Predictive headers are a bonus ──────────────────────────────────


def test_soft_saturation_hint_skips_growth(adaptive) -> None:
    sched, slot, _clock, demand = adaptive(OPENAI)
    demand.fill().wait(1)
    hint = SaturationHint(score=0.75, suggested_max=None, reason="t", family="openai")
    for _ in range(20):
        sched.record_throughput(slot.node_id, saturation_hint=hint)
    assert slot.current_limit == 5
    assert slot.saw_predictive_headers is True


def test_headers_are_read_by_family_for_any_adaptive_endpoint(
    adaptive, monkeypatch,
) -> None:
    """An OpenAI-compatible host that sends ``x-ratelimit-*`` gets the
    bonus; nothing about the provider's name is consulted."""
    sched, slot, _clock, demand = adaptive(ROUTER)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    client = LLMClient(provider="openai-compatible", model="m",
                       endpoint_url=ROUTER["url"], endpoint_id="router")
    demand.fill().wait(1)
    nearly_spent = {"x-ratelimit-limit-requests": "100",
                    "x-ratelimit-remaining-requests": "5"}
    for _ in range(20):
        client._record_throughput(headers=nearly_spent, status=200)
    assert slot.current_limit == 5
    assert slot.saw_predictive_headers is True

    plenty = {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "95"}
    for _ in range(5):
        client._record_throughput(headers=plenty, status=200)
    assert slot.current_limit == 6


def test_no_headers_at_all_still_discovers(adaptive) -> None:
    sched, slot, _clock, demand = adaptive(GEMINI)
    demand.fill().wait(1)
    _round(sched, slot)
    assert slot.current_limit == 6
    assert slot.saw_predictive_headers is False


def test_remaining_requests_header_never_rewrites_capacity(adaptive) -> None:
    """Requests left in a minute are not a number of simultaneous requests."""
    sched, slot, _clock, _demand = adaptive(dict(OPENAI, cloud_concurrency=20))
    slot.current_limit = 20
    sched.record_throughput(slot.node_id, rate_limit_remaining=1)
    assert (slot.max_concurrent, slot.current_limit) == (20, 20)


# ── Status ──────────────────────────────────────────────────────────


def test_status_reports_the_capacity_model(adaptive) -> None:
    sched, slot, _clock, demand = adaptive(ROUTER)
    demand.fill().wait(2)
    node = sched.status()["nodes"][slot.node_id]
    assert node["capacity_model"] == "adaptive"
    assert node["waiting_requests"] == 2
    assert node["in_flight_requests"] == 5
    assert node["saw_predictive_headers"] is False


def test_outcome_constants_spell_the_contract() -> None:
    from prep.core import cloud_retry

    assert (sched_mod.OUTCOME_SUCCESS, cloud_retry.SUCCESS) == ("success", "success")
    assert (sched_mod.OUTCOME_RATE_LIMITED, cloud_retry.RATE_LIMITED) == (
        "rate_limited", "rate_limited",
    )
    assert (sched_mod.OUTCOME_TRANSIENT, cloud_retry.TRANSIENT) == ("transient", "transient")
    assert (sched_mod.OUTCOME_NEUTRAL, cloud_retry.NEUTRAL) == ("neutral", "neutral")


def test_blocker4_over_1050_rate_limit_confirmations_do_not_overflow(adaptive) -> None:
    """Blocker 4 & Minor 9: > 1050 rate-limit hits must not raise
    OverflowError in 60 * 2**(n-1); counters and hold stay bounded."""
    sched, slot, clock, demand = adaptive(ROUTER)
    for _ in range(1100):
        slot._last_backoff_time = 0.0
        demand.fill()
        sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
        demand.release()

    assert slot.current_limit == 1
    assert slot.ceiling_confirmations <= PipelineScheduler._MAX_CEILING_CONFIRMATIONS
    assert slot.ceiling_locked_until <= clock.now + PipelineScheduler._CEILING_HOLD_MAX_S + 1e-6


def test_minor5_explicit_tier_10_and_50_start_at_tier_and_adapt_down(adaptive) -> None:
    """Minor 5: explicit Custom 10 / Custom 50 start discovery at 10 / 50
    instead of 5, and back off when rate-limited."""
    for tier in (10, 50):
        ep = {**OPENAI, "id": f"oai_{tier}", "cloud_concurrency": tier}
        sched, slot, clock, demand = adaptive(ep)
        assert slot.current_limit == tier
        assert slot.dynamic_capacity == tier
        assert sched.full_budget_for_swarm("openai", endpoint_id=ep["id"]) == tier
        demand.hold(tier)
        sched.record_throughput(slot.node_id, outcome=OUTCOME_RATE_LIMITED)
        assert slot.current_limit < tier
        demand.close()
        clock.advance(5)
