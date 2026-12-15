"""Deterministic tests for bounded frontier HTTP retries."""
from __future__ import annotations

from email.utils import formatdate

import pytest

from prep.core.cloud_retry import (
    CloudRetryPolicy,
    is_retryable_status,
    response_outcome,
    server_retry_delay,
)


class Response:
    def __init__(self, status: int, headers: dict[str, str] | None = None) -> None:
        self.status_code = status
        self.headers = headers or {}


def test_retry_after_seconds_and_case_insensitive_headers() -> None:
    assert server_retry_delay({"Retry-After": "2.5"}) == 2.5
    assert server_retry_delay({"RETRY-AFTER-MS": "250"}) == 0.25


def test_retry_after_http_date() -> None:
    assert server_retry_delay(
        {"Retry-After": formatdate(1020, usegmt=True)},
        wall_time=lambda: 1000,
    ) == 20


def test_malformed_retry_header_falls_back_to_exponential_delay() -> None:
    policy = CloudRetryPolicy(random_source=lambda: 0.5)
    decision = policy.after_response(Response(429, {"Retry-After": "never"}))
    assert decision.retry is True
    assert decision.delay == 5.0


def test_second_delay_is_exponential() -> None:
    policy = CloudRetryPolicy(random_source=lambda: 0.5)
    assert policy.after_response(Response(503)).delay == 5.0
    assert policy.after_response(Response(503)).delay == 10.0


def test_exhaustion_does_not_request_another_sleep() -> None:
    policy = CloudRetryPolicy(max_retries=2, random_source=lambda: 0.5)
    assert policy.after_response(Response(503)).retry
    assert policy.after_response(Response(503)).retry
    decision = policy.after_response(Response(503))
    assert not decision.retry
    assert "exhausted" in decision.reason


def test_rate_limit_retries_use_time_budget_beyond_two_attempts() -> None:
    policy = CloudRetryPolicy(max_retries=2, random_source=lambda: 0.5)
    assert policy.after_response(Response(429)).retry  # 5s
    assert policy.after_response(Response(429)).retry  # 10s
    assert policy.after_response(Response(429)).retry  # 20s (>2 retries!)
    assert policy.after_response(Response(429)).retry  # 40s
    assert policy.after_response(Response(429)).retry  # 75s (sum=150s <= 180s)
    over = policy.after_response(Response(429))        # +75s > 180s
    assert not over.retry
    assert "budget" in over.reason


def test_server_delay_is_bounded() -> None:
    policy = CloudRetryPolicy(max_total_delay=10)
    decision = policy.after_response(Response(429, {"Retry-After": "3600"}))
    assert not decision.retry
    assert "cap" in decision.reason


def test_non_retryable_response_does_not_consume_budget() -> None:
    policy = CloudRetryPolicy()
    assert not policy.after_response(Response(400)).retry
    assert policy.attempted_retries == 0


@pytest.mark.parametrize("headers", [{}, {"Retry-After": "-1"}, {"Retry-After": "invalid"}])
def test_invalid_headers_use_fallback(headers: dict[str, str]) -> None:
    assert CloudRetryPolicy(random_source=lambda: 0.5).after_response(
        Response(429, headers)
    ).delay == 5.0


# ── Phase 153 review, finding 8 ──────────────────────────────────────


@pytest.mark.parametrize("headers,expected", [
    ({"Retry-After": "5"}, 5.0),
    ({"Retry-After": " 5 "}, 5.0),
    ({"Retry-After": "0"}, 0.0),
    ({"Retry-After": "1e3"}, 1000.0),
    ({"Retry-After": "-1"}, None),
    ({"Retry-After": "nan"}, None),
    ({"Retry-After": "inf"}, None),
    ({"Retry-After": "-inf"}, None),
    ({"Retry-After": "soon"}, None),
    ({"Retry-After": ""}, None),
    ({"retry-after-ms": "1500"}, 1.5),
    ({"retry-after-ms": "nan", "Retry-After": "7"}, 7.0),
    ({"retry-after-ms": "inf", "Retry-After": "7"}, 7.0),
    ({"retry-after-ms": "-5", "Retry-After": "7"}, 7.0),
    ({}, None),
])
def test_retry_hint_parsing(headers: dict[str, str], expected: float | None) -> None:
    """Reviewer probe P9. ``inf`` used to come back as a delay and ``nan``
    fell through by accident."""
    assert server_retry_delay(headers) == expected


def test_zoneless_http_date_is_utc() -> None:
    """An HTTP date is GMT whether or not it says so. Read as local time
    the wait was off by the machine's UTC offset."""
    now = 1_700_000_000.0  # Tue, 14 Nov 2023 22:13:20 GMT
    assert server_retry_delay(
        {"Retry-After": "Tue, 14 Nov 2023 22:13:50"}, wall_time=lambda: now,
    ) == 30.0
    assert server_retry_delay(
        {"Retry-After": "Tue, 14 Nov 2023 22:13:50 GMT"}, wall_time=lambda: now,
    ) == 30.0
    assert server_retry_delay(
        {"Retry-After": "Tue, 14 Nov 2000 22:13:50 GMT"}, wall_time=lambda: now,
    ) == 0.0


@pytest.mark.parametrize("status,headers,retryable", [
    (408, {}, True),
    (429, {}, True),
    (500, {}, True),
    (502, {}, True),
    (503, {}, True),
    (504, {}, True),
    (529, {}, True),
    (599, {}, True),
    (402, {}, False),
    (402, {"Retry-After": "3"}, True),
    (402, {"retry-after-ms": "250"}, True),
    (402, {"Retry-After": "garbage"}, False),
    (409, {}, False),                      # the draft retried conflicts
    (400, {}, False),
    (401, {}, False),
    (403, {}, False),
    (404, {}, False),
    (422, {}, False),
    (200, {}, False),
    (429, {"x-should-retry": "false"}, False),
    (529, {"X-Should-Retry": "False"}, False),
    (429, {"x-should-retry": "true"}, True),
])
def test_which_responses_are_retried(status: int, headers: dict[str, str], retryable: bool) -> None:
    assert is_retryable_status(status, headers) is retryable
    assert CloudRetryPolicy(random_source=lambda: 0.5).after_response(
        Response(status, headers)
    ).retry is retryable


@pytest.mark.parametrize("status,headers,outcome", [
    (200, {}, "success"),
    (204, {}, "success"),
    (429, {}, "rate_limited"),
    (402, {"Retry-After": "3"}, "rate_limited"),
    (503, {"Retry-After": "3"}, "rate_limited"),
    (529, {"retry-after-ms": "900"}, "rate_limited"),
    (402, {}, "neutral"),
    (503, {}, "transient"),
    (529, {}, "transient"),
    (500, {}, "transient"),
    (502, {"Retry-After": "3"}, "transient"),
    (408, {}, "transient"),
    (400, {}, "neutral"),
    (401, {}, "neutral"),
    (403, {}, "neutral"),
    (404, {}, "neutral"),
    (409, {}, "neutral"),
    (422, {}, "neutral"),
])
def test_what_a_response_says_about_capacity(
    status: int, headers: dict[str, str], outcome: str,
) -> None:
    """One table for every provider, from status and headers alone."""
    assert response_outcome(status, headers) == outcome


def test_one_wait_is_capped() -> None:
    """Single-wait cap (75s) covers a full 60s window plus jitter, while
    rejecting absurd hints above 75s."""
    policy = CloudRetryPolicy(random_source=lambda: 1.0)
    over = policy.after_response(Response(429, {"Retry-After": "76"}))
    assert not over.retry and "cap" in over.reason
    assert policy.attempted_retries == 0

    under = policy.after_response(Response(429, {"Retry-After": "61"}))
    assert under.retry
    assert under.delay == 75.0, "jitter never carries a wait past the 75s cap"


@pytest.mark.parametrize("rand", [0.0, 0.3, 1.0])
def test_server_hint_gets_jitter_and_never_less_than_asked(rand: float) -> None:
    policy = CloudRetryPolicy(random_source=lambda: rand)
    delay = policy.after_response(Response(429, {"Retry-After": "8"})).delay
    assert delay == pytest.approx(8.0 * (1 + 0.25 * rand))
    assert 8.0 <= delay <= 10.0


def test_total_wait_is_bounded() -> None:
    policy = CloudRetryPolicy(max_retries=10, max_total_delay=45, random_source=lambda: 0.0)
    waits = []
    while True:
        decision = policy.after_response(Response(429, {"Retry-After": "20"}))
        if not decision.retry:
            break
        waits.append(decision.delay)
    assert waits == [20.0, 20.0]
    assert "budget" in decision.reason


def test_patching_time_sleep_reaches_the_policy() -> None:
    """Reviewer probe P7b: ``sleep=time.sleep`` as a default argument was
    bound when the class was defined, so patching ``time.sleep`` did
    nothing and tests really slept."""
    from unittest.mock import patch

    with patch("prep.core.cloud_retry.time.sleep") as fake:
        assert CloudRetryPolicy().sleep(0.6) is True
    assert fake.called
    assert sum(call.args[0] for call in fake.call_args_list) == pytest.approx(0.6)


def test_sleep_stops_when_aborted() -> None:
    slept: list[float] = []
    aborted = {"now": False}

    def _sleep(seconds: float) -> None:
        slept.append(seconds)
        if len(slept) == 3:
            aborted["now"] = True

    policy = CloudRetryPolicy(sleep=_sleep)
    assert policy.sleep(30.0, abort=lambda: aborted["now"]) is False
    assert len(slept) == 3, "stopped within one slice of the abort"
    assert policy.sleep(1.0, abort=lambda: True) is False
    assert len(slept) == 3, "an abort already set means no sleep at all"
