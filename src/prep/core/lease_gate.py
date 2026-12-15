"""Single-owner worker thread and non-reentrant task lease gate for embedded stores.

Embedded native stores (Rust PyO3 graph handles, SQLite connections, ONNX
sessions) corrupt in-memory or transactional state if an awaiting coroutine is
cancelled mid-call while a second coroutine immediately enters the store.

- ``SingleOwnerWorker`` executes synchronous store operations on a dedicated
  single-thread executor and shields in-flight native calls through repeated
  ``asyncio.CancelledError`` deliveries so the native call finishes cleanly
  before cancellation propagates to the caller.
- ``LeaseGate`` enforces non-reentrant, task-owned exclusive leases over a
  store or multi-step transaction.

Adapted under the Apache License, Version 2.0 from graphiti
(Copyright 2026, Zep Software, Inc.).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from itertools import count
from typing import Any, TypeVar

__all__ = [
    "Lease",
    "LeaseGate",
    "LeaseOwnershipError",
    "SingleOwnerWorker",
]

T = TypeVar("T")


class LeaseOwnershipError(RuntimeError):
    """Raised when a task re-enters a held lease or releases a lease it does not own."""


class SingleOwnerWorker:
    """Runs synchronous native store operations on one owner thread with shielded cancellation."""

    def __init__(self, thread_name_prefix: str = "prep-store-owner") -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=thread_name_prefix)
        self._closed = False

    @property
    def closed(self) -> bool:
        """Whether ``aclose()`` has been called on this worker."""
        return self._closed

    async def run(self, function: Callable[..., T], *args: Any) -> T:
        """Submits ``function(*args)`` and waits for completion even under caller cancellation."""
        if self._closed:
            raise RuntimeError("SingleOwnerWorker is closed")
        future: Future[T] = self._executor.submit(function, *args)
        wrapped = asyncio.wrap_future(future)
        try:
            return await asyncio.shield(wrapped)
        except asyncio.CancelledError:
            if future.cancel():
                raise
            outcome: BaseException | None = None
            while True:
                try:
                    await asyncio.shield(wrapped)
                except asyncio.CancelledError as repeated:
                    if wrapped.cancelled():
                        outcome = repeated
                        break
                    continue
                except BaseException as error:
                    outcome = error
                    break
                else:
                    break
            if outcome is not None:
                raise asyncio.CancelledError() from outcome
            raise

    async def aclose(self) -> None:
        """Drains any running call and shuts down the owner thread."""
        if self._closed:
            return
        self._closed = True
        await asyncio.to_thread(self._executor.shutdown, True)


@dataclass(slots=True)
class Lease:
    """Represents one active exclusive store lease held by an asyncio Task."""

    token: int
    owner: asyncio.Task[Any] | None
    explicit: bool
    released: bool = False


class LeaseGate:
    """Non-reentrant async lease gate serializing task access to an embedded store."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._tokens = count()
        self._lease: Lease | None = None

    @property
    def owner(self) -> asyncio.Task[Any] | None:
        """Task currently holding the lease, or ``None`` if unlocked."""
        return None if self._lease is None or self._lease.released else self._lease.owner

    @property
    def explicit(self) -> bool:
        """Whether the active lease was acquired explicitly for a multi-step session."""
        return self._lease is not None and not self._lease.released and self._lease.explicit

    async def acquire(self, *, explicit: bool = False) -> Lease:
        """Acquires the exclusive lease for ``asyncio.current_task()``."""
        current = asyncio.current_task()
        if current is not None and self.owner is current and self._lease is not None:
            raise LeaseOwnershipError("The current task already holds this store lease")
        acquired = False
        try:
            await self._lock.acquire()
            acquired = True
            lease = Lease(token=next(self._tokens), owner=current, explicit=explicit)
            self._lease = lease
            return lease
        except BaseException:
            if acquired:
                self._lease = None
                self._lock.release()
            raise

    async def release(self, lease: Lease) -> None:
        """Releases ``lease``; raises ``LeaseOwnershipError`` if called by another task."""
        if lease.released:
            return
        if self._lease is not lease or lease.owner is not asyncio.current_task():
            raise LeaseOwnershipError("Only the lease-owning task can release it")
        lease.released = True
        self._lease = None
        self._lock.release()

    @asynccontextmanager
    async def hold(self, *, explicit: bool = False) -> AsyncIterator[Lease]:
        """Async context manager acquiring and releasing an exclusive store lease."""
        lease = await self.acquire(explicit=explicit)
        try:
            yield lease
        finally:
            await self.release(lease)
