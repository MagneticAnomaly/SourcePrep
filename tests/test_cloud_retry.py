"""Deterministic tests for bounded frontier HTTP retries."""
from __future__ import annotations

from email.utils import formatdate

import pytest

from prep.core.cloud_retry import CloudRetryPolicy, server_retry_delay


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
    assert policy.after_response(Response(429)).retry
    assert policy.after_response(Response(429)).retry
    decision = policy.after_response(Response(429))
    assert not decision.retry
    assert "exhausted" in decision.reason


def test_server_delay_is_bounded() -> None:
    policy = CloudRetryPolicy(max_total_delay=10)
    decision = policy.after_response(Response(429, {"Retry-After": "3600"}))
    assert not decision.retry
    assert "budget" in decision.reason


def test_non_retryable_response_does_not_consume_budget() -> None:
    policy = CloudRetryPolicy()
    assert not policy.after_response(Response(400)).retry
    assert policy.attempted_retries == 0


@pytest.mark.parametrize("headers", [{}, {"Retry-After": "-1"}, {"Retry-After": "invalid"}])
def test_invalid_headers_use_fallback(headers: dict[str, str]) -> None:
    assert CloudRetryPolicy(random_source=lambda: 0.5).after_response(
        Response(429, headers)
    ).delay == 5.0
