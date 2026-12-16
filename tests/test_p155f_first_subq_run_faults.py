"""Faults found by the first SubQ run on Labor Ethics (2026-12-15).

``docs/Phase155_UltraLongContextScaling/09_FIRST_SUBQ_RUN_RESULTS_2026-12-15.md`` has the run.

* The concepts stage asks for a JSON array and sends ``json_object``, which obliges an
  OpenAI-compatible model to answer with an object. Every candidate was discarded.
* A single-file enrichment answer cut at the output cap parsed to one of its nested objects
  and was saved as an empty row. The cap (3,000 characters) was below the length of a
  complete answer: the 80 answers in the baseline log run from 1,234 to 9,423 characters.
* ``subq-savant-1.4`` at ``reasoning_effort: low`` ended its turn with no answer text on
  5 of 21 replayed module-synthesis requests, and on 0 of 21 at ``high``.

The second run (same day) found two of those fixes short:

* Reading an array out of an object did not help the concepts stage. With
  ``json_object`` and a prompt that asks for an array, the model writes one object whose
  keys repeat, concept after concept. With the prompt asking for an object, as the
  request format does, 3 workers returned 37 candidates.
* At ``high`` the model still ended 9 of 60 module-synthesis turns with no answer text.
  The client asks again once.

No request leaves the machine: every test replaces the client's HTTP session.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest
import requests

from prep.core.concept_generate_grounding import build_worker_scopes
from prep.core.concept_generate_prompt import build_worker_payload, build_worker_prompt
from prep.core.concept_synthesizer import (
    SYNTH_SYSTEM_PROMPT,
    Grounding,
    build_synthesis_prompt,
    parse_synthesis_response,
)
from prep.core.docs_grounding import DocsGrounding
from prep.core.epistemic_enrichment import EpistemicEnricher
from prep.core.llm_client import TASK_MAX_CHARS, LLMClient, _parse_json_response
from prep.core.model_capabilities import clear_runtime_overrides, resolve_caps

SUBQ_URL = "https://api.subq.ai/v1"
ANTHROPIC_URL = "https://api.anthropic.com"
OLLAMA_URL = "http://localhost:11434"

# The longest of the 80 single-file enrichment answers in the baseline run's daemon log.
LONGEST_ANSWER_SEEN = 9_423

SUMMARY = (
    "Generates firebase.json and public/_headers from public/chapters.json for single-site "
    "and multi-site hosting. It validates each active chapter's campaign URLs, emits hosting "
    "targets with redirects and rewrites, and writes one strict CSP to every target. Run "
    "with --check it exits non-zero when the generated files differ from the registry."
)

ENRICHMENT_ANSWER: dict[str, Any] = {
    "extended_summary": SUMMARY,
    "domain_tags": ["hosting-config", "security-headers", "chapter-routing", "build-tooling"],
    "architecture_layer": "build",
    "subsystem": "hosting-config-generator",
    "design_patterns": ["generator", "verifier", "single-source-of-truth"],
    "cross_references": [
        {
            "target": f"docs/GUIDE_{n}.md",
            "relationship": "references",
            "context": f"Section {n} explains, in order, how hosting targets, redirects and headers are derived.",
        }
        for n in range(8)
    ],
    "tech_debt": [
        {
            "issue": f"Unchecked assumption number {n} about the registry format",
            "severity": "low",
            "context": "JSON.parse errors surface as raw exceptions, without a message that names the file.",
        }
        for n in range(4)
    ],
    "staleness_risk": "medium",
    "epistemic_confidence": 0.92,
}
ANSWER_TEXT = json.dumps(ENRICHMENT_ANSWER, indent=2)


@pytest.fixture(autouse=True)
def _forget_learned_parameters():
    clear_runtime_overrides()
    yield
    clear_runtime_overrides()


class _Resp:
    def __init__(self, status_code: int, payload: Any = None, *, text: str | None = None) -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers: dict[str, str] = {}
        self.text = text if text is not None else json.dumps(payload)

    def json(self) -> Any:
        return self._payload

    def close(self) -> None:
        pass

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class _Stream(_Resp):
    """A streamed chat completion: one content delta per piece, then the usage chunk."""

    def __init__(self, pieces: list[str]) -> None:
        super().__init__(200, None, text="")
        self.headers = {"Content-Type": "text/event-stream"}
        chunks: list[dict[str, Any]] = [{"choices": [{"delta": {"content": p}}]} for p in pieces]
        chunks.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        chunks.append({"choices": [], "usage": {"prompt_tokens": 900, "completion_tokens": 2400}})
        self._lines = [f"data: {json.dumps(c)}" for c in chunks] + ["data: [DONE]"]

    def iter_lines(self, decode_unicode: bool = True):
        yield from self._lines


def _openai_ok() -> _Resp:
    return _Resp(200, {
        "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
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


def _subq_client(slot: str | None = None) -> LLMClient:
    client = LLMClient(SUBQ_URL, "subq-savant-1.4", provider="openai-compatible", api_key="not-a-real-key")
    if slot:
        client._model_slot = slot
    return client


def _concept(title: str) -> dict[str, Any]:
    return {
        "title": title,
        "category": "architecture",
        "counter_evidence": "ce",
        "falsification": "fa",
        "tier_pairwise": "closer_to_lower",
        "tier": "T2",
        "anchors": ["src/x.py"],
        "refined_content": "rc",
    }


class TestConceptArrayInsideAnObject:
    def test_an_array_under_a_concepts_key_is_read(self):
        text = json.dumps({"concepts": [_concept("A"), _concept("B")]})
        assert [c.title for c in parse_synthesis_response(text)] == ["A", "B"]

    def test_the_only_array_in_an_object_is_read_whatever_its_key(self):
        text = json.dumps({"cross_cutting": [_concept("A")]})
        assert [c.title for c in parse_synthesis_response(text)] == ["A"]

    def test_the_concepts_key_wins_over_another_array(self):
        text = json.dumps({"notes": ["checked the audit findings"], "concepts": [_concept("A")]})
        assert [c.title for c in parse_synthesis_response(text)] == ["A"]

    def test_a_fenced_object_is_read(self):
        text = "```json\n" + json.dumps({"concepts": [_concept("A")]}, indent=2) + "\n```"
        assert [c.title for c in parse_synthesis_response(text)] == ["A"]

    def test_two_arrays_with_no_concepts_key_are_refused(self):
        text = json.dumps({"first": [_concept("A")], "second": [_concept("B")]})
        assert parse_synthesis_response(text) == []

    def test_an_object_with_an_empty_array_gives_no_concepts(self):
        assert parse_synthesis_response('{"concepts": []}') == []


class TestCutAnswerParsing:
    def test_a_complete_answer_parses_to_all_its_fields(self):
        assert _parse_json_response(ANSWER_TEXT) == ENRICHMENT_ANSWER

    @pytest.mark.parametrize("kept", [0.45, 0.6, 0.75, 0.9])
    def test_an_answer_cut_inside_a_nested_object_keeps_its_top_level_fields(self, kept: float):
        cut = ANSWER_TEXT[: int(len(ANSWER_TEXT) * kept)]

        parsed = _parse_json_response(cut)

        assert parsed is not None
        assert parsed["extended_summary"] == SUMMARY
        assert parsed["architecture_layer"] == "build"
        assert parsed["domain_tags"] == ENRICHMENT_ANSWER["domain_tags"]

    def test_a_cut_answer_keeps_the_nested_entries_that_were_complete(self):
        cut = ANSWER_TEXT[: ANSWER_TEXT.index("docs/GUIDE_5.md")]

        parsed = _parse_json_response(cut)

        assert parsed is not None
        assert [ref["target"] for ref in parsed["cross_references"]] == [f"docs/GUIDE_{n}.md" for n in range(5)]

    def test_a_cut_answer_inside_a_code_fence_keeps_its_top_level_fields(self):
        fenced = "```json\n" + ANSWER_TEXT
        cut = fenced[: int(len(fenced) * 0.6)]

        parsed = _parse_json_response(cut)

        assert parsed is not None
        assert parsed["extended_summary"] == SUMMARY

    def test_json_after_prose_that_contains_braces_is_still_found(self):
        text = 'The module exports {named} helpers and nothing else.\n{"a": 1, "b": {"c": 2}}'
        assert _parse_json_response(text) == {"a": 1, "b": {"c": 2}}


def _enricher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str) -> EpistemicEnricher:
    client = _subq_client("large")
    monkeypatch.setattr(client, "generate", lambda *a, **kw: (answer, 100))
    return EpistemicEnricher(client, tmp_path, tmp_path)


class TestEnrichmentRowFromOneFile:
    def test_a_cut_answer_still_fills_the_row(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        cut = ANSWER_TEXT[: int(len(ANSWER_TEXT) * 0.75)]
        enricher = _enricher(tmp_path, monkeypatch, cut)

        entry = enricher._call_and_parse("file:scripts/build.mjs", "scripts/build.mjs", "prompt")

        assert entry is not None
        assert entry.extended_summary == SUMMARY
        assert entry.architecture_layer == "build"
        assert entry.subsystem == "hosting-config-generator"

    def test_an_answer_with_none_of_the_rows_fields_saves_no_row(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        fragment = json.dumps({"target": "docs/GUIDE_1.md", "relationship": "references", "context": "x"})
        enricher = _enricher(tmp_path, monkeypatch, fragment)

        assert enricher._call_and_parse("file:scripts/build.mjs", "scripts/build.mjs", "prompt") is None


class TestSingleFileOutputCap:
    def test_the_longest_answer_seen_is_not_cut_on_a_streamed_response(self, monkeypatch: pytest.MonkeyPatch):
        answer = json.dumps({"extended_summary": "s" * LONGEST_ANSWER_SEEN})[:LONGEST_ANSWER_SEEN]
        pieces = [answer[i : i + 97] for i in range(0, len(answer), 97)]
        client = _subq_client("large")
        _wire(monkeypatch, client, [_Stream(pieces)])

        text, _ = client.generate("p", json_mode=False, think=False, max_chars=TASK_MAX_CHARS["epistemic"])

        assert text == answer

    def test_an_ollama_answer_over_the_cap_still_records_its_usage(self, monkeypatch: pytest.MonkeyPatch):
        # Ollama Cloud returns the whole answer as one NDJSON line, so the usage is in hand.
        line = {"response": "w" * 13_000, "done": True, "prompt_eval_count": 500, "eval_count": 3_000}
        client = LLMClient(OLLAMA_URL, "deepseek-v4-pro:cloud", provider="ollama")
        _wire(monkeypatch, client, [_Resp(200, None, text=json.dumps(line))])
        recorded: list[tuple[int, int, int]] = []
        monkeypatch.setattr(
            client, "_record_telemetry",
            lambda prompt, completion, total, **kw: recorded.append((prompt, completion, total)),
        )

        _, tokens = client.generate("p", json_mode=False, think=False, max_chars=12_000)

        assert recorded == [(500, 3_000, 3_500)]
        assert tokens == 3_500


class TestReasoningEffortFloor:
    def test_savant_declares_high_as_the_lowest_effort_to_send(self):
        caps = resolve_caps(None, "subq-savant-1.4", provider="openai-compatible", endpoint_url=SUBQ_URL)
        assert caps.reasoning.min_effort == "high"

    @pytest.mark.parametrize("slot", [None, "small", "code", "large", "coordinator"])
    def test_a_call_that_asks_for_no_thinking_goes_to_savant_at_high(self, monkeypatch: pytest.MonkeyPatch, slot):
        client = _subq_client(slot)
        sent = _wire(monkeypatch, client, [_openai_ok()])

        client.generate("p", think=False)

        assert sent[0]["reasoning_effort"] == "high"

    def test_a_small_slot_call_goes_to_savant_at_high(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("small")
        sent = _wire(monkeypatch, client, [_openai_ok()])

        client.generate("p")

        assert sent[0]["reasoning_effort"] == "high"

    def test_an_explicit_low_is_raised_to_the_floor(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("large")
        sent = _wire(monkeypatch, client, [_openai_ok()])

        client.generate("p", reasoning_effort="low")

        assert sent[0]["reasoning_effort"] == "high"

    def test_an_effort_above_the_floor_is_kept(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("large")
        sent = _wire(monkeypatch, client, [_openai_ok()])

        client.generate("p", reasoning_effort="max")

        assert sent[0]["reasoning_effort"] == "max"

    def test_a_model_with_no_floor_still_gets_its_lowest_effort(self, monkeypatch: pytest.MonkeyPatch):
        client = LLMClient(ANTHROPIC_URL, "claude-opus-5-5", provider="anthropic", api_key="not-a-real-key")
        answer = _Resp(200, {
            "content": [{"type": "text", "text": "ok"}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 5},
        })
        sent = _wire(monkeypatch, client, [answer])

        client.generate("p", think=False)

        assert sent[0]["output_config"] == {"effort": "low"}


def _no_answer(reasoning_tokens: int = 219) -> _Resp:
    """HTTP 200, ``finish_reason: stop``, reasoning spent and no content: what SubQ sent."""
    return _Resp(200, {
        "choices": [{"message": {"content": ""}, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": 48_147,
            "completion_tokens": reasoning_tokens + 1,
            "completion_tokens_details": {"reasoning_tokens": reasoning_tokens},
        },
    })


class TestTurnThatEndsWithNoAnswer:
    def test_it_is_logged_with_the_model_and_the_reasoning_spend(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = _subq_client("large")
        _wire(monkeypatch, client, [_no_answer(309), _no_answer(309)])

        with caplog.at_level(logging.WARNING, logger="prep.core.llm_client"):
            text, _ = client.generate("p", json_mode=False)

        assert text == ""
        messages = [r.getMessage() for r in caplog.records]
        assert any("no answer text" in m and "subq-savant-1.4" in m and "309" in m for m in messages)

    def test_an_ordinary_answer_is_not_logged(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = _subq_client("large")
        _wire(monkeypatch, client, [_openai_ok()])

        with caplog.at_level(logging.WARNING, logger="prep.core.llm_client"):
            client.generate("p", json_mode=False)

        assert not any("no answer text" in r.getMessage() for r in caplog.records)


class TestTurnThatEndsWithNoAnswerIsAskedAgain:
    def test_the_second_answer_is_returned(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("large")
        sent = _wire(monkeypatch, client, [_no_answer(), _openai_ok()])

        text, tokens = client.generate("p", json_mode=False)

        assert text == "ok"
        assert len(sent) == 2
        assert sent[0] == sent[1]
        assert tokens == (48_147 + 220) + (10 + 5)

    def test_it_is_asked_again_once_only(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("large")
        sent = _wire(monkeypatch, client, [_no_answer(), _no_answer(108), _openai_ok()])

        text, _ = client.generate("p", json_mode=False)

        assert text == ""
        assert len(sent) == 2

    def test_both_requests_have_their_usage_recorded(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("large")
        _wire(monkeypatch, client, [_no_answer(), _openai_ok()])
        recorded: list[tuple[int, int]] = []
        monkeypatch.setattr(
            client, "_record_telemetry",
            lambda prompt, completion, total, **kw: recorded.append((prompt, completion)),
        )

        client.generate("p", json_mode=False)

        assert recorded == [(48_147, 220), (10, 5)]

    def test_an_ordinary_answer_is_sent_once(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("large")
        sent = _wire(monkeypatch, client, [_openai_ok(), _openai_ok()])

        client.generate("p", json_mode=False)

        assert len(sent) == 1

    def test_an_empty_answer_from_a_model_that_did_not_reason_is_not_asked_again(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("large")
        sent = _wire(monkeypatch, client, [_no_answer(0), _openai_ok()])

        text, _ = client.generate("p", json_mode=False)

        assert text == ""
        assert len(sent) == 1

    def test_the_flag_from_one_call_does_not_reach_the_next(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client("large")
        sent = _wire(monkeypatch, client, [_no_answer(), _no_answer(), _openai_ok()])

        client.generate("p", json_mode=False)
        client.generate("q", json_mode=False)

        assert len(sent) == 3


class TestConceptPromptsAskForAnObject:
    """``json_object`` and a prompt that asks for an array disagree; the model flattens the array."""

    def test_the_system_prompt_asks_for_an_object_holding_a_concepts_list(self):
        assert '{"concepts": [' in SYNTH_SYSTEM_PROMPT
        assert "JSON ARRAY" not in SYNTH_SYSTEM_PROMPT

    def test_the_worker_prompt_asks_for_the_same_object(self):
        scope = build_worker_scopes(1)[0]
        payload = build_worker_payload(scope, grounding=Grounding(project_name="empty"), docs=DocsGrounding())

        _system, user = build_worker_prompt(payload)

        assert '{"concepts": [' in user
        assert "JSON ARRAY" not in user

    def test_the_single_call_prompt_asks_for_the_same_object(self):
        _system, user = build_synthesis_prompt(Grounding(project_name="empty"))

        assert '{"concepts": [' in user
        assert "JSON array" not in user

    def test_a_cut_object_keeps_the_concepts_that_were_complete(self):
        whole = json.dumps({"concepts": [_concept("First claim"), _concept("Second claim"), _concept("Third claim")]})
        cut = whole[: whole.index("Third claim") + 3]

        assert [c.title for c in parse_synthesis_response(cut)] == ["First claim", "Second claim"]

    def test_an_array_with_no_object_around_it_is_still_read(self):
        answer = json.dumps([_concept("First claim"), _concept("Second claim")])

        assert [c.title for c in parse_synthesis_response(answer)] == ["First claim", "Second claim"]


class TestRateLimitCode:
    def test_the_code_in_a_429_body_is_logged(self, monkeypatch: pytest.MonkeyPatch, caplog):
        monkeypatch.setattr("prep.core.cloud_retry.CloudRetryPolicy.sleep", lambda self, _d, abort=None: True)
        client = _subq_client("large")
        limited = _Resp(429, {"error": {
            "message": "Too many concurrent requests.",
            "type": "rate_limit_error",
            "code": "rate_limit_exceeded",
            "param": None,
        }})
        answers = iter([limited, _openai_ok()])

        with caplog.at_level(logging.INFO, logger="prep.core.llm_client"):
            client._cloud_request_with_retries(lambda: next(answers))

        assert any("rate_limit_exceeded" in r.getMessage() for r in caplog.records)
