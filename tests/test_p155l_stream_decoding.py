"""Phase 155: a streamed answer reaches the caller with the characters the model wrote.

Every SubQ capture of 2026-12-16 had its non-ASCII characters garbled, because ``requests``
reads a ``text/event-stream`` response that names no charset as ISO-8859-1. The stand-ins in
the other test files hand the client prepared lines and skip that step, so the responses here
are built by ``requests`` itself from raw bytes.
"""

from __future__ import annotations

import io
import json
from typing import Any

import pytest
import requests
from requests.adapters import HTTPAdapter
from urllib3.response import HTTPResponse

from prep.core.llm_client import LLMClient

SUBQ_URL = "https://api.subq.ai/v1"
LMSTUDIO_URL = "http://localhost:1234"

NO_CHARSET = "text/event-stream"
WITH_CHARSET = "text/event-stream; charset=utf-8"


class _CannedAdapter(HTTPAdapter):
    """Answers every request with the same bytes, through ``requests``' own response building."""

    def __init__(self, body: bytes, content_type: str) -> None:
        super().__init__()
        self._body = body
        self._content_type = content_type

    def send(self, request: requests.PreparedRequest, *args: Any, **kwargs: Any) -> requests.Response:
        raw = HTTPResponse(
            body=io.BytesIO(self._body),
            headers={"Content-Type": self._content_type},
            status=200,
            preload_content=False,
        )
        response = self.build_response(request, raw)
        if not kwargs.get("stream"):
            response.content  # noqa: B018  (a Session reads the body here when it is not streamed)
        return response


def _events(chunks: list[dict[str, Any]]) -> bytes:
    """The chunks as an event stream, with non-ASCII characters sent as themselves."""
    lines = [f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks]
    return "".join([*lines, "data: [DONE]\n\n"]).encode("utf-8")


def _answer_from_openai_stream(pieces: list[str], content_type: str) -> str:
    chunks: list[dict[str, Any]] = [{"choices": [{"delta": {"content": p}}]} for p in pieces]
    chunks.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
    chunks.append({"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 10}})
    client = LLMClient(SUBQ_URL, "subq-savant-1.4", provider="openai-compatible", api_key="not-a-real-key")
    client._session.mount("https://", _CannedAdapter(_events(chunks), content_type))
    text, _tokens = client.generate("Say it", stream=True, json_mode=False)
    return text


class TestOpenAICompatibleStream:
    @pytest.mark.parametrize("content_type", [NO_CHARSET, WITH_CHARSET])
    def test_non_ascii_characters_arrive_as_sent(self, content_type: str) -> None:
        pieces = ["Pay — see §4, ", "“quoted” → ", "日本語"]
        assert _answer_from_openai_stream(pieces, content_type) == "".join(pieces)

    @pytest.mark.parametrize("content_type", [NO_CHARSET, WITH_CHARSET])
    @pytest.mark.parametrize(
        "character",
        [
            pytest.param("✅", id="check-mark-whose-last-byte-is-0x85"),
            pytest.param(" ", id="line-separator"),
            pytest.param("\u0085", id="next-line"),
        ],
    )
    def test_no_chunk_is_lost_to_a_line_break_inside_it(self, character: str, content_type: str) -> None:
        # JSON lets these through unescaped, and str.splitlines() breaks a line at each of them.
        pieces = ["before ", f"mid{character}dle ", "after"]
        assert _answer_from_openai_stream(pieces, content_type) == "".join(pieces)

    def test_a_character_split_between_two_reads_is_whole(self) -> None:
        # iter_lines() reads 512 bytes at a time; three-byte characters straddle that boundary.
        pieces = ["—" * 700, "end"]
        assert _answer_from_openai_stream(pieces, NO_CHARSET) == "".join(pieces)

    def test_a_byte_that_is_not_utf8_costs_one_character(self) -> None:
        body = _events([{"choices": [{"delta": {"content": "good BAD good"}, "finish_reason": "stop"}]}])
        client = LLMClient(SUBQ_URL, "subq-savant-1.4", provider="openai-compatible", api_key="not-a-real-key")
        client._session.mount("https://", _CannedAdapter(body.replace(b"BAD", b"\xff"), NO_CHARSET))
        text, _tokens = client.generate("Say it", stream=True, json_mode=False)
        assert text == "good � good"


class TestLMStudioEventBody:
    @pytest.mark.parametrize("content_type", [NO_CHARSET, WITH_CHARSET])
    def test_non_ascii_characters_arrive_as_sent(self, content_type: str) -> None:
        pieces = ["Pay — see §4, ", "done ✅ ", "“end”"]
        events: list[dict[str, Any]] = [{"type": "message.delta", "content": p} for p in pieces]
        events.append({"type": "chat.end", "result": {"stats": {"input_tokens": 10, "total_output_tokens": 10}}})
        client = LLMClient(LMSTUDIO_URL, "qwen3", provider="lm-studio")
        client._session.mount("http://", _CannedAdapter(_events(events), content_type))
        text, _tokens = client.generate("Say it", json_mode=False)
        assert text == "".join(pieces)
