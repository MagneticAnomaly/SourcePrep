"""A single file's enrichment answer that was cut (Phase 155K).

Deepening asks for one file at a time. On 2026-12-16 the baseline on the frozen copy of
Labor Ethics, the first run whose client logged an Ollama answer cut at its limit, showed
two of its 20 deepening answers stopping at 2,048 output tokens: ``docs/ROADMAP.md`` after
9,162 characters and ``docs/AI_GUIDE.md`` after 9,400, both inside the ``context`` string of
a cross reference. The parser closes such an answer by hand, so each was saved as a row
with no ``tech_debt``, no ``staleness_risk`` and the default confidence of 0.5, in place of
the complete row the batched tier had written. Every earlier capture has rows with that
signature: 5 in the first baseline, 6 in its rerun (which has 6 deepening answers of
exactly 2,048 tokens) and 1 in each of SubQ runs 5 and 6, where the answer for
``docs/AI_GUIDE.md`` was stopped by the 12,000-character cap instead.

Two things are fixed here. A stream the client leaves at the character cap, or because the
answer repeats itself, is recorded as cut. And a single-file answer that was cut is asked
for once more with twice the room; when that answer is cut too, no row is saved and the
file keeps the row it had.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from prep.core.epistemic_enrichment import EpistemicEnricher, EpistemicEntry
from prep.core.llm_client import TASK_MAX_CHARS, LLMClient, answer_was_cut, batched_max_chars
from tests.test_p155h_cut_batch_answers import (
    CLIENT_LOG,
    ENRICH_LOG,
    _answer,
    _complete,
    _doc_nodes,
    _doc_tier,
    _files_asked,
    _messages,
    _pieces,
    _Resp,
    _rows_for,
    _Stream,
    _subq_client,
    _wire,
)
from tests.test_p155j_ollama_cut_answers import _closing_line, _ollama_client

# What one file's request reserves for the answer, and the cap on its characters.
ONE_FILE_TOKENS = 2_048
ONE_FILE_CHARS = TASK_MAX_CHARS["epistemic"]


def _words(count: int) -> str:
    """Prose with no repeated line and no run of whitespace."""
    return " ".join(f"word{n}" for n in range(count))


def _doc_answer(path: str, *, note: str = "first answer", context_words: int = 12) -> dict[str, Any]:
    return {
        "extended_summary": f"Summary of {path} from the {note}.",
        "domain_tags": ["guide"],
        "architecture_layer": "documentation",
        "subsystem": "docs",
        "doc_type": "guide",
        "doc_status": "current",
        "decision_chains": [{"decision": "d", "rationale": "r", "tradeoffs": "t"}],
        "cross_references": [
            {"target": f"docs/REF_{n}.md", "relationship": "references", "context": _words(context_words)}
            for n in range(1, 5)
        ],
        "tech_debt": [{"item": "stale section", "severity": "low", "context": "section 4"}],
        "staleness_risk": "low",
        "epistemic_confidence": 0.9,
    }


def _text(answer: dict[str, Any]) -> str:
    return json.dumps(answer, indent=2)


def _cut_in_the_last_cross_reference(answer: dict[str, Any]) -> str:
    """The answer as it arrives when the limit falls inside the last cross reference's context."""
    text = _text(answer)
    return text[: text.index('"tech_debt"') - 30]


class _OneFile:
    """One document sent through the single-file path against scripted answers."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: LLMClient) -> None:
        self.node = _doc_nodes(tmp_path, 1)[0]
        self.path = self.node["file_path"]
        self.client = client
        self.sent: list[dict[str, Any]] = []
        self.enricher = EpistemicEnricher(client, tmp_path, tmp_path)
        self._monkeypatch = monkeypatch
        self.row: EpistemicEntry | None = None

    def answer_with(self, answers: list[_Resp]) -> None:
        self.sent = _wire(self._monkeypatch, self.client, answers)

    def run(self) -> _OneFile:
        self.row = self.enricher.enrich_node(self.node, [], {self.node["id"]: self.node}, {}, {})
        return self


def _on_deepseek(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _OneFile:
    return _OneFile(tmp_path, monkeypatch, _ollama_client())


def _on_subq(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _OneFile:
    return _OneFile(tmp_path, monkeypatch, _subq_client())


def _cut_at_the_token_limit(one: _OneFile, *, note: str = "first answer", tokens: int = ONE_FILE_TOKENS) -> _Resp:
    text = _cut_in_the_last_cross_reference(_doc_answer(one.path, note=note))
    return _closing_line(text, done_reason="length", eval_count=tokens)


def _whole(one: _OneFile, *, note: str = "first answer") -> _Resp:
    return _closing_line(_text(_doc_answer(one.path, note=note)), done_reason="stop", eval_count=900)


def _longer_than_the_cap(one: _OneFile, *, note: str = "first answer", chars: int = 15_000) -> _Stream:
    """A complete streamed answer of about ``chars`` characters."""
    answer = _doc_answer(one.path, note=note, context_words=chars // 4 // 9)
    text = _text(answer)
    assert ONE_FILE_CHARS < len(text) < 2 * ONE_FILE_CHARS
    return _Stream(_pieces(text), completion_tokens=6_000, reasoning_tokens=2_000)


# ── The client: a stream it leaves before the model is done ─────────────────────────────


class TestStreamLeftBeforeTheAnswerEnded:
    def _ask(self, client: LLMClient, *, max_chars: int) -> str:
        text, _tokens = client.generate(
            "prompt", system="system", num_predict=2_048, json_mode=False, think=False, max_chars=max_chars,
        )
        return text

    def test_a_stream_stopped_at_the_character_cap_is_marked_as_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        _wire(monkeypatch, client, [_Stream(_pieces(_words(600)))])

        text = self._ask(client, max_chars=1_000)

        assert 1_000 < len(text) < 1_200
        assert client.last_response_meta["finish_reason"] == "max_chars"
        assert answer_was_cut(client.last_response_meta)

    def test_a_stream_shorter_than_the_cap_is_not_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        _wire(monkeypatch, client, [_Stream(_pieces(_words(100)))])

        text = self._ask(client, max_chars=1_000)

        assert text == _words(100)
        assert not answer_was_cut(client.last_response_meta)

    def test_a_stream_stopped_for_repeating_itself_is_marked_as_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        line = "this line of the answer comes back again and again without end\n"
        _wire(monkeypatch, client, [_Stream(_pieces("An opening line that is said once only.\n" + line * 40))])

        text = self._ask(client, max_chars=50_000)

        assert text.count(line.strip()) == 1
        assert client.last_response_meta["finish_reason"] == "repetition"
        assert answer_was_cut(client.last_response_meta)

    def test_an_ollama_answer_cut_back_for_repeating_itself_is_marked_as_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _ollama_client()
        line = "this line of the answer comes back again and again without end\n"
        looping = "An opening line that is said once only.\n" + line * 40
        _wire(monkeypatch, client, [_closing_line(looping, done_reason="stop")])

        text = self._ask(client, max_chars=50_000)

        assert text.count(line.strip()) == 1
        assert client.last_response_meta["finish_reason"] == "repetition"
        assert answer_was_cut(client.last_response_meta)

    def test_a_whole_ollama_answer_longer_than_the_cap_is_not_cut(self, monkeypatch: pytest.MonkeyPatch):
        # Ollama answers in one piece, so the cap has nothing to stop: the text is whole.
        client = _ollama_client()
        _wire(monkeypatch, client, [_closing_line(_words(600), done_reason="stop")])

        text = self._ask(client, max_chars=1_000)

        assert text == _words(600)
        assert not answer_was_cut(client.last_response_meta)


# ── One file, answer cut at the output token limit (deepseek through Ollama) ────────────


class TestOneFileAnswerCutAtTheTokenLimit:
    def test_a_complete_answer_is_sent_once(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        one = _on_deepseek(tmp_path, monkeypatch)
        one.answer_with([_whole(one)])

        one.run()

        assert len(one.sent) == 1
        assert one.sent[0]["options"]["num_predict"] == ONE_FILE_TOKENS
        assert one.row is not None and one.row.staleness_risk == "low"

    def test_the_cut_answer_alone_would_make_a_row_without_its_closing_fields(self):
        # What the parser recovers from the cut text: the reason it must not be saved.
        from prep.core.llm_client import _parse_json_response

        parsed = _parse_json_response(_cut_in_the_last_cross_reference(_doc_answer("docs/GUIDE_01.md")))

        assert isinstance(parsed, dict) and "cross_references" in parsed
        assert "staleness_risk" not in parsed and "epistemic_confidence" not in parsed

    def test_the_file_is_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        one = _on_deepseek(tmp_path, monkeypatch)
        one.answer_with([_cut_at_the_token_limit(one), _whole(one, note="second answer")])

        one.run()

        assert len(one.sent) == 2
        assert one.row is not None
        assert one.row.extended_summary == f"Summary of {one.path} from the second answer."

    def test_the_row_saved_has_its_closing_fields(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        one = _on_deepseek(tmp_path, monkeypatch)
        one.answer_with([_cut_at_the_token_limit(one), _whole(one, note="second answer")])

        one.run()

        assert one.row is not None
        assert one.row.staleness_risk == "low"
        assert one.row.epistemic_confidence == 0.9
        assert one.row.tech_debt == [{"item": "stale section", "severity": "low", "context": "section 4"}]
        assert len(one.row.cross_references or []) == 4

    def test_the_second_request_has_twice_the_output_limit(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        one = _on_deepseek(tmp_path, monkeypatch)
        one.answer_with([_cut_at_the_token_limit(one), _whole(one, note="second answer")])

        one.run()

        assert one.sent[1]["options"]["num_predict"] == 2 * ONE_FILE_TOKENS
        assert one.sent[1]["prompt"] == one.sent[0]["prompt"]

    def test_the_second_request_has_room_in_its_context_for_the_longer_answer(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ):
        one = _on_deepseek(tmp_path, monkeypatch)
        one.answer_with([_cut_at_the_token_limit(one), _whole(one, note="second answer")])

        one.run()

        first, second = (body["options"]["num_ctx"] for body in one.sent)
        assert second == first + ONE_FILE_TOKENS

    def test_an_answer_cut_twice_saves_no_row(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        one = _on_deepseek(tmp_path, monkeypatch)
        one.answer_with([
            _cut_at_the_token_limit(one),
            _cut_at_the_token_limit(one, note="second answer", tokens=2 * ONE_FILE_TOKENS),
        ])

        one.run()

        assert len(one.sent) == 2
        assert one.row is None

    def test_both_cuts_are_logged_with_the_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        one = _on_deepseek(tmp_path, monkeypatch)
        one.answer_with([
            _cut_at_the_token_limit(one),
            _cut_at_the_token_limit(one, note="second answer", tokens=2 * ONE_FILE_TOKENS),
        ])

        with caplog.at_level(logging.WARNING, logger=ENRICH_LOG):
            one.run()

        said = [m for m in _messages(caplog) if one.path in m]
        assert any("was cut" in m and "asking again" in m and "4096 tokens" in m for m in said), said
        assert any("was cut again" in m and "saving no row" in m for m in said), said

    def test_the_client_logs_each_cut_with_its_limit(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        one = _on_deepseek(tmp_path, monkeypatch)
        one.answer_with([
            _cut_at_the_token_limit(one),
            _cut_at_the_token_limit(one, note="second answer", tokens=2 * ONE_FILE_TOKENS),
        ])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            one.run()

        cuts = [m for m in _messages(caplog) if "was cut at the output limit" in m]
        assert ["limit of 2048 tokens" in cuts[0], "limit of 4096 tokens" in cuts[1]] == [True, True], cuts


# ── One file, stream stopped at the character cap (the SubQ model) ──────────────────────


class TestOneFileAnswerStoppedAtTheCharacterCap:
    def test_the_file_is_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        one = _on_subq(tmp_path, monkeypatch)
        one.answer_with([_longer_than_the_cap(one), _longer_than_the_cap(one, note="second answer")])

        one.run()

        assert len(one.sent) == 2

    def test_the_second_answer_may_be_twice_as_long(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        one = _on_subq(tmp_path, monkeypatch)
        one.answer_with([_longer_than_the_cap(one), _longer_than_the_cap(one, note="second answer")])

        one.run()

        # The second answer is as long as the first. It is whole only if its cap was raised.
        assert one.row is not None
        assert one.row.extended_summary == f"Summary of {one.path} from the second answer."
        assert one.row.staleness_risk == "low"
        assert one.row.epistemic_confidence == 0.9

    def test_an_answer_longer_than_twice_the_cap_saves_no_row(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        one = _on_subq(tmp_path, monkeypatch)
        far_too_long = _text(_doc_answer(one.path, context_words=1_000))
        assert len(far_too_long) > 2 * ONE_FILE_CHARS
        one.answer_with([_Stream(_pieces(far_too_long)), _Stream(_pieces(far_too_long))])

        one.run()

        assert len(one.sent) == 2
        assert one.row is None


# ── A batch of documents, stream stopped at the batch's character cap ───────────────────


class TestBatchedAnswerStoppedAtTheCharacterCap:
    def test_the_half_written_entry_is_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 3)
        rows = _rows_for(tier, [1, 2, 3])
        for row in rows:
            row["cross_references"] = [{"target": "README.md", "relationship": "references", "context": _words(1_500)}]
        cap = batched_max_chars("epistemic", 3)
        # The cap falls inside the third entry.
        assert len(_answer(rows[:2])) < cap < len(_answer(rows))
        tier.answer_with([
            _Stream(_pieces(_answer(rows))),
            _complete(_rows_for(tier, [3], note="second answer", renumber=True)),
        ])

        tier.run()

        assert len(tier.sent) == 2
        assert _files_asked(tier.sent[1]) == [tier.paths[2]]
        assert tier.summary(3) == f"Summary of {tier.paths[2]} from the second answer."
        assert (tier.done, tier.failed) == (3, 0)

