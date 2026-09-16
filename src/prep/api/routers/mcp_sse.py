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
from urllib.parse import urlparse

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["mcp"])

# The MCPServer talks to the daemon over HTTP. Mounted here that is a loopback
# self-call: cheap, and it keeps the proven server-mode request path unchanged
# rather than forking a second in-process code path that could drift.
_DEFAULT_DAEMON_URL = "http://127.0.0.1:8400"

# sessionId -> {"queue": asyncio.Queue, "server": MCPServer}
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


def _origin_allowed(origin: Optional[str]) -> bool:
    """Reject cross-origin SSE to blunt DNS-rebinding against a local daemon.

    Absent Origin is allowed: non-browser MCP clients do not send one.
    """
    if not origin or origin == "null":
        return True
    host = urlparse(origin).hostname
    return host in {"127.0.0.1", "localhost", "::1"}


@router.get("/mcp/sse")
async def mcp_sse(request: Request) -> Response:
    """Open an MCP session and stream server->client messages."""
    if not _origin_allowed(request.headers.get("origin")):
        return Response(status_code=403, content="Origin not allowed")

    session_id = uuid.uuid4().hex
    queue: asyncio.Queue = asyncio.Queue()

    server = _new_session_server()

    async def _notify(notification: dict, q: asyncio.Queue = queue) -> None:
        await q.put(notification)

    server._notification_callback = _notify
    _sessions[session_id] = {"queue": queue, "server": server}

    async def event_generator():
        yield f"event: endpoint\ndata: /mcp/message?sessionId={session_id}\n\n"
        try:
            while True:
                message = await queue.get()
                yield f"event: message\ndata: {json.dumps(message)}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            await server.close()
            _sessions.pop(session_id, None)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/mcp/message")
async def mcp_message(request: Request, sessionId: str) -> Response:
    """Accept a client->server JSON-RPC message for an open SSE session."""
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

    asyncio.create_task(process())
    return Response(status_code=202)
