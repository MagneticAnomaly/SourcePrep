"""An answer cut at the output limit on the Ollama path (Phase 155J).

The fresh baseline of 2026-12-16 ran Labor Ethics with ``deepseek-v4-pro:cloud`` in Deep
reasoning, through Ollama. Its request for 17 documents was sent with ``num_predict``
10,700 (600 tokens a file and 500 for the wrapper) and came back with 10,700 output
tokens: 47,123 characters that stop inside a string of the fifteenth entry. The first
baseline's request returned 10,700 output tokens too. Ollama says so in the closing line
of the response (``done_reason: "length"``), and the client did not read it. So the
enricher, which drops the last entry of a cut answer and asks for that file again, kept
the half-written entry as a row. The request that asked again for the two files left out
was cut at its own limit of 2,048 tokens, and both of its rows were counted.

Two things are fixed here. The client records why an Ollama answer ended and logs an
answer cut at the limit, as it does for the other providers. A document batch reserves
1,200 output tokens a file: the fifteen entries deepseek wrote average 713 tokens, and
the two files left for the second request did not fit in 1,024 each.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

import pytest

from prep.core.epistemic_enrichment import EpistemicEnricher
from prep.core.llm_client import LLMClient, answer_was_cut
from prep.core.model_capabilities import resolve_caps
from tests.test_p155h_cut_batch_answers import (
    CLIENT_LOG,
    ENRICH_LOG,
    _answer,
    _doc_nodes,
    _messages,
    _Resp,
    _rows_for,
    _Tier,
    _wire,
)

OLLAMA_URL = "http://localhost:11434"
DEEPSEEK = "deepseek-v4-pro:cloud"

# What a batch of documents reserves: 1,200 tokens a file and 500 for the wrapper.
PER_DOCUMENT, WRAPPER = 1_200, 500
# The baseline's cut answer: 10,700 tokens less the wrapper, over the 15 entries it holds.
ENTRY_DEEPSEEK_WROTE = 713


def _ollama_client() -> LLMClient:
    client = LLMClient(OLLAMA_URL, DEEPSEEK, provider="ollama")
    client._model_slot = "large"
    return client


def _closing_line(text: str, *, done_reason: str | None, eval_count: int = 900) -> _Resp:
    """A whole Ollama answer: with ``stream: false`` it is one line that is also the closing one."""
    line: dict[str, Any] = {
        "model": DEEPSEEK, "response": text, "done": True,
        "prompt_eval_count": 2_000, "eval_count": eval_count, "total_duration": 4_000_000_000,
    }
    if done_reason is not None:
        line["done_reason"] = done_reason
    return _Resp(200, line, text=json.dumps(line))


# ── The client ───────────────────────────────────────────────────────────────────────────


class TestOllamaAnswerCutAtTheOutputLimit:
    def test_an_answer_that_stopped_at_the_limit_is_marked_as_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _ollama_client()
        _wire(monkeypatch, client, [_closing_line("one, two, three,", done_reason="length", eval_count=8)])

        text, _tokens = client.generate("Count to fifty.", num_predict=8)

        assert text == "one, two, three,"
        assert answer_was_cut(client.last_response_meta)

    def test_a_complete_answer_is_not_marked_as_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _ollama_client()
        _wire(monkeypatch, client, [_closing_line("ok", done_reason="stop", eval_count=2)])

        client.generate("Reply with ok.", num_predict=400)

        assert client.last_response_meta["finish_reason"] == "stop"
        assert not answer_was_cut(client.last_response_meta)

    def test_a_cut_answer_is_logged_with_the_limit_and_the_tokens_written(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    ):
        client = _ollama_client()
        _wire(monkeypatch, client, [_closing_line("x" * 47_123, done_reason="length", eval_count=10_700)])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            client.generate("Describe 17 documents.", num_predict=10_700)

        cut = [m for m in _messages(caplog) if "was cut at the output limit" in m]
        assert len(cut) == 1
        assert DEEPSEEK in cut[0]
        assert "limit of 10700 tokens (10700 output tokens" in cut[0]
        assert "47123 characters of answer" in cut[0]

    def test_a_complete_answer_is_not_logged_as_cut(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    ):
        client = _ollama_client()
        _wire(monkeypatch, client, [_closing_line("ok", done_reason="stop", eval_count=2)])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            client.generate("Reply with ok.", num_predict=400)

        assert not [m for m in _messages(caplog) if "was cut at the output limit" in m]

    def test_a_complete_answer_after_a_cut_one_is_not_marked_as_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _ollama_client()
        _wire(monkeypatch, client, [
            _closing_line("one, two,", done_reason="length", eval_count=8),
            _closing_line("ok", done_reason="stop", eval_count=2),
        ])

        client.generate("Count to fifty.", num_predict=8)
        client.generate("Reply with ok.", num_predict=400)

        assert not answer_was_cut(client.last_response_meta)

    def test_an_answer_whose_closing_line_gives_no_reason_is_not_marked_as_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _ollama_client()
        _wire(monkeypatch, client, [_closing_line("ok", done_reason=None, eval_count=2)])

        text, _tokens = client.generate("Reply with ok.", num_predict=400)

        assert text == "ok"
        assert not answer_was_cut(client.last_response_meta)


# ── Batched enrichment of documents through Ollama ───────────────────────────────────────


class _OllamaTier(_Tier):
    """A batched tier whose requests go to deepseek through Ollama."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nodes: list[dict[str, Any]]):
        super().__init__(tmp_path, monkeypatch, nodes)
        self.client = _ollama_client()
        self.enricher = EpistemicEnricher(self.client, tmp_path, tmp_path)
        monkeypatch.setattr(self.enricher, "_write_epistemic", lambda *a, **kw: None)


def _doc_tier(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, count: int) -> _OllamaTier:
    return _OllamaTier(tmp_path, monkeypatch, _doc_nodes(tmp_path, count))


def _files_asked(body: dict[str, Any]) -> list[str]:
    return re.findall(r"^=== DOC FILE \d+: (.+?) ===$", str(body["prompt"]), flags=re.MULTILINE)


def _complete(rows: list[dict[str, Any]]) -> _Resp:
    return _closing_line(_answer(rows), done_reason="stop", eval_count=700 * len(rows))


def _cut_inside_the_entry_after(tier: _Tier, numbers: list[int], *, limit: int) -> _Resp:
    """An answer with whole entries for ``numbers`` that stops in a string of the next file's entry."""
    half = (
        f'{{"id":{numbers[-1] + 1},"file":"{tier.paths[numbers[-1]]}",'
        '"extended_summary":"Half of a summary from the first answer.","domain_tags":["guide"],'
        '"decision_chains":[{"decision":"d","rationale":"39 states share ZCTAs across state lines, so postal code alone'
    )
    text = _answer(_rows_for(tier, numbers))[: -len("]}")] + "," + half
    return _closing_line(text, done_reason="length", eval_count=limit)


class TestDocumentBatchCutAtTheLimitOnOllama:
    def test_the_entry_the_limit_cut_short_is_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 4)
        tier.answer_with([
            _cut_inside_the_entry_after(tier, [1, 2], limit=PER_DOCUMENT * 4 + WRAPPER),
            _complete(_rows_for(tier, [3, 4], note="second answer", renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (4, 0)
        assert _files_asked(tier.sent[1]) == tier.paths[2:]
        assert tier.summary(3) == f"Summary of {tier.paths[2]} from the second answer."

    def test_the_log_says_the_answer_was_cut(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    ):
        tier = _doc_tier(tmp_path, monkeypatch, 4)
        tier.answer_with([
            _cut_inside_the_entry_after(tier, [1, 2], limit=PER_DOCUMENT * 4 + WRAPPER),
            _complete(_rows_for(tier, [3, 4], note="second answer", renumber=True)),
        ])

        with caplog.at_level(logging.WARNING, logger=ENRICH_LOG):
            tier.run()

        asked = [m for m in _messages(caplog) if "asking again for" in m]
        assert len(asked) == 1
        assert "rows for 2 of 4 files (the answer was cut); asking again for 2" in asked[0]

    def test_a_half_written_entry_in_the_second_answer_is_not_saved_as_a_row(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    ):
        tier = _doc_tier(tmp_path, monkeypatch, 4)
        second = _OllamaTier(tmp_path, monkeypatch, tier.nodes[2:])
        tier.answer_with([
            _cut_inside_the_entry_after(tier, [1, 2], limit=PER_DOCUMENT * 4 + WRAPPER),
            _cut_inside_the_entry_after(second, [1], limit=PER_DOCUMENT * 2 + WRAPPER),
        ])

        with caplog.at_level(logging.WARNING, logger=ENRICH_LOG):
            tier.run()

        assert (tier.done, tier.failed) == (3, 1)
        assert tier.nodes[3]["id"] not in tier.rows
        assert any(f"no row after asking again for 1 of 4 files: {tier.paths[3]}" in m for m in _messages(caplog))

    def test_a_batch_of_documents_reserves_1200_tokens_a_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([_complete(_rows_for(tier, list(range(1, 9))))])

        tier.run()

        assert (tier.done, tier.failed) == (8, 0)
        assert tier.sent[0]["options"]["num_predict"] == PER_DOCUMENT * 8 + WRAPPER == 10_100

    def test_a_batch_of_17_documents_has_room_for_entries_the_size_deepseek_wrote(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ):
        tier = _doc_tier(tmp_path, monkeypatch, 17)
        tier.answer_with([_complete(_rows_for(tier, list(range(1, 18))))])

        tier.run()

        # 17 files at 1,200 is 20,900, above what the model can write in one answer.
        ceiling = resolve_caps(None, DEEPSEEK, provider="ollama", endpoint_url=OLLAMA_URL).max_output
        assert ceiling == 16_384
        assert tier.sent[0]["options"]["num_predict"] == ceiling
        assert ceiling >= ENTRY_DEEPSEEK_WROTE * 17 + WRAPPER

    def test_the_second_request_for_two_documents_reserves_1200_tokens_a_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ):
        tier = _doc_tier(tmp_path, monkeypatch, 17)
        tier.answer_with([
            _complete(_rows_for(tier, list(range(1, 16)))),
            _complete(_rows_for(tier, [16, 17], note="second answer", renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (17, 0)
        assert tier.sent[1]["options"]["num_predict"] == PER_DOCUMENT * 2 + WRAPPER == 2_900
