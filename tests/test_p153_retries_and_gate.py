"""Phase 153 (F, finding 8): retries and the request gate, at the client.

A retry's wait must not sit on a request-gate lease, must stop when the
pipeline stops, and each rejected attempt must reach the scheduler exactly
once. On an adaptive endpoint the gate is strict: a call waits for a lease
instead of going ahead uncapped.

The scheduler, its slots and the gate are real. Only HTTP is fake: the
client's session returns canned responses.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Optional

import pytest
import requests

from prep.core.cloud_retry import CloudRetryPolicy
from prep.core.llm_client import LLMClient, LLMRequestAborted
from prep.services.pipeline import scheduler as sched_mod
from prep.services.pipeline.scheduler import PipelineScheduler

ROUTER = {"id": "router", "provider": "openai-compatible",
          "url": "https://openrouter.ai/api/v1", "cloud_concurrency": 0}
OLLAMA = {"id": "oll", "provider": "ollama", "url": "http://localhost:11434",
          "local_concurrency": 1, "cloud_concurrency": 1}


class _Resp:
    def __init__(self, status: int, headers: Optional[dict[str, str]] = None) -> None:
        self.status_code = status
        self.headers = headers or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self) -> dict:
        return {"choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


@pytest.fixture
def router(saved_endpoints, monkeypatch):
    """An adaptive endpoint, its scheduler installed as the singleton."""
    def _make(ceiling: int = 0) -> tuple[PipelineScheduler, LLMClient]:
        saved_endpoints([dict(ROUTER, cloud_concurrency=ceiling)])
        sched = PipelineScheduler()
        sched.sync_endpoint_concurrency()
        monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
        client = LLMClient(ROUTER["url"], "m", provider="openai-compatible",
                           endpoint_id="router")
        return sched, client
    return _make


def _serve(monkeypatch, client: LLMClient, responses: list[Any]) -> list[int]:
    """Make the client's HTTP layer return ``responses`` in order."""
    sent: list[int] = []
    queue = iter(responses)

    def _post(*args: Any, **kwargs: Any) -> Any:
        sent.append(len(sent) + 1)
        item = next(queue)
        if isinstance(item, BaseException):
            raise item
        return item

    monkeypatch.setattr(client._session, "post", _post)
    return sent


def _spy_reports(monkeypatch, sched: PipelineScheduler) -> list[str]:
    """Record every outcome that reaches the real scheduler."""
    seen: list[str] = []
    real = sched.record_throughput

    def _record(node_id: str, *args: Any, **kwargs: Any) -> None:
        seen.append(kwargs.get("outcome") or "?")
        real(node_id, *args, **kwargs)

    monkeypatch.setattr(sched, "record_throughput", _record)
    return seen


# ── The retry wait and the lease ────────────────────────────────────


def test_retry_wait_does_not_hold_the_gate_lease(router, monkeypatch) -> None:
    """Reviewer probe P7 + Blocker 4: a retry wait releases the gate lease
    for both transient (503) and rate-limited (429) responses. Transient sleeps
    let another caller through immediately; 429 paces the endpoint slot."""
    sched, client = router(1)
    slot = sched._slots["cloud:router"]
    during: dict[str, Any] = {}

    def _sleep(self: CloudRetryPolicy, delay: float, abort: Any = None) -> bool:
        during["delay"] = delay
        during["in_flight"] = slot.in_flight_requests
        other = sched.acquire_request("cloud:router", timeout=0.05)
        during["second_caller_got_in"] = other is not None
        sched.release_request(other)
        return True

    monkeypatch.setattr(CloudRetryPolicy, "sleep", _sleep)
    sent = _serve(monkeypatch, client, [_Resp(503), _Resp(200)])

    text, _tokens = client.generate(prompt="hi", json_mode=False)

    assert text == "ok"
    assert sent == [1, 2]
    assert during["delay"] > 0
    assert during["in_flight"] == 0, "the lease was given up for the wait"
    assert during["second_caller_got_in"] is True
    assert slot.in_flight_requests == 0, "and the retry's lease was released"
    assert not slot._live_tokens


def test_rate_limit_wait_releases_lease_and_paces_endpoint(router, monkeypatch) -> None:
    """On 429 the gate lease is released (no deadlock) AND new callers are
    paced behind the Retry-After deadline until it expires."""
    sched, client = router(1)
    slot = sched._slots["cloud:router"]
    now = [100.0]
    sched._now = lambda: now[0]  # type: ignore[method-assign]
    during: dict[str, Any] = {}

    def _sleep(self: CloudRetryPolicy, delay: float, abort: Any = None) -> bool:
        during["delay"] = delay
        during["in_flight"] = slot.in_flight_requests
        blocked = sched.acquire_request("cloud:router", timeout=0.03)
        during["blocked_while_paced"] = blocked is None
        sched.release_request(blocked)
        now[0] += delay + 0.01
        return True

    monkeypatch.setattr(CloudRetryPolicy, "sleep", _sleep)
    sent = _serve(monkeypatch, client, [_Resp(429, {"Retry-After": "20"}), _Resp(200)])

    text, _tokens = client.generate(prompt="hi", json_mode=False)

    assert text == "ok"
    assert sent == [1, 2]
    assert 20.0 <= during["delay"] <= 25.0
    assert during["in_flight"] == 0
    assert during["blocked_while_paced"] is True
    assert slot.in_flight_requests == 0
    assert not slot._live_tokens


def test_retry_takes_a_lease_again_before_sending(router, monkeypatch) -> None:
    sched, client = router(1)
    slot = sched._slots["cloud:router"]
    in_flight_at_send: list[int] = []

    monkeypatch.setattr(CloudRetryPolicy, "sleep", lambda self, delay, abort=None: True)
    queue = iter([_Resp(503), _Resp(200)])

    def _post(*args: Any, **kwargs: Any) -> Any:
        in_flight_at_send.append(slot.in_flight_requests)
        return next(queue)

    monkeypatch.setattr(client._session, "post", _post)
    client.generate(prompt="hi", json_mode=False)
    assert in_flight_at_send == [1, 1]


def test_retry_waits_its_turn_when_another_request_took_the_slot(router, monkeypatch) -> None:
    sched, client = router(1)
    intruder: dict[str, Any] = {}

    def _sleep(self: CloudRetryPolicy, delay: float, abort: Any = None) -> bool:
        intruder["token"] = sched.acquire_request("cloud:router", timeout=0.05)
        threading.Timer(0.15, lambda: sched.release_request(intruder["token"])).start()
        return True

    monkeypatch.setattr(CloudRetryPolicy, "sleep", _sleep)
    _serve(monkeypatch, client, [_Resp(503), _Resp(200)])
    started = time.monotonic()
    client.generate(prompt="hi", json_mode=False)
    assert time.monotonic() - started >= 0.12, "the retry queued behind the other request"
    assert sched._slots["cloud:router"].in_flight_requests == 0


# ── Abort ───────────────────────────────────────────────────────────


def test_retry_wait_is_abortable(router, monkeypatch) -> None:
    """Finding 8: a 30 s wait could not be interrupted by cancelling the
    pipeline or by a soft-hold."""
    sched, client = router()
    cancelled = threading.Event()
    client.abort_check = cancelled.is_set
    slept: list[float] = []

    def _real_time_sleep(seconds: float) -> None:
        slept.append(seconds)
        if len(slept) == 2:
            cancelled.set()

    monkeypatch.setattr("prep.core.cloud_retry.time.sleep", _real_time_sleep)
    sent = _serve(monkeypatch, client, [_Resp(429, {"Retry-After": "25"}), _Resp(200)])

    with pytest.raises(LLMRequestAborted):
        client.generate(prompt="hi", json_mode=False)

    assert sent == [1], "nothing was sent after the abort"
    assert len(slept) == 2, "the wait stopped within a slice"
    assert sched._slots["cloud:router"].in_flight_requests == 0


def test_abort_seen_between_attempts_stops_the_retry(router, monkeypatch) -> None:
    sched, client = router()
    client.abort_check = lambda: True
    monkeypatch.setattr("prep.core.cloud_retry.time.sleep", lambda seconds: None)
    sent = _serve(monkeypatch, client, [_Resp(500), _Resp(200)])
    with pytest.raises(LLMRequestAborted):
        client._cloud_request_with_retries(lambda: client._session.post())
    assert sent == [1]


def test_pre_dispatch_abort_refuses_adaptive_request(router, monkeypatch) -> None:
    """Blocker 3: an aborted or soft-held adaptive call must not dispatch
    a fresh HTTP request even on its first attempt."""
    sched, client = router()
    client.abort_check = lambda: True
    sent = _serve(monkeypatch, client, [_Resp(200)])
    with pytest.raises(LLMRequestAborted):
        client.generate(prompt="hi", json_mode=False)
    assert sent == []
    assert sched._slots["cloud:router"].in_flight_requests == 0


# ── Reporting ───────────────────────────────────────────────────────


def test_recovered_retry_reports_the_rejection_and_no_success(router, monkeypatch) -> None:
    """Through the whole ``generate()`` path: one 429, then success."""
    sched, client = router()
    now = [100.0]
    sched._now = lambda: now[0]  # type: ignore[method-assign]
    seen = _spy_reports(monkeypatch, sched)

    def _sleep(self: CloudRetryPolicy, delay: float, abort: Any = None) -> bool:
        now[0] += delay + 0.01
        return True

    monkeypatch.setattr(CloudRetryPolicy, "sleep", _sleep)
    _serve(monkeypatch, client, [_Resp(429, {"Retry-After": "1"}), _Resp(200)])

    client.generate(prompt="hi", json_mode=False)

    assert seen == ["rate_limited"]


def test_clean_success_reports_one_success(router, monkeypatch) -> None:
    sched, client = router()
    seen = _spy_reports(monkeypatch, sched)
    _serve(monkeypatch, client, [_Resp(200)])
    client.generate(prompt="hi", json_mode=False)
    assert seen == ["success"]


@pytest.mark.parametrize("responses,expected", [
    ([_Resp(429, {"Retry-After": "61"}), _Resp(429, {"Retry-After": "61"}), _Resp(429, {"Retry-After": "61"})], ["rate_limited"] * 3),
    ([_Resp(500), _Resp(503), _Resp(502)], ["transient"] * 3),
    ([_Resp(529, {"Retry-After": "1"}), _Resp(200)], ["rate_limited"]),
    ([_Resp(401)], ["neutral"]),
    ([_Resp(402)], ["neutral"]),
    ([_Resp(429, {"x-should-retry": "false"})], ["rate_limited"]),
    ([_Resp(429, {"Retry-After": "600"})], ["rate_limited"]),
    ([requests.exceptions.Timeout("slow")], ["transient"]),
])
def test_every_rejected_attempt_is_reported_exactly_once(
    router, monkeypatch, responses, expected,
) -> None:
    sched, client = router()
    now = [100.0]
    sched._now = lambda: now[0]  # type: ignore[method-assign]
    seen = _spy_reports(monkeypatch, sched)

    def _sleep(self: CloudRetryPolicy, delay: float, abort: Any = None) -> bool:
        now[0] += delay + 0.01
        return True

    monkeypatch.setattr(CloudRetryPolicy, "sleep", _sleep)
    sent = _serve(monkeypatch, client, list(responses))
    try:
        client.generate(prompt="hi", json_mode=False)
    except (requests.HTTPError, requests.exceptions.Timeout):
        pass
    assert seen == expected
    assert len(sent) == len(responses)


@pytest.mark.parametrize("provider,url,ok", [
    ("google", "https://generativelanguage.googleapis.com",
     {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}),
    ("azure-openai", "https://res.openai.azure.com",
     {"choices": [{"message": {"content": "ok"}}]}),
    ("anthropic", "https://api.anthropic.com", {"content": [{"type": "text", "text": "ok"}]}),
    ("openai", "https://api.openai.com/v1", {"choices": [{"message": {"content": "ok"}}]}),
])
def test_every_cloud_transport_reports_successes_and_rejections(
    saved_endpoints, monkeypatch, provider, url, ok,
) -> None:
    """Gemini reported nothing and Azure neither retried nor reported, so
    an adaptive slot behind either could neither grow nor back off."""
    saved_endpoints([{"id": "ep", "provider": provider, "url": url, "cloud_concurrency": 0}])
    sched = PipelineScheduler()
    now = [100.0]
    sched._now = lambda: now[0]  # type: ignore[method-assign]
    sched.sync_endpoint_concurrency()
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    assert sched._slots["cloud:ep"].capacity_model == "adaptive"
    client = LLMClient(url, "m", provider=provider, endpoint_id="ep", api_key="k")
    seen = _spy_reports(monkeypatch, sched)

    def _sleep(self: CloudRetryPolicy, delay: float, abort: Any = None) -> bool:
        now[0] += delay + 0.01
        return True

    monkeypatch.setattr(CloudRetryPolicy, "sleep", _sleep)

    class _Ok(_Resp):
        def json(self) -> dict:
            return ok

    _serve(monkeypatch, client, [_Ok(200), _Resp(429), _Ok(200)])
    assert client.generate(prompt="hi", json_mode=False)[0] == "ok"
    assert client.generate(prompt="hi", json_mode=False)[0] == "ok"
    assert seen == ["success", "rate_limited"]


# ── The gate ────────────────────────────────────────────────────────


def test_adaptive_gate_waits_instead_of_going_ahead_uncapped(router, monkeypatch) -> None:
    """Before, a call that waited 120 s at the gate went ahead anyway. On
    an adaptive endpoint that breaks the user's ceiling and draws the
    rejections the limit exists to avoid."""
    sched, client = router(1)
    monkeypatch.setattr("prep.core.llm_client._REQUEST_GATE_TIMEOUT_S", 0.05)
    held = sched.acquire_request("cloud:router", timeout=1)
    sent = _serve(monkeypatch, client, [_Resp(200)])
    done = threading.Event()

    def _call() -> None:
        # The session is per thread: serve this thread's too.
        monkeypatch.setattr(client._session, "post", lambda *a, **k: (sent.append(1), _Resp(200))[1])
        client.generate(prompt="hi", json_mode=False)
        done.set()

    worker = threading.Thread(target=_call, daemon=True)
    worker.start()
    time.sleep(0.4)                       # eight gate timeouts' worth
    assert not done.is_set()
    assert sent == [], "nothing was sent while the ceiling was in use"
    assert sched._slots["cloud:router"].in_flight_requests == 1

    sched.release_request(held)
    assert done.wait(5)
    assert sched._slots["cloud:router"].in_flight_requests == 0


def test_adaptive_gate_wait_is_abortable(router, monkeypatch) -> None:
    sched, client = router(1)
    held = sched.acquire_request("cloud:router", timeout=1)
    cancelled = threading.Event()
    client.abort_check = cancelled.is_set
    sent = _serve(monkeypatch, client, [_Resp(200)])
    threading.Timer(0.1, cancelled.set).start()

    started = time.monotonic()
    with pytest.raises(LLMRequestAborted):
        client.generate(prompt="hi", json_mode=False)

    assert time.monotonic() - started < 3
    assert sent == []
    assert sched._slots["cloud:router"].waiting_requests == 0
    sched.release_request(held)


def test_ollama_gate_still_times_out_and_proceeds(saved_endpoints, monkeypatch) -> None:
    """Rule 1: for a fixed-plan slot the gate is what it was. After the
    timeout the call goes ahead, and ``abort_check`` is not consulted."""
    saved_endpoints([OLLAMA])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    monkeypatch.setattr("prep.core.llm_client._REQUEST_GATE_TIMEOUT_S", 0.1)
    client = LLMClient("http://localhost:11434", "kimi-k2.5:cloud", provider="ollama",
                       endpoint_id="oll")
    client.abort_check = lambda: True
    held = sched.acquire_request("cloud:oll", timeout=1)

    class _Ollama(_Resp):
        text = '{"response": "ok", "done": true, "eval_count": 1, "prompt_eval_count": 1}'

        def close(self) -> None:
            pass

    monkeypatch.setattr(client._session, "post", lambda *a, **k: _Ollama(200))
    text, _tokens = client.generate(prompt="hi", json_mode=False)
    assert text == "ok"
    sched.release_request(held)


def test_remove_node_wakes_strict_adaptive_waiter(router) -> None:
    """Minor 8: removing an adaptive node wakes blocked infinite-wait callers
    and fails cleanly rather than stranding them."""
    sched, client = router(1)
    held = sched.acquire_request("cloud:router", timeout=1)
    results: list[Any] = []
    waiter_started = threading.Event()

    def _waiter() -> None:
        waiter_started.set()
        results.append(sched.acquire_request("cloud:router", timeout=None))

    thread = threading.Thread(target=_waiter, daemon=True)
    thread.start()
    waiter_started.wait(1)
    deadline = time.monotonic() + 2
    while sched._slots["cloud:router"].waiting_requests < 1:
        assert time.monotonic() < deadline
        time.sleep(0.005)

    sched.remove_node("cloud:router")
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert results == [None]
    sched.release_request(held)


def test_strict_gate_non_hook_caller_raises_typed_timeout(router, monkeypatch) -> None:
    """Minor 8: callers without an abort_check hook get a bounded wait that
    raises RequestGateTimeoutError instead of bypassing the ceiling."""
    from prep.core.llm_client import RequestGateTimeoutError

    sched, client = router(1)
    client.abort_check = None
    monkeypatch.setattr("prep.core.llm_client._STRICT_CALLER_TIMEOUT_S", 0.06)
    monkeypatch.setattr("prep.core.llm_client._REQUEST_GATE_TIMEOUT_S", 0.02)
    held = sched.acquire_request("cloud:router", timeout=1)
    sent = _serve(monkeypatch, client, [_Resp(200)])
    try:
        with pytest.raises(RequestGateTimeoutError):
            client.generate(prompt="hi", json_mode=False)
        assert sent == []
    finally:
        sched.release_request(held)


def test_uncapped_retry_after_does_not_freeze_endpoint_pacing(router, monkeypatch) -> None:
    """Review Blocker 1: when a provider sends Retry-After: 86400 (daily quota)
    above policy.max_delay, the caller fails fast AND pace_slot is capped at
    policy.max_delay instead of locking the endpoint gate for 24 hours."""
    sched, client = router(1)
    now = [1000.0]
    sched._now = lambda: now[0]  # type: ignore[method-assign]
    _serve(monkeypatch, client, [_Resp(429, {"Retry-After": "86400"})])

    with pytest.raises(requests.HTTPError):
        client.generate(prompt="hi", json_mode=False)

    slot = sched._slots["cloud:router"]
    assert slot.pacing_until <= now[0] + 75.0 + 1e-6
    assert sched.acquire_request("cloud:router", timeout=0.02) is None
    now[0] += 76.0
    tok = sched.acquire_request("cloud:router", timeout=0.1)
    assert tok is not None
    sched.release_request(tok)
