"""MCP Server-Sent Events transport, served by the daemon itself.

Historically MCP-over-HTTP meant `prep mcp --transport http`, a second process
on a second port that proxied back to this daemon. That is a second thing to
install, run and keep in sync — and a non-editable copy of it silently serves
stale code.

Mounting the transport here means one process, one port, and a plain URL that
any MCP client can point at:

    {"type": "sse", "url": "http://127.0.0.1:8400/mcp/sse"}

That also covers hosts which cannot exec a local binary at all. Claude Desktop
spawns stdio MCP servers through Contents/Helpers/disclaimer, which disclaims
macOS TCC responsibility; the child is then attributed to its own interpreter
and cannot read external volumes. A URL sidesteps the spawn entirely.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

from prep.api.security import origin_allowed
from prep.api.shutdown import daemon_stopping

logger = logging.getLogger(__name__)

router = APIRouter(tags=["mcp"])

# The MCPServer talks to the daemon over HTTP. Mounted here that is a loopback
# self-call: cheap, and it keeps the proven server-mode request path unchanged
# rather than forking a second in-process code path that could drift.
_DEFAULT_DAEMON_URL = "http://127.0.0.1:8400"

# SSE comment frames sent while a session is idle. Client HTTP stacks
# enforce an idle body timeout on the stream (undici, used by mcp-remote,
# kills it at ~300s with "Body Timeout Error"); without bytes on the wire
# every idle session dies on that timer and has to reconnect. 60s of margin
# keeps the stream open for a full day of idling at ~2.4KB/day of traffic.
_DEFAULT_KEEPALIVE_SEC = 60.0


def _keepalive_interval() -> float:
    """Seconds between SSE comment frames. 0 disables (env override)."""
    raw = os.environ.get("PREP_SSE_KEEPALIVE_SEC")
    if raw is None:
        return _DEFAULT_KEEPALIVE_SEC
    try:
        return max(0.0, float(raw))
    except ValueError:
        logger.warning("Invalid PREP_SSE_KEEPALIVE_SEC=%r, using default", raw)
        return _DEFAULT_KEEPALIVE_SEC

# Seconds between an open stream's checks for a stop request, the cadence
# /events checks at.
_STOP_POLL_SEC = 0.2

# Queue sentinel that ends a stream: the daemon is stopping and the session
# has nothing left to answer.
_STOP = object()

# sessionId -> {"queue": asyncio.Queue, "server": MCPServer, "in_flight": int}
# in_flight counts the client requests accepted and not yet answered.
_sessions: Dict[str, Dict[str, Any]] = {}


def _daemon_url() -> str:
    """Self-address for the loopback call. Override when not on the default port."""
    return os.environ.get("PREP_DAEMON_URL", _DEFAULT_DAEMON_URL).rstrip("/")


def _new_session_server() -> Any:
    """One MCPServer per SSE session.

    ``use_process_cwd=False``: this server runs inside the daemon, whose cwd
    is wherever ``prep serve`` was launched — usually one particular repo.
    That is not a signal about the remote client's workspace; treating it as
    one answered every remote client with the daemon's own project.
    """
    from prep.mcp.server import MCPServer  # runtime import: avoids circular import

    return MCPServer(
        daemon_url=_daemon_url(), project_id=None, auto_detect=True, use_process_cwd=False
    )


def _origin_allowed(request: Request) -> bool:
    """Apply the daemon's Origin policy (prep.api.security) to an MCP request.

    The daemon's OriginGuardMiddleware covers writes only, and opening the
    SSE stream is a GET that starts a full MCP session, so the stream needs
    its own check. ``/mcp/message`` repeats it so the routes stay guarded if
    they are mounted on an app without that middleware. A missing Origin
    passes, because mcp-remote and other native MCP clients send none.
    """
    return origin_allowed(
        request.headers.get("origin"),
        scheme=request.url.scheme,
        host=request.headers.get("host"),
    )


@router.get("/mcp/sse")
async def mcp_sse(request: Request) -> Response:
    """Open an MCP session and stream server->client messages."""
    if not _origin_allowed(request):
        return Response(status_code=403, content="Origin not allowed")

    session_id = uuid.uuid4().hex
    queue: asyncio.Queue = asyncio.Queue()

    server = _new_session_server()

    async def _notify(notification: dict, q: asyncio.Queue = queue) -> None:
        await q.put(notification)

    server._notification_callback = _notify
    session: dict[str, Any] = {"queue": queue, "server": server, "in_flight": 0}
    _sessions[session_id] = session

    async def event_generator():
        yield f"event: endpoint\ndata: /mcp/message?sessionId={session_id}\n\n"
        keepalive = _keepalive_interval()
        pump: Optional[asyncio.Task] = None
        if keepalive > 0:
            # Race-free keepalive: a background task pushes a sentinel into
            # the queue every `keepalive` seconds. queue.get() itself is never
            # cancelled (asyncio.wait_for on get() can drop a message on the
            # 3.11 timeout/completion race, bpo-42130 — a dropped MCP response
            # would hang the client's request).
            async def _keepalive_pump() -> None:
                while True:
                    await asyncio.sleep(keepalive)
                    await queue.put(None)

            pump = asyncio.create_task(_keepalive_pump())

        # The stream ends when the daemon is told to stop: uvicorn waits for
        # open responses before it exits, and this one never ends. A request
        # the session has already sent is answered first. The daemon finishes
        # the work it has accepted before it exits, so ending the stream
        # sooner would only throw that answer away. The stop goes through the
        # queue, like the keepalive, so queue.get() is still never cancelled.
        async def _stop_watch() -> None:
            while not daemon_stopping(request.app) or session["in_flight"]:
                await asyncio.sleep(_STOP_POLL_SEC)
            await queue.put(_STOP)

        watch = asyncio.create_task(_stop_watch())
        try:
            while True:
                message = await queue.get()
                if message is _STOP:
                    break
                if message is None:
                    # SSE comment frame: ignored by every EventSource parser,
                    # but resets the client's idle body timer so the stream is
                    # not killed by a "Body Timeout Error" ~every 300s.
                    yield ": keepalive\n\n"
                    continue
                yield f"event: message\ndata: {json.dumps(message)}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            for task in (pump, watch):
                if task is None:
                    continue
                task.cancel()
                try:
                    await task
                except BaseException:
                    # CancelledError from the cancel() itself; anything else
                    # from teardown is non-fatal — the session is closing.
                    pass
            await server.close()
            _sessions.pop(session_id, None)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/mcp/message")
async def mcp_message(request: Request, sessionId: str) -> Response:
    """Accept a client->server JSON-RPC message for an open SSE session."""
    if not _origin_allowed(request):
        return Response(status_code=403, content="Origin not allowed")

    session = _sessions.get(sessionId)
    if session is None:
        return Response(status_code=404, content="Session not found")

    try:
        body = await request.json()
    except Exception as e:
        logger.error("MCP SSE: malformed message body: %s", e)
        return Response(status_code=400, content="Malformed JSON")

    queue = session["queue"]
    server = session["server"]

    async def process() -> None:
        try:
            response = await server.handle_request(body)
            if response:
                await queue.put(response)
        except Exception as e:
            logger.error("MCP SSE: error processing request: %s", e)
        finally:
            session["in_flight"] -= 1

    # Counted before the task starts, so a stop request arriving in between
    # still waits for this answer.
    session["in_flight"] += 1
    asyncio.create_task(process())
    return Response(status_code=202)
