"""Phase 155E Wave 2 tests: SubQ additive reasoning headroom, TPM retry refund,
multi-param 400 stripping, endpoint metadata preservation, exact cost & budget."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from prep.core.model_capabilities import (
    ModelCapabilities,
    RateLimitSpec,
    ReasoningCapability,
    chars_per_token_for_model,
    clear_runtime_overrides,
    record_token_ratio,
    resolve_caps,
)
from prep.core.prompt_budget import (
    ALWAYS_REASONING_MIN_OUTPUT,
    clamp_batch_num_predict,
    output_bounded_max_items,
)


@pytest.fixture(autouse=True)
def _reset_overrides():
    clear_runtime_overrides()
    yield
    clear_runtime_overrides()


def test_additive_always_reasoning_budget_and_item_cap():
    savant = ModelCapabilities(
        endpoint_id="ep-subq",
        model="subq-savant-1.4",
        provider="openai-compatible",
        is_local=False,
        context_window=4_194_304,
        max_output=65_536,
        reasoning=ReasoningCapability(mode="always", supported_efforts=("low", "high", "max")),
        rate_limits=RateLimitSpec(
            concurrent_requests=10,
            concurrent_input_tokens=5_000_000,
            input_tpm=5_000_000,
        ),
    )
    # Single-item call gets base + 16K reasoning reserve
    assert clamp_batch_num_predict(4000, savant, item_count=1) == 4000 + ALWAYS_REASONING_MIN_OUTPUT
    # 16K desired answer gets 32K total rather than 0 reasoning headroom
    assert clamp_batch_num_predict(16_000, savant, item_count=1) == 32_000
    # output_bounded_max_items reserves 16K reasoning before sizing 80% of remaining output
    assert output_bounded_max_items(savant, 500) == 79  # floor(0.8 * (65536 - 16000) / 500)

    # Non-always models remain unchanged
    ollama_caps = ModelCapabilities(
        endpoint_id="local", model="qwen3:32b", provider="ollama", is_local=True,
        context_window=32_768, max_output=16_384,
        reasoning=ReasoningCapability(mode="toggle"),
    )
    assert clamp_batch_num_predict(4000, ollama_caps, item_count=1) == 4000


def test_scheduler_refund_tpm_on_retry_and_catalog_discovery_seed(monkeypatch):
    from prep.services.pipeline.scheduler import PipelineScheduler, concurrency_store

    # 1) Fresh Auto slot seeded with 10 starts at 10 and grows past 10 under demand; 429 lowers & holds it
    endpoints_auto = [
        {"id": "subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "cloud_concurrency": 0},
    ]
    monkeypatch.setattr(
        "prep.services.settings_store.settings.get",
        lambda key, default=None: {"saved_endpoints": endpoints_auto} if key == "llm_config" else default,
    )
    sched = PipelineScheduler()
    clock = {"now": 2000.0}
    sched._now = lambda: clock["now"]  # type: ignore[method-assign]
    sched.sync_endpoint_concurrency()

    assert sched.seed_adaptive_initial_limit("cloud:subq", 10) is True
    slot = sched._slots["cloud:subq"]
    assert slot.current_limit == 10
    assert slot.discovered_ceiling is None
    assert slot.dynamic_capacity == 10

    sched.configure_node_token_limits(
        "cloud:subq",
        max_concurrent_input_tokens=5_000_000,
        input_tpm_limit=5_000_000,
        model="subq-savant-1.4",
        overwrite=True,
    )

    # Simulate queued demand (10 in-flight + waiting waiter) and a full round of 10 successes -> grows past 10
    tokens = [
        sched.acquire_request("cloud:subq", timeout=0.2, estimated_input_tokens=100, model="subq-savant-1.4")
        for _ in range(10)
    ]
    assert all(t is not None for t in tokens)
    slot.peak_in_flight = 10
    slot.waiting_requests = 1
    for _ in range(10):
        sched.record_throughput("cloud:subq", outcome="success")
    slot.waiting_requests = 0
    assert slot.current_limit > 10
    assert slot.dynamic_capacity > 10

    # A 429 lowers current_limit and sets/holds discovered_ceiling
    sched.record_throughput("cloud:subq", is_429_or_timeout=True, outcome="rate_limited")
    assert slot.current_limit < 11
    assert slot.discovered_ceiling == slot.current_limit
    for t in tokens:
        sched.release_request(t, refund_tpm=False)

    # 2) User ceiling 4 wins over catalog seed 10; user ceiling 20 is NOT pulled down to 10
    for user_cap in (4, 20):
        monkeypatch.setattr(
            "prep.services.settings_store.settings.get",
            lambda key, default=None, cap=user_cap: {
                "saved_endpoints": [
                    {"id": f"subq-{cap}", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "cloud_concurrency": cap},
                ]
            } if key == "llm_config" else default,
        )
        s_cap = PipelineScheduler()
        s_cap.sync_endpoint_concurrency()
        nid = f"cloud:subq-{user_cap}"
        assert s_cap.seed_adaptive_initial_limit(nid, 10) is False
        assert s_cap._slots[nid].dynamic_capacity == user_cap

    # 3) Hydrated ConcurrencyStore record keeps precedence over catalog seed 10
    monkeypatch.setattr(
        "prep.services.settings_store.settings.get",
        lambda key, default=None: {"saved_endpoints": endpoints_auto} if key == "llm_config" else default,
    )
    store = concurrency_store()
    monkeypatch.setattr(
        store,
        "load_full",
        lambda nid, tier: {"ceiling": 7, "locked_until": 0.0, "algo_version": 2},
    )
    s_hyd = PipelineScheduler()
    s_hyd._now = lambda: clock["now"]  # type: ignore[method-assign]
    s_hyd.sync_endpoint_concurrency()
    assert s_hyd.seed_adaptive_initial_limit("cloud:subq", 10) is False
    assert s_hyd._slots["cloud:subq"].dynamic_capacity == 7

    # 4) Rejected 429 attempt refunded from 60s TPM window on retry
    tok1 = sched.acquire_request("cloud:subq", timeout=0.2, estimated_input_tokens=4_000_000, model="subq-savant-1.4")
    assert tok1 is not None
    sched.release_request(tok1, refund_tpm=True)

    # Should still have full 5M TPM available (no double-charge!)
    tok2 = sched.acquire_request("cloud:subq", timeout=0.2, estimated_input_tokens=4_000_000, model="subq-savant-1.4")
    assert tok2 is not None
    sched.release_request(tok2, refund_tpm=False)

    # Completed request stays in TPM window -> next 2M request blocked inside 60s
    assert sched.acquire_request("cloud:subq", timeout=0.05, estimated_input_tokens=2_000_000, model="subq-savant-1.4") is None


def test_llm_client_strips_multiple_400_params_and_closes_retries(monkeypatch):
    from prep.core.llm_client import LLMClient

    calls: list[dict] = []
    closed_count = 0

    class FakeResp:
        def __init__(self, status_code: int, payload_data: dict | None = None, text: str = ""):
            self.status_code = status_code
            self._data = payload_data or {}
            self.text = text
            self.headers = {"content-type": "application/json"}

        def json(self):
            return self._data

        def close(self):
            nonlocal closed_count
            closed_count += 1

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}: {self.text}")

    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        calls.append(dict(json or {}))
        if len(calls) == 1:
            return FakeResp(400, text='{"error": {"param": "prompt_cache_key"}}')
        if len(calls) == 2:
            return FakeResp(400, text='{"error": {"param": "reasoning_effort"}}')
        return FakeResp(200, {
            "choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
        })

    client = LLMClient(
        endpoint_url="https://api.subq.ai/v1",
        model="subq-savant-1.4",
        provider="openai-compatible",
        api_key="test-key",
        endpoint_id="ep-subq",
    )
    client._model_slot = "small"
    monkeypatch.setattr(client._session, "post", fake_post)
    monkeypatch.setattr(
        "prep.services.pipeline.scheduler.pipeline_scheduler.acquire_request",
        lambda *a, **kw: ("local:default", 1),
    )
    monkeypatch.setattr(
        "prep.services.pipeline.scheduler.pipeline_scheduler.release_request",
        lambda *a, **kw: None,
    )

    text, _ = client.generate("hello world", prompt_cache_key="k1", think=False)
    assert '"ok": true' in text
    assert len(calls) == 3
    assert closed_count >= 2


def test_record_token_ratio_ignores_tiny_pings():
    record_token_ratio("tiny-model", 20, 1)  # < 500 chars -> ignored
    assert chars_per_token_for_model("tiny-model") == pytest.approx(4.0)


def test_endpoint_probe_uses_normalized_v1_and_omits_max_tokens_1_for_always_reasoning(monkeypatch):
    import asyncio
    from prep.services.pipeline import endpoint_probe

    captured: list[tuple[str, dict]] = []

    class FakeAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, method, url, headers=None, json=None):
            captured.append((url, dict(json or {})))
            return SimpleNamespace(status_code=200, headers={}, text="ok")

    monkeypatch.setattr("httpx.AsyncClient", FakeAsyncClient, raising=False)
    ep = {"id": "subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "api_key": "k"}
    status, _hdrs, err = asyncio.run(
        endpoint_probe._dispatch_request(endpoint=ep, model="subq-savant-1.4", timeout_s=5.0)
    )
    assert status == "ok" and err is None
    assert captured[0][0] == "https://api.subq.ai/v1/chat/completions"
    assert "max_tokens" not in captured[0][1]


def test_subq_concurrency_limits_entry_and_reasoning_leaks():
    limits = json.loads(Path("src/prep/data/concurrency_limits.json").read_text())
    subq = limits["providers"]["subquadratic"]
    assert subq["match"][0]["hosts"] == ["subq.ai"]
    assert subq["tiers"] == []

    import prep.server as server_mod
    assert server_mod.TASK_TO_SLOT["agent"] == "large"

    block = {"endpoint_id": "ep1", "model": "subq-savant-1.4", "slot": "large", "tasks": ["audit"]}
    llm_cfg = {"saved_endpoints": [{"id": "ep1", "provider": "openai-compatible", "url": "https://api.subq.ai/v1"}]}
    client = server_mod._create_client_from_block(block, llm_cfg, "audit")
    assert getattr(client, "_model_slot", None) == "large"

    from prep.core.audit.synthesizer import AuditSynthesizer
    mock_llm = MagicMock()
    mock_llm.model = "subq-savant-1.4"
    mock_llm.provider = "openai-compatible"
    mock_llm.endpoint_id = "ep1"
    mock_llm.endpoint_url = "https://api.subq.ai/v1"
    mock_llm.generate.return_value = ("# Report", 10)
    synth = AuditSynthesizer(mock_llm, project_name="p", project_id="p1")
    synth._run_cached_report(
        task_suffix="Summarize",
        legacy_prompt="",
        legacy_system="System",
    )
    assert mock_llm.generate.call_args.kwargs.get("think") is False


def test_audit_log_sql_aggregation_exact_cost_and_budget_enforcement(tmp_path, monkeypatch):
    from prep.core.audit_log import AuditLog
    from prep.core.budget_enforcement import check_budget
    from prep.core.cost_estimation import estimate_usage_cost

    log = AuditLog()
    log.init(tmp_path / "audit.db")
    log.record_token_usage(
        provider="openai-compatible",
        model="subq-savant-1.4",
        tokens=1_001_000,
        stage="concepts",
        project_id="p1",
        prompt_tokens=1_000_000,
        completion_tokens=1_000,
        cached_tokens=800_000,
        reasoning_tokens=500,
        cost_usd=0.0285,
    )
    log.record_token_usage(
        provider="openai-compatible",
        model="subq-savant-1.4",
        tokens=2_000_000,
        stage="atlas",
        project_id="p2",
        prompt_tokens=2_000_000,
        completion_tokens=0,
        cached_tokens=0,
        reasoning_tokens=0,
        cost_usd=0.20,
    )
    usage_all = log.get_token_usage()
    assert usage_all["total_tokens"] == 3_001_000
    assert usage_all["prompt_tokens"] == 3_000_000
    assert usage_all["completion_tokens"] == 1_000
    assert usage_all["cached_tokens"] == 800_000
    assert usage_all["reasoning_tokens"] == 500
    assert usage_all["cost_usd"] == pytest.approx(0.2285)

    cost_res = estimate_usage_cost(usage_all)
    assert cost_res["total_estimated_cost_usd"] == pytest.approx(0.2285)

    # Budget enforcement honors monthly_cost_limit_usd & org-wide query even with per_project_token_limit set
    monkeypatch.setattr("prep.core.audit_log.audit_log", log)
    monkeypatch.setattr(
        "prep.core.budget_enforcement._load_budget_config",
        lambda _root: {
            "per_project_token_limit": 5_000_000,
            "monthly_cost_limit_usd": 0.20,
        },
    )
    status = check_budget(project_id="p1", project_root=tmp_path)
    assert status.allowed is False
    assert status.cost_cap_usd == pytest.approx(0.20)


def test_put_global_config_preserves_server_owned_endpoint_metadata(monkeypatch):
    import asyncio
    from prep.api.routers import system as system_router

    stored = {
        "llm_config": {
            "saved_endpoints": [
                {
                    "id": "ep-subq",
                    "name": "SubQ",
                    "provider": "openai-compatible",
                    "url": "https://api.subq.ai/v1",
                    "models": ["subq-savant-1.4"],
                    "model_details": [{"name": "subq-savant-1.4", "context_tokens": 4194304}],
                    "model_overrides": {"subq-savant-1.4": {"context_window": 4194304}},
                    "context_window": 4194304,
                    "blocked": False,
                },
            ],
        },
    }

    saved_capture: list[dict] = []
    monkeypatch.setattr("prep.server._load_ui_config", lambda: copy.deepcopy(stored))
    monkeypatch.setattr("prep.server._save_ui_config", lambda cfg: saved_capture.append(copy.deepcopy(cfg)))
    monkeypatch.setattr("prep.services.pipeline.scheduler.pipeline_scheduler.sync_endpoint_concurrency", lambda: None)

    # Incoming payload omits server-owned metadata fields (as UI auto-save does)
    async def _req_json():
        return {
            "llm_config": {
                "saved_endpoints": [
                    {
                        "id": "ep-subq",
                        "name": "SubQ Renamed",
                        "provider": "openai-compatible",
                        "url": "https://api.subq.ai/v1",
                    },
                ],
            },
        }

    fake_req = SimpleNamespace(json=_req_json)
    res = asyncio.run(system_router.update_global_config_v2(fake_req))
    ep_out = res["data"]["llm_config"]["saved_endpoints"][0]
    assert ep_out["name"] == "SubQ Renamed"
    assert ep_out["models"] == ["subq-savant-1.4"]
    assert ep_out["model_overrides"] == {"subq-savant-1.4": {"context_window": 4194304}}
    assert ep_out["context_window"] == 4194304
    assert ep_out["blocked"] is False
