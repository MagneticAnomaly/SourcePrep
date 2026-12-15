"""Phase 119: recovery only fires when the gate has recently been binding.

Phase 153 note: the slots these tests build by hand (``ComputeSlot(...)``
with no ``capacity_model``) run the pre-Phase-153 AIMD, which is still what
local slots, Ollama Cloud's fixed-plan slot and unconfigured slots run. A
cloud slot configured from an endpoint, or by ``configure_node`` with no
saved endpoint, is adaptive and follows the rules pinned in
``tests/test_p153_adaptive_dynamics.py`` instead: no doubling, growth only
with requests waiting, ceilings held for minutes.
"""
from __future__ import annotations

import time
from unittest.mock import patch

from prep.services.pipeline.scheduler import ComputeSlot, PipelineScheduler


def _cloud_slot(node_id: str = "cloud:ep-test", current_limit: int = 6) -> ComputeSlot:
    return ComputeSlot(
        node_id=node_id,
        max_concurrent=0,
        current_limit=current_limit,
        min_limit=3,
        mode="congestion_avoidance",
    )


def _set_slot(sched: PipelineScheduler, slot: ComputeSlot) -> ComputeSlot:
    sched._slots[slot.node_id] = slot
    return slot


def test_demand_recovery_skipped_when_idle() -> None:
    """If nothing was waiting on the gate, current_limit must NOT grow."""
    sched = PipelineScheduler()
    slot = _set_slot(sched, _cloud_slot(current_limit=6))

    fake_now = 10_000.0
    with patch("prep.services.pipeline.scheduler.time.time", return_value=fake_now):
        sched._maybe_demand_recover(slot)

    assert slot.current_limit == 6


def test_demand_recovery_grows_when_gate_was_binding() -> None:
    """When acquire_request observed the gate binding within the demand
    window, the next acquire after cooldown grows current_limit by 1."""
    sched = PipelineScheduler()
    slot = _set_slot(sched, _cloud_slot(current_limit=6))

    base = 10_000.0
    # Simulate gate having been binding 5 seconds ago.
    slot._gate_binding_until = base + 30   # within window from base
    slot._last_backoff_time = 0.0          # well past cooldown
    slot._last_recovery_time = 0.0         # well past recovery interval

    with patch("prep.services.pipeline.scheduler.time.time", return_value=base):
        sched._maybe_demand_recover(slot)

    assert slot.current_limit == 7


def test_demand_recovery_skipped_during_backoff_cooldown() -> None:
    sched = PipelineScheduler()
    slot = _set_slot(sched, _cloud_slot(current_limit=6))
    base = 10_000.0
    slot._gate_binding_until = base + 30
    slot._last_backoff_time = base - 5   # 5 s ago — still in 30 s cooldown
    slot._last_recovery_time = 0.0

    with patch("prep.services.pipeline.scheduler.time.time", return_value=base):
        sched._maybe_demand_recover(slot)

    assert slot.current_limit == 6


def test_demand_recovery_clamps_at_locked_ceiling() -> None:
    """When a discovered ceiling is locked, recovery cannot grow past it."""
    sched = PipelineScheduler()
    slot = _set_slot(sched, _cloud_slot(current_limit=11))
    slot.discovered_ceiling = 12
    slot.ceiling_locked_until = 99_999_999.0
    base = 10_000.0
    slot._gate_binding_until = base + 30
    slot._last_backoff_time = 0.0
    slot._last_recovery_time = 0.0

    with patch("prep.services.pipeline.scheduler.time.time", return_value=base):
        sched._maybe_demand_recover(slot)
    assert slot.current_limit == 12

    # Second tick — already at ceiling, no further growth.
    slot._last_recovery_time = 0.0
    with patch("prep.services.pipeline.scheduler.time.time", return_value=base):
        sched._maybe_demand_recover(slot)
    assert slot.current_limit == 12


def test_acquire_request_marks_gate_binding(monkeypatch) -> None:
    """Phase 119: acquire_request stamps slot._gate_binding_until when the
    waiter actually had to wait. We test the marking by directly setting
    in_flight to current_limit and checking the stamp."""
    sched = PipelineScheduler()
    slot = _set_slot(sched, _cloud_slot(current_limit=2))
    slot.in_flight_requests = 2  # gate is full

    base = 10_000.0
    monkeypatch.setattr("prep.services.pipeline.scheduler.time.time", lambda: base)
    monkeypatch.setattr(
        "prep.services.pipeline.scheduler.time.monotonic",
        lambda: 0.0,
    )

    # Acquire with timeout=0 (won't actually block, but must observe binding).
    token = sched.acquire_request("cloud:ep-test", timeout=0.0)
    assert token is None  # gate full, returned None

    # _gate_binding_until should have been stamped.
    assert slot._gate_binding_until > base


def test_rate_limit_at_the_limit_records_a_short_held_ceiling() -> None:
    """A rate limit with the slot at least half full learns a ceiling from
    the in-flight count and holds it for a minute. (Before Phase 153 any
    failure in congestion_avoidance locked it for 24 hours.)"""
    from prep.services.pipeline import concurrency_store as store_mod

    sched = PipelineScheduler()
    base = 1_000_000.0
    sched._now = lambda: base  # type: ignore[method-assign]
    sched.configure_node("cloud:ep-edge", max_concurrent=0)
    slot = sched._slots["cloud:ep-edge"]
    slot.current_limit = 16
    slot.in_flight_requests = 8
    slot.mode = "congestion_avoidance"

    sched.record_throughput("cloud:ep-edge", outcome="rate_limited")

    # In-memory state: 8 in flight, a fifth off.
    assert slot.current_limit == 7
    assert slot.discovered_ceiling == 7
    assert slot.ceiling_locked_until == base + 60.0

    # Persisted state
    record = store_mod.concurrency_store().load_full("cloud:ep-edge", "__default__")
    assert record is not None
    assert record["ceiling"] == 7
    assert record["locked_until"] == base + 60.0


def test_jumpstart_backoff_does_not_lock(monkeypatch, tmp_path) -> None:
    """Backoff during jumpstart is exploration, not a confirmed edge — no lock."""
    from prep.core import paths as paths_mod
    from prep.services.pipeline import concurrency_store as store_mod

    monkeypatch.setattr(paths_mod, "data_dir", lambda: tmp_path)
    store_mod._store = None

    sched = PipelineScheduler()
    sched.configure_node("cloud:ep-jump", max_concurrent=1)
    slot = sched._slots["cloud:ep-jump"]
    slot.mode = "jumpstart"
    slot.current_limit = 10
    slot.in_flight_requests = 5

    base = 1_000_000.0
    monkeypatch.setattr("prep.services.pipeline.scheduler.time.time", lambda: base)

    sched._record_throughput_for_slot(slot, queue_time_ms=0.0, is_429_or_timeout=True)

    # The backoff still happens, but no lock is recorded.
    assert slot.discovered_ceiling is None
    assert slot.ceiling_locked_until == 0.0
    record = store_mod.concurrency_store().load_full("cloud:ep-jump", "__default__")
    # save() may have been called for the backoff itself (legacy path) but
    # without a lock — assert the record reflects that.
    if record is not None:
        assert record["locked_until"] == 0.0


def test_locked_ceiling_blocks_growth_above() -> None:
    """While a learned ceiling is held, growth reaches it and stops."""
    sched = PipelineScheduler()
    base = 1_000_000.0
    sched._now = lambda: base  # type: ignore[method-assign]
    sched.configure_node("cloud:ep-cap", max_concurrent=0)
    slot = sched._slots["cloud:ep-cap"]
    slot.mode = "congestion_avoidance"
    slot.current_limit = 9
    slot.discovered_ceiling = 10
    slot.ceiling_locked_until = base + 3600
    # Real demand, so the held ceiling is what caps growth at 10 and not
    # the absence of a queue.
    slot.waiting_requests = 1
    slot.peak_in_flight = 20

    # 9 successful calls = one round → one step.
    for _ in range(9):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)

    # Allowed to climb to ceiling, not above.
    assert slot.current_limit == 10

    # More full rounds — still capped.
    slot.peak_in_flight = 20
    for _ in range(40):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)
    assert slot.current_limit == 10


def test_hold_expires_and_growth_resumes_under_demand() -> None:
    """After the hold passes, one cautious step above the ceiling."""
    sched = PipelineScheduler()
    base = 100_000.0
    sched._now = lambda: base  # type: ignore[method-assign]
    sched.configure_node("cloud:ep-ttl", max_concurrent=0)
    slot = sched._slots["cloud:ep-ttl"]
    slot.mode = "congestion_avoidance"
    slot.current_limit = 10
    slot.discovered_ceiling = 10
    slot.ceiling_locked_until = 100.0  # already in the past
    slot.waiting_requests = 1
    slot.peak_in_flight = 10

    for _ in range(10):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)
    # One cautious +1 probe permitted.
    assert slot.current_limit == 11
    assert slot._history[-1]["reason"] == "demand_recovery"


def test_configure_node_hydrates_a_live_hold_from_store() -> None:
    """A daemon restart keeps a ceiling whose hold has not run out."""
    from prep.services.pipeline import concurrency_store as store_mod

    now = time.time()
    store_mod.concurrency_store().save_edge(
        "cloud:ep-restart", "__default__",
        ceiling=12, locked_until=now + 1000, edge_observed_at=now - 60,
        algo_version=store_mod.ADAPTIVE_ALGO_VERSION,
    )

    sched = PipelineScheduler()
    sched.configure_node("cloud:ep-restart", max_concurrent=0)
    slot = sched._slots["cloud:ep-restart"]

    assert slot.discovered_ceiling == 12
    assert slot.ceiling_locked_until == now + 1000
    # current_limit hydrates to the ceiling (we know it was achievable).
    assert slot.current_limit == 12
    # Mode is congestion_avoidance: we have a known edge, not exploration.
    assert slot.mode == "congestion_avoidance"


def test_configure_node_drops_a_hold_that_ran_out_while_stopped() -> None:
    """A hold that expired while the daemon was down is not a ceiling."""
    from prep.services.pipeline import concurrency_store as store_mod

    now = time.time()
    store_mod.concurrency_store().save_edge(
        "cloud:ep-stale", "__default__",
        ceiling=12, locked_until=now - 5, edge_observed_at=now - 65,
        algo_version=store_mod.ADAPTIVE_ALGO_VERSION,
    )
    sched = PipelineScheduler()
    sched.configure_node("cloud:ep-stale", max_concurrent=0)
    slot = sched._slots["cloud:ep-stale"]
    assert slot.current_limit == 12
    assert slot.discovered_ceiling is None
    assert slot.ceiling_locked_until == 0.0


def test_configure_node_hydrates_ceiling_only_when_unlocked(monkeypatch, tmp_path) -> None:
    """A pre-Phase-119 record (or jumpstart-grown row) has locked_until=0.

    The slot should still seed current_limit from the persisted ceiling
    (it's a known-good operating point) and switch to congestion_avoidance,
    BUT should NOT hydrate the lock fields — that lets AIMD continue
    probing upward instead of being clamped at a phantom ceiling.
    """
    from prep.core import paths as paths_mod
    from prep.services.pipeline import concurrency_store as store_mod

    monkeypatch.setattr(paths_mod, "data_dir", lambda: tmp_path)
    store_mod._store = None

    # Unlocked save() path: writes current-version ceiling with locked_until=0.
    store_mod.concurrency_store().save(
        "cloud:ep-legacy", "__default__", ceiling=8,
        algo_version=store_mod.ADAPTIVE_ALGO_VERSION,
    )

    sched = PipelineScheduler()
    sched.configure_node("cloud:ep-legacy", max_concurrent=0)
    slot = sched._slots["cloud:ep-legacy"]

    # Ceiling hydrated as starting point, but NO lock applied.
    assert slot.current_limit == 8
    assert slot.mode == "congestion_avoidance"
    assert slot.discovered_ceiling is None
    assert slot.ceiling_locked_until == 0.0


def test_new_cloud_slot_uses_ollama_probe_when_no_persistence(
    monkeypatch, saved_endpoints,
) -> None:
    """First-time configuration of the default Ollama endpoint's cloud
    slot probes /api/ps for its starting ``current_limit``. The plan stays
    the capacity."""
    from prep.services.pipeline import ollama_probe as probe_mod

    monkeypatch.setattr(probe_mod, "probe_ollama_concurrency", lambda host, timeout=1.5: 12)
    saved_endpoints([{
        "id": "default_ollama", "provider": "ollama",
        "url": "http://localhost:11434", "cloud_concurrency": 10,
    }])

    sched = PipelineScheduler()
    sched.configure_node("cloud:default_ollama", max_concurrent=10)
    slot = sched._slots["cloud:default_ollama"]

    # Probe seeded the slot at 12 (not the legacy 5 default).
    assert slot.current_limit == 12
    assert slot.capacity_model == "fixed_plan"
    assert slot.dynamic_capacity == 10


# ───────────────────────────────────────────────────────────────────────
# Phase 119 amendment: upward path (jumpstart + congestion_avoidance) is
# also demand-gated. Same rule as the recovery path: cloud growth requires
# that the gate was binding within _DEMAND_WINDOW_S seconds.
# ───────────────────────────────────────────────────────────────────────

def test_jumpstart_blocked_when_gate_not_binding(monkeypatch, tmp_path) -> None:
    """Phase 119 amendment: jumpstart doubling requires gate-binding evidence."""
    from prep.core import paths as paths_mod
    from prep.services.pipeline import concurrency_store as store_mod

    monkeypatch.setattr(paths_mod, "data_dir", lambda: tmp_path)
    store_mod._store = None

    sched = PipelineScheduler()
    sched.configure_node("cloud:ep-jump", max_concurrent=0)
    slot = sched._slots["cloud:ep-jump"]
    slot.mode = "jumpstart"
    slot.current_limit = 10
    slot.in_flight_requests = 2  # well below limit
    slot._gate_binding_until = 0.0  # gate has NOT been binding

    # 10 successful calls = batch_size complete, but gate never binding.
    for _ in range(10):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)

    assert slot.current_limit == 10, (
        f"Expected NO growth (gate never binding), got current_limit={slot.current_limit}"
    )


def test_fresh_slot_grows_one_step_under_demand_not_double() -> None:
    """Phase 153: with requests waiting, a full round of successes grows
    the limit by an eighth (at least 1). The Phase 82 doubling is gone:
    providers punish fast ramps."""
    sched = PipelineScheduler()
    sched.configure_node("cloud:ep-jump-ok", max_concurrent=0)
    slot = sched._slots["cloud:ep-jump-ok"]
    slot.mode = "jumpstart"
    slot.current_limit = 10
    slot.peak_in_flight = 10
    slot.waiting_requests = 1

    for _ in range(10):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)

    assert slot.current_limit == 11


def test_additive_increase_blocked_when_gate_not_binding(monkeypatch, tmp_path) -> None:
    """Same gate also applies to congestion_avoidance +1 growth."""
    from prep.core import paths as paths_mod
    from prep.services.pipeline import concurrency_store as store_mod

    monkeypatch.setattr(paths_mod, "data_dir", lambda: tmp_path)
    store_mod._store = None

    sched = PipelineScheduler()
    sched.configure_node("cloud:ep-ca", max_concurrent=0)
    slot = sched._slots["cloud:ep-ca"]
    slot.mode = "congestion_avoidance"
    slot.current_limit = 10
    slot._gate_binding_until = 0.0

    for _ in range(20):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)

    assert slot.current_limit == 10


def test_a_recent_binding_stamp_alone_does_not_grow() -> None:
    """Phase 153: growth needs a request waiting now. The 60-second "was
    binding" stamp that Phase 119 keyed growth on is not demand."""
    sched = PipelineScheduler()
    sched.configure_node("cloud:ep-ca-ok", max_concurrent=0)
    slot = sched._slots["cloud:ep-ca-ok"]
    slot.mode = "congestion_avoidance"
    slot.current_limit = 10
    slot.peak_in_flight = 10
    slot._gate_binding_until = time.time() + 60.0

    for _ in range(50):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)
    assert slot.current_limit == 10

    slot.waiting_requests = 1
    for _ in range(10):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)
    assert slot.current_limit == 11


def test_local_slot_growth_not_demand_gated(monkeypatch, tmp_path) -> None:
    """Local slots have a hard VRAM ceiling — demand-gating should not apply.

    A local slot at current_limit < max_concurrent must still be able to grow
    on success batches alone (we know max_concurrent is real)."""
    from prep.core import paths as paths_mod
    from prep.services.pipeline import concurrency_store as store_mod

    monkeypatch.setattr(paths_mod, "data_dir", lambda: tmp_path)
    store_mod._store = None

    sched = PipelineScheduler()
    sched.configure_node("local:ep-gpu", max_concurrent=4)
    slot = sched._slots["local:ep-gpu"]
    slot.mode = "congestion_avoidance"
    slot.current_limit = 1
    slot._gate_binding_until = 0.0  # gate never observed binding

    # Local slots ignore the gate — should still climb to max_concurrent.
    for _ in range(50):
        sched._record_throughput_for_slot(slot, queue_time_ms=10.0)

    assert slot.current_limit == 4, (
        f"Local slot must climb on success alone (no gate); got {slot.current_limit}"
    )
