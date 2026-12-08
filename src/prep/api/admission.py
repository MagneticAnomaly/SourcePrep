"""Per-lane FastAPI admission control with bounded queue wait and disconnect abandonment.

Bounds both concurrent execution (``max_in_flight``) and queue wait time
(``max_wait_seconds``) per operation lane so heavy indexing, search bursts, or
abandoned requests never starve ``/health``, SSE streams, or lightweight UI
status polls. Excess requests receive ``503`` with ``Retry-After`` before
request body deserialization, and queued callers that disconnect give up their
place in line immediately.

Adapted under the MIT License from hindsight
(Copyright (c) 2025 Vectorize AI, Inc.).
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from .disconnect import RequestCancellationToken, get_scope_cancellation_token

logger = logging.getLogger(__name__)

__all__ = [
    "AdmissionAbandoned",
    "AdmissionController",
    "AdmissionMiddleware",
    "AdmissionRejected",
    "LANE_HEAVY_MUTATION",
    "LANE_READ_QUERY",
    "LaneConfig",
    "LaneStats",
    "admit_for",
    "build_default_admission_controller",
    "classify_request_lane",
]

LANE_READ_QUERY = "read_query"
LANE_HEAVY_MUTATION = "heavy_mutation"

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class LaneConfig:
    """Concurrency and queue-wait ceiling for one operation lane."""

    max_in_flight: int
    max_wait_seconds: float

    @property
    def enabled(self) -> bool:
        """Whether this lane enforces admission limits (``max_in_flight > 0``)."""
        return self.max_in_flight > 0


class AdmissionRejected(Exception):
    """Raised when a request cannot acquire a lane permit within ``max_wait_seconds``."""

    def __init__(self, lane: str, waited_seconds: float, limit: int) -> None:
        self.lane = lane
        self.waited_seconds = waited_seconds
        self.limit = limit
        super().__init__(
            f"admission refused for {lane!r} after waiting {waited_seconds * 1000:.0f}ms "
            f"(limit {limit} concurrent)"
        )

    @property
    def retry_after_seconds(self) -> int:
        """Whole-second ``Retry-After`` hint for HTTP 503 responses."""
        return max(1, round(self.waited_seconds)) if self.waited_seconds else 1


class AdmissionAbandoned(Exception):
    """Raised when a client disconnects while queued for a lane permit."""

    def __init__(self, lane: str) -> None:
        self.lane = lane
        super().__init__(f"client disconnected while queued for {lane!r}")


class _ClientGone(Exception):
    """Internal marker signalling client disconnect won the permit acquire race."""


async def _acquire_unless_abandoned(
    semaphore: asyncio.Semaphore,
    timeout: float,
    abandoned: RequestCancellationToken | None,
) -> None:
    if abandoned is None:
        await asyncio.wait_for(semaphore.acquire(), timeout=timeout)
        return

    if abandoned.cancelled:
        raise _ClientGone()

    acquire = asyncio.ensure_future(semaphore.acquire())
    gone = asyncio.ensure_future(abandoned.wait())
    try:
        done, _ = await asyncio.wait(
            {acquire, gone},
            timeout=timeout,
            return_when=asyncio.FIRST_COMPLETED,
        )
    finally:
        gone.cancel()

    if acquire in done:
        acquire.result()
        return

    acquire.cancel()
    try:
        await acquire
    except asyncio.CancelledError:
        pass
    else:
        semaphore.release()

    if gone in done:
        raise _ClientGone()
    raise TimeoutError()


@dataclass
class LaneStats:
    """Observable admission counters for one operation lane."""

    admitted: int = 0
    rejected: int = 0
    abandoned: int = 0
    in_flight: int = 0
    queued: int = 0
    total_wait_seconds: float = 0.0

    @property
    def mean_wait_ms(self) -> float:
        """Mean wait time in milliseconds across admitted and rejected requests."""
        total = self.admitted + self.rejected
        return (self.total_wait_seconds / total * 1000.0) if total else 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serializes lane metrics to a JSON-compatible dictionary."""
        return {
            "admitted": self.admitted,
            "rejected": self.rejected,
            "abandoned": self.abandoned,
            "in_flight": self.in_flight,
            "queued": self.queued,
            "mean_wait_ms": round(self.mean_wait_ms, 2),
        }


class AdmissionController:
    """Manages per-lane semaphores, wait deadlines, and admission statistics."""

    def __init__(self, lanes: dict[str, LaneConfig]) -> None:
        self._configs = dict(lanes)
        self._semaphores: dict[str, asyncio.Semaphore] = {
            name: asyncio.Semaphore(cfg.max_in_flight)
            for name, cfg in lanes.items()
            if cfg.enabled
        }
        self._stats: dict[str, LaneStats] = {name: LaneStats() for name in lanes}

    def lane_config(self, operation: str) -> LaneConfig | None:
        """Returns the ``LaneConfig`` for ``operation``, or ``None`` if ungated."""
        return self._configs.get(operation)

    def stats(self) -> dict[str, LaneStats]:
        """Returns live ``LaneStats`` keyed by lane name."""
        return self._stats

    @asynccontextmanager
    async def admit(
        self,
        operation: str,
        abandoned: RequestCancellationToken | None = None,
    ) -> AsyncIterator[None]:
        """Acquires a permit for ``operation`` for the duration of the context block."""
        semaphore = self._semaphores.get(operation)
        if semaphore is None:
            yield
            return

        config = self._configs[operation]
        stats = self._stats[operation]
        started = time.monotonic()
        stats.queued += 1
        timeout = 0.001 if config.max_wait_seconds <= 0 else config.max_wait_seconds
        try:
            await _acquire_unless_abandoned(semaphore, timeout, abandoned)
        except _ClientGone:
            waited = time.monotonic() - started
            stats.abandoned += 1
            logger.info(
                "admission abandoned: lane=%s waited=%.3fs limit=%d queued=%d",
                operation,
                waited,
                config.max_in_flight,
                stats.queued,
            )
            raise AdmissionAbandoned(operation) from None
        except TimeoutError:
            waited = time.monotonic() - started
            stats.rejected += 1
            stats.total_wait_seconds += waited
            logger.warning(
                "admission refused: lane=%s waited=%.3fs limit=%d in_flight=%d queued=%d",
                operation,
                waited,
                config.max_in_flight,
                stats.in_flight,
                stats.queued,
            )
            raise AdmissionRejected(operation, waited, config.max_in_flight) from None
        finally:
            stats.queued -= 1

        waited = time.monotonic() - started
        stats.admitted += 1
        stats.total_wait_seconds += waited
        stats.in_flight += 1
        try:
            yield
        finally:
            stats.in_flight -= 1
            semaphore.release()


def admit_for(operation: str) -> Callable[[Request], AsyncIterator[None]]:
    """Builds a FastAPI ``Depends`` callable gating a route on ``operation``."""

    async def _admit_dep(request: Request) -> AsyncIterator[None]:
        controller: AdmissionController | None = getattr(request.app.state, "admission", None)
        if controller is None:
            yield
            return
        abandoned = get_scope_cancellation_token(request.scope)
        try:
            async with controller.admit(operation, abandoned=abandoned):
                yield
        except AdmissionAbandoned:
            raise HTTPException(status_code=499, detail="client disconnected while queued") from None
        except AdmissionRejected as exc:
            raise HTTPException(
                status_code=503,
                detail=f"Server is at capacity for '{exc.lane}' ({exc.limit} concurrent); try again shortly.",
                headers={"Retry-After": str(exc.retry_after_seconds)},
            ) from None

    return _admit_dep


_HEAVY_MUTATION_SUFFIXES = (
    "/build",
    "/rebuild",
    "/start",
    "/audit/run",
    "/archeology/run",
)

_READ_QUERY_SEGMENTS = (
    "/search",
    "/context",
    "/impact",
    "/neighbors",
    "/graph",
    "/trace/",
    "/knowledge/",
)


def classify_request_lane(method: str, path: str) -> str | None:
    """Maps an HTTP ``(method, path)`` to an admission lane, or ``None`` to bypass.

    ``/health``, ``/events``, ``/mcp`` streams, static UI assets, and lightweight
    project/status/settings reads return ``None`` so they are never queued behind
    compute-heavy searches or build triggers.
    """
    if not path or path in ("/health", "/events") or method == "OPTIONS":
        return None
    if path.startswith(("/ui", "/assets", "/mcp", "/docs", "/openapi.json")):
        return None

    if method in ("POST", "PUT"):
        if any(path.endswith(suffix) for suffix in _HEAVY_MUTATION_SUFFIXES):
            return LANE_HEAVY_MUTATION
        if any(seg in path for seg in ("/search", "/context", "/impact")):
            return LANE_READ_QUERY
        return None

    if method == "GET":
        if path.endswith("/status"):
            return None
        if any(seg in path for seg in _READ_QUERY_SEGMENTS):
            return LANE_READ_QUERY
    return None


def _has_valid_daemon_token_if_required(scope: Scope) -> bool:
    """Returns False when ``PREP_DAEMON_TOKEN`` is set and the request fails bearer auth.

    Prevents unauthenticated requests from consuming lane permits ahead of
    downstream auth middleware rejection.
    """
    expected = os.environ.get("PREP_DAEMON_TOKEN")
    if not expected:
        return True
    auth = Headers(scope=scope).get("authorization") or ""
    if not auth.startswith("Bearer "):
        return False
    provided = auth[7:]
    return bool(provided) and hmac.compare_digest(provided, expected)


def build_default_admission_controller() -> AdmissionController:
    """Constructs the default daemon ``AdmissionController`` from environment knobs.

    Set ``PREP_ADMISSION_READ_MAX_IN_FLIGHT=0`` or
    ``PREP_ADMISSION_MUTATION_MAX_IN_FLIGHT=0`` to disable a lane.
    """
    read_max = max(0, _env_int("PREP_ADMISSION_READ_MAX_IN_FLIGHT", 32))
    read_wait = max(0.0, _env_float("PREP_ADMISSION_READ_MAX_WAIT_SEC", 5.0))
    mut_max = max(0, _env_int("PREP_ADMISSION_MUTATION_MAX_IN_FLIGHT", 8))
    mut_wait = max(0.0, _env_float("PREP_ADMISSION_MUTATION_MAX_WAIT_SEC", 3.0))
    return AdmissionController(
        {
            LANE_READ_QUERY: LaneConfig(max_in_flight=read_max, max_wait_seconds=read_wait),
            LANE_HEAVY_MUTATION: LaneConfig(max_in_flight=mut_max, max_wait_seconds=mut_wait),
        }
    )


class AdmissionMiddleware:
    """Pure-ASGI per-lane admission middleware rejecting excess load before body reads."""

    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        controller: AdmissionController | None = None,
    ) -> None:
        self.app = app
        self._controller = controller

    def _resolve_controller(self, scope: Scope) -> AdmissionController | None:
        if self._controller is not None:
            return self._controller
        asgi_app = scope.get("app")
        state = getattr(asgi_app, "state", None)
        return getattr(state, "admission", None)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        lane = classify_request_lane(scope.get("method", "GET"), scope.get("path", ""))
        if lane is None:
            await self.app(scope, receive, send)
            return

        controller = self._resolve_controller(scope)
        if controller is None or controller.lane_config(lane) is None:
            await self.app(scope, receive, send)
            return

        if not _has_valid_daemon_token_if_required(scope):
            await self.app(scope, receive, send)
            return

        abandoned = get_scope_cancellation_token(scope)
        try:
            async with controller.admit(lane, abandoned=abandoned):
                await self.app(scope, receive, send)
        except AdmissionAbandoned:
            # Client already closed its socket; nothing useful to send.
            return
        except AdmissionRejected as exc:
            response = JSONResponse(
                status_code=503,
                headers={"Retry-After": str(exc.retry_after_seconds)},
                content={
                    "success": False,
                    "data": None,
                    "error": {
                        "code": "ADMISSION_REJECTED",
                        "message": (
                            f"Daemon is at capacity for '{exc.lane}' "
                            f"({exc.limit} concurrent); try again shortly."
                        ),
                        "hint": f"Retry after {exc.retry_after_seconds}s.",
                    },
                },
            )
            await response(scope, receive, send)
