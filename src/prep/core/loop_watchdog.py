"""Off-loop asyncio event-loop stall watchdog.

Monitors an asyncio event loop from a dedicated OS daemon thread using
``loop.call_soon_threadsafe`` and ``sys._current_frames()``. When synchronous
work blocks the loop longer than the configured threshold, logs the exact
blocking Python stack frame without interfering with loop execution or
emitting false positives during clean daemon shutdown.

Adapted under the MIT License from hindsight
(Copyright (c) 2025 Vectorize AI, Inc.).
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import threading
import time
import traceback
from collections.abc import Callable

logger = logging.getLogger(__name__)

__all__ = [
    "LoopWatchdog",
    "start",
    "stop",
]

_ACTIVE_WATCHDOG: LoopWatchdog | None = None
_ACTIVE_LOCK = threading.Lock()


def _env_enabled(name: str, *, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _env_ms(name: str, default_ms: int, *, minimum_ms: int = 50) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default_ms / 1000.0
    try:
        parsed = int(raw)
        return max(minimum_ms, parsed) / 1000.0
    except ValueError:
        return default_ms / 1000.0


class LoopWatchdog:
    """Detects asyncio event-loop stalls from an off-loop thread and logs the blocking stack."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        *,
        stall_threshold_s: float = 2.0,
        poll_interval_s: float = 0.5,
        on_stall: Callable[[float, str], None] | None = None,
    ) -> None:
        self._loop = loop
        self._stall_threshold_s = stall_threshold_s
        self._poll_interval_s = poll_interval_s
        self._on_stall = on_stall
        self._stop = threading.Event()
        self._loop_thread_id: int | None = None
        self._thread = threading.Thread(
            target=self._run,
            name="prep-loop-watchdog",
            daemon=True,
        )
        self._started = False
        self.stall_count = 0

    def start(self) -> None:
        """Starts the background watchdog thread without blocking the event loop."""
        if self._started:
            return
        self._loop_thread_id = threading.get_ident()
        self._started = True
        self._thread.start()
        logger.info(
            "Event-loop watchdog started (stall_threshold=%.2fs, poll_interval=%.2fs)",
            self._stall_threshold_s,
            self._poll_interval_s,
        )

    def stop(self) -> None:
        """Signals the watchdog thread to exit and waits briefly for termination."""
        self._stop.set()
        if self._started and self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=self._poll_interval_s + self._stall_threshold_s + 1.0)

    def _run(self) -> None:
        while not self._stop.wait(self._poll_interval_s):
            serviced = threading.Event()
            sent_at = time.monotonic()

            def _ping(ev: threading.Event = serviced) -> None:
                self._loop_thread_id = threading.get_ident()
                ev.set()

            try:
                self._loop.call_soon_threadsafe(_ping)
            except RuntimeError:
                return  # Event loop closed.

            if not serviced.wait(self._stall_threshold_s):
                # Ignore in-flight pings interrupted by stop() on the loop thread.
                if self._stop.is_set():
                    return
                self._report(sent_at)
                # Emit at most one report per stall episode until the ping is serviced.
                while not serviced.wait(self._poll_interval_s):
                    if self._stop.is_set():
                        return

    def _report(self, sent_at: float) -> None:
        self.stall_count += 1
        frame = sys._current_frames().get(self._loop_thread_id or -1)
        stack = (
            "".join(traceback.format_stack(frame))
            if frame is not None
            else "<loop-thread frame unavailable>"
        )
        blocked_for = time.monotonic() - sent_at
        if self._on_stall is not None:
            self._on_stall(blocked_for, stack)
            return
        logger.warning(
            "EVENT LOOP BLOCKED for >= %.2fs (%.2fs elapsed). "
            "Coroutines and /health cannot be scheduled. Blocking stack:\n%s",
            self._stall_threshold_s,
            blocked_for,
            stack,
        )


def start(loop: asyncio.AbstractEventLoop | None = None) -> LoopWatchdog | None:
    """Starts the process-wide loop watchdog unless ``PREP_LOOP_WATCHDOG=0``."""
    global _ACTIVE_WATCHDOG
    if not _env_enabled("PREP_LOOP_WATCHDOG", default=True):
        return None
    target_loop = loop if loop is not None else asyncio.get_running_loop()
    threshold_s = _env_ms("PREP_LOOP_WATCHDOG_THRESHOLD_MS", 2000)
    poll_s = _env_ms("PREP_LOOP_WATCHDOG_POLL_MS", 500)
    with _ACTIVE_LOCK:
        if _ACTIVE_WATCHDOG is not None:
            _ACTIVE_WATCHDOG.stop()
        watchdog = LoopWatchdog(
            target_loop,
            stall_threshold_s=threshold_s,
            poll_interval_s=poll_s,
        )
        watchdog.start()
        _ACTIVE_WATCHDOG = watchdog
        return watchdog


def stop() -> None:
    """Stops the process-wide loop watchdog if running."""
    global _ACTIVE_WATCHDOG
    with _ACTIVE_LOCK:
        watchdog, _ACTIVE_WATCHDOG = _ACTIVE_WATCHDOG, None
    if watchdog is not None:
        watchdog.stop()
