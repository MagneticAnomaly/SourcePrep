"""
MCP transport layers — stdio and Streamable HTTP.
"""
from __future__ import annotations

import asyncio
import json
import logging
import signal
import sys
import uuid
from typing import Any, Dict, Optional

try:
    from fastapi import FastAPI, Request, Response
    from fastapi.responses import StreamingResponse
    import uvicorn
except ImportError:
    FastAPI = None
    uvicorn = None

# Separate from the FastAPI guard so an ImportError here cannot null out
# FastAPI and uvicorn and report the whole HTTP transport as missing.
try:
    from starlette.types import ASGIApp

    from prep.api.security import LoopbackHostMiddleware, OriginGuardMiddleware
    from prep.api.shutdown import daemon_stopping, shutdown_grace_seconds
except ImportError:
    # Starlette ships with FastAPI; without it run_http exits before any app
    # is built, so the stub only lets the class statement below run.
    OriginGuardMiddleware = object  # type: ignore

from typing import TYPE_CHECKING

from .errors import MCPError

if TYPE_CHECKING:
    from .server import MCPServer

logger = logging.getLogger(__name__)

# The HTTP server's /sse stream stops the way the daemon's /mcp/sse does
# (prep.api.routers.mcp_sse): it checks for a stop request this often, and the
# sentinel on its queue ends it.
_STOP_POLL_SEC = 0.2
_STOP = object()


def _safe_write_stdout(data: str) -> bool:
    """Write to stdout, returning False if the pipe is broken."""
    try:
        sys.stdout.write(data)
        sys.stdout.flush()
        return True
    except (BrokenPipeError, OSError) as e:
        logger.error("stdout pipe broken: %s", e)
        return False


async def run_stdio(server: "MCPServer") -> None:
    """
    Run the MCP server over stdio transport.

    Reads JSON-RPC messages from stdin, writes responses to stdout.
    Messages are newline-delimited.
    """
    loop = asyncio.get_event_loop()
    exit_reason = "stdin EOF"

    # Catch signals that would otherwise kill the process silently.
    # Python's default SIGTERM raises SystemExit (BaseException), which
    # bypasses `except Exception` — so we'd exit with no log entry.
    def _on_signal(signum, _frame):
        nonlocal exit_reason
        name = signal.Signals(signum).name
        exit_reason = f"received {name} (signal {signum})"
        logger.warning("MCP stdio server %s", exit_reason)
        raise SystemExit(128 + signum)

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        try:
            signal.signal(sig, _on_signal)
        except (OSError, ValueError):
            pass  # some signals can't be caught in threads

    def read_line():
        return sys.stdin.readline()

    # OPP-2: Wire notification callback so server can push resource updates
    async def _stdio_notify(notification: dict) -> None:
        _safe_write_stdout(json.dumps(notification) + "\n")
    server._notification_callback = _stdio_notify

    try:
        while True:
            # Read line in a separate thread to avoid blocking the event loop
            line_str = await loop.run_in_executor(None, read_line)
            if not line_str:
                logger.info("MCP stdio server exiting: stdin closed (EOF)")
                break

            line_str = line_str.strip()
            if not line_str:
                continue

            try:
                request = json.loads(line_str)
            except json.JSONDecodeError as e:
                from .server import JSONRPC_VERSION
                from .errors import PARSE_ERROR
                error_response = {
                    "jsonrpc": JSONRPC_VERSION,
                    "id": None,
                    "error": {"code": PARSE_ERROR, "message": f"Parse error: {e}"},
                }
                _safe_write_stdout(json.dumps(error_response) + "\n")
                continue

            response = await server.handle_request(request)
            if response is not None:
                if not _safe_write_stdout(json.dumps(response) + "\n"):
                    exit_reason = "stdout pipe broken"
                    logger.error("Cannot write response — stdout broken, exiting")
                    break

    except SystemExit:
        pass  # already logged in _on_signal
    except Exception as e:
        exit_reason = f"unhandled exception: {e}"
        logger.exception("Error in stdio loop")
    finally:
        logger.info("MCP stdio server shutting down: %s", exit_reason)
        await server.close()


class TrustedOriginMiddleware(OriginGuardMiddleware):
    """Origin check for the standalone transport, on every HTTP method.

    It applies the daemon's policy (``prep.api.security.origin_allowed``):
    no Origin, the request's own origin, the desktop app or a
    ``PREP_DEV_ORIGINS`` entry. The comparison is on the full origin, so
    ``http://localhost.evil.com`` and other localhost ports do not pass.
    Unlike the daemon, GET is checked too, because ``GET /sse`` opens an MCP
    session.
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app, methods=None)


def build_http_app(
    daemon_url: str,
    project_id: str | None,
    auto_detect: bool,
) -> FastAPI:
    """Build the HTTP SSE app that ``run_http`` serves.

    Separate from ``run_http`` so tests can drive the app, including its
    Host and Origin checks, without binding a port.
    """
    app = FastAPI()

    # The daemon's Host and Origin policy (prep.api.security). The Host check
    # is added last so it runs first and refuses a DNS-rebound request before
    # anything else sees it.
    app.add_middleware(TrustedOriginMiddleware)
    app.add_middleware(LoopbackHostMiddleware)

    # Session state: sessionId -> {"queue": asyncio.Queue, "server": MCPServer,
    # "in_flight": int}. in_flight counts the client requests accepted and not
    # yet answered.
    from .server import MCPServer  # runtime import to avoid circular
    sessions: Dict[str, Dict[str, Any]] = {}

    @app.get("/sse")
    async def sse(request: Request):
        session_id = uuid.uuid4().hex
        queue = asyncio.Queue()
        
        server = MCPServer(
            daemon_url=daemon_url,
            project_id=project_id,
            auto_detect=auto_detect
        )
        # OPP-2: Wire notification callback for SSE transport
        async def _sse_notify(notification: dict, q=queue) -> None:
            await q.put(notification)
        server._notification_callback = _sse_notify

        session: dict[str, Any] = {"queue": queue, "server": server, "in_flight": 0}
        sessions[session_id] = session

        async def event_generator():
            endpoint = f"/message?sessionId={session_id}"
            yield f"event: endpoint\ndata: {endpoint}\n\n"
            # Same idle-body-timeout defense as the daemon's mcp_sse.py: push
            # a sentinel every 60s so the stream emits an SSE comment frame.
            # queue.get() is never cancelled (bpo-42130 race).
            async def _keepalive_pump() -> None:
                while True:
                    await asyncio.sleep(60.0)
                    await queue.put(None)

            pump = asyncio.create_task(_keepalive_pump())

            # The stream ends when this server is told to stop: uvicorn waits
            # for open responses before it exits, and this one never ends. A
            # request the session has already sent is answered first. The
            # stop goes through the queue, like the keepalive, so queue.get()
            # is still never cancelled.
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
                        yield ": keepalive\n\n"
                        continue
                    yield f"event: message\ndata: {json.dumps(message)}\n\n"
            except asyncio.CancelledError:
                pass
            finally:
                for task in (pump, watch):
                    task.cancel()
                    try:
                        await task
                    except BaseException:
                        pass
                await server.close()
                if session_id in sessions:
                    del sessions[session_id]

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    @app.post("/message")
    async def handle_message(request: Request, sessionId: str):
        if sessionId not in sessions:
            return Response(status_code=404, content="Session not found")
            
        session = sessions[sessionId]
        queue = session["queue"]
        server = session["server"]
        
        try:
            body = await request.json()
            
            async def process():
                try:
                    response = await server.handle_request(body)
                    if response:
                        await queue.put(response)
                except Exception as e:
                    logger.error(f"Error processing request: {e}")
                finally:
                    session["in_flight"] -= 1

            # Counted before the task starts, so a stop request arriving in
            # between still waits for this answer.
            session["in_flight"] += 1
            asyncio.create_task(process())
            return Response(status_code=202)
            
        except Exception as e:
            logger.error(f"Error handling message: {e}")
            return Response(status_code=500, content=str(e))

    return app


async def run_http(
    daemon_url: str,
    project_id: Optional[str],
    auto_detect: bool,
    host: str,
    port: int
) -> None:
    """Run the MCP server over HTTP SSE transport until a stop signal.

    It stops the way the daemon does (``prep.api.shutdown``): an open ``/sse``
    stream ends itself on the stop request, and anything still open after
    ``PREP_SHUTDOWN_GRACE_SEC`` is cancelled.
    """
    if not FastAPI or not uvicorn:
        logger.error("FastAPI/Uvicorn not installed. Cannot run HTTP transport.")
        sys.exit(1)

    app = build_http_app(daemon_url, project_id, auto_detect)

    print(f"[prep] Starting MCP HTTP server at http://{host}:{port}/sse", file=sys.stderr)
    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=shutdown_grace_seconds(),
    )
    server = uvicorn.Server(config)
    # Where the /sse stream reads the stop request (daemon_stopping).
    app.state.uvicorn_server = server
    await server.serve()


# =============================================================================
# Entry Point
# =============================================================================

