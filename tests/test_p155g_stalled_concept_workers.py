"""Faults found by the third SubQ run on Labor Ethics (2026-12-15).

The concept generation swarm sent its three requests to SubQ. One stream
ended with no answer text, no finish reason and no usage, and was read as an
empty answer without a log line. The other two streams were still open 23
minutes later: SubQ writes ``: keepalive`` comments and empty reasoning
chunks while the model works, so the client's read timeout, which counts
silence, never ran out. The swarm waited out its whole 1,500 second budget
and the stage saved no concepts.

The workers here call a real ``LLMClient`` over a fake HTTP session, so the
abort check inside the client's stream loop is the one under test.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest

from prep.core import concept_generate_swarm as gen_swarm
from prep.core.concept_generate_grounding import build_worker_scopes
from prep.core.llm_client import LLMClient, LLMRequestAborted
from prep.core.model_capabilities import clear_runtime_overrides

SUBQ_URL = "https://api.subq.example/v1"
ROLE_CHUNK = {"choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}}]}
REASONING_CHUNK = {"choices": [{"index": 0, "delta": {"reasoning": None}}]}


@pytest.fixture(autouse=True)
def _forget_learned_parameters() -> Iterator[None]:
    clear_runtime_overrides()
    yield
    clear_runtime_overrides()


def _concept(title: str, category: str) -> dict[str, Any]:
    return {
        "title": title,
        "category": category,
        "counter_evidence": "ce",
        "falsification": "fa",
        "tier_pairwise": "closer_to_lower",
        "tier": "T2",
        "anchors": ["src/x.py"],
        "refined_content": "rc",
    }


class _Stream:
    """A streamed chat completion made of the lines given."""

    status_code = 200

    def __init__(self, lines: list[str]) -> None:
        self.headers = {"Content-Type": "text/event-stream"}
        self._lines = lines
        self.closed = False

    def iter_lines(self, decode_unicode: bool = True) -> Iterator[str]:
        yield from self._lines

    def close(self) -> None:
        self.closed = True

    def raise_for_status(self) -> None:
        pass


def _data(chunk: dict[str, Any]) -> str:
    return f"data: {json.dumps(chunk)}"


def _answered(text: str) -> _Stream:
    """Content, a finish reason and the usage chunk: a complete answer."""
    return _Stream([
        _data(ROLE_CHUNK),
        _data(REASONING_CHUNK),
        _data({"choices": [{"index": 0, "delta": {"content": text}}]}),
        _data({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}),
        _data({"choices": [], "usage": {
            "prompt_tokens": 95_000, "completion_tokens": 6_000,
            "completion_tokens_details": {"reasoning_tokens": 2_700},
        }}),
        "data: [DONE]",
    ])


def _ended_with_nothing() -> _Stream:
    """The stream SubQ closed on one worker: keepalives, reasoning chunks, then nothing."""
    return _Stream([_data(ROLE_CHUNK), ": keepalive", _data(REASONING_CHUNK), ": keepalive"])


class _NeverEnds(_Stream):
    """Keepalives and reasoning chunks for as long as the client keeps reading."""

    def __init__(self) -> None:
        super().__init__([])
        self.lines_read = 0

    def iter_lines(self, decode_unicode: bool = True) -> Iterator[str]:
        yield _data(ROLE_CHUNK)
        while not self.closed:
            self.lines_read += 1
            time.sleep(0.01)
            yield ": keepalive" if self.lines_read % 2 else _data(REASONING_CHUNK)


def _client() -> LLMClient:
    client = LLMClient(SUBQ_URL, "subq-savant-1.4", provider="openai-compatible", api_key="not-a-real-key")
    client._model_slot = "large"
    return client


def _wire(monkeypatch: pytest.MonkeyPatch, client: LLMClient, responses: list[_Stream]) -> list[dict[str, Any]]:
    """Answer the client's requests from ``responses`` and return the bodies it sent."""
    sent: list[dict[str, Any]] = []
    queue = list(responses)

    def _post(url: str, json: Any = None, headers: Any = None, timeout: Any = None, **kw: Any) -> _Stream:
        sent.append(dict(json))
        return queue.pop(0)

    monkeypatch.setattr(client._session, "post", _post)
    return sent


class TestStreamThatEndsWithNothing:
    def test_it_is_asked_again_and_the_second_answer_is_returned(self, monkeypatch: pytest.MonkeyPatch):
        client = _client()
        sent = _wire(monkeypatch, client, [_ended_with_nothing(), _answered("the answer")])

        text, _ = client.generate("p", json_mode=False, stream=True)

        assert text == "the answer"
        assert len(sent) == 2
        assert sent[0] == sent[1]

    def test_it_is_logged_with_the_model(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = _client()
        _wire(monkeypatch, client, [_ended_with_nothing(), _answered("the answer")])

        with caplog.at_level(logging.WARNING, logger="prep.core.llm_client"):
            client.generate("p", json_mode=False, stream=True)

        assert any(
            "subq-savant-1.4" in r.getMessage() and "no finish reason" in r.getMessage()
            for r in caplog.records
        )

    def test_it_is_asked_again_once_only(self, monkeypatch: pytest.MonkeyPatch):
        client = _client()
        sent = _wire(monkeypatch, client, [
            _ended_with_nothing(), _ended_with_nothing(), _answered("never read"),
        ])

        text, _ = client.generate("p", json_mode=False, stream=True)

        assert text == ""
        assert len(sent) == 2

    def test_a_complete_answer_is_sent_once(self, monkeypatch: pytest.MonkeyPatch):
        client = _client()
        sent = _wire(monkeypatch, client, [_answered("the answer"), _answered("never read")])

        text, _ = client.generate("p", json_mode=False, stream=True)

        assert text == "the answer"
        assert len(sent) == 1

    def test_an_answer_the_client_cut_at_its_cap_is_not_asked_again(self, monkeypatch: pytest.MonkeyPatch):
        """A cut stream has no finish reason and no usage either, but it has text."""
        client = _client()
        long_answer = _Stream(
            [_data({"choices": [{"index": 0, "delta": {"content": "x" * 400}}]}) for _ in range(40)]
        )
        sent = _wire(monkeypatch, client, [long_answer, _answered("never read")])

        text, _ = client.generate("p", json_mode=False, stream=True, max_chars=2_000)

        assert text.startswith("x")
        assert len(sent) == 1


# A worker prompt in the run was about 340,000 characters. The client streams
# any prompt of 100,000 characters or more.
WORKER_PROMPT = "u" * 100_000


def _worker(client: LLMClient, *, timeout_s: float, gave_up: threading.Event | None = None) -> list[Any]:
    scope = build_worker_scopes(3)[0]
    return gen_swarm._run_one_worker(
        llm=client, system="s", user=WORKER_PROMPT, scope=scope, timeout_s=timeout_s,
        gave_up=gave_up if gave_up is not None else threading.Event(),
    )


def _concepts_answer() -> _Stream:
    category = build_worker_scopes(3)[0].categories[0]
    return _answered(json.dumps({"concepts": [_concept("One", category), _concept("Two", category)]}))


class TestConceptWorkerTimeLimit:
    def test_a_worker_whose_stream_never_ends_is_stopped_and_asked_again(self, monkeypatch: pytest.MonkeyPatch):
        client = _client()
        stalled = _NeverEnds()
        sent = _wire(monkeypatch, client, [stalled, _concepts_answer()])

        started = time.monotonic()
        concepts = _worker(client, timeout_s=0.3)

        assert [c.title for c in concepts] == ["One", "Two"]
        assert len(sent) == 2
        assert stalled.closed
        assert time.monotonic() - started < 5

    def test_the_second_ask_is_logged_with_the_worker(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = _client()
        _wire(monkeypatch, client, [_NeverEnds(), _concepts_answer()])

        with caplog.at_level(logging.WARNING, logger="prep.core.concept_generate_swarm"):
            _worker(client, timeout_s=0.3)

        label = build_worker_scopes(3)[0].label
        assert any(label in r.getMessage() and "asking again" in r.getMessage() for r in caplog.records)

    def test_a_worker_is_asked_again_once_only(self, monkeypatch: pytest.MonkeyPatch):
        client = _client()
        sent = _wire(monkeypatch, client, [_NeverEnds(), _NeverEnds(), _concepts_answer()])

        started = time.monotonic()
        with pytest.raises(LLMRequestAborted):
            _worker(client, timeout_s=0.3)

        assert len(sent) == 2
        assert time.monotonic() - started < 5

    def test_a_worker_stopped_because_the_swarm_gave_up_is_not_asked_again(self, monkeypatch: pytest.MonkeyPatch):
        client = _client()
        sent = _wire(monkeypatch, client, [_NeverEnds(), _concepts_answer()])
        gave_up = threading.Event()
        threading.Timer(0.2, gave_up.set).start()

        with pytest.raises(LLMRequestAborted):
            _worker(client, timeout_s=30.0, gave_up=gave_up)

        assert len(sent) == 1

    def test_a_worker_that_answers_in_time_is_asked_once(self, monkeypatch: pytest.MonkeyPatch):
        client = _client()
        sent = _wire(monkeypatch, client, [_concepts_answer(), _concepts_answer()])

        concepts = _worker(client, timeout_s=30.0)

        assert len(concepts) == 2
        assert len(sent) == 1

    def test_two_asks_and_the_wait_for_the_first_worker_fit_in_the_swarm_budget(self):
        from prep.core.prefix_gate import PrefixCacheGate

        warm_wait = PrefixCacheGate().warm_timeout_s
        assert 2 * gen_swarm.DEFAULT_PER_WORKER_TIMEOUT_S + warm_wait <= gen_swarm.DEFAULT_TOTAL_TIMEOUT_S

    def test_the_limit_is_above_the_slowest_healthy_worker_measured(self):
        """A healthy SubQ worker at high effort took 207 s in the replay of this run."""
        assert gen_swarm.DEFAULT_PER_WORKER_TIMEOUT_S >= 2 * 207
