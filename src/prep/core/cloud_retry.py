"""Bounded retry timing for frontier cloud HTTP transports.

Rate-limit budgets are not connection counts. Retries wait as requested by
the server (or exponentially with jitter), while the scheduler separately
controls in-flight capacity.
"""
from __future__ import annotations

import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

_RETRYABLE_STATUSES = frozenset((408, 409, 429, 500, 502, 503, 504, 529))


def is_retryable_status(status: int) -> bool:
    return status in _RETRYABLE_STATUSES


def _header(headers: Mapping[str, str], name: str) -> str | None:
    target = name.lower()
    for key, value in headers.items():
        if key.lower() == target:
            return str(value)
    return None


def server_retry_delay(
    headers: Mapping[str, str],
    *,
    wall_time: Callable[[], float] | None = None,
) -> float | None:
    """Parse retry-after-ms / Retry-After; return None for invalid values."""
    millis = _header(headers, "retry-after-ms")
    if millis is not None:
        try:
            value = float(millis) / 1000.0
            if value >= 0:
                return value
        except ValueError:
            pass
    value = _header(headers, "retry-after")
    if value is None:
        return None
    try:
        seconds = float(value)
        return seconds if seconds >= 0 else None
    except ValueError:
        try:
            now = wall_time() if wall_time else time.time()
            return max(0.0, parsedate_to_datetime(value).timestamp() - now)
        except (TypeError, ValueError, OverflowError):
            return None


@dataclass(frozen=True)
class RetryDecision:
    retry: bool
    delay: float = 0.0
    reason: str = ""


class CloudRetryPolicy:
    """Fixed attempt budget plus a cumulative sleep deadline."""

    def __init__(
        self,
        max_retries: int = 2,
        *,
        base_delay: float = 5.0,
        max_delay: float = 60.0,
        max_total_delay: float = 90.0,
        sleep: Callable[[float], None] = time.sleep,
        random_source: Callable[[], float] = random.random,
        wall_time: Callable[[], float] = time.time,
    ) -> None:
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.max_total_delay = max_total_delay
        self._sleep = sleep
        self._random = random_source
        self._wall_time = wall_time
        self._attempt = 0
        self._elapsed_delay = 0.0

    @property
    def attempted_retries(self) -> int:
        return self._attempt

    def after_response(self, response: object) -> RetryDecision:
        """Report every rejected attempt, then sleep only if retry is viable."""
        status = int(getattr(response, "status_code", 0))
        if not is_retryable_status(status):
            return RetryDecision(False)
        headers = getattr(response, "headers", {}) or {}
        if self._attempt >= self.max_retries:
            return RetryDecision(False, reason=f"retry budget exhausted ({status})")

        suggested = server_retry_delay(headers, wall_time=self._wall_time)
        fallback = min(
            self.base_delay * (2 ** self._attempt) * (0.75 + 0.5 * self._random()),
            self.max_delay,
        )
        delay = suggested if suggested is not None else fallback
        remaining = self.max_total_delay - self._elapsed_delay
        if remaining <= 0:
            return RetryDecision(False, reason="retry delay budget exhausted")
        if delay > remaining:
            # An excessive server hint does not permit an unbounded sleep.
            return RetryDecision(False, reason="retry delay exceeds remaining budget")
        self._attempt += 1
        self._elapsed_delay += delay
        logger_message = f"retryable HTTP {status}; retry {self._attempt}/{self.max_retries}"
        return RetryDecision(True, delay=delay, reason=logger_message)

    def sleep(self, delay: float) -> None:
        self._sleep(delay)
