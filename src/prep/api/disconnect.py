"""Pure-ASGI client-disconnect detection that works outside BaseHTTPMiddleware.

Starlette's ``@app.middleware("http")`` (``BaseHTTPMiddleware``) wraps downstream
handlers behind memory streams, preventing ``Request.is_disconnected()`` from
observing ``http.disconnect`` once the request body has been read.

``ClientDisconnectMiddleware`` sits outside ``BaseHTTPMiddleware`` where it owns
the raw ASGI ``receive`` callable, forwards body chunks through a queue, and
trips a ``RequestCancellationToken`` stored on ``scope`` as soon as
``http.disconnect`` arrives. Streaming SSE, MCP transport, WebSocket, and static
UI paths pass straight through untouched.

Adapted under the MIT License from hindsight
(Copyright (c) 2025 Vectorize AI, Inc.).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from starlette.datastructures import Headers

__all__ = [
    "ClientDisconnectMiddleware",
    "RequestCancellationToken",
    "RequestCancelledError",
    "SCOPE_CANCELLATION_TOKEN",
    "get_request_cancellation_token",
    "get_scope_cancellation_token",
    "should_monitor_disconnect",
]

SCOPE_CANCELLATION_TOKEN = "prep.cancellation_token"
_CLIENT_DISCONNECTED_REASON = "client disconnected"

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]

_BYPASS_PREFIXES = (
    "/events",
    "/mcp",
    "/ui",
    "/assets",
    "/docs",
    "/openapi.json",
)


class RequestCancelledError(Exception):
    """Raised at a cooperative checkpoint when an HTTP client has disconnected."""

    def __init__(self, reason: str = "request cancelled") -> None:
        super().__init__(reason)
        self.reason = reason


class RequestCancellationToken:
    """Cooperative cancellation signal safe across asyncio tasks and worker threads."""

    __slots__ = ("_cancelled", "_event", "_loop", "_reason")

    def __init__(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        self._event = asyncio.Event()
        self._loop = loop
        self._cancelled = False
        self._reason = "request cancelled"

    def cancel(self, reason: str = "request cancelled") -> None:
        """Signals cancellation idempotently; the first recorded reason wins."""
        if self._cancelled:
            return
        self._cancelled = True
        self._reason = reason
        if self._loop is not None:
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is self._loop:
                self._event.set()
            else:
                with contextlib.suppress(RuntimeError):
                    self._loop.call_soon_threadsafe(self._event.set)
        else:
            self._event.set()

    @property
    def cancelled(self) -> bool:
        """Whether cancellation has been signalled."""
        return self._cancelled

    @property
    def is_cancelled(self) -> bool:
        """Alias matching ``prep.services.cancellation.CancellationToken.is_cancelled``."""
        return self._cancelled

    @property
    def reason(self) -> str:
        """Reason recorded by the first ``cancel()`` call."""
        return self._reason

    def raise_if_cancelled(self) -> None:
        """Raises ``RequestCancelledError`` if cancellation has been signalled."""
        if self._cancelled:
            raise RequestCancelledError(self._reason)

    async def wait(self) -> None:
        """Suspends until cancellation is signalled."""
        if self._cancelled:
            return
        await self._event.wait()


def should_monitor_disconnect(scope: Scope) -> bool:
    """Returns whether ``scope`` is a non-streaming HTTP request worth disconnect tracking."""
    if scope.get("type") != "http":
        return False
    method = scope.get("method", "GET")
    if method == "OPTIONS":
        return False
    path = scope.get("path", "")
    if path == "/health" or path.startswith(_BYPASS_PREFIXES):
        return False
    accept = Headers(scope=scope).get("accept", "")
    if "text/event-stream" in accept.lower():
        return False
    return True


class ClientDisconnectMiddleware:
    """Attaches and trips a scope-level ``RequestCancellationToken`` on ``http.disconnect``."""

    def __init__(self, app: Callable[..., Awaitable[None]]) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not should_monitor_disconnect(scope):
            await self.app(scope, receive, send)
            return

        loop = asyncio.get_running_loop()
        token = RequestCancellationToken(loop=loop)
        scope[SCOPE_CANCELLATION_TOKEN] = token
        # Bounded at 2 messages so single-chunk JSON requests immediately observe
        # a subsequent http.disconnect while parked in admission control, without
        # buffering multi-megabyte chunked uploads ahead of body consumption.
        queue: asyncio.Queue[MutableMapping[str, Any]] = asyncio.Queue(maxsize=2)

        async def _pump() -> None:
            while True:
                message = await receive()
                if message.get("type") == "http.disconnect":
                    token.cancel(_CLIENT_DISCONNECTED_REASON)
                    await queue.put(message)
                    return
                await queue.put(message)

        async def _proxied_receive() -> MutableMapping[str, Any]:
            return await queue.get()

        pump_task = asyncio.create_task(_pump())
        try:
            await self.app(scope, _proxied_receive, send)
        finally:
            pump_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await pump_task


def get_scope_cancellation_token(scope: Scope) -> RequestCancellationToken | None:
    """Returns the ``RequestCancellationToken`` attached to ``scope``, if present."""
    token = scope.get(SCOPE_CANCELLATION_TOKEN)
    return token if isinstance(token, RequestCancellationToken) else None


def get_request_cancellation_token(request: Any) -> RequestCancellationToken | None:
    """Extracts the ``RequestCancellationToken`` from a FastAPI/Starlette ``Request``."""
    scope = getattr(request, "scope", None)
    if isinstance(scope, MutableMapping):
        return get_scope_cancellation_token(scope)
    return None
