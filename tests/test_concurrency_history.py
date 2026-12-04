"""Phase 119 Task 15: per-slot AIMD ring buffer + /compute/concurrency/history.

The "Concurrency Health" weather-report panel needs a recent-events feed
to show how the latency-aware AIMD has moved a node's concurrency over
time.  This module covers:

  * the event helper appends to the per-slot ring buffer
  * a demand-gated grow appends a ``demand_recovery`` event
  * a backoff in CA mode appends both a ``backoff`` and an ``edge_lock`` event
  * the GET ``/compute/concurrency/history`` endpoint returns the buffer

In-memory only — does not survive daemon restart.
"""
from __future__ import annotations

import time

from fastapi.testclient import TestClient


# ── Fixtures / helpers ───────────────────────────────────────────


def _make_app():
    from prep.server import app
    return app


def _fresh_slot(node_id: str = "cloud:hist-test"):
    """Configure a fresh cloud slot with an empty ring buffer."""
    from prep.services.pipeline.scheduler import pipeline_scheduler

    # Drop any prior slot from earlier tests.
    pipeline_scheduler._slots.pop(node_id, None)
    pipeline_scheduler._queues.pop(node_id, None)
    # Auto: these tests move the limit, and an explicit ceiling of 1 would
    # (rightly) hold it at 1.
    pipeline_scheduler.configure_node(node_id, max_concurrent=0)
    slot = pipeline_scheduler._slots[node_id]
    slot._history.clear()
    return slot


# ── _record_history primitive ────────────────────────────────────


def test_record_history_appends_event_with_required_fields() -> None:
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot = _fresh_slot("cloud:rec-1")
    with pipeline_scheduler._lock:
        pipeline_scheduler._record_history(slot, 5, 10, "additive_increase")
    assert len(slot._history) == 1
    ev = slot._history[0]
    assert set(ev.keys()) >= {
        "ts", "node_id", "before", "after", "reason", "in_flight", "mode",
    }
    assert ev["node_id"] == "cloud:rec-1"
    assert ev["before"] == 5
    assert ev["after"] == 10
    assert ev["reason"] == "additive_increase"


def test_record_history_respects_maxlen() -> None:
    """The ring buffer caps at maxlen=50; old events drop off the left."""
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot = _fresh_slot("cloud:rec-cap")
    with pipeline_scheduler._lock:
        for i in range(60):
            pipeline_scheduler._record_history(slot, i, i + 1, "additive_increase")
    assert len(slot._history) == 50
    # Oldest retained event is the 11th one we recorded (60 - 50 = 10).
    assert slot._history[0]["before"] == 10


# ── Demand-gated recovery → demand_recovery event ────────────────


def test_demand_recovery_appends_event() -> None:
    """Growing back past a learned ceiling, once its hold has run out and
    requests are waiting, appends a ``demand_recovery`` event.

    Phase 153 rewrote this test, not the code under it. It used to
    configure the slot with ``max_concurrent=1``, poke ``current_limit``
    to 5 and expect ``_maybe_demand_recover`` to grow it to 6 off a
    "was binding" time stamp. That state cannot exist any more (an
    explicit ceiling bounds ``current_limit``), and that path is the one
    that let the limit climb with nothing in flight. Recovery now happens
    where all growth does: a full round of successes under real demand.
    """
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot = _fresh_slot("cloud:demand-1")
    now = time.time()
    slot.current_limit = 5
    slot.discovered_ceiling = 5
    slot.ceiling_locked_until = now - 1     # the hold has run out
    slot.peak_in_flight = 5
    slot.waiting_requests = 1               # a request is queued at the gate

    for _ in range(5):                      # one full round
        pipeline_scheduler.record_throughput("cloud:demand-1", outcome="success")
    slot.waiting_requests = 0

    # Confirm the grow happened AND was logged.
    assert slot.current_limit == 6
    assert len(slot._history) == 1
    ev = slot._history[-1]
    assert ev["reason"] == "demand_recovery"
    assert ev["before"] == 5
    assert ev["after"] == 6


def test_stamp_based_recovery_leaves_an_adaptive_slot_alone() -> None:
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot = _fresh_slot("cloud:demand-2")
    now = time.time()
    slot._last_backoff_time = now - 1000
    slot._last_recovery_time = now - 1000
    slot._gate_binding_until = now + 30
    with pipeline_scheduler._lock:
        pipeline_scheduler._maybe_demand_recover(slot)
    assert slot.current_limit == 5
    assert len(slot._history) == 0


# ── Rate limit at the limit → backoff + edge_lock events ─────────


def test_rate_limit_at_the_limit_appends_backoff_and_edge_lock() -> None:
    """A rate limit with the slot at least half full records both a
    ``backoff`` event (the limit shrinking) and an ``edge_lock`` event
    (the learned ceiling being held)."""
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot = _fresh_slot("cloud:backoff-1")
    slot.current_limit = 16
    slot.in_flight_requests = 8
    slot.mode = "congestion_avoidance"

    pipeline_scheduler.record_throughput("cloud:backoff-1", outcome="rate_limited")

    reasons = [ev["reason"] for ev in slot._history]
    assert "backoff" in reasons, f"expected backoff event, got {reasons}"
    assert "edge_lock" in reasons, f"expected edge_lock event, got {reasons}"
    # The backoff event records the shrink.
    backoff_ev = next(ev for ev in slot._history if ev["reason"] == "backoff")
    assert backoff_ev["before"] == 16
    assert backoff_ev["after"] == 7


def test_transient_failure_appends_neither_backoff_nor_edge_lock() -> None:
    """A timeout or a 5xx pauses growth. It is not a backoff and it locks
    nothing, whatever mode the slot is in."""
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot = _fresh_slot("cloud:backoff-js")
    slot.current_limit = 8
    slot.in_flight_requests = 8
    slot.mode = "jumpstart"

    pipeline_scheduler.record_throughput("cloud:backoff-js", outcome="transient")

    reasons = [ev["reason"] for ev in slot._history]
    assert reasons == ["growth_paused"]
    assert slot.current_limit == 8
    assert slot.discovered_ceiling is None


# ── /compute/concurrency/history endpoint ───────────────────────


def test_history_endpoint_returns_per_node_buffer() -> None:
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot = _fresh_slot("cloud:api-hist")
    with pipeline_scheduler._lock:
        pipeline_scheduler._record_history(slot, 1, 2, "additive_increase")
        pipeline_scheduler._record_history(slot, 2, 4, "jumpstart")

    app = _make_app()
    client = TestClient(app)
    resp = client.get("/compute/concurrency/history")
    assert resp.status_code == 200
    body = resp.json()
    assert "history" in body
    assert "cloud:api-hist" in body["history"]
    events = body["history"]["cloud:api-hist"]
    assert len(events) == 2
    assert events[0]["reason"] == "additive_increase"
    assert events[1]["reason"] == "jumpstart"
    # All required fields present
    for ev in events:
        assert set(ev.keys()) >= {
            "ts", "node_id", "before", "after", "reason", "in_flight", "mode",
        }


def test_history_endpoint_filters_by_node_id() -> None:
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot_a = _fresh_slot("cloud:api-filter-a")
    slot_b = _fresh_slot("cloud:api-filter-b")
    with pipeline_scheduler._lock:
        pipeline_scheduler._record_history(slot_a, 1, 2, "jumpstart")
        pipeline_scheduler._record_history(slot_b, 3, 4, "additive_increase")

    app = _make_app()
    client = TestClient(app)
    resp = client.get(
        "/compute/concurrency/history",
        params={"node_id": "cloud:api-filter-a"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "cloud:api-filter-a" in body["history"]
    assert "cloud:api-filter-b" not in body["history"]


def test_history_endpoint_respects_limit() -> None:
    from prep.services.pipeline.scheduler import pipeline_scheduler

    slot = _fresh_slot("cloud:api-limit")
    with pipeline_scheduler._lock:
        for i in range(20):
            pipeline_scheduler._record_history(
                slot, i, i + 1, "additive_increase",
            )

    app = _make_app()
    client = TestClient(app)
    resp = client.get(
        "/compute/concurrency/history",
        params={"node_id": "cloud:api-limit", "limit": 5},
    )
    assert resp.status_code == 200
    events = resp.json()["history"]["cloud:api-limit"]
    assert len(events) == 5
    # Last 5 events — i.e. before values 15..19
    assert events[0]["before"] == 15
    assert events[-1]["before"] == 19
