"""Request rules that differ by provider: fixed sampling, thinking effort, usage accounting.

Read on 2026-12-15:

* Subquadratic's Chat Completions page. ``temperature`` is fixed at 1; any other value is a
  400 with ``code: unsupported_value``, and ``param`` names the field.
* Anthropic's API reference for the Claude 5 models. Sampling parameters are a 400,
  ``thinking: disabled`` is a 400 on Opus 5.5 and Sonnet 5.5, effort goes in
  ``output_config.effort``, cached input is reported outside ``input_tokens``, and thinking
  spend is reported in ``usage.output_tokens_details.thinking_tokens``.

No request leaves the machine: every test replaces the client's HTTP session.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
import requests

from prep.core.cost_estimation import estimate_cost_detailed
from prep.core.llm_client import LLMClient
from prep.core.model_capabilities import (
    clear_runtime_overrides,
    parse_unsupported_param_from_error,
    resolve_caps,
)

SUBQ_URL = "https://api.subq.ai/v1"
ANTHROPIC_URL = "https://api.anthropic.com"
CLAUDE_5_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2")

# The body api.subq.ai returned on 2026-12-15 for a request with ``temperature: 0.1``.
SUBQ_TEMPERATURE_400 = {
    "error": {
        "message": "Unsupported value: 'temperature' must be 1.",
        "type": "invalid_request_error",
        "code": "unsupported_value",
        "param": "temperature",
    }
}
# Anthropic's wording for a rejected sampling parameter is not in the reference. This body
# names the field and uses none of the words the parser treats as "unsupported".
ANTHROPIC_TEMPERATURE_400 = {
    "type": "error",
    "error": {
        "type": "invalid_request_error",
        "message": "`temperature` may only be set to 1 for this model.",
    },
}


@pytest.fixture(autouse=True)
def _forget_learned_parameters():
    clear_runtime_overrides()
    yield
    clear_runtime_overrides()


class _Resp:
    def __init__(self, status_code: int, payload: Any, headers: dict[str, str] | None = None) -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.text = json.dumps(payload)

    def json(self) -> Any:
        return self._payload

    def close(self) -> None:
        pass

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def _openai_ok() -> _Resp:
    return _Resp(200, {
        "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    })


def _anthropic_ok(**usage: Any) -> _Resp:
    return _Resp(200, {
        "content": [{"type": "text", "text": "ok"}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 10, "output_tokens": 5, **usage},
    })


def _wire(monkeypatch: pytest.MonkeyPatch, client: LLMClient, responses: list[_Resp]) -> list[dict[str, Any]]:
    """Answer the client's requests from ``responses`` and return the bodies it sent."""
    sent: list[dict[str, Any]] = []
    queue = list(responses)

    def _post(url: str, json: Any = None, headers: Any = None, timeout: Any = None, **kw: Any) -> _Resp:
        sent.append(dict(json))
        return queue.pop(0)

    monkeypatch.setattr(client._session, "post", _post)
    return sent


def _subq_client(model: str = "subq-savant-1.4") -> LLMClient:
    return LLMClient(SUBQ_URL, model, provider="openai-compatible", api_key="not-a-real-key")


def _claude_client(model: str, slot: str | None = None) -> LLMClient:
    client = LLMClient(ANTHROPIC_URL, model, provider="anthropic", api_key="not-a-real-key")
    if slot:
        client._model_slot = slot
    return client


class TestCapabilities:
    def test_savant_does_not_accept_a_temperature(self):
        caps = resolve_caps(None, "subq-savant-1.4", provider="openai-compatible", endpoint_url=SUBQ_URL)
        assert caps.accepts_temperature is False

    def test_a_model_the_catalog_does_not_know_accepts_a_temperature(self):
        caps = resolve_caps(None, "acme-reasoner-1", provider="openai-compatible", endpoint_url="https://api.acme.test/v1")
        assert caps.accepts_temperature is True

    @pytest.mark.parametrize("model", CLAUDE_5_MODELS)
    def test_claude_5_models_are_in_the_catalog(self, model: str):
        caps = resolve_caps(None, model, provider="anthropic", endpoint_url=ANTHROPIC_URL)
        assert caps.context_window == 1_000_000
        assert caps.max_output == 128_000
        assert caps.reasoning.mode == "always"
        assert "low" in caps.reasoning.supported_efforts
        assert caps.accepts_temperature is False

    @pytest.mark.parametrize(
        ("model", "price_in", "price_cached_in", "price_out"),
        [
            ("claude-opus-5-5", 4.0, 0.2, 20.0),
            ("claude-sonnet-5-5", 2.0, 0.1, 10.0),
            ("claude-fable-5-2", 8.0, 0.2, 40.0),
        ],
    )
    def test_claude_5_prices(self, model: str, price_in: float, price_cached_in: float, price_out: float):
        caps = resolve_caps(None, model, provider="anthropic", endpoint_url=ANTHROPIC_URL)
        assert (caps.price_in, caps.price_cached_in, caps.price_out) == (price_in, price_cached_in, price_out)

    def test_haiku_5_5_has_no_single_price(self):
        # Its price steps up above 100K prompt tokens, which one number cannot express.
        caps = resolve_caps(None, "claude-haiku-5-5", provider="anthropic", endpoint_url=ANTHROPIC_URL)
        assert caps.price_in is None
        assert caps.price_out is None

    def test_a_claude_sonnet_5_5_call_gets_a_cost(self):
        est = estimate_cost_detailed(
            1_000_000, 10_000, model="claude-sonnet-5-5", provider="anthropic", endpoint_url=ANTHROPIC_URL,
        )
        assert est["estimated_cost_usd"] == pytest.approx(2.10)

    def test_opus_4_7_rejects_a_temperature_and_has_a_1m_window(self):
        caps = resolve_caps(None, "claude-opus-4-7", provider="anthropic", endpoint_url=ANTHROPIC_URL)
        assert caps.accepts_temperature is False
        assert caps.context_window == 1_000_000


class TestRejectedParameterParsing:
    def test_a_400_that_names_temperature_means_drop_it_whatever_the_wording(self):
        sent = ["model", "messages", "max_tokens", "temperature"]
        assert parse_unsupported_param_from_error(json.dumps(ANTHROPIC_TEMPERATURE_400), sent) == "temperature"

    def test_the_subq_error_names_temperature(self):
        sent = ["model", "messages", "temperature", "max_tokens"]
        assert parse_unsupported_param_from_error(json.dumps(SUBQ_TEMPERATURE_400), sent) == "temperature"

    def test_the_param_field_alone_is_enough(self):
        body = {"error": {"message": "Unsupported value.", "code": "unsupported_value", "param": "temperature"}}
        assert parse_unsupported_param_from_error(json.dumps(body), ["temperature", "max_tokens"]) == "temperature"

    def test_a_400_about_something_else_names_nothing(self):
        body = json.dumps({"type": "error", "error": {"type": "invalid_request_error", "message": "prompt is too long"}})
        assert parse_unsupported_param_from_error(body, ["model", "messages", "max_tokens", "temperature"]) is None


class TestOpenAICompatibleSampling:
    def test_a_savant_request_carries_no_temperature(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        sent = _wire(monkeypatch, client, [_openai_ok()])
        client.generate("Analyze", temperature=0.1)
        assert "temperature" not in sent[0]

    def test_other_models_keep_the_temperature_they_were_given(self, monkeypatch: pytest.MonkeyPatch):
        client = LLMClient("https://api.acme.test/v1", "acme-chat-1", provider="openai-compatible", api_key="not-a-real-key")
        sent = _wire(monkeypatch, client, [_openai_ok()])
        client.generate("Analyze", temperature=0.3)
        assert sent[0]["temperature"] == 0.3

    def test_a_400_naming_temperature_is_resent_without_it_and_remembered(self, monkeypatch: pytest.MonkeyPatch):
        client = LLMClient("https://api.acme.test/v1", "acme-reasoner-1", provider="openai-compatible", api_key="not-a-real-key")
        sent = _wire(monkeypatch, client, [_Resp(400, SUBQ_TEMPERATURE_400), _openai_ok(), _openai_ok()])

        text, _ = client.generate("Analyze", temperature=0.1)
        assert text == "ok"
        assert sent[0]["temperature"] == 0.1
        assert "temperature" not in sent[1]

        client.generate("Again", temperature=0.1)
        assert len(sent) == 3
        assert "temperature" not in sent[2]


class TestAnthropicRequest:
    @pytest.mark.parametrize("model", CLAUDE_5_MODELS)
    def test_a_claude_5_request_carries_no_temperature(self, monkeypatch: pytest.MonkeyPatch, model: str):
        client = _claude_client(model)
        sent = _wire(monkeypatch, client, [_anthropic_ok()])
        client.generate("Plan the swarm", temperature=0.4)
        assert "temperature" not in sent[0]

    def test_an_older_claude_keeps_its_temperature(self, monkeypatch: pytest.MonkeyPatch):
        client = _claude_client("claude-sonnet-4-6")
        sent = _wire(monkeypatch, client, [_anthropic_ok()])
        client.generate("Plan the swarm", temperature=0.4)
        assert sent[0]["temperature"] == 0.4

    def test_think_false_asks_for_the_lowest_effort(self, monkeypatch: pytest.MonkeyPatch):
        # Neither Opus 5.5 nor Sonnet 5.5 accepts ``thinking: disabled``; low effort is the floor.
        client = _claude_client("claude-sonnet-5-5", slot="coordinator")
        sent = _wire(monkeypatch, client, [_anthropic_ok()])
        client.generate("Plan the swarm", think=False)
        assert sent[0]["output_config"] == {"effort": "low"}
        assert "thinking" not in sent[0]

    @pytest.mark.parametrize(("slot", "effort"), [("coordinator", "high"), ("large", "high"), ("small", "low"), ("code", "low")])
    def test_effort_follows_the_slot(self, monkeypatch: pytest.MonkeyPatch, slot: str, effort: str):
        client = _claude_client("claude-opus-5-5", slot=slot)
        sent = _wire(monkeypatch, client, [_anthropic_ok()])
        client.generate("Summarize")
        assert sent[0]["output_config"] == {"effort": effort}

    def test_an_explicit_effort_wins_over_the_slot(self, monkeypatch: pytest.MonkeyPatch):
        client = _claude_client("claude-opus-5-5", slot="small")
        sent = _wire(monkeypatch, client, [_anthropic_ok()])
        client.generate("Summarize", reasoning_effort="max")
        assert sent[0]["output_config"] == {"effort": "max"}

    def test_a_claude_without_adaptive_thinking_gets_no_effort(self, monkeypatch: pytest.MonkeyPatch):
        # ``effort`` is an error on Sonnet 4.5 and Haiku 4.5.
        client = _claude_client("claude-sonnet-4-5", slot="large")
        sent = _wire(monkeypatch, client, [_anthropic_ok()])
        client.generate("Summarize", think=False)
        assert "output_config" not in sent[0]

    def test_thinking_gets_room_in_max_tokens(self, monkeypatch: pytest.MonkeyPatch):
        # Thinking tokens count against max_tokens, so a 2,048-token reserve can be spent
        # before the answer starts.
        client = _claude_client("claude-opus-5-5", slot="coordinator")
        sent = _wire(monkeypatch, client, [_anthropic_ok()])
        client.generate("Plan the swarm", num_predict=2048)
        assert sent[0]["max_tokens"] == 16_000

    def test_max_tokens_stays_within_the_output_cap(self, monkeypatch: pytest.MonkeyPatch):
        client = _claude_client("claude-opus-5-5", slot="large")
        sent = _wire(monkeypatch, client, [_anthropic_ok()])
        client.generate("Summarize", num_predict=200_000)
        assert sent[0]["max_tokens"] == 128_000

    def test_a_400_naming_temperature_is_resent_without_it_and_remembered(self, monkeypatch: pytest.MonkeyPatch):
        client = _claude_client("claude-opus-9")  # not in the catalog
        sent = _wire(monkeypatch, client, [_Resp(400, ANTHROPIC_TEMPERATURE_400), _anthropic_ok(), _anthropic_ok()])

        text, _ = client.generate("Plan the swarm", temperature=0.4)
        assert text == "ok"
        assert sent[0]["temperature"] == 0.4
        assert "temperature" not in sent[1]

        client.generate("Again", temperature=0.4)
        assert len(sent) == 3
        assert "temperature" not in sent[2]

    def test_any_other_400_is_raised_after_one_request(self, monkeypatch: pytest.MonkeyPatch):
        client = _claude_client("claude-opus-5-5")
        body = {"type": "error", "error": {"type": "invalid_request_error", "message": "prompt is too long"}}
        sent = _wire(monkeypatch, client, [_Resp(400, body)])
        with pytest.raises(requests.HTTPError):
            client.generate("Plan the swarm")
        assert len(sent) == 1

    def test_usage_counts_cached_input_and_thinking(self, monkeypatch: pytest.MonkeyPatch):
        client = _claude_client("claude-sonnet-5-5", slot="large")
        _wire(monkeypatch, client, [_anthropic_ok(
            input_tokens=100,
            cache_read_input_tokens=900,
            cache_creation_input_tokens=50,
            output_tokens=400,
            output_tokens_details={"thinking_tokens": 300},
        )])
        _, total = client.generate("Summarize", system="Rules", prompt_cache_key="proj:stage")
        meta = client.last_response_meta
        assert meta["prompt_tokens"] == 1050
        assert meta["cached_tokens"] == 900
        assert meta["completion_tokens"] == 400
        assert meta["reasoning_tokens"] == 300
        assert total == 1450
