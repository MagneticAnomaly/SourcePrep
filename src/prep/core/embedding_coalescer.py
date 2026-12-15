"""Zero-wait dynamic batch coalescer for concurrent async embedding callers.

Merges concurrent per-chunk or per-file async embedding calls into shared
``embed_batch`` backend requests without introducing timer delays:
- A lone caller arriving when a slot is free dispatches on the next event-loop
  tick (``await asyncio.sleep(0)``).
- An ``N``-task fan-out automatically coalesces parked callers up to
  ``resolve_max_batch_size()`` while in-flight slots are busy.

Adapted under the MIT License from hindsight
(Copyright (c) 2025 Vectorize AI, Inc.).
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, cast

from prep.core.embedder import Embedder, EmbeddingResult

__all__ = [
    "CoalescerStats",
    "CoalescingEmbedder",
    "DEFAULT_MAX_BATCH_SIZE",
    "MAX_CONCURRENT_REQUESTS",
    "resolve_default_concurrency",
    "resolve_max_batch_size",
]

MAX_CONCURRENT_REQUESTS = 4
DEFAULT_MAX_BATCH_SIZE = 64


@dataclass
class _Waiter:
    """Holds one caller's input texts and the future delivering its results."""

    texts: list[str]
    future: asyncio.Future[list[EmbeddingResult]]


@dataclass
class CoalescerStats:
    """Running totals for coalesced embedding dispatches."""

    texts: int = 0
    requests: int = 0
    largest_request: int = 0

    def record(self, batch_texts: int) -> None:
        """Records one completed backend batch request of size ``batch_texts``."""
        self.texts += batch_texts
        self.requests += 1
        self.largest_request = max(self.largest_request, batch_texts)

    def describe(self) -> str:
        """Formats a concise human-readable summary of coalescing efficiency."""
        if not self.requests:
            return "Embeddings: no texts embedded"
        return (
            f"Embeddings: {self.texts} texts in {self.requests} backend request(s) "
            f"(avg {self.texts / self.requests:.1f}, max {self.largest_request} texts per request)"
        )


def resolve_default_concurrency(backend: Any) -> int:
    """Chooses the default in-flight slot count for ``backend``.

    Single-session local ONNX backends (``NativeEmbedder``) serialize on one
    inference session, so ``1`` active slot avoids thread contention while
    maximizing batch accumulation across parked coroutines. Remote/HTTP
    backends default to ``MAX_CONCURRENT_REQUESTS`` unless they advertise
    ``max_concurrent_requests``.
    """
    explicit = getattr(backend, "max_concurrent_requests", None)
    if isinstance(explicit, int) and explicit >= 1:
        return min(explicit, MAX_CONCURRENT_REQUESTS)
    if type(backend).__name__ == "NativeEmbedder":
        return 1
    return MAX_CONCURRENT_REQUESTS


def resolve_max_batch_size(backend: Any, slots: int = 1) -> int:
    """Computes the per-slot text hand-off budget for ``backend``."""
    backend_batch_size = getattr(backend, "batch_size", None)
    if not isinstance(backend_batch_size, int) or backend_batch_size <= 0:
        backend_batch_size = getattr(backend, "_batch_size", None)
    if not isinstance(backend_batch_size, int) or backend_batch_size <= 0:
        return DEFAULT_MAX_BATCH_SIZE
    concurrency = getattr(backend, "max_concurrent_requests", 1)
    if not isinstance(concurrency, int) or concurrency < 1:
        concurrency = 1
    requests_per_slot = max(1, concurrency // max(1, slots))
    return backend_batch_size * requests_per_slot


async def _invoke_backend_batch(backend: Any, texts: list[str]) -> list[EmbeddingResult]:
    """Dispatches ``texts`` to ``backend`` via async hook or worker thread."""
    async_batch: Callable[[list[str]], Awaitable[list[EmbeddingResult]]] | None = getattr(
        backend, "embed_batch_async", None
    )
    if callable(async_batch):
        return await async_batch(texts)

    async_docs: Callable[[list[str]], Awaitable[list[list[float]]]] | None = getattr(
        backend, "embed_documents_async", None
    )
    if callable(async_docs):
        vectors = await async_docs(texts)
        model_name = getattr(backend, "model", None) or getattr(backend, "repo_id", "unknown")
        return [EmbeddingResult(vector=v, model=str(model_name)) for v in vectors]

    return await asyncio.to_thread(backend.embed_batch, texts)


class CoalescingEmbedder(Embedder):
    """Wraps an ``Embedder`` to coalesce concurrent async requests into shared batches."""

    def __init__(
        self,
        backend: Any,
        *,
        max_batch_size: int | None = None,
        max_concurrent_requests: int | None = None,
    ) -> None:
        resolved_slots = (
            max_concurrent_requests
            if max_concurrent_requests is not None and max_concurrent_requests >= 1
            else resolve_default_concurrency(backend)
        )
        self._backend = backend
        self._max_concurrent_requests = resolved_slots
        self._max_batch_size = (
            max_batch_size
            if max_batch_size is not None and max_batch_size >= 1
            else resolve_max_batch_size(backend, slots=resolved_slots)
        )
        self._slots = asyncio.Semaphore(resolved_slots)
        self._pending: deque[_Waiter] = deque()
        self._dispatcher: asyncio.Task[None] | None = None
        self._in_flight: set[asyncio.Task[None]] = set()
        self._closed = False
        self.stats = CoalescerStats()

    @property
    def backend(self) -> Any:
        """Underlying embedder instance."""
        return self._backend

    @property
    def max_batch_size(self) -> int:
        """Maximum combined texts dispatched in one coalesced request."""
        return self._max_batch_size

    @property
    def max_concurrent_requests(self) -> int:
        """Maximum concurrent backend requests allowed in flight."""
        return self._max_concurrent_requests

    @property
    def dimension(self) -> int:
        """Embedding vector dimension delegated to the underlying backend."""
        dim = getattr(self._backend, "dimension", None) or getattr(self._backend, "DIM", None)
        if isinstance(dim, int):
            return dim
        raise AttributeError(f"{type(self._backend).__name__} does not expose dimension")

    def embed(self, text: str) -> EmbeddingResult:
        """Synchronously delegates a single embedding call to the underlying backend."""
        return cast(EmbeddingResult, self._backend.embed(text))

    def embed_batch(self, texts: list[str]) -> list[EmbeddingResult]:
        """Synchronously delegates a batch embedding call to the underlying backend."""
        return cast(list[EmbeddingResult], self._backend.embed_batch(texts))

    async def embed_async(self, text: str) -> EmbeddingResult:
        """Coalesces a single text with concurrent async callers and returns its ``EmbeddingResult``."""
        results = await self.embed_batch_async([text])
        return results[0]

    async def embed_batch_async(self, texts: list[str]) -> list[EmbeddingResult]:
        """Coalesces ``texts`` with concurrent async callers into optimal backend batches."""
        if not texts:
            return []
        if self._closed:
            raise RuntimeError("CoalescingEmbedder is closed")
        waiter = _Waiter(
            texts=list(texts),
            future=asyncio.get_running_loop().create_future(),
        )
        self._pending.append(waiter)
        self._ensure_dispatcher()
        return await waiter.future

    async def embed_documents_async(self, texts: list[str]) -> list[list[float]]:
        """Coalesces ``texts`` and returns raw float vectors for each input text."""
        results = await self.embed_batch_async(texts)
        return [r.vector for r in results]

    def close(self) -> None:
        """Stops dispatching new batches and cancels parked waiters without closing the shared backend."""
        self._closed = True
        dispatcher, self._dispatcher = self._dispatcher, None
        if dispatcher is not None and not dispatcher.done():
            dispatcher.cancel()
        for waiter in self._pending:
            if not waiter.future.done():
                waiter.future.cancel()
        self._pending.clear()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._backend, name)

    def _ensure_dispatcher(self) -> None:
        if self._closed:
            return
        if self._dispatcher is None or self._dispatcher.done():
            self._dispatcher = asyncio.create_task(self._dispatch_loop())

    async def _dispatch_loop(self) -> None:
        while self._pending and not self._closed:
            await self._slots.acquire()
            try:
                # One event-loop yield allows all already-scheduled sibling tasks
                # to append to _pending before taking the batch, with zero timer lag.
                await asyncio.sleep(0)
                batch = self._take_batch()
            except BaseException:
                self._slots.release()
                raise
            if not batch:
                self._slots.release()
                return
            request = asyncio.create_task(self._run_request(batch))
            self._in_flight.add(request)
            request.add_done_callback(self._in_flight.discard)

    def _take_batch(self) -> list[_Waiter]:
        batch: list[_Waiter] = []
        budget = 0
        while self._pending:
            waiter = self._pending[0]
            if batch and budget + len(waiter.texts) > self._max_batch_size:
                break
            batch.append(self._pending.popleft())
            budget += len(waiter.texts)
        return batch

    async def _run_request(self, batch: list[_Waiter]) -> None:
        try:
            texts = [text for waiter in batch for text in waiter.texts]
            try:
                results = await _invoke_backend_batch(self._backend, texts)
                if len(results) != len(texts):
                    raise RuntimeError(
                        f"Embedding backend returned {len(results)} vectors for {len(texts)} texts"
                    )
            except BaseException as exc:
                for waiter in batch:
                    if not waiter.future.done():
                        waiter.future.set_exception(exc)
                        waiter.future.exception()
                if isinstance(exc, asyncio.CancelledError):
                    raise
                return

            self.stats.record(len(texts))
            offset = 0
            for waiter in batch:
                count = len(waiter.texts)
                if not waiter.future.done():
                    waiter.future.set_result(results[offset : offset + count])
                offset += count
        finally:
            self._slots.release()
            if self._pending and not self._closed:
                self._ensure_dispatcher()
