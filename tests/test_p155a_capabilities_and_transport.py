"""Phase 155A tests: ModelCapabilities resolver, SubQ transport, 2D scheduler, telemetry, and router."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest
import requests

from prep.core.audit_log import AuditLog
from prep.core.batch_profiles import (
    BatchProfileName,
    is_cloud_model_via_ollama,
    resolve_profile,
)
from prep.core.context_config import (
    PipelineTask,
    compute_module_cap,
    compute_num_ctx,
    compute_optimal_settings,
)
from prep.core.cost_estimation import estimate_cost_detailed, get_model_pricing
from prep.core.llm_client import (
    LLMClient,
    LLMOutputTruncatedError,
    LLMRequestAborted,
    _normalize_openai_v1_base,
)
from prep.core.model_awareness import is_cloud_provider
from prep.core.model_capabilities import (
    clamp_reasoning_effort,
    clear_runtime_overrides,
    estimate_tokens,
    is_parameter_unsupported,
    normalize_price_per_1m,
    parse_context_limit_from_error,
    parse_unsupported_param_from_error,
    record_provider_context_limit,
    record_token_ratio,
    resolve_caps,
)
from prep.services.pipeline import scheduler as sched_mod
from prep.services.pipeline.scheduler import PipelineScheduler
from prep.services.token_telemetry import (
    TokenTelemetryStore,
    inherit_telemetry_context,
    set_telemetry_context,
)


@pytest.fixture(autouse=True)
def _clean_runtime_caps():
    clear_runtime_overrides()
    yield
    clear_runtime_overrides()


# ── Step 2: Capabilities Resolver ────────────────────────────────────


class TestResolveCaps:
    def test_subq_savant_and_snap_catalog(self):
        caps = resolve_caps(
            "ep-subq",
            "subq-savant-latest",
            provider="openai-compatible",
            endpoint_url="https://api.subq.ai/v1",
            ui_config={},
        )
        assert caps.context_window == 4_194_304
        assert caps.effective_window == 4_194_304
        assert caps.max_output == 65_536
        assert caps.is_local is False
        assert caps.reasoning.mode == "always"
        assert caps.reasoning.supported_efforts == ("low", "high", "max")
        assert caps.structured_output is True
        assert caps.is_chat_model is True
        assert caps.price_in == pytest.approx(0.10)
        assert caps.price_cached_in == pytest.approx(0.01)
        assert caps.price_out == pytest.approx(0.50)
        assert caps.rate_limits.concurrent_requests == 10
        assert caps.rate_limits.concurrent_input_tokens == 5_000_000
        assert caps.rate_limits.input_tpm == 5_000_000
        assert caps.context_source == "catalog"

        snap = resolve_caps(
            "ep-subq",
            "subq-snap-1.3",
            provider="openai-compatible",
            endpoint_url="https://api.subq.ai/v1",
            ui_config={},
        )
        assert snap.is_chat_model is False
        assert snap.context_window == 393_216

    def test_unknown_model_stays_unknown_never_262144(self):
        caps = resolve_caps(
            "ep-custom",
            "totally-unlisted-custom-model-99b",
            provider="openai-compatible",
            endpoint_url="https://custom.example.com/v1",
            ui_config={},
        )
        assert caps.context_window is None
        assert caps.effective_window is None
        assert caps.context_source == "unknown"
        assert caps.is_local is False

    def test_precedence_override_listing_provider_error_cache_catalog(self):
        cfg = {
            "llm_config": {
                "model_context_cache": {"gpt-4.1": 111_111},
                "saved_endpoints": [
                    {
                        "id": "ep-1",
                        "provider": "openai",
                        "url": "https://api.openai.com/v1",
                        "context_window": 333_333,
                        "models": [
                            {
                                "name": "gpt-4.1",
                                "context_tokens": 555_555,
                                "max_output_tokens": 32_768,
                                "pricing": {"prompt": "0.000002", "completion": "0.000008"},
                            },
                        ],
                        "model_overrides": {
                            "gpt-4.1": {"context_window": 777_777, "effective_context": 500_000},
                        },
                    },
                ],
            },
        }
        c1 = resolve_caps("ep-1", "gpt-4.1", ui_config=cfg)
        assert c1.context_window == 777_777
        assert c1.effective_window == 500_000
        assert c1.context_source == "override"
        assert c1.price_in == pytest.approx(2.0)

        # Strip model_overrides -> listing wins
        del cfg["llm_config"]["saved_endpoints"][0]["model_overrides"]
        c2 = resolve_caps("ep-1", "gpt-4.1", ui_config=cfg)
        assert c2.context_window == 555_555
        assert c2.context_source == "listing"

        # Strip model entry -> endpoint override wins
        cfg["llm_config"]["saved_endpoints"][0]["models"] = []
        c3 = resolve_caps("ep-1", "gpt-4.1", ui_config=cfg)
        assert c3.context_window == 333_333
        assert c3.context_source == "override"

        # Strip endpoint context_window -> runtime 400 error limit wins over cache/catalog
        del cfg["llm_config"]["saved_endpoints"][0]["context_window"]
        record_provider_context_limit("ep-1", "gpt-4.1", 444_444)
        c4 = resolve_caps("ep-1", "gpt-4.1", ui_config=cfg)
        assert c4.context_window == 444_444
        assert c4.context_source == "provider_error"

    def test_locality_and_ollama_cloud_cap(self):
        remote = resolve_caps(None, "m", provider="openai-compatible", endpoint_url="https://api.subq.ai/v1", ui_config={})
        local = resolve_caps(None, "m", provider="openai-compatible", endpoint_url="http://127.0.0.1:8000/v1", ui_config={})
        assert remote.is_local is False
        assert local.is_local is True

        oll_cloud = resolve_caps(None, "gemini-2.5-pro:cloud", provider="ollama", endpoint_url="http://localhost:11434", ui_config={})
        assert oll_cloud.is_local is False
        assert oll_cloud.max_output == 16_384

    def test_reasoning_clamping_and_helpers(self):
        assert clamp_reasoning_effort("none", ("low", "high", "max")) == "low"
        assert clamp_reasoning_effort("medium", ("low", "high", "max")) in ("low", "high")
        assert clamp_reasoning_effort("max", ("low", "high", "max")) == "max"
        assert normalize_price_per_1m("0.000003") == pytest.approx(3.0)
        assert normalize_price_per_1m(0.10) == pytest.approx(0.10)
        assert parse_context_limit_from_error("This model's maximum context length is 131072 tokens.") == 131072
        assert parse_unsupported_param_from_error(
            '{"error": {"message": "unsupported_value", "param": "reasoning_effort"}}',
            ["model", "reasoning_effort"],
        ) == "reasoning_effort"

    def test_token_estimation_calibration(self):
        assert estimate_tokens("a" * 400, "subq-savant-1.4") == 100
        record_token_ratio("subq-savant-1.4", 4000, 1600)  # observed 2.5 chars/token
        est = estimate_tokens("a" * 400, "subq-savant-1.4")
        assert est > 100


# ── Step 3: Consumers of resolve_caps ────────────────────────────────


class TestConsumerWiring:
    def test_context_config_no_default_clamp_and_no_cloud_vram_throttle(self, monkeypatch):
        # Unknown model: no 262,144 clamp!
        assert compute_num_ctx(400_000, 32_000, model="totally-unlisted-model") == 432_512
        # Known Savant: fits up to 4M (includes +512 safety margin)
        assert compute_num_ctx(2_000_000, 65_536, model="subq-savant-latest", provider="openai-compatible", endpoint_url="https://api.subq.ai/v1") == 2_066_048
        # Cloud module cap never drops to local VRAM 50-150
        assert compute_module_cap(400, available_vram_gb=8.0, is_local=False, context_window=1_048_576) == 400

        # Cloud compute_optimal_settings never calls detect_available_vram_gb
        monkeypatch.setattr(
            "prep.core.context_config.detect_available_vram_gb",
            lambda: (_ for _ in ()).throw(AssertionError("must not probe local VRAM for cloud")),
        )
        np, ctx, warnings = compute_optimal_settings(
            PipelineTask.ATLAS,
            50_000,
            "subq-savant-latest",
            provider="openai-compatible",
            endpoint_url="https://api.subq.ai/v1",
        )
        assert warnings == []
        assert np == 32_768
        assert ctx > 80_000

    def test_batch_profiles_262k_local_qwen_not_cloud_and_google(self):
        assert is_cloud_model_via_ollama("ollama", "qwen3.5:35b-a3b", context_tokens=262_144) is False
        assert resolve_profile("ollama", "qwen3.5:35b-a3b", context_tokens=262_144).name == BatchProfileName.OFF
        assert resolve_profile("google", "gemini-2.5-pro").name == BatchProfileName.LARGE
        assert resolve_profile(
            "openai-compatible", "llama-3.3-70b",
            endpoint_url="http://127.0.0.1:8000/v1",
        ).name == BatchProfileName.OFF

    def test_cost_estimation_and_model_awareness_and_archeology_timeout(self):
        pricing = get_model_pricing("subq-savant-latest", "openai-compatible", endpoint_url="https://api.subq.ai/v1")
        assert pricing == pytest.approx((0.10, 0.50))

        detailed = estimate_cost_detailed(
            prompt_tokens=2_000_000,
            completion_tokens=100_000,
            cached_tokens=1_500_000,
            reasoning_tokens=40_000,
            model="subq-savant-latest",
            provider="openai-compatible",
            endpoint_url="https://api.subq.ai/v1",
        )
        # Uncached = 500K @ $0.10 = $0.05; Cached = 1.5M @ $0.01 = $0.015; Out = 100K @ $0.50 = $0.05
        assert detailed["pricing_found"] is True
        assert detailed["estimated_cost_usd"] == pytest.approx(0.115)

        assert is_cloud_provider("azure-openai") is True
        assert is_cloud_provider("openai-compatible", "http://127.0.0.1:8000/v1") is False
        assert is_cloud_provider("openai-compatible", "https://api.subq.ai/v1") is True

        import prep.server as server
        assert "concepts" in server._LONG_TIMEOUT_TASKS
        assert "group_reasoning" in server._LONG_TIMEOUT_TASKS
        assert "advisor" in server._LONG_TIMEOUT_TASKS


# ── Step 4: LLMClient SubQ Transport, Streaming & 400 Recovery ───────


class _FakeHTTPResp:
    def __init__(
        self,
        status_code: int,
        payload: Any = None,
        *,
        headers: Optional[dict[str, str]] = None,
        text: str = "",
        sse_lines: Optional[list[str]] = None,
    ) -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.text = text if text else (json.dumps(payload) if payload is not None else "")
        self._sse_lines = sse_lines
        self.closed = False

    def json(self) -> Any:
        return self._payload

    def iter_lines(self, decode_unicode: bool = True):
        for line in (self._sse_lines or []):
            yield line

    def close(self) -> None:
        self.closed = True

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class TestLLMClientSubQTransport:
    def test_v1_url_normalization(self):
        assert _normalize_openai_v1_base("https://api.subq.ai/v1") == "https://api.subq.ai/v1"
        assert _normalize_openai_v1_base("https://api.subq.ai") == "https://api.subq.ai/v1"
        assert _normalize_openai_v1_base("https://v1.example.com") == "https://v1.example.com/v1"

    def test_openai_compat_sends_max_tokens_json_object_reasoning_effort_cache_key(self, monkeypatch):
        captured: dict[str, Any] = {}
        client = LLMClient("https://api.subq.ai/v1", "subq-savant-latest", provider="openai-compatible", api_key="k")
        client._model_slot = "small"

        def _post(url, json=None, headers=None, timeout=None, **kw):
            captured["url"] = url
            captured["payload"] = dict(json)
            captured["headers"] = dict(headers)
            return _FakeHTTPResp(200, {
                "choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 1000,
                    "completion_tokens": 200,
                    "prompt_tokens_details": {"cached_tokens": 800},
                    "completion_tokens_details": {"reasoning_tokens": 150},
                },
            })

        monkeypatch.setattr(client._session, "post", _post)
        text, total = client.generate(
            "Analyze",
            system="Sys",
            num_predict=2048,
            json_mode=True,
            think=False,  # never "none" for Savant; raised to its min_effort, "high"
            prompt_cache_key="proj1:concepts",
        )
        assert text == '{"ok": true}'
        assert total == 1200
        assert captured["url"] == "https://api.subq.ai/v1/chat/completions"
        assert captured["payload"]["max_tokens"] == 16_000  # Savant always-reasoning floor
        assert captured["payload"]["response_format"] == {"type": "json_object"}
        # "low" is accepted by the API but ends about one turn in four with no answer text
        # (tests/test_p155f_first_subq_run_faults.py), so the catalog sets min_effort "high".
        assert captured["payload"]["reasoning_effort"] == "high"
        assert captured["payload"]["prompt_cache_key"] == "proj1:concepts"
        assert captured["headers"]["x-session-id"] == "proj1:concepts"
        assert client.last_response_meta["cached_tokens"] == 800
        assert client.last_response_meta["reasoning_tokens"] == 150

    def test_finish_reason_length_empty_content_raises_no_retry(self, monkeypatch):
        calls = []
        client = LLMClient("https://api.subq.ai/v1", "subq-savant-1.4", provider="openai-compatible")

        def _post(*args, **kwargs):
            calls.append(1)
            return _FakeHTTPResp(200, {
                "choices": [{"message": {"content": None}, "finish_reason": "length"}],
                "usage": {"prompt_tokens": 500, "completion_tokens": 16_000},
            })

        monkeypatch.setattr(client._session, "post", _post)
        with pytest.raises(LLMOutputTruncatedError) as exc:
            client.generate("Hi", num_predict=16_000)
        assert len(calls) == 1
        assert "16000" in str(exc.value)

    def test_http_400_unsupported_param_strips_resends_and_remembers(self, monkeypatch):
        sent_payloads: list[dict[str, Any]] = []
        client = LLMClient("https://compat.example.com/v1", "custom-model", provider="openai-compatible", endpoint_id="ep-c")

        def _post(*args, json=None, **kwargs):
            sent_payloads.append(dict(json))
            if "reasoning_effort" in json:
                return _FakeHTTPResp(400, {
                    "error": {"code": "unsupported_value", "param": "reasoning_effort", "message": "Unsupported parameter reasoning_effort"},
                })
            return _FakeHTTPResp(200, {
                "choices": [{"message": {"content": '{"done": 1}'}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            })

        monkeypatch.setattr(client._session, "post", _post)
        text, _ = client.generate("Hi", reasoning_effort="low")
        assert text == '{"done": 1}'
        assert len(sent_payloads) == 2
        assert "reasoning_effort" in sent_payloads[0]
        assert "reasoning_effort" not in sent_payloads[1]
        assert is_parameter_unsupported("ep-c", "custom-model", "reasoning_effort") is True

        # Next call omits it up front
        client.generate("Hi again", reasoning_effort="high")
        assert len(sent_payloads) == 3
        assert "reasoning_effort" not in sent_payloads[2]

    def test_http_400_context_limit_is_learned(self, monkeypatch):
        client = LLMClient("https://compat.example.com/v1", "unknown-131k", provider="openai-compatible", endpoint_id="ep-ctx")
        monkeypatch.setattr(
            client._session,
            "post",
            lambda *a, **kw: _FakeHTTPResp(
                400,
                {"error": {"message": "maximum context length is 131072 tokens"}},
            ),
        )
        with pytest.raises(requests.HTTPError):
            client.generate("Hi")
        caps = resolve_caps("ep-ctx", "unknown-131k", provider="openai-compatible", endpoint_url="https://compat.example.com/v1", ui_config={})
        assert caps.context_window == 131_072
        assert caps.context_source == "provider_error"

    def test_sse_streaming_fires_on_first_chunk_and_captures_usage(self, monkeypatch):
        client = LLMClient("https://api.subq.ai/v1", "subq-savant-1.4", provider="openai-compatible")
        sse = [
            'data: {"choices": [{"delta": {"reasoning_content": "thinking..."}}]}',
            'data: {"choices": [{"delta": {"content": "{\\"a\\": "}}]}',
            'data: {"choices": [{"delta": {"content": "1}"}, "finish_reason": "stop"}]}',
            'data: {"choices": [], "usage": {"prompt_tokens": 12000, "completion_tokens": 300, "prompt_tokens_details": {"cached_tokens": 10000}}}',
            'data: [DONE]',
        ]
        monkeypatch.setattr(
            client._session,
            "post",
            lambda *a, **kw: _FakeHTTPResp(200, headers={"Content-Type": "text/event-stream"}, sse_lines=sse),
        )
        hook_calls: list[int] = []
        text, tokens = client.generate(
            "Big prompt",
            stream=True,
            on_first_chunk=lambda: hook_calls.append(len(hook_calls) + 1),
        )
        assert hook_calls == [1]  # Fired on first delta ONLY
        assert text == '{"a": 1}'
        assert tokens == 12_300
        assert client.last_response_meta["streamed"] is True
        assert client.last_response_meta["cached_tokens"] == 10_000

    def test_sse_streaming_respects_abort(self, monkeypatch):
        client = LLMClient("https://api.subq.ai/v1", "subq-savant-1.4", provider="openai-compatible")
        aborted = [False]
        client.abort_check = lambda: aborted[0]

        def _lines():
            yield 'data: {"choices": [{"delta": {"content": "part1"}}]}'
            aborted[0] = True
            yield 'data: {"choices": [{"delta": {"content": "part2"}}]}'

        resp = MagicMock()
        resp.status_code = 200
        resp.headers = {"Content-Type": "text/event-stream"}
        resp.iter_lines = lambda decode_unicode=True: _lines()
        monkeypatch.setattr(client._session, "post", lambda *a, **kw: resp)

        with pytest.raises(LLMRequestAborted):
            client.generate("Stream", stream=True)
        resp.close.assert_called_once()

    def test_claude_cli_does_not_truncate_input_prompt(self, monkeypatch):
        captured: dict[str, Any] = {}
        client = LLMClient("local://claude", "claude-sonnet-4", provider="claude-cli")
        monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/claude")
        monkeypatch.setattr(
            "subprocess.run",
            lambda cmd, input=None, **kw: (
                captured.update({"input": input})
                or MagicMock(returncode=0, stdout='{"result": "ok", "usage": {"input_tokens": 50, "output_tokens": 10}}', stderr="")
            ),
        )
        text, tokens = client.generate("X" * 5000, max_chars=200)
        assert len(captured["input"]) == 5000
        assert text == "ok" and tokens == 60


# ── Step 5: 2D Scheduler Gate & Input-TPM Pacer ──────────────────────


class TestScheduler2DGate:
    def test_concurrent_input_tokens_gate_blocks_above_5m_without_inflating_waiting_requests(self, saved_endpoints):
        saved_endpoints([{"id": "subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "cloud_concurrency": 0}])
        sched = PipelineScheduler()
        sched.sync_endpoint_concurrency()
        sched.configure_node_token_limits("cloud:subq", max_concurrent_input_tokens=5_000_000)

        t1 = sched.acquire_request("cloud:subq", timeout=0.5, estimated_input_tokens=2_400_000)
        t2 = sched.acquire_request("cloud:subq", timeout=0.5, estimated_input_tokens=2_400_000)
        assert t1 is not None and t2 is not None
        assert sched._slots["cloud:subq"].in_flight_input_tokens == 4_800_000

        # 3rd 2.4M request exceeds 5M -> blocked even though in_flight_requests (2) < dynamic_capacity (5)
        assert sched.acquire_request("cloud:subq", timeout=0.05, estimated_input_tokens=2_400_000) is None
        # waiting_requests must stay 0 when blocked solely by token budget
        assert sched._slots["cloud:subq"].waiting_requests == 0

        sched.release_request(t1)
        t3 = sched.acquire_request("cloud:subq", timeout=0.5, estimated_input_tokens=2_400_000)
        assert t3 is not None
        sched.release_request(t2)
        sched.release_request(t3)
        assert sched._slots["cloud:subq"].in_flight_input_tokens == 0

    def test_idle_oversize_request_is_deadlock_free(self, saved_endpoints):
        saved_endpoints([{"id": "subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "cloud_concurrency": 0}])
        sched = PipelineScheduler()
        sched.sync_endpoint_concurrency()
        sched.configure_node_token_limits(
            "cloud:subq", max_concurrent_input_tokens=5_000_000, input_tpm_limit=5_000_000,
        )
        t = sched.acquire_request("cloud:subq", timeout=0.2, estimated_input_tokens=6_000_000)
        assert t is not None
        sched.release_request(t)

    def test_input_tpm_pacer_and_reconciliation(self, saved_endpoints):
        saved_endpoints([{"id": "subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "cloud_concurrency": 0}])
        sched = PipelineScheduler()
        clock = {"now": 1000.0}
        sched._now = lambda: clock["now"]  # type: ignore[method-assign]
        sched.sync_endpoint_concurrency()
        sched.configure_node_token_limits("cloud:subq", input_tpm_limit=5_000_000)

        t1 = sched.acquire_request("cloud:subq", timeout=0.2, estimated_input_tokens=3_000_000)
        assert t1 is not None
        # Reconcile actual prompt tokens down to 2.0M -> opens 3.0M headroom in 60s window
        sched.reconcile_input_tokens(t1, 2_000_000)
        sched.release_request(t1)

        t2 = sched.acquire_request("cloud:subq", timeout=0.2, estimated_input_tokens=3_000_000)
        assert t2 is not None
        sched.release_request(t2)

        # Now 5.0M consumed in current 60s window -> 100K more is blocked until window rolls
        assert sched.acquire_request("cloud:subq", timeout=0.05, estimated_input_tokens=100_000) is None
        clock["now"] += 61.0
        t3 = sched.acquire_request("cloud:subq", timeout=0.2, estimated_input_tokens=100_000)
        assert t3 is not None
        sched.release_request(t3)


# ── Step 6: Telemetry & AuditLog Wiring ──────────────────────────────


class TestTelemetryAndAuditWiring:
    def test_telemetry_records_cached_reasoning_cost_and_audit_log(self, tmp_path: Path, monkeypatch):
        store = TokenTelemetryStore()
        store.init(tmp_path / "tel.db")
        audit = AuditLog()
        audit.init(tmp_path / "audit.db")

        monkeypatch.setattr("prep.core.audit_log.get_audit_log", lambda: audit)
        monkeypatch.setattr("prep.services.pipeline.scheduler.pipeline_scheduler._slots", {})

        client = LLMClient(
            "https://api.subq.ai/v1", "subq-savant-1.4",
            provider="openai-compatible", endpoint_id="ep-subq",
        )
        client._telemetry_store = store
        monkeypatch.setattr(
            requests.Session,
            "post",
            lambda self_sess, *a, **kw: _FakeHTTPResp(200, {
                "choices": [{"message": {"content": '{"k": 1}'}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 1_000_000,
                    "completion_tokens": 200_000,
                    "prompt_tokens_details": {"cached_tokens": 500_000},
                    "completion_tokens_details": {"reasoning_tokens": 100_000},
                },
            }),
        )

        with set_telemetry_context("proj-x", "concepts"):
            fn = inherit_telemetry_context(lambda: client.generate("Hi", stream=False))
            th = threading.Thread(target=fn)
            th.start()
            th.join(timeout=5)

        agg = store.get_aggregated_usage("proj-x")
        assert agg["concepts"]["cached_tokens"] == 500_000
        assert agg["concepts"]["reasoning_tokens"] == 100_000
        # 500K * $0.10 + 500K * $0.01 + 200K * $0.50 = 0.05 + 0.005 + 0.10 = $0.155
        assert agg["concepts"]["cost_usd"] == pytest.approx(0.155)

        usage = audit.get_token_usage(project_id="proj-x")
        assert usage["total_tokens"] == 1_200_000
        assert usage["call_count"] == 1
        store.close()


# ── Step 7: Router Discovery & Test Fixes ────────────────────────────


class TestRouterDiscoveryAndTests:
    def test_proxy_models_filters_snap_enriches_savant_and_persists(self, monkeypatch):
        from prep.api.routers.llm import LLMProxyRequest, proxy_models

        saved_store = {
            "llm_config": {
                "model_context_cache": {},
                "saved_endpoints": [
                    {"id": "ep-subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1"},
                ],
            },
        }
        monkeypatch.setattr("prep.server._load_ui_config", lambda: saved_store)
        monkeypatch.setattr("prep.server._save_ui_config", lambda cfg: saved_store.update(cfg))
        monkeypatch.setattr(
            "prep.api.routers.llm.requests.get",
            lambda *a, **kw: _FakeHTTPResp(200, {
                "data": [
                    {"id": "subq-savant-1.4"},
                    {"id": "subq-snap-1.3"},
                ],
            }),
        )

        out = proxy_models(LLMProxyRequest(
            provider="openai-compatible",
            url="https://api.subq.ai/v1",
            api_key="k",
            endpoint_id="ep-subq",
        ))
        data = out["data"]
        assert data["models"] == ["subq-savant-1.4"]
        assert data["filtered_non_chat_models"] == ["subq-snap-1.3"]
        detail = data["model_details"][0]
        assert detail["context_tokens"] == 4_194_304
        assert detail["context_window"] == "4.2M"
        assert detail["max_output_tokens"] == 65_536
        # Persisted directly on saved_endpoints and model_context_cache
        ep_models = saved_store["llm_config"]["saved_endpoints"][0]["models"]
        assert ep_models[0]["context_tokens"] == 4_194_304
        assert saved_store["llm_config"]["model_context_cache"]["subq-savant-1.4"] == 4_194_304

    def test_proxy_models_anthropic_uses_x_api_key_and_v1_models(self, monkeypatch):
        from prep.api.routers.llm import LLMProxyRequest, proxy_models

        seen: dict[str, Any] = {}

        def _get(url, headers=None, **kw):
            seen["url"] = url
            seen["headers"] = dict(headers or {})
            return _FakeHTTPResp(200, {"data": [{"id": "claude-4.6-sonnet"}]})

        monkeypatch.setattr("prep.api.routers.llm.requests.get", _get)
        out = proxy_models(LLMProxyRequest(
            provider="anthropic", url="https://api.anthropic.com", api_key="sk-ant",
        ))
        assert seen["url"] == "https://api.anthropic.com/v1/models"
        assert seen["headers"]["x-api-key"] == "sk-ant"
        assert seen["headers"]["anthropic-version"] == "2023-06-01"
        assert out["data"]["models"] == ["claude-4.6-sonnet"]

    def test_proxy_test_model_omits_max_tokens_5_for_always_reasoning_model(self, monkeypatch):
        from prep.api.routers.llm import LLMModelTestRequest, proxy_test_model

        sent: dict[str, Any] = {}

        def _post(url, headers=None, json=None, **kw):
            sent["url"] = url
            sent["body"] = dict(json or {})
            return _FakeHTTPResp(200, {"choices": [{"message": {"content": "Hi"}}]})

        monkeypatch.setattr("prep.api.routers.llm.requests.post", _post)
        res = proxy_test_model(LLMModelTestRequest(
            provider="openai-compatible",
            url="https://api.subq.ai/v1",
            model="subq-savant-latest",
            api_key="k",
            slot="large_model",
        ))
        assert res["data"]["success"] is True
        assert "max_tokens" not in sent["body"]
        assert sent["body"]["reasoning_effort"] == "low"
        assert res["data"]["recommendations"]["detected_context_window"] == 4_194_304
