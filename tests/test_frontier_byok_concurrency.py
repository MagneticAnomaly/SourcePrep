"""Phase 153: adaptive BYOK must not inherit Ollama's fixed 10 cap."""
from __future__ import annotations

import threading
import time
from unittest.mock import patch

import pytest
import requests

from prep.core.llm_client import LLMClient
from prep.services.pipeline.scheduler import PipelineScheduler


def _settings(monkeypatch, endpoints: list[dict]) -> None:
    monkeypatch.setattr(
        "prep.services.settings_store.settings.get",
        lambda key, default=None: {"saved_endpoints": endpoints}
        if key == "llm_config" else default,
    )


@pytest.fixture
def endpoint() -> dict:
    return {
        "id": "router",
        "provider": "openai-compatible",
        "url": "https://openrouter.ai/api/v1",
        "cloud_concurrency": 0,
    }


def test_auto_survives_reconfiguration_and_grows_above_ten(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 0)
    assert sched._slots["cloud:router"].dynamic_capacity == 5
    sched.configure_node("cloud:router", 0)
    assert sched._slots["cloud:router"].max_concurrent == 0

    slot = sched._slots["cloud:router"]
    for expected in (10, 20):
        slot.success_streak = slot.current_limit
        slot._gate_binding_until = time.time() + 60
        sched.record_throughput("cloud:router")
        assert slot.dynamic_capacity == expected
        assert slot.max_concurrent == 0


def test_custom_cap_bounds_jumpstart_and_recovery(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 8)
    slot = sched._slots["cloud:router"]
    slot.current_limit = 8
    slot.success_streak = 8
    slot._gate_binding_until = time.time() + 60
    sched.record_throughput("cloud:router")
    assert slot.current_limit == 8
    slot._last_recovery_time = 0
    sched._maybe_demand_recover(slot)
    assert slot.current_limit == 8


def test_auto_can_back_off_to_one(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 0)
    slot = sched._slots["cloud:router"]
    slot.in_flight_requests = 1
    sched.record_throughput("cloud:router", is_429_or_timeout=True)
    assert slot.dynamic_capacity == 1
    assert slot.min_limit == 1


def test_raw_remaining_rpm_does_not_mutate_capacity(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 20)
    slot = sched._slots["cloud:router"]
    slot.current_limit = 20
    sched.record_throughput("cloud:router", rate_limit_remaining=1)
    assert slot.max_concurrent == 20
    assert slot.current_limit == 20


def test_explicit_to_auto_transition_clears_old_lock(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 1)
    slot = sched._slots["cloud:router"]
    slot.discovered_ceiling = 1
    slot.ceiling_locked_until = time.time() + 86400
    cleared = []
    with patch("prep.services.pipeline.scheduler.concurrency_store") as mock_store:
        mock_store.return_value.clear.side_effect = lambda *args: cleared.append(args)
        sched.sync_endpoint_concurrency(
            previous_llm_config={"saved_endpoints": [
                {**endpoint, "cloud_concurrency": 1},
            ]},
        )
    assert cleared
    assert slot.current_limit == 5
    assert slot.max_concurrent == 0
    assert slot.discovered_ceiling is None


def test_repeated_auto_sync_keeps_learned_state(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 0)
    sched._slots["cloud:router"].current_limit = 17
    sched.sync_endpoint_concurrency(
        previous_llm_config={"saved_endpoints": [endpoint]},
    )
    assert sched._slots["cloud:router"].current_limit == 17


def test_openrouter_updates_only_its_cloud_slot(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint, {
        "id": "other", "provider": "openai-compatible",
        "url": "https://other.example/v1", "cloud_concurrency": 0,
    }])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 0)
    sched.configure_node("cloud:other", 0)
    client = LLMClient(
        provider="openai-compatible", model="test-model",
        endpoint_url=endpoint["url"], endpoint_id="router",
    )
    with patch("prep.services.pipeline.scheduler.pipeline_scheduler", sched):
        client._record_throughput(is_429_or_timeout=True)
    router = sched._slots["cloud:router"]
    other = sched._slots["cloud:other"]
    assert router.current_limit == 1
    assert other.current_limit == 5


class _Response:
    def __init__(self, status: int, headers: dict[str, str] | None = None) -> None:
        self.status_code = status
        self.headers = headers or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


def test_transport_reports_final_rejection_once(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 0)
    client = LLMClient(
        provider="openai-compatible", model="test-model",
        endpoint_url=endpoint["url"], endpoint_id="router",
    )
    calls = []

    def fake_record(*args, **kwargs):
        calls.append((args, kwargs))

    with patch("prep.services.pipeline.scheduler.pipeline_scheduler", sched), \
         patch("prep.core.cloud_retry.time.sleep"), \
         patch.object(client, "_record_throughput", fake_record):
        with pytest.raises(requests.HTTPError):
            client._cloud_request_with_retries(
                lambda: _Response(429, {"Retry-After": "0"})
            )
    assert len(calls) == 3


def test_recovered_retry_does_not_emit_success_growth(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 0)
    client = LLMClient(
        provider="openai-compatible", model="test-model",
        endpoint_url=endpoint["url"], endpoint_id="router",
    )
    with patch("prep.services.pipeline.scheduler.pipeline_scheduler", sched), \
         patch("prep.core.cloud_retry.time.sleep"):
        response, retried = client._cloud_request_with_retries(
            iter([_Response(429, {"Retry-After": "0"}), _Response(200)]).__next__
        )
    assert response.status_code == 200
    assert retried


def test_custom_gate_blocks_ninth_request_until_release(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 8)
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


def test_non_retryable_error_reports_once_without_retry(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 0)
    client = LLMClient(
        provider="openai-compatible", model="test-model",
        endpoint_url=endpoint["url"], endpoint_id="router",
    )
    reports = []
    with patch("prep.services.pipeline.scheduler.pipeline_scheduler", sched), \
         patch.object(client, "_record_throughput", lambda **kw: reports.append(kw)):
        with pytest.raises(requests.HTTPError):
            client._cloud_request_with_retries(lambda: _Response(400))
    assert len(reports) == 1
    assert reports[0]["is_429_or_timeout"] is False


def test_public_openrouter_stage_and_configuration_share_cloud_slot(monkeypatch, endpoint) -> None:
    _settings(monkeypatch, [endpoint])
    sched = PipelineScheduler()
    assert sched.resolve_node_for_model(
        "openai-compatible", "anthropic/claude-test", "router",
    ) == "cloud:router"
    sched.load_from_settings()
    assert sched._slots["cloud:router"].max_concurrent == 0
    assert sched._slots["cloud:router"].dynamic_capacity == 5


def test_google_and_ollama_keep_fixed_cap_on_rejection(monkeypatch) -> None:
    _settings(monkeypatch, [
        {"id": "google", "provider": "google", "cloud_concurrency": 10},
        {"id": "ollama", "provider": "ollama", "url": "http://localhost:11434", "cloud_concurrency": 10},
    ])
    sched = PipelineScheduler()
    for node in ("cloud:google", "cloud:ollama"):
        sched.configure_node(node, 10)
        sched.record_throughput(node, is_429_or_timeout=True)
        assert sched._slots[node].dynamic_capacity == 10


def test_compatible_local_endpoint_stays_local(monkeypatch) -> None:
    _settings(monkeypatch, [{
        "id": "local-compatible", "provider": "openai-compatible",
        "url": "http://localhost:1234/v1", "local_concurrency": 2,
    }])
    sched = PipelineScheduler()
    assert sched.resolve_node_for_model(
        "openai-compatible", "local-model", "local-compatible",
    ) == "local:local-compatible"


def test_replacement_endpoint_does_not_inherit_old_lock(monkeypatch) -> None:
    old = {"id": "router", "provider": "ollama", "url": "http://localhost:11434", "cloud_concurrency": 10}
    new = {"id": "router", "provider": "openai-compatible", "url": "https://openrouter.ai/api/v1", "cloud_concurrency": 0}
    _settings(monkeypatch, [new])
    sched = PipelineScheduler()
    sched.configure_node("cloud:router", 10)
    sched._slots["cloud:router"].current_limit = 1
    sched._slots["cloud:router"].discovered_ceiling = 1
    with patch("prep.services.pipeline.scheduler.concurrency_store"):
        sched.sync_endpoint_concurrency(
            previous_llm_config={"saved_endpoints": [old]},
        )
    assert sched._slots["cloud:router"].discovered_ceiling is None
    assert sched._slots["cloud:router"].dynamic_capacity == 5
