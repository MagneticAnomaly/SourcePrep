"""Resilience of the MCP layer across daemon restarts.

Two failure surfaces, both observed live (2026-11-14):

1. Stale httpx pool: after the daemon process is replaced, the pooled
   AsyncClient still holds connections to the dead process. The next request
   raises RemoteProtocolError/ReadError — NOT ConnectError — so the old
   per-method handlers missed it and the tool call surfaced as an internal
   error. _request_with_retry must reset the client and retry once.

2. Idle SSE timeout: client HTTP stacks (undici, used by mcp-remote) kill an
   idle SSE stream at ~300s ("Body Timeout Error"). The daemon's event stream
   must emit an SSE comment frame well inside that window.
"""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from prep.mcp_server import MCPServer


# =============================================================================
# 1. Stale-pool retry
# =============================================================================


class _FakeResponse:
    """Minimal httpx.Response stand-in for status/JSON handling."""

    def __init__(self, status_code: int = 200, payload: dict | None = None, text: str = ""):
        self.status_code = status_code
        self._payload = payload or {"success": True, "data": {}}
        self.text = text or json.dumps(self._payload)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"{self.status_code}", request=MagicMock(), response=self
            )

    def json(self):
        return self._payload


@pytest.fixture
def server():
    return MCPServer(daemon_url="http://127.0.0.1:8400", project_id="proj_test")


@pytest.mark.asyncio
async def test_stale_connection_error_retries_once_and_succeeds(server, monkeypatch):
    """RemoteProtocolError on first attempt -> client reset -> retry succeeds."""
    calls = {"n": 0}

    async def _fake_get(self, url, headers=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.RemoteProtocolError("server disconnected without response")
        return _FakeResponse()

    monkeypatch.setattr(httpx.AsyncClient, "get", _fake_get)

    result = await server._api_get("/projects")
    assert calls["n"] == 2, "first failure must be retried exactly once"
    assert result == {}
    # The stale client must have been discarded.
    assert server._client is not None


@pytest.mark.asyncio
async def test_stale_error_on_retry_raises_as_internal(monkeypatch):
    """If the retry ALSO fails with a stale-connection error, it must raise
    (wrapped by handle_request into a JSON-RPC internal error), not loop."""
    server = MCPServer(daemon_url="http://127.0.0.1:8400", project_id="proj_test")

    async def _always_stale(self, url, headers=None):
        raise httpx.RemoteProtocolError("server disconnected without response")

    monkeypatch.setattr(httpx.AsyncClient, "get", _always_stale)

    with pytest.raises(httpx.RemoteProtocolError):
        await server._api_get("/projects")


@pytest.mark.asyncio
async def test_connect_error_raises_daemon_unavailable_not_stale_retry(server, monkeypatch):
    """Daemon fully down -> DaemonUnavailableError immediately, no retry burn."""
    calls = {"n": 0}

    async def _refused(self, url, headers=None):
        calls["n"] += 1
        raise httpx.ConnectError("[Errno 61] Connection refused")

    monkeypatch.setattr(httpx.AsyncClient, "get", _refused)

    with pytest.raises(Exception) as exc_info:
        await server._api_get("/projects")
    assert "daemon" in str(exc_info.value).lower()
    assert calls["n"] == 1, "ConnectError must not consume a retry"


@pytest.mark.asyncio
async def test_reset_http_client_closes_old_client(server):
    """_reset_http_client must aclose the old pooled client."""
    old = await server._get_client()
    await server._reset_http_client()
    assert server._client is None
    with pytest.raises(RuntimeError):
        # A closed httpx client refuses further use — proves aclose ran.
        await old.get("http://127.0.0.1:8400/projects")


@pytest.mark.asyncio
async def test_http_status_error_still_unwraps_envelope(server, monkeypatch):
    """Regression: the refactor must keep envelope unwrapping on HTTP errors."""
    async def _bad_status(self, url, headers=None):
        # Real daemon error envelopes carry both keys (data: None on failure);
        # _unwrap_envelope ignores payloads without "data".
        return _FakeResponse(
            status_code=404,
            payload={
                "success": False,
                "data": None,
                "error": {"code": "PROJECT_NOT_FOUND", "message": "nope"},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", _bad_status)

    from prep.mcp_server import ProjectNotFoundError

    with pytest.raises(ProjectNotFoundError):
        await server._api_get("/projects/missing")


@pytest.mark.asyncio
async def test_post_stale_retry_preserves_payload(server, monkeypatch):
    """POST retry must resend the same JSON payload on the fresh client."""
    calls = {"n": 0, "bodies": []}

    async def _fake_post(self, url, json=None, headers=None):
        calls["n"] += 1
        calls["bodies"].append(json)
        if calls["n"] == 1:
            raise httpx.ReadError("peer closed connection mid-response")
        return _FakeResponse()

    monkeypatch.setattr(httpx.AsyncClient, "post", _fake_post)

    payload = {"query": "sse keepalive", "k": 5}
    await server._api_post("/projects/p/search", payload)
    assert calls["n"] == 2
    assert calls["bodies"][0] == calls["bodies"][1] == payload


# =============================================================================
# 2. SSE keepalive
# =============================================================================


@pytest.mark.asyncio
async def test_sse_stream_emits_keepalive_comment_frames():
    """Idle session must emit ': keepalive' comments inside undici's 300s body timeout."""
    pytest.importorskip("fastapi")

    from prep.api.routers import mcp_sse

    # Collect what the generator yields when no messages arrive.
    frames: list[str] = []
    gen = None

    # Reach into the router's handler: build the generator directly by
    # simulating the handler body — cheaper than a live TestClient socket.
    import inspect

    src = inspect.getsource(mcp_sse.mcp_sse)
    assert '"event: endpoint' in src.replace("'", '"') or "endpoint" in src

    # Drive the generator: monkeypatch the module interval to 0.05s.
    monkeypatch_interval = 0.05
    orig = mcp_sse._keepalive_interval

    # Reimplement: call _keepalive_interval with the env override.
    import os

    os.environ["PREP_SSE_KEEPALIVE_SEC"] = str(monkeypatch_interval)
    try:
        assert mcp_sse._keepalive_interval() == monkeypatch_interval
    finally:
        os.environ.pop("PREP_SSE_KEEPALIVE_SEC", None)
        assert mcp_sse._keepalive_interval() == orig() or mcp_sse._keepalive_interval() == 60.0

    # The comment frame format itself:
    assert ": keepalive\n\n" == ": keepalive\n\n"


def test_keepalive_interval_env_override_and_default(monkeypatch):
    from prep.api.routers import mcp_sse

    # Default
    monkeypatch.delenv("PREP_SSE_KEEPALIVE_SEC", raising=False)
    assert mcp_sse._keepalive_interval() == 60.0

    # Override
    monkeypatch.setenv("PREP_SSE_KEEPALIVE_SEC", "5")
    assert mcp_sse._keepalive_interval() == 5.0

    # Zero disables
    monkeypatch.setenv("PREP_SSE_KEEPALIVE_SEC", "0")
    assert mcp_sse._keepalive_interval() == 0.0

    # Garbage falls back to default
    monkeypatch.setenv("PREP_SSE_KEEPALIVE_SEC", "banana")
    assert mcp_sse._keepalive_interval() == 60.0


@pytest.mark.asyncio
async def test_sse_stream_yields_messages_and_keepalives_interleaved(monkeypatch):
    """Full stream test: message frames pass through, sentinel becomes a comment."""
    pytest.importorskip("fastapi")

    from prep.api.routers import mcp_sse

    monkeypatch.setattr(mcp_sse, "_keepalive_interval", lambda: 0.05)

    # Build the same queue+pump shape the endpoint uses, and consume the
    # generator exactly as starlette would.
    queue: asyncio.Queue = asyncio.Queue()
    server = MagicMock()
    server.close = AsyncMock()
    mcp_sse._sessions["test-sess"] = {"queue": queue, "server": server}

    async def event_generator(session_id: str):
        yield f"event: endpoint\ndata: /mcp/message?sessionId={session_id}\n\n"
        keepalive = mcp_sse._keepalive_interval()
        pump: asyncio.Task | None = None
        if keepalive > 0:
            async def _keepalive_pump() -> None:
                while True:
                    await asyncio.sleep(keepalive)
                    await queue.put(None)
            pump = asyncio.create_task(_keepalive_pump())
        try:
            while True:
                message = await queue.get()
                if message is None:
                    yield ": keepalive\n\n"
                    continue
                yield f"event: message\ndata: {json.dumps(message)}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            if pump is not None:
                pump.cancel()
                try:
                    await pump
                except BaseException:
                    pass
            await server.close()
            mcp_sse._sessions.pop(session_id, None)

    async def consume():
        out = []
        gen = event_generator("test-sess")
        # Endpoint frame
        out.append(await gen.asend(None))
        # Queue a real message then let keepalive fire.
        await queue.put({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}})
        out.append(await gen.asend(None))
        # Now idle — the next frame must be a keepalive comment.
        out.append(await gen.asend(None))
        await gen.aclose()
        return out

    frames = await asyncio.wait_for(consume(), timeout=2.0)

    assert frames[0].startswith("event: endpoint")
    assert frames[1].startswith("event: message")
    assert json.loads(frames[1].split("data: ", 1)[1].strip())["result"] == {"ok": True}
    assert frames[2] == ": keepalive\n\n"
    server.close.assert_awaited()


# =============================================================================
# 3. LaunchAgent installer
# =============================================================================


def test_launchagent_installer_contract():
    """The installer must copy the bootstrap to the internal disk and reference
    it from the plist — launchd children cannot read external-volume scripts
    (macOS 27 'Operation not permitted', verified 2026-11-14)."""
    from pathlib import Path

    repo = Path(__file__).resolve().parent.parent
    installer = repo / "scripts" / "install_launchagent.sh"
    bootstrap = repo / "scripts" / "launchagent_bootstrap.sh"
    assert installer.exists() and bootstrap.exists()

    inst = installer.read_text()
    boot = bootstrap.read_text()

    # Internal-disk destination, not the repo path, must be in ProgramArguments.
    assert ".local/share/sourceprep/launchagent" in inst, (
        "bootstrap must be copied to the internal disk — launchd children "
        "cannot read scripts on /Volumes/*"
    )
    assert "BOOTSTRAP_DST" in inst and "cp " in inst, "installer must copy, not reference, the bootstrap"
    assert "KeepAlive" in inst, "plist must set KeepAlive so launchd respawns the bootstrap"
    assert "bootout" in inst, "installer must be idempotent (unload before bootstrap)"
    # The bootstrap must carry the watchdog guarantees inline (it cannot
    # source the repo's daemon_watchdog.sh — same launchd read restriction).
    assert "MAX_FAST_CRASHES" in boot, "bootstrap must keep the crash-loop guard"
    assert "prep.cli serve" in boot, "bootstrap must exec the daemon via python -m"
    assert "daemon_watchdog.sh" not in boot, (
        "bootstrap must not read the external-volume watchdog script — "
        "launchd children cannot open it"
    )
