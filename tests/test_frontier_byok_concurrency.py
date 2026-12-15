"""Phase 153: adaptive BYOK must not inherit Ollama's fixed 10 cap.

The draft's tests, corrected by the review. Where a test had encoded a
defect (Auto backing off to 1 on one failure, growth by doubling off a
time stamp, Gemini treated as fixed plan, a retry test that asserted
nothing, sleeps patched where the patch could not reach) it now asserts
the repaired behaviour. Endpoints are saved in the real settings store.
"""
from __future__ import annotations

import threading
import time

import pytest
import requests

from prep.core.cloud_retry import CloudRetryPolicy
from prep.core.llm_client import LLMClient
from prep.services.pipeline import scheduler as sched_mod
from prep.services.pipeline.concurrency_store import concurrency_store
from prep.services.pipeline.scheduler import PipelineScheduler


@pytest.fixture
def endpoint() -> dict:
    return {
        "id": "router",
        "provider": "openai-compatible",
        "url": "https://openrouter.ai/api/v1",
        "cloud_concurrency": 0,
    }


@pytest.fixture
def no_sleep(monkeypatch) -> list[float]:
    """Record retry waits instead of taking them."""
    slept: list[float] = []

    def _sleep(self, delay, abort=None):
        slept.append(delay)
        return True

    monkeypatch.setattr(CloudRetryPolicy, "sleep", _sleep)
    return slept


def _scheduler(saved_endpoints, *endpoints: dict) -> PipelineScheduler:
    saved_endpoints(list(endpoints))
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    return sched


def _client(endpoint: dict) -> LLMClient:
    return LLMClient(
        provider=endpoint["provider"], model="test-model",
        endpoint_url=endpoint["url"], endpoint_id=endpoint["id"],
    )


class _Response:
    def __init__(self, status: int, headers: dict[str, str] | None = None) -> None:
        self.status_code = status
        self.headers = headers or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


def test_auto_survives_reconfiguration_and_grows_above_ten(saved_endpoints, endpoint) -> None:
    """Auto stays Auto across a re-sync, and demand carries the limit past
    Ollama Cloud's fixed 10. (The draft got there by doubling off a time
    stamp; it now takes rounds of successes with requests waiting.)"""
    sched = _scheduler(saved_endpoints, endpoint)
    slot = sched._slots["cloud:router"]
    assert slot.dynamic_capacity == 5
    sched.sync_endpoint_concurrency()
    assert slot.max_concurrent == 0

    while slot.current_limit <= 10:
        held = [sched.acquire_request("cloud:router", timeout=1) for _ in range(slot.current_limit)]
        slot.waiting_requests = 1                  # one more queued at the gate
        for _ in range(slot.current_limit):
            sched.record_throughput("cloud:router", outcome="success")
        slot.waiting_requests = 0
        for token in held:
            sched.release_request(token)
    assert slot.dynamic_capacity == 11
    assert slot.max_concurrent == 0


def test_custom_cap_bounds_growth_and_recovery(saved_endpoints, endpoint) -> None:
    sched = _scheduler(saved_endpoints, dict(endpoint, cloud_concurrency=8))
    slot = sched._slots["cloud:router"]
    slot.current_limit = 8
    slot.peak_in_flight = 8
    slot.waiting_requests = 1
    for _ in range(40):
        sched.record_throughput("cloud:router", outcome="success")
    assert slot.current_limit == 8
    slot._last_recovery_time = 0
    sched._maybe_demand_recover(slot)
    assert slot.current_limit == 8
    slot.waiting_requests = 0


def test_auto_does_not_back_off_below_the_swarm_floor(saved_endpoints, endpoint) -> None:
    """With the adaptive floor of 1, a low-utilization 429 lowers the limit
    to in_flight, and repeated rate limits reach 1 cleanly."""
    sched = _scheduler(saved_endpoints, endpoint)
    slot = sched._slots["cloud:router"]
    slot.in_flight_requests = 1
    sched.record_throughput("cloud:router", outcome="rate_limited")
    assert slot.dynamic_capacity == 1

    for _ in range(4):
        slot._last_backoff_time = 0.0
        slot.in_flight_requests = slot.current_limit
        sched.record_throughput("cloud:router", outcome="rate_limited")
    assert slot.dynamic_capacity == 1
    assert slot.min_limit == 1


def test_raw_remaining_rpm_does_not_mutate_capacity(saved_endpoints, endpoint) -> None:
    sched = _scheduler(saved_endpoints, dict(endpoint, cloud_concurrency=20))
    slot = sched._slots["cloud:router"]
    slot.current_limit = 20
    sched.record_throughput("cloud:router", rate_limit_remaining=1)
    assert slot.max_concurrent == 20
    assert slot.current_limit == 20


def test_explicit_to_auto_transition_clears_old_lock(saved_endpoints, endpoint) -> None:
    sched = _scheduler(saved_endpoints, dict(endpoint, cloud_concurrency=1))
    slot = sched._slots["cloud:router"]
    slot.discovered_ceiling = 1
    slot.ceiling_locked_until = time.time() + 86400
    concurrency_store().save_edge(
        "cloud:router", "__default__", ceiling=1,
        locked_until=slot.ceiling_locked_until, edge_observed_at=time.time(),
    )

    saved_endpoints([endpoint])                    # the user picks Auto
    sched.sync_endpoint_concurrency()

    assert concurrency_store().load_full("cloud:router", "__default__") is None
    assert slot.current_limit == 5
    assert slot.max_concurrent == 0
    assert slot.discovered_ceiling is None


def test_repeated_auto_sync_keeps_learned_state(saved_endpoints, endpoint) -> None:
    sched = _scheduler(saved_endpoints, endpoint)
    sched._slots["cloud:router"].current_limit = 17
    sched.sync_endpoint_concurrency()
    sched.load_from_settings()
    assert sched._slots["cloud:router"].current_limit == 17


def test_openrouter_updates_only_its_cloud_slot(saved_endpoints, monkeypatch, endpoint) -> None:
    other = {"id": "other", "provider": "openai-compatible",
             "url": "https://other.example/v1", "cloud_concurrency": 0}
    sched = _scheduler(saved_endpoints, endpoint, other)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    router = sched._slots["cloud:router"]
    router.in_flight_requests = 5

    _client(endpoint)._record_throughput(
        is_429_or_timeout=True, status=429, outcome="rate_limited",
    )

    assert router.current_limit == 4
    assert sched._slots["cloud:other"].current_limit == 5
    assert sched._slots["cloud:other"]._growth_paused_until == 0.0


def test_transport_reports_final_rejection_once(
    saved_endpoints, monkeypatch, endpoint, no_sleep,
) -> None:
    sched = _scheduler(saved_endpoints, endpoint)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    client = _client(endpoint)
    calls: list[dict] = []
    monkeypatch.setattr(client, "_record_throughput", lambda **kw: calls.append(kw))

    # Transient failures (503) remain bounded by 2 retries (3 total calls).
    with pytest.raises(requests.HTTPError):
        client._cloud_request_with_retries(lambda: _Response(503))
    assert len(calls) == 3
    assert [c["outcome"] for c in calls] == ["transient"] * 3
    assert len(no_sleep) == 2

    # 429 with Retry-After: 0 uses the bounded rate-limit retry budget (>2),
    # and never loops indefinitely.
    calls.clear()
    no_sleep.clear()
    with pytest.raises(requests.HTTPError):
        client._cloud_request_with_retries(
            lambda: _Response(429, {"Retry-After": "0"})
        )
    assert len(calls) > 3
    assert all(c["outcome"] == "rate_limited" for c in calls)
    assert len(no_sleep) == len(calls) - 1


def test_recovered_retry_does_not_emit_success_growth(
    saved_endpoints, monkeypatch, endpoint, no_sleep,
) -> None:
    """A request that succeeds after a 429 reports the 429 and nothing
    else. (The draft's version of this test made no assertion about it.)"""
    sched = _scheduler(saved_endpoints, endpoint)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    client = _client(endpoint)
    slot = sched._slots["cloud:router"]
    slot.in_flight_requests = 5                    # a full slot
    slot.waiting_requests = 1                      # and demand behind it
    slot.success_streak = 4                        # one success from a step

    responses = iter([_Response(429, {"Retry-After": "0"}), _Response(200)])
    response, retried = client._cloud_request_with_retries(lambda: next(responses))

    assert response.status_code == 200
    assert retried is True
    assert slot.current_limit == 4, "the 429 was reported"
    assert slot.success_streak == 0, "and no success after it"
    assert [ev["reason"] for ev in slot._history][-2:] == ["backoff", "edge_lock"]
    slot.waiting_requests = 0


def test_custom_gate_blocks_ninth_request_until_release(saved_endpoints, endpoint) -> None:
    sched = _scheduler(saved_endpoints, dict(endpoint, cloud_concurrency=8))
    slot = sched._slots["cloud:router"]
    slot.current_limit = 8
    held = [sched.acquire_request("cloud:router", timeout=1) for _ in range(8)]
    entered = threading.Event()

    def ninth() -> None:
        sched.acquire_request("cloud:router", timeout=3)
        entered.set()

    thread = threading.Thread(target=ninth)
    thread.start()
    time.sleep(0.1)
    assert not entered.is_set()
    sched.release_request(held[0])
    thread.join(timeout=1)
    assert entered.is_set()
    assert slot.in_flight_requests == 8


def test_non_retryable_error_reports_once_without_retry(
    saved_endpoints, monkeypatch, endpoint, no_sleep,
) -> None:
    sched = _scheduler(saved_endpoints, endpoint)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    client = _client(endpoint)
    reports: list[dict] = []
    monkeypatch.setattr(client, "_record_throughput", lambda **kw: reports.append(kw))

    with pytest.raises(requests.HTTPError):
        client._cloud_request_with_retries(lambda: _Response(400))

    assert len(reports) == 1
    assert reports[0]["is_429_or_timeout"] is False
    assert reports[0]["outcome"] == "neutral"
    assert no_sleep == []


def test_public_openrouter_stage_and_configuration_share_cloud_slot(
    saved_endpoints, endpoint,
) -> None:
    saved_endpoints([endpoint])
    sched = PipelineScheduler()
    assert sched.resolve_node_for_model(
        "openai-compatible", "anthropic/claude-test", "router",
    ) == "cloud:router"
    sched.load_from_settings()
    assert sched._slots["cloud:router"].max_concurrent == 0
    assert sched._slots["cloud:router"].dynamic_capacity == 5
    assert "local:router" not in sched._slots


def test_ollama_keeps_fixed_cap_on_rejection_and_google_adapts(saved_endpoints) -> None:
    """Only Ollama Cloud queues over-limit requests, so only it keeps a
    fixed plan. Gemini rejects with 429 RESOURCE_EXHAUSTED and adapts under
    its ceiling. (The draft kept Gemini fixed.)"""
    sched = _scheduler(
        saved_endpoints,
        {"id": "google", "provider": "google",
         "url": "https://generativelanguage.googleapis.com", "cloud_concurrency": 10},
        {"id": "ollama", "provider": "ollama", "url": "http://localhost:11434",
         "cloud_concurrency": 10},
    )
    for node in ("cloud:google", "cloud:ollama"):
        slot = sched._slots[node]
        slot.current_limit = 10
        slot.in_flight_requests = 10
        sched.record_throughput(node, outcome="rate_limited")
    assert sched._slots["cloud:ollama"].dynamic_capacity == 10
    assert sched._slots["cloud:google"].dynamic_capacity == 8


def test_compatible_local_endpoint_stays_local(saved_endpoints) -> None:
    saved_endpoints([{
        "id": "local-compatible", "provider": "openai-compatible",
        "url": "http://localhost:1234/v1", "local_concurrency": 2,
    }])
    sched = PipelineScheduler()
    assert sched.resolve_node_for_model(
        "openai-compatible", "local-model", "local-compatible",
    ) == "local:local-compatible"


def test_replacement_endpoint_does_not_inherit_old_lock(saved_endpoints) -> None:
    old = {"id": "router", "provider": "ollama", "url": "http://localhost:11434",
           "cloud_concurrency": 10}
    new = {"id": "router", "provider": "openai-compatible",
           "url": "https://openrouter.ai/api/v1", "cloud_concurrency": 0}
    sched = _scheduler(saved_endpoints, old)
    sched._slots["cloud:router"].current_limit = 1
    sched._slots["cloud:router"].discovered_ceiling = 1

    saved_endpoints([new])
    sched.sync_endpoint_concurrency()

    assert sched._slots["cloud:router"].discovered_ceiling is None
    assert sched._slots["cloud:router"].dynamic_capacity == 5
    assert sched._slots["cloud:router"].capacity_model == "adaptive"
    assert "local:router" not in sched._slots
