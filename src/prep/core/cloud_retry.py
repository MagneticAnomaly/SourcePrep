"""Bounded retry timing for cloud HTTP transports.

Two questions about a response are answered here, for every provider, from
the status code and headers alone (no per-provider error-code tables):

* :func:`response_outcome` — what the response says about the endpoint's
  capacity. The scheduler acts on it.
* :class:`CloudRetryPolicy` — whether to send the request again, and after
  how long.

Rate-limit budgets are not connection counts. A retry waits as long as the
server asks (or exponentially with jitter when it does not say), while the
scheduler separately controls how many requests are in flight.
"""
from __future__ import annotations

import math
import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC
from email.utils import parsedate_to_datetime

# Outcome names. The same strings as prep.services.pipeline.scheduler's
# OUTCOME_* constants; kept as literals so this module imports nothing
# from the pipeline package.
SUCCESS = "success"
RATE_LIMITED = "rate_limited"
TRANSIENT = "transient"
NEUTRAL = "neutral"

# Statuses that mean "you are over a limit" only when the server also says
# when to come back: OpenRouter's 402 in_flight_budget_exhausted, a 503 or
# Anthropic's 529 shed with a Retry-After. Without the hint a 402 is about
# money and a 503/529 is the provider's own trouble.
_RATE_LIMIT_WITH_HINT = frozenset((402, 503, 529))

# How long one abortable sleep slice lasts.
_SLEEP_SLICE_S = 0.25


def _header(headers: Mapping[str, str], name: str) -> str | None:
    target = name.lower()
    for key, value in headers.items():
        if str(key).lower() == target:
            return str(value)
    return None


def _finite_non_negative(text: str) -> float | None:
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return value


def server_retry_delay(
    headers: Mapping[str, str],
    *,
    wall_time: Callable[[], float] | None = None,
) -> float | None:
    """Seconds the server asked us to wait, or None if it did not say.

    Reads ``retry-after-ms`` first, then ``Retry-After`` as seconds or as
    an HTTP date. A date without a zone is UTC, as HTTP dates are. Values
    that are negative, not finite or not parseable count as absent.
    """
    millis = _header(headers, "retry-after-ms")
    if millis is not None:
        value = _finite_non_negative(millis)
        if value is not None:
            return value / 1000.0
    raw = _header(headers, "retry-after")
    if raw is None:
        return None
    raw = raw.strip()
    if not raw:
        return None
    seconds = _finite_non_negative(raw)
    if seconds is not None:
        return seconds
    try:
        float(raw)
    except ValueError:
        pass
    else:
        return None  # a number, but negative or not finite
    try:
        when = parsedate_to_datetime(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    now = wall_time() if wall_time else time.time()
    try:
        return max(0.0, when.timestamp() - now)
    except (OverflowError, ValueError):
        return None


def _should_not_retry(headers: Mapping[str, str]) -> bool:
    """``x-should-retry: false``: the server says retrying will not help."""
    return (_header(headers, "x-should-retry") or "").strip().lower() == "false"


def is_retryable_status(status: int, headers: Mapping[str, str] | None = None) -> bool:
    """Whether a response with this status may be sent again.

    408, 429 and every 5xx (529 included) are. A 402 is only when it
    carries a retry hint. ``x-should-retry: false`` overrides all of them.
    """
    headers = headers or {}
    if _should_not_retry(headers):
        return False
    if status in (408, 429) or 500 <= status <= 599:
        return True
    if status == 402:
        return server_retry_delay(headers) is not None
    return False


def response_outcome(status: int, headers: Mapping[str, str] | None = None) -> str:
    """What a response says about the endpoint's capacity.

    * 2xx / 3xx: ``success``.
    * 429, or a 402 / 503 / 529 that carries a retry hint: ``rate_limited``.
      The only outcome a capacity ceiling may be learned from.
    * 408 and any other 5xx: ``transient``. The request failed, which says
      nothing about how many we may send at once.
    * every other 4xx: ``neutral``. The request was refused for what it
      was (bad key, bad body, no credit), not for how many there were.
    """
    headers = headers or {}
    if status < 400:
        return SUCCESS
    if status == 429:
        return RATE_LIMITED
    if status in _RATE_LIMIT_WITH_HINT and server_retry_delay(headers) is not None:
        return RATE_LIMITED
    if status == 408 or 500 <= status <= 599:
        return TRANSIENT
    return NEUTRAL


@dataclass(frozen=True)
class RetryDecision:
    retry: bool
    delay: float = 0.0
    reason: str = ""
    outcome: str = ""


class CloudRetryPolicy:
    """Bounded retry policy for cloud HTTP transports.

    * Transient failures (408, 5xx without a retry hint) keep the small
      attempt cap (``max_retries``, default 2) and ``max_total_delay``
      (default 90 s).
    * Rate-limit rejections (429, or 402/503/529 with a retry hint) are
      bounded by total elapsed wait time (``max_rate_limit_delay``,
      default 180 s) rather than two attempts, and ``max_delay`` (default
      75 s) covers a full 60 s per-minute window plus jitter.
    """

    def __init__(
        self,
        max_retries: int = 2,
        *,
        base_delay: float = 5.0,
        max_delay: float = 75.0,
        max_total_delay: float = 90.0,
        max_rate_limit_delay: float | None = None,
        max_rate_limit_retries: int | None = None,
        hint_jitter: float = 0.25,
        sleep: Callable[[float], None] | None = None,
        random_source: Callable[[], float] | None = None,
        wall_time: Callable[[], float] | None = None,
    ) -> None:
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.max_total_delay = max_total_delay
        if max_rate_limit_delay is not None:
            self.max_rate_limit_delay = float(max_rate_limit_delay)
        elif max_total_delay != 90.0:
            self.max_rate_limit_delay = float(max_total_delay)
        else:
            self.max_rate_limit_delay = 180.0
        if max_rate_limit_retries is not None:
            self.max_rate_limit_retries = int(max_rate_limit_retries)
        elif max_retries <= 0:
            self.max_rate_limit_retries = 0
        else:
            # Never loop forever on Retry-After: 0 while still giving rate
            # limits enough retries to cover a 180 s window at short hints.
            self.max_rate_limit_retries = max(24, int(max_retries) * 12)
        self.hint_jitter = hint_jitter
        # Resolved when used, not here: a default bound at definition
        # would make ``patch("prep.core.cloud_retry.time.sleep")`` a no-op.
        self._sleep = sleep
        self._random = random_source
        self._wall_time = wall_time
        self._attempt = 0
        self._transient_attempts = 0
        self._rate_limit_attempts = 0
        self._elapsed_delay = 0.0

    @property
    def attempted_retries(self) -> int:
        return self._attempt

    def _rand(self) -> float:
        return (self._random or random.random)()

    def after_response(self, response: object) -> RetryDecision:
        """Decide whether to retry ``response`` and after how long."""
        status = int(getattr(response, "status_code", 0))
        headers = getattr(response, "headers", {}) or {}
        if not is_retryable_status(status, headers):
            return RetryDecision(False)

        outcome = response_outcome(status, headers)
        is_rate_limited = outcome == RATE_LIMITED
        if not is_rate_limited and self._transient_attempts >= self.max_retries:
            return RetryDecision(
                False,
                reason=f"retry budget exhausted ({status})",
                outcome=outcome,
            )
        if is_rate_limited and self._rate_limit_attempts >= self.max_rate_limit_retries:
            return RetryDecision(
                False,
                reason=f"rate-limit retry cap exhausted ({status})",
                outcome=outcome,
            )

        suggested = server_retry_delay(
            headers, wall_time=self._wall_time or time.time,
        )
        if suggested is not None:
            if suggested > self.max_delay:
                return RetryDecision(
                    False,
                    reason=(
                        f"server asked for {suggested:.0f}s, over the "
                        f"{self.max_delay:.0f}s cap on one wait"
                    ),
                    outcome=outcome,
                )
            # Jitter is added, never subtracted: not before the server
            # asked, and not all at the same instant as everyone else.
            delay = min(
                suggested * (1.0 + self.hint_jitter * self._rand()),
                self.max_delay,
            )
        else:
            exp_step = (
                min(self._rate_limit_attempts, 4)
                if is_rate_limited
                else self._transient_attempts
            )
            delay = min(
                self.base_delay * (2 ** exp_step) * (0.75 + 0.5 * self._rand()),
                self.max_delay,
            )

        budget = self.max_rate_limit_delay if is_rate_limited else self.max_total_delay
        remaining = budget - self._elapsed_delay
        if remaining <= 0:
            return RetryDecision(
                False, reason="retry delay budget exhausted", outcome=outcome,
            )
        if delay > remaining:
            return RetryDecision(
                False, reason="retry delay exceeds remaining budget", outcome=outcome,
            )

        self._attempt += 1
        if is_rate_limited:
            self._rate_limit_attempts += 1
            reason = f"rate-limited HTTP {status}; retry {self._rate_limit_attempts}"
        else:
            self._transient_attempts += 1
            reason = (
                f"retryable HTTP {status}; retry "
                f"{self._transient_attempts}/{self.max_retries}"
            )
        self._elapsed_delay += delay
        return RetryDecision(True, delay=delay, reason=reason, outcome=outcome)

    def sleep(
        self, delay: float, abort: Callable[[], bool] | None = None,
    ) -> bool:
        """Wait ``delay`` seconds. Returns False if ``abort`` cut it short.

        The wait is taken in short slices so a cancelled or held pipeline
        stops waiting within a fraction of a second.
        """
        sleeper = self._sleep or time.sleep
        remaining = max(0.0, float(delay))
        while remaining > 0:
            if abort is not None and abort():
                return False
            step = min(remaining, _SLEEP_SLICE_S)
            sleeper(step)
            remaining -= step
        return not (abort is not None and abort())
