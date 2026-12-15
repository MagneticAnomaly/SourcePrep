"""Phase A 8: a fixed-plan provider's plan is its capacity, full stop.

For Ollama Cloud the user's plan tier is the single source of truth: it
queues requests beyond the plan instead of rejecting them, so there is no
signal to discover a ceiling from. A transient 429 must NOT move the limit,
and must NOT persist a discovered ceiling that overrides the user's stated
max on every restart.

Phase 153 narrowed "fixed plan" to Ollama Cloud alone (Gemini and Kimi
reject with a 429 and became adaptive) and replaced the per-slot
``supports_auto_detect`` flag with ``capacity_model``. These tests run
against endpoints saved in the real settings store and the real resolver;
nothing on the scheduler is patched.
"""
from __future__ import annotations

import logging
import time

import pytest

from prep.services.pipeline.concurrency_store import concurrency_store
from prep.services.pipeline.scheduler import ComputeSlot, PipelineScheduler

OLLAMA = {"id": "oll", "provider": "ollama", "url": "http://localhost:11434",
          "local_concurrency": 2, "cloud_concurrency": 10}
OPENAI = {"id": "oai", "provider": "openai", "url": "https://api.openai.com/v1",
          "cloud_concurrency": 0}


@pytest.fixture
def ollama(saved_endpoints) -> PipelineScheduler:
    saved_endpoints([OLLAMA])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    return sched


def test_fixed_plan_skips_md_entirely(ollama) -> None:
    """2026-05-17 inversion of the Phase 119-a8 contract.

    The original Phase 119-a8 fix gated only the persist path, but the
    in-memory multiplicative-decrease step kept firing — driving
    current_limit down on 503s from the local Ollama proxy under bursty
    cloud-relay load. Symptom: Group Reasoning ran at 10 workers, Audit ran
    at 3 on the same project/slot a few minutes later.

    The contract: for a fixed-plan slot the MD path is skipped entirely:
      - current_limit is NOT modified
      - no ``backoff`` or ``edge_lock`` history event is recorded
      - discovered_ceiling stays None
      - _last_backoff_time IS still bumped so the cooldown bookkeeping
        and demand-recovery cadence stay coherent
    """
    slot = ollama._slots["cloud:oll"]
    assert slot.capacity_model == "fixed_plan"
    slot.in_flight_requests = 5
    slot._history.clear()

    ollama.record_throughput("cloud:oll", is_429_or_timeout=True)

    reasons = [ev["reason"] for ev in slot._history]
    assert "backoff" not in reasons
    assert "edge_lock" not in reasons
    assert slot.current_limit == 10
    assert slot.dynamic_capacity == 10
    assert slot.discovered_ceiling is None
    assert slot.ceiling_locked_until == 0.0
    assert slot._last_backoff_time > 0.0
    assert concurrency_store().load_full("cloud:oll", "__default__") is None


@pytest.mark.parametrize("outcome", ["rate_limited", "transient"])
def test_fixed_plan_ignores_the_new_outcome_vocabulary_too(ollama, outcome) -> None:
    slot = ollama._slots["cloud:oll"]
    slot.in_flight_requests = 10
    ollama.record_throughput("cloud:oll", outcome=outcome)
    assert (slot.current_limit, slot.dynamic_capacity) == (10, 10)
    assert slot.discovered_ceiling is None


def test_dynamic_capacity_is_the_plan_whatever_current_limit_says() -> None:
    """Even if something drives current_limit below max_concurrent, the
    property returns max_concurrent for a fixed-plan slot. An adaptive
    slot in the same shape honours the min() clamp."""
    fixed = ComputeSlot(
        node_id="cloud:fixed", max_concurrent=10, current_limit=3,
        capacity_model="fixed_plan",
    )
    assert fixed.dynamic_capacity == 10

    adaptive = ComputeSlot(
        node_id="cloud:adaptive", max_concurrent=10, current_limit=3,
        capacity_model="adaptive",
    )
    assert adaptive.dynamic_capacity == 3


def test_user_tier_change_clears_stale_lock(ollama, saved_endpoints) -> None:
    """When the user picks a new plan, configure_node snaps current_limit
    to it and clears any leftover ceiling or lock."""
    slot = ollama._slots["cloud:oll"]
    slot.current_limit = 1
    slot.discovered_ceiling = 1
    slot.ceiling_locked_until = 9_999_999_999.0
    slot._history.clear()

    saved_endpoints([dict(OLLAMA, cloud_concurrency=3)])
    ollama.sync_endpoint_concurrency()

    assert slot.max_concurrent == 3
    assert slot.current_limit == 3
    assert slot.discovered_ceiling is None
    assert slot.ceiling_locked_until == 0.0
    assert [ev["reason"] for ev in slot._history] == ["user_tier_set"]


# ── Which slots are fixed plan: the real resolver, real settings ─────


def test_ollama_cloud_slot_is_fixed_plan_even_at_a_localhost_url(ollama) -> None:
    """OSS Ollama at localhost can proxy *:cloud models out to ollama.com
    on the user's behalf — the slot prefix encodes the destination, not
    the URL host."""
    assert ollama._slots["cloud:oll"].capacity_model == "fixed_plan"


def test_ollama_local_slot_is_local(ollama) -> None:
    assert ollama._slots["local:oll"].capacity_model == "local"


@pytest.mark.parametrize("endpoint", [
    {"id": "kimi", "provider": "openai-compatible", "url": "https://api.moonshot.ai/v1"},
    {"id": "gem", "provider": "google", "url": "https://generativelanguage.googleapis.com"},
    {"id": "generic", "provider": "openai-compatible", "url": "https://api.example.com/v1"},
    {"id": "claude", "provider": "anthropic", "url": "https://api.anthropic.com"},
], ids=lambda e: e["id"])
def test_every_other_cloud_endpoint_is_adaptive(saved_endpoints, endpoint) -> None:
    """Phase 153: Kimi and Gemini reject over-limit requests with a 429
    like everyone else, so they no longer get fixed-cap treatment."""
    saved_endpoints([dict(endpoint, cloud_concurrency=0)])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    slot = sched._slots[f"cloud:{endpoint['id']}"]
    assert slot.capacity_model == "adaptive"
    assert slot.max_concurrent == 0
    assert f"local:{endpoint['id']}" not in sched._slots


def test_cloud_node_with_no_saved_endpoint_is_adaptive_and_says_so(caplog) -> None:
    """A ``cloud:<id>`` that matches no saved endpoint is treated as an
    adaptive cloud endpoint, with a WARNING so there is a breadcrumb."""
    sched = PipelineScheduler()
    with caplog.at_level(logging.WARNING):
        sched.configure_node("cloud:nonexistent", 10)
    assert sched._slots["cloud:nonexistent"].capacity_model == "adaptive"
    assert any("no saved endpoint" in rec.message for rec in caplog.records)


# ── Hydration: regression for the user's exact bug ───────────────────


def test_configure_node_discards_persisted_lock_for_fixed_plan(saved_endpoints) -> None:
    """The user's reported bug: a pre-Phase-A AIMD backoff persisted
    ``ceiling=1, locked_until=future`` for the Ollama Cloud slot. On
    daemon restart, configure_node hydrated this stale record and the
    Plan dropdown's Max=10 was overridden to 1/1."""
    concurrency_store().save_edge(
        "cloud:oll", "__default__", ceiling=1,
        locked_until=time.time() + 24 * 3600, edge_observed_at=time.time(),
    )
    saved_endpoints([OLLAMA])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()

    slot = sched._slots["cloud:oll"]
    assert slot.max_concurrent == 10
    assert slot.current_limit == 10
    assert slot.discovered_ceiling is None
    assert slot.ceiling_locked_until == 0.0
    assert slot.mode == "congestion_avoidance"
    assert concurrency_store().load_full("cloud:oll", "__default__") is None


def test_configure_node_keeps_what_an_adaptive_slot_learned(saved_endpoints) -> None:
    """For an adaptive endpoint the persisted limit is genuinely useful —
    a restart should resume from it rather than rediscover from 5."""
    from prep.services.pipeline.concurrency_store import ADAPTIVE_ALGO_VERSION

    concurrency_store().save(
        "cloud:oai", "__default__", ceiling=20, algo_version=ADAPTIVE_ALGO_VERSION,
    )
    saved_endpoints([OPENAI])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    slot = sched._slots["cloud:oai"]
    assert slot.current_limit == 20
    assert slot.mode == "congestion_avoidance"
    assert [ev["reason"] for ev in slot._history] == ["hydrate"]


# ── /compute/concurrency/clear ───────────────────────────────────────


def test_clear_endpoint_resets_fixed_plan_to_max_in_ca(saved_endpoints, monkeypatch) -> None:
    """The clear endpoint historically reset cloud slots to jumpstart=5.
    On a fixed plan the user's max IS the answer."""
    from prep.api.routers import compute as compute_router
    from prep.services.pipeline import scheduler as sched_mod

    saved_endpoints([OLLAMA])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    sched._slots["cloud:oll"].current_limit = 3

    body = compute_router.clear_concurrency_lock("cloud:oll")

    assert body["new_limit"] == 10
    assert body["new_mode"] == "congestion_avoidance"


# ── _persist_cloud_ceiling gate ──────────────────────────────────────


def test_persist_cloud_ceiling_skipped_for_fixed_plan() -> None:
    """A limit persisted for a fixed-plan slot would override the user's
    plan on the next restart. Nothing is written."""
    sched = PipelineScheduler()
    slot = ComputeSlot(
        node_id="cloud:persist-fixed", max_concurrent=10, current_limit=5,
        capacity_model="fixed_plan",
    )
    sched._persist_cloud_ceiling(slot)
    assert concurrency_store().load_full("cloud:persist-fixed", "__default__") is None
