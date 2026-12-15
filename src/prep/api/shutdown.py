"""Stopping the daemon while clients are still connected.

uvicorn answers Ctrl-C and SIGTERM by closing the port and then waiting for
every open connection to finish, with no limit unless it is given one. The
dashboard's ``/events`` stream and an MCP client's ``/mcp/sse`` stream never
finish by themselves, so a daemon with a dashboard tab open used to close its
port and stay alive until the tab went away.

Two things end that wait:

- A long-lived stream polls :func:`daemon_stopping` and ends itself, so the
  usual stop is immediate and quiet. ``/events`` and ``/mcp/sse`` do. An MCP
  stream first answers the requests its client has already sent.
- Anything still open after :func:`shutdown_grace_seconds` is cancelled by
  uvicorn, which logs an error for it. A client that stalls half way through
  a request ends this way, and so does an MCP request that outlasts the
  grace period.

:func:`run_daemon` sets up both. ``prep mcp --transport http`` is a separate
server with an MCP stream of its own, and ``prep.mcp.transport.run_http``
sets up both for it.
"""

from __future__ import annotations

import logging
import os
import sys

from fastapi import FastAPI

logger = logging.getLogger(__name__)

_DEFAULT_GRACE_SEC = 5

# The exit code uvicorn.run gives an application that fails to start.
_STARTUP_FAILURE = 3


def shutdown_grace_seconds() -> int:
    """Seconds a stop signal waits for open connections before uvicorn cancels them.

    Passed to uvicorn as ``timeout_graceful_shutdown``. When it runs out,
    uvicorn logs an error, cancels what is still open and runs the application
    shutdown as usual. ``PREP_SHUTDOWN_GRACE_SEC`` overrides the default; 0
    does not wait.
    """
    raw = os.environ.get("PREP_SHUTDOWN_GRACE_SEC")
    if raw is None:
        return _DEFAULT_GRACE_SEC
    try:
        return max(0, int(raw))
    except ValueError:
        logger.warning("Invalid PREP_SHUTDOWN_GRACE_SEC=%r, using default", raw)
        return _DEFAULT_GRACE_SEC


def daemon_stopping(app: FastAPI) -> bool:
    """True once the server running ``app`` has been told to stop.

    False when no server is recorded on the app: under a test client, and
    behind the reloader, which runs the app in a child process.
    """
    server = getattr(app.state, "uvicorn_server", None)
    return bool(getattr(server, "should_exit", False))


def run_daemon(app: FastAPI, *, host: str, port: int) -> None:
    """Serve ``app`` until a stop signal, then exit whoever is still connected.

    Does what ``uvicorn.run`` does for one process without reload. It builds
    the server itself so the server can be recorded on ``app.state``, where
    :func:`daemon_stopping` reads its stop request.
    """
    import uvicorn

    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        timeout_graceful_shutdown=shutdown_grace_seconds(),
    )
    server = uvicorn.Server(config)
    app.state.uvicorn_server = server
    try:
        server.run()
    except KeyboardInterrupt:
        # uvicorn raises Ctrl-C again once it has shut down.
        pass
    if not server.started:
        sys.exit(_STARTUP_FAILURE)
