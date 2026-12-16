"""Faults the fourth and fifth SubQ runs on Labor Ethics found (2026-12-16).

``docs/Phase155_UltraLongContextScaling/10_SUBQ_RUNS_2_TO_4_RESULTS_2026-12-16.md`` has run
4. One batched enrichment request for 17 documents came back with rows for 3 of them.

* The request's recorded output is 26,700 tokens, which is the limit it was sent with
  (600 a file, 500, and 16,000 for reasoning). The client hands on an answer that was cut
  at the limit without a log line.
* The same request needs about 10,500 answer tokens when it goes well (10,515 in a replay
  the next morning, 11,732 and 11,894 in runs 2 and 3). The cut answer had 17,179 and
  three rows. A fourth entry with so much as its ``id`` written would have made a fourth
  row, so about 15,000 tokens went either between the third entry and the fourth (a run
  of whitespace) or into a member of the third that never ended. The body was not kept,
  so which of the two is not known. Nothing in the client stops a run of whitespace.
* A file with no row in a batched answer was counted as failed. It was not named in the
  log and not asked for again.

Runs 3, 4 and 5 had four requests fail the instant they were sent, with
``RemoteDisconnected('Remote end closed connection without response')``. That fits a
request sent on a kept-alive connection the provider had closed. The client did not send
it again. A batch was halved for it in runs 3 and 5, and in runs 4 and 5 the editorial
curator fell back to its rule-based pass.

No request leaves the machine. Every test replaces the client's HTTP session, except one
that talks to a server it starts on 127.0.0.1.
"""

from __future__ import annotations

import http.client
import json
import logging
import re
import socket
import threading
from pathlib import Path
from typing import Any

import pytest
import requests
import urllib3

from prep.core.epistemic_enrichment import EpistemicEnricher, EpistemicEntry, _ends_inside_an_entry
from prep.core.llm_client import (
    STREAM_WHITESPACE_RUN_LIMIT,
    LLMClient,
    answer_was_cut,
)
from prep.core.model_capabilities import clear_runtime_overrides, resolve_caps

SUBQ_URL = "https://api.subq.ai/v1"
ANTHROPIC_URL = "https://api.anthropic.com"
CLIENT_LOG = "prep.core.llm_client"
ENRICH_LOG = "prep.core.epistemic_enrichment"

# What a batched request reserves: 600 tokens a file, 500 for the wrapper, 16,000 for reasoning.
# A batch too small to reach the single-file allowance of 2,048 gets that instead.
PER_FILE, WRAPPER, REASONING, ONE_FILE = 600, 500, 16_000, 2_048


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
    """A streamed chat completion: one content delta per piece, a finish reason, the usage."""

    def __init__(
        self,
        pieces: list[str],
        *,
        finish_reason: str | None = "stop",
        completion_tokens: int = 2_400,
        reasoning_tokens: int = 0,
    ) -> None:
        super().__init__(200, None, text="")
        self.headers = {"Content-Type": "text/event-stream"}
        chunks: list[dict[str, Any]] = [{"choices": [{"delta": {"content": p}}]} for p in pieces]
        if finish_reason is not None:
            chunks.append({"choices": [{"delta": {}, "finish_reason": finish_reason}]})
        chunks.append({"choices": [], "usage": {
            "prompt_tokens": 900,
            "completion_tokens": completion_tokens,
            "completion_tokens_details": {"reasoning_tokens": reasoning_tokens},
        }})
        self._lines = [f"data: {json.dumps(c)}" for c in chunks] + ["data: [DONE]"]
        self.lines_read = 0

    def iter_lines(self, decode_unicode: bool = True):
        for line in self._lines:
            self.lines_read += 1
            yield line


def _pieces(text: str, size: int = 97) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]


def _wire(monkeypatch: pytest.MonkeyPatch, client: LLMClient, responses: list[_Resp]) -> list[dict[str, Any]]:
    """Answer the client's requests from ``responses`` and return the bodies it sent."""
    sent: list[dict[str, Any]] = []
    queue = list(responses)

    def _post(url: str, json: Any = None, headers: Any = None, timeout: Any = None, **kw: Any) -> _Resp:
        sent.append(dict(json))
        return queue.pop(0)

    monkeypatch.setattr(client._session, "post", _post)
    return sent


def _subq_client() -> LLMClient:
    client = LLMClient(SUBQ_URL, "subq-savant-1.4", provider="openai-compatible", api_key="not-a-real-key")
    client._model_slot = "large"
    return client


def _messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records]


# ── The client: a connection the provider closed before it answered ─────────────────────


def _dropped(inner: BaseException | None = None) -> requests.exceptions.ConnectionError:
    """What ``requests`` raises when a reused connection turns out to be closed."""
    inner = inner or http.client.RemoteDisconnected("Remote end closed connection without response")
    return requests.exceptions.ConnectionError(urllib3.exceptions.ProtocolError("Connection aborted.", inner))


def _unreachable() -> requests.exceptions.ConnectionError:
    """What ``requests`` raises when no connection to the host can be opened."""
    refused = urllib3.exceptions.NewConnectionError(
        None, "Failed to establish a new connection: [Errno 61] Connection refused",  # type: ignore[arg-type]
    )
    return requests.exceptions.ConnectionError(
        urllib3.exceptions.MaxRetryError(None, "/v1/chat/completions", refused),  # type: ignore[arg-type]
    )


class TestConnectionClosedBeforeAnyResponse:
    ANSWER = '{"verdict":"keep"}'

    def _wire(self, monkeypatch: pytest.MonkeyPatch, client: LLMClient, outcomes: list[Any]) -> list[str]:
        """Play ``outcomes`` in order, raising the exceptions, and record what the session did."""
        events: list[str] = []
        queue = list(outcomes)

        def _post(url: str, json: Any = None, headers: Any = None, timeout: Any = None, **kw: Any) -> Any:
            events.append("post")
            outcome = queue.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        monkeypatch.setattr(client._session, "post", _post)
        monkeypatch.setattr(client._session, "close", lambda: events.append("close"))
        return events

    def _ask(self, client: LLMClient) -> str:
        text, _tokens = client.generate("p", json_mode=False, think=False, num_predict=2_048, max_chars=204_500)
        return text

    def test_the_request_is_sent_once_more(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        events = self._wire(monkeypatch, client, [_dropped(), _Stream(_pieces(self.ANSWER))])

        assert self._ask(client) == self.ANSWER
        assert events.count("post") == 2

    def test_the_second_send_does_not_reuse_a_pooled_connection(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        events = self._wire(monkeypatch, client, [_dropped(), _Stream(_pieces(self.ANSWER))])

        self._ask(client)

        assert events == ["post", "close", "post"]

    def test_it_is_logged_with_the_model(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = _subq_client()
        self._wire(monkeypatch, client, [_dropped(), _Stream(_pieces(self.ANSWER))])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            self._ask(client)

        dropped = [m for m in _messages(caplog) if "closed the connection" in m]
        assert len(dropped) == 1
        assert "subq-savant-1.4" in dropped[0]
        assert "sending it once more" in dropped[0]

    def test_a_request_dropped_twice_fails(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        events = self._wire(monkeypatch, client, [_dropped(), _dropped(), _Stream(_pieces(self.ANSWER))])

        with pytest.raises(requests.exceptions.ConnectionError):
            self._ask(client)
        assert events.count("post") == 2

    def test_a_reset_connection_is_sent_once_more_too(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        reset = _dropped(ConnectionResetError(54, "Connection reset by peer"))
        events = self._wire(monkeypatch, client, [reset, _Stream(_pieces(self.ANSWER))])

        assert self._ask(client) == self.ANSWER
        assert events.count("post") == 2

    def test_a_host_that_cannot_be_reached_is_not_tried_again(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        events = self._wire(monkeypatch, client, [_unreachable(), _Stream(_pieces(self.ANSWER))])

        with pytest.raises(requests.exceptions.ConnectionError):
            self._ask(client)
        assert events == ["post"]

    def test_a_request_that_timed_out_is_not_sent_again(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        events = self._wire(monkeypatch, client, [requests.exceptions.ReadTimeout("read timed out"), _Stream(_pieces(self.ANSWER))])

        with pytest.raises(requests.exceptions.Timeout):
            self._ask(client)
        assert events == ["post"]

    def test_a_stage_that_was_told_to_stop_does_not_send_again(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        events = self._wire(monkeypatch, client, [_dropped(), _Stream(_pieces(self.ANSWER))])
        client.abort_check = lambda: events.count("post") >= 1

        with pytest.raises(requests.exceptions.ConnectionError):
            self._ask(client)
        assert events == ["post"]

    def test_an_anthropic_request_is_sent_once_more_too(self, monkeypatch: pytest.MonkeyPatch):
        client = LLMClient(ANTHROPIC_URL, "claude-opus-5-5", provider="anthropic", api_key="not-a-real-key")
        answer = _Resp(200, {
            "content": [{"type": "text", "text": self.ANSWER}], "stop_reason": "end_turn",
            "usage": {"input_tokens": 900, "output_tokens": 12},
        })
        events = self._wire(monkeypatch, client, [_dropped(), answer])

        assert self._ask(client) == self.ANSWER
        assert events.count("post") == 2


class _HangsUpOnce:
    """A server on 127.0.0.1 that closes its first connection unanswered and answers the rest."""

    def __init__(self, answer: str) -> None:
        self.connections = 0
        self._answer = answer
        self._listener = socket.create_server(("127.0.0.1", 0))
        self._listener.settimeout(10)
        self.port = self._listener.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _read_request(self, conn: socket.socket) -> None:
        data = b""
        while b"\r\n\r\n" not in data:
            piece = conn.recv(65_536)
            if not piece:
                return
            data += piece
        head, _, body = data.partition(b"\r\n\r\n")
        length = int(re.search(rb"(?i)content-length: *(\d+)", head).group(1))  # type: ignore[union-attr]
        while len(body) < length:
            body += conn.recv(65_536)

    def _serve(self) -> None:
        try:
            while True:
                conn, _addr = self._listener.accept()
                self.connections += 1
                with conn:
                    conn.settimeout(10)
                    self._read_request(conn)
                    if self.connections == 1:
                        continue
                    events = [
                        {"choices": [{"delta": {"content": self._answer}}]},
                        {"choices": [{"delta": {}, "finish_reason": "stop"}]},
                        {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 7}},
                    ]
                    body = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
                    conn.sendall(
                        b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n"
                        + body.encode()
                    )
        except OSError:
            return

    def close(self) -> None:
        self._listener.close()
        self._thread.join(timeout=5)


class TestConnectionClosedOverARealSocket:
    """The other tests raise a hand-built exception. This one gets it from the HTTP stack."""

    def test_a_request_the_server_hangs_up_on_is_answered_on_a_second_connection(self, caplog):
        server = _HangsUpOnce('{"verdict":"keep"}')
        try:
            client = LLMClient(
                f"http://127.0.0.1:{server.port}/v1", "subq-savant-1.4",
                provider="openai-compatible", api_key="not-a-real-key",
            )
            with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
                text, _tokens = client.generate("p", json_mode=False, think=False, num_predict=64, max_chars=2_000)
        finally:
            server.close()

        assert text == '{"verdict":"keep"}'
        assert server.connections == 2
        assert sum("closed the connection" in m for m in _messages(caplog)) == 1


# ── The client: an answer cut at the output token limit ─────────────────────────────────


class TestAnswerCutAtTheOutputLimit:
    ANSWER = '{"results":[{"id":1,"file":"README.md","extended_summary":"Describes the proj'

    def _cut(self) -> _Stream:
        return _Stream(_pieces(self.ANSWER), finish_reason="length", completion_tokens=26_700, reasoning_tokens=9_521)

    def test_it_is_logged_with_the_limit_and_the_token_counts(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = _subq_client()
        _wire(monkeypatch, client, [self._cut()])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            client.generate("p", json_mode=False, think=False, num_predict=26_700, max_chars=204_500)

        cut = [m for m in _messages(caplog) if "cut at the output limit" in m]
        assert len(cut) == 1
        assert "subq-savant-1.4" in cut[0]
        assert "26700" in cut[0]
        assert "9521" in cut[0]

    def test_the_text_that_arrived_is_returned(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        _wire(monkeypatch, client, [self._cut()])

        text, _ = client.generate("p", json_mode=False, think=False, num_predict=26_700, max_chars=204_500)

        assert text == self.ANSWER

    def test_the_caller_can_tell_it_was_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        _wire(monkeypatch, client, [self._cut()])

        client.generate("p", json_mode=False, think=False, num_predict=26_700, max_chars=204_500)

        assert answer_was_cut(client.last_response_meta) is True

    def test_a_complete_answer_is_not_logged_and_not_cut(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = _subq_client()
        _wire(monkeypatch, client, [_Stream(_pieces('{"results":[]}'))])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            client.generate("p", json_mode=False, think=False, num_predict=26_700, max_chars=204_500)

        assert not any("cut at the output limit" in m for m in _messages(caplog))
        assert answer_was_cut(client.last_response_meta) is False

    def test_an_anthropic_answer_that_stops_at_max_tokens_is_logged_too(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = LLMClient(ANTHROPIC_URL, "claude-opus-5-5", provider="anthropic", api_key="not-a-real-key")
        _wire(monkeypatch, client, [_Resp(200, {
            "content": [{"type": "text", "text": self.ANSWER}],
            "stop_reason": "max_tokens",
            "usage": {"input_tokens": 900, "output_tokens": 4_096},
        })])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            text, _ = client.generate("p", json_mode=False, num_predict=4_096)

        assert text == self.ANSWER
        assert any("cut at the output limit" in m and "claude-opus-5-5" in m for m in _messages(caplog))
        assert answer_was_cut(client.last_response_meta) is True

    @pytest.mark.parametrize("reason", ["stop", "end_turn", "STOP", None, ""])
    def test_an_answer_that_ended_by_itself_is_not_cut(self, reason):
        assert answer_was_cut({"finish_reason": reason}) is False

    def test_no_response_meta_is_not_a_cut(self):
        assert answer_was_cut({}) is False


# ── The client: a run of whitespace in a stream ─────────────────────────────────────────


class TestRunOfWhitespaceInAStream:
    HEAD = '{"results":[{"id":1,"file":"README.md","extended_summary":"Describes the project."},'

    def _runaway(self, *, head: str | None = None, after: int = 400) -> _Stream:
        """The head, then one-newline pieces to the limit, then ``after`` more of them."""
        head = self.HEAD if head is None else head
        return _Stream(
            _pieces(head) + ["\n"] * (STREAM_WHITESPACE_RUN_LIMIT + after),
            finish_reason="length", completion_tokens=26_700, reasoning_tokens=9_521,
        )

    def test_the_stream_is_left_soon_after_the_run_passes_the_limit(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        stream = self._runaway()
        _wire(monkeypatch, client, [stream])

        client.generate("p", json_mode=False, think=False, max_chars=204_500)

        assert stream.lines_read <= len(_pieces(self.HEAD)) + STREAM_WHITESPACE_RUN_LIMIT + 2

    def test_the_text_before_the_run_is_returned(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        _wire(monkeypatch, client, [self._runaway()])

        text, _ = client.generate("p", json_mode=False, think=False, max_chars=204_500)

        assert text == self.HEAD

    def test_it_is_logged_with_the_model_and_the_length_of_the_run(self, monkeypatch: pytest.MonkeyPatch, caplog):
        client = _subq_client()
        _wire(monkeypatch, client, [self._runaway()])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            client.generate("p", json_mode=False, think=False, max_chars=204_500)

        hits = [m for m in _messages(caplog) if "whitespace" in m]
        assert len(hits) == 1
        assert "subq-savant-1.4" in hits[0]
        assert str(len(self.HEAD)) in hits[0]

    def test_the_caller_can_tell_it_was_cut(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        _wire(monkeypatch, client, [self._runaway()])

        client.generate("p", json_mode=False, think=False, max_chars=204_500)

        assert answer_was_cut(client.last_response_meta) is True

    def test_a_request_with_no_character_cap_is_guarded_too(self, monkeypatch: pytest.MonkeyPatch):
        # The concept workers stream without a cap (they pass on_first_chunk, not max_chars).
        client = _subq_client()
        stream = self._runaway()
        _wire(monkeypatch, client, [stream])

        text, _ = client.generate("p", json_mode=True, think=False, on_first_chunk=lambda: None)

        assert text == self.HEAD
        assert stream.lines_read < len(stream._lines)

    def test_a_run_split_over_pieces_of_any_size_counts_as_one(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        run = [" \n  ", "\t", "    \n\n"] * STREAM_WHITESPACE_RUN_LIMIT
        stream = _Stream(_pieces(self.HEAD) + run)
        _wire(monkeypatch, client, [stream])

        text, _ = client.generate("p", json_mode=False, think=False, max_chars=204_500)

        assert text == self.HEAD
        assert stream.lines_read < len(stream._lines)

    def test_indented_json_is_read_to_the_end(self, monkeypatch: pytest.MonkeyPatch, caplog):
        rows = [{"id": n, "file": f"docs/G{n}.md", "decision_chains": [{"decision": "d", "rationale": "r"}]} for n in range(40)]
        answer = json.dumps({"results": rows}, indent=12)
        client = _subq_client()
        _wire(monkeypatch, client, [_Stream(_pieces(answer, 7))])

        with caplog.at_level(logging.WARNING, logger=CLIENT_LOG):
            text, _ = client.generate("p", json_mode=False, think=False, max_chars=204_500)

        assert text == answer
        assert not any("whitespace" in m for m in _messages(caplog))
        assert answer_was_cut(client.last_response_meta) is False

    def test_whitespace_just_under_the_limit_between_two_entries_is_kept(self, monkeypatch: pytest.MonkeyPatch):
        answer = self.HEAD + " " * (STREAM_WHITESPACE_RUN_LIMIT - 1) + '{"id":2}]}'
        client = _subq_client()
        _wire(monkeypatch, client, [_Stream(_pieces(answer, 11))])

        text, _ = client.generate("p", json_mode=False, think=False, max_chars=204_500)

        assert text == answer

    def test_a_stream_of_nothing_but_whitespace_is_asked_again(self, monkeypatch: pytest.MonkeyPatch):
        client = _subq_client()
        sent = _wire(monkeypatch, client, [self._runaway(head=""), _Stream(_pieces('{"results":[]}'))])

        text, _ = client.generate("p", json_mode=False, think=False, max_chars=204_500)

        assert text == '{"results":[]}'
        assert len(sent) == 2

    def test_no_pipeline_answer_needs_a_run_as_long_as_the_limit(self):
        # Deepest indentation in a pretty-printed answer is tens of characters. The limit
        # has to be far above that and still small next to a token limit's worth of them.
        assert 500 <= STREAM_WHITESPACE_RUN_LIMIT <= 5_000


# ── The enricher: files a batched answer has no row for ─────────────────────────────────


def _doc_nodes(repo: Path, count: int) -> list[dict[str, Any]]:
    (repo / "docs").mkdir(exist_ok=True)
    nodes = []
    for n in range(1, count + 1):
        path = f"docs/GUIDE_{n:02d}.md"
        (repo / path).write_text(f"# Guide {n}\n\nHow part {n} of the site is set up.\n", encoding="utf-8")
        nodes.append({
            "id": f"file:{path}", "kind": "file", "file_path": path, "language": "markdown",
            "metadata": {"section_count": 6, "ref_count": 4},
        })
    return nodes


def _code_nodes(repo: Path, count: int) -> list[dict[str, Any]]:
    (repo / "src").mkdir(exist_ok=True)
    nodes = []
    for n in range(1, count + 1):
        path = f"src/part_{n:02d}.py"
        (repo / path).write_text(f"def part_{n}():\n    return {n}\n", encoding="utf-8")
        nodes.append({"id": f"file:{path}", "kind": "file", "file_path": path, "language": "python"})
    return nodes


def _row(n: int, path: str, *, note: str = "first answer") -> dict[str, Any]:
    return {
        "id": n,
        "file": path,
        "extended_summary": f"Summary of {path} from the {note}.",
        "domain_tags": ["guide"],
        "architecture_layer": "documentation",
        "subsystem": "docs",
        "decision_chains": [{"decision": "d", "rationale": "r", "tradeoffs": "t"}],
        "cross_references": [{"target": "README.md", "relationship": "references", "context": "c"}],
        "staleness_risk": "low",
        "epistemic_confidence": 0.9,
    }


def _answer(rows: list[dict[str, Any]]) -> str:
    return json.dumps({"results": rows}, separators=(",", ":"))


def _complete(rows: list[dict[str, Any]]) -> _Stream:
    return _Stream(_pieces(_answer(rows)), completion_tokens=7_000, reasoning_tokens=2_000)


def _cut_after(rows: list[dict[str, Any]], tail: str = ",") -> _Stream:
    """An answer that stops at the token limit after ``rows``: no closing brackets."""
    text = _answer(rows)[: -len("]}")] + tail
    return _Stream(_pieces(text), finish_reason="length", completion_tokens=26_700, reasoning_tokens=9_521)


def _files_asked(body: dict[str, Any]) -> list[str]:
    prompt = str(body["messages"][-1]["content"])
    return re.findall(r"^=== (?:DOC|CODE) FILE \d+: (.+?) ===$", prompt, flags=re.MULTILINE)


class _Tier:
    """One batched tier of ``nodes`` run against scripted answers."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nodes: list[dict[str, Any]]):
        self.nodes = nodes
        self.paths = [n["file_path"] for n in nodes]
        self.client = _subq_client()
        self.sent: list[dict[str, Any]] = []
        self.enricher = EpistemicEnricher(self.client, tmp_path, tmp_path)
        self._monkeypatch = monkeypatch
        monkeypatch.setattr(self.enricher, "_write_epistemic", lambda *a, **kw: None)
        self.rows: dict[str, EpistemicEntry] = {}
        self.done = self.failed = -1

    def answer_with(self, answers: list[_Resp]) -> None:
        self.sent = _wire(self._monkeypatch, self.client, answers)

    def run(self) -> _Tier:
        self.done, self.failed = self.enricher._enrich_tier_batched(
            self.nodes, [], {n["id"]: n for n in self.nodes}, {}, self.rows, 50, 15,
        )
        return self

    def summary(self, n: int) -> str:
        return self.rows[self.nodes[n - 1]["id"]].extended_summary


def _doc_tier(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, count: int) -> _Tier:
    return _Tier(tmp_path, monkeypatch, _doc_nodes(tmp_path, count))


def _rows_for(tier: _Tier, numbers: list[int], *, note: str = "first answer", renumber: bool = False) -> list[dict[str, Any]]:
    """Rows for the files with these 1-based positions in the tier.

    ``renumber`` gives them the ids 1, 2, 3 of a request that asked for those files only.
    """
    return [
        _row(i if renumber else n, tier.paths[n - 1], note=note)
        for i, n in enumerate(numbers, 1)
    ]


class TestFilesABatchedAnswerLeftOut:
    def test_the_subq_model_has_the_output_limit_these_tests_assume(self):
        caps = resolve_caps(None, "subq-savant-1.4", provider="openai-compatible", endpoint_url=SUBQ_URL)
        assert caps.max_output == 65_536
        assert caps.reasoning.mode == "always"

    def test_a_complete_answer_is_sent_once(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([_complete(_rows_for(tier, list(range(1, 9))))])

        tier.run()

        assert (tier.done, tier.failed) == (8, 0)
        assert len(tier.sent) == 1
        assert tier.sent[0]["max_tokens"] == PER_FILE * 8 + WRAPPER + REASONING

    def test_files_left_out_of_a_cut_answer_are_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2, 3])),
            _complete(_rows_for(tier, [4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (8, 0)
        assert len(tier.sent) == 2
        assert tier.summary(8) == f"Summary of {tier.paths[7]} from the second answer."

    def test_the_second_request_names_only_the_files_with_no_row(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2, 3])),
            _complete(_rows_for(tier, [4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        tier.run()

        assert _files_asked(tier.sent[0]) == tier.paths
        assert _files_asked(tier.sent[1]) == tier.paths[3:]

    def test_the_last_entry_of_a_cut_answer_is_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        # The limit falls inside an entry. What closing it by hand keeps is half an entry.
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        half = ',{"id":4,"file":"docs/GUIDE_04.md","extended_summary":"Summary of half an entry.","domain_tags":["gu'
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2, 3]), tail=half),
            _complete(_rows_for(tier, [4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        tier.run()

        assert _files_asked(tier.sent[1]) == tier.paths[3:]
        assert tier.summary(4) == "Summary of docs/GUIDE_04.md from the second answer."
        assert tier.summary(3) == "Summary of docs/GUIDE_03.md from the first answer."

    def test_an_answer_cut_after_it_was_complete_keeps_every_row(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 4)
        whole = _answer(_rows_for(tier, [1, 2, 3, 4])) + "\n\n\n"
        tier.answer_with([
            _Stream(_pieces(whole), finish_reason="length", completion_tokens=18_900, reasoning_tokens=9_000),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (4, 0)
        assert len(tier.sent) == 1

    def test_after_a_cut_the_second_request_gets_the_allowance_for_its_own_files(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        # Run 4's cut answer was a runaway, not an answer the limit was too small for. A
        # second request with the model's whole output limit would let it run 2.5 times as far.
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2, 3])),
            _complete(_rows_for(tier, [4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        tier.run()

        assert tier.sent[0]["max_tokens"] == PER_FILE * 8 + WRAPPER + REASONING
        assert tier.sent[1]["max_tokens"] == PER_FILE * 5 + WRAPPER + REASONING

    def test_files_a_complete_answer_left_out_are_asked_for_again_at_the_usual_limit(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _complete(_rows_for(tier, [1, 2, 4, 5, 7, 8])),
            _complete(_rows_for(tier, [3, 6], note="second answer", renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (8, 0)
        assert _files_asked(tier.sent[1]) == [tier.paths[2], tier.paths[5]]
        assert tier.sent[1]["max_tokens"] == ONE_FILE + REASONING
        assert tier.summary(6) == "Summary of docs/GUIDE_06.md from the second answer."
        assert tier.summary(7) == "Summary of docs/GUIDE_07.md from the first answer."

    def test_an_entry_with_none_of_the_rows_fields_is_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 4)
        bare = {"id": 3, "file": tier.paths[2]}
        tier.answer_with([
            _complete(_rows_for(tier, [1, 2]) + [bare] + _rows_for(tier, [4])),
            _complete(_rows_for(tier, [3], note="second answer", renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (4, 0)
        assert _files_asked(tier.sent[1]) == [tier.paths[2]]
        assert tier.summary(3) == "Summary of docs/GUIDE_03.md from the second answer."

    def test_files_are_asked_for_again_once_only(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2, 3])),
            _cut_after(_rows_for(tier, [4, 5], note="second answer", renumber=True)),
            _complete(_rows_for(tier, [6, 7, 8], note="third answer", renumber=True)),
        ])

        tier.run()

        assert len(tier.sent) == 2
        assert (tier.done, tier.failed) == (5, 3)

    def test_files_with_no_row_after_the_second_answer_are_named_in_the_log(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2, 3])),
            _complete(_rows_for(tier, [4, 5, 6], note="second answer", renumber=True)),
        ])

        with caplog.at_level(logging.WARNING, logger=ENRICH_LOG):
            tier.run()

        assert (tier.done, tier.failed) == (6, 2)
        last = [m for m in _messages(caplog) if "no row" in m][-1]
        assert "docs/GUIDE_07.md" in last and "docs/GUIDE_08.md" in last
        assert "docs/GUIDE_06.md" not in last

    def test_the_log_says_how_many_rows_came_back_and_that_the_answer_was_cut(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2, 3])),
            _complete(_rows_for(tier, [4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        with caplog.at_level(logging.WARNING, logger=ENRICH_LOG):
            tier.run()

        first = next(m for m in _messages(caplog) if "asking again" in m)
        assert "3 of 8" in first
        assert "cut" in first
        assert "docs/GUIDE_04.md" in first

    def test_the_log_shows_how_the_short_answer_ended(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2, 3]), tail=',{"id":4,"file":"docs/GUIDE_04.md","extended_summary":"It stops he'),
            _complete(_rows_for(tier, [4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        with caplog.at_level(logging.WARNING, logger=ENRICH_LOG):
            tier.run()

        first = next(m for m in _messages(caplog) if "asking again" in m)
        assert "It stops he" in first

    def test_a_complete_answer_logs_nothing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        tier = _doc_tier(tmp_path, monkeypatch, 4)
        tier.answer_with([_complete(_rows_for(tier, [1, 2, 3, 4]))])

        with caplog.at_level(logging.WARNING, logger=ENRICH_LOG):
            tier.run()

        assert not [m for m in _messages(caplog) if "asking again" in m or "no row" in m]

    def test_code_files_left_out_are_asked_for_again_too(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _Tier(tmp_path, monkeypatch, _code_nodes(tmp_path, 6))
        tier.answer_with([
            _cut_after(_rows_for(tier, [1, 2])),
            _complete(_rows_for(tier, [3, 4, 5, 6], note="second answer", renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (6, 0)
        assert _files_asked(tier.sent[1]) == tier.paths[2:]
        assert tier.sent[1]["max_tokens"] == PER_FILE * 4 + WRAPPER + REASONING
        assert tier.summary(6) == "Summary of src/part_06.py from the second answer."

    def test_files_after_a_run_of_whitespace_are_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        # The shape that fits run 4: three entries, then whitespace up to the token limit.
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        head = _answer(_rows_for(tier, [1, 2, 3]))[: -len("]}")] + ","
        runaway = _Stream(
            _pieces(head) + ["\n"] * (STREAM_WHITESPACE_RUN_LIMIT + 500),
            finish_reason="length", completion_tokens=26_700, reasoning_tokens=9_521,
        )
        tier.answer_with([
            runaway,
            _complete(_rows_for(tier, [4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (8, 0)
        assert runaway.lines_read < len(runaway._lines)
        assert _files_asked(tier.sent[1]) == tier.paths[3:]
        assert tier.summary(3) == "Summary of docs/GUIDE_03.md from the first answer."

    def test_a_request_that_fails_is_still_halved(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 4)
        tier.answer_with([
            _Resp(400, {"error": {"message": "bad request"}}),
            _complete(_rows_for(tier, [1, 2], renumber=True)),
            _complete(_rows_for(tier, [3, 4], renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (4, 0)
        assert [_files_asked(b) for b in tier.sent[1:]] == [tier.paths[:2], tier.paths[2:]]



class TestWhereACutAnswerStops:
    ENTRY = '{"id":1,"file":"a.md","extended_summary":"Has } and ] and \\" in it."}'

    @pytest.mark.parametrize("text", [
        '{"results":[' + ENTRY + ',{"id":2,"file":"b.md","extended_summ',
        '{"results":[' + ENTRY + ',{"id":2,"tech_debt":[{"item":"x"},',
        '{"results":[' + ENTRY + ',{',
        "[" + ENTRY + ',{"id":2,',
        '```json\n{"results":[' + ENTRY + ',{"id":2',
    ])
    def test_inside_an_entry(self, text: str):
        assert _ends_inside_an_entry(text) is True

    @pytest.mark.parametrize("text", [
        '{"results":[' + ENTRY + ",",
        '{"results":[' + ENTRY,
        '{"results":[' + ENTRY + "]",
        '{"results":[' + ENTRY + "]}",
        '{"results":[' + ENTRY + "]}\n\n\n",
        "[" + ENTRY + ",",
        "[" + ENTRY + "]",
        "",
        "no json here",
    ])
    def test_between_entries_or_after_the_last(self, text: str):
        assert _ends_inside_an_entry(text) is False

