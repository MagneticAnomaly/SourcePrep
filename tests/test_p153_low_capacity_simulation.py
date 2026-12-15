"""Phase 153 Repair Round 2: low-capacity account simulation & Blocker 2.

Rebuilds the 9-row simulation matrix from the Round 2 handoff using the
real ``PipelineScheduler``, request gate, endpoint-wide pacing,
``CloudRetryPolicy``, and ``LLMClient.generate()`` against an in-memory
provider with compressed time.

"Base" mirrors the pre-153 behaviour described in the handoff:
* gate of 3 (Auto) or custom value (Custom 1),
* worker pool of 5,
* retries of 5 s then 10 s (or Retry-After <= 30 s) holding the gate lease.
"""
from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import pytest
import requests

from prep.core import cloud_retry as cloud_retry_mod
from prep.core.cloud_retry import CloudRetryPolicy
from prep.core.llm_client import LLMClient
from prep.services.pipeline import scheduler as sched_mod
from prep.services.pipeline.concurrency_store import concurrency_store
from prep.services.pipeline.scheduler import PipelineScheduler

# 1.0 simulated second == 5 ms real wall time (60 s == 0.30 s real).
SCALE = 0.005


class _FakeHTTPResponse:
    def __init__(self, status_code: int, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> None:
        self.status_code = status_code
        self._body = body or {}
        self.headers = headers or {}
        self.text = ""

    def json(self) -> dict[str, Any]:
        return self._body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            err = requests.HTTPError(f"HTTP {self.status_code}")
            err.response = self  # type: ignore[assignment]
            raise err


class InMemoryCloudProvider:
    """Thread-safe simulated provider enforcing concurrency and/or RPM limits."""

    def __init__(
        self,
        *,
        max_concurrent: int | None = None,
        rpm: int | None = None,
        retry_after_window: bool = False,
        latency_sim_s: float = 0.4,
        scale: float = SCALE,
    ) -> None:
        self.max_concurrent = max_concurrent
        self.rpm = rpm
        self.retry_after_window = retry_after_window
        self.latency_sim_s = latency_sim_s
        self.scale = scale
        self._lock = threading.Lock()
        self._in_flight = 0
        self._window_start = time.monotonic()
        self._window_count = 0

    def _window_len_real(self) -> float:
        return 60.0 * self.scale

    def handle(self) -> _FakeHTTPResponse:
        now = time.monotonic()
        with self._lock:
            if self.max_concurrent is not None and self._in_flight >= self.max_concurrent:
                headers = (
                    {"Retry-After": f"{max(1.0 * self.scale, 0.002):.4f}"}
                    if self.retry_after_window
                    else {}
                )
                return _FakeHTTPResponse(429, headers=headers)
            if self.rpm is not None:
                win_len = self._window_len_real()
                if now - self._window_start >= win_len:
                    self._window_start = now
                    self._window_count = 0
                if self._window_count >= self.rpm:
                    rem_real = max(0.0, win_len - (now - self._window_start))
                    headers: dict[str, str] = {}
                    if self.retry_after_window:
                        # Retry-After passed in scaled seconds (matching scaled CloudRetryPolicy).
                        headers["Retry-After"] = f"{max(rem_real, 0.002):.4f}"
                    return _FakeHTTPResponse(429, headers=headers)
                self._window_count += 1
            self._in_flight += 1

        try:
            time.sleep(self.latency_sim_s * self.scale)
            return _FakeHTTPResponse(
                200,
                body={"choices": [{"message": {"content": "ok"}}]},
            )
        finally:
            with self._lock:
                self._in_flight -= 1


@dataclass
class SimResult:
    completed: int
    failed: int
    elapsed_real_s: float
    final_limit: int = 0
    errors: list[str] = field(default_factory=list)


def _scale_runtime(monkeypatch, scale: float = SCALE) -> None:
    """Scale sleep/wait timers uniformly without altering algorithm logic."""
    orig_init = CloudRetryPolicy.__init__

    def _scaled_init(self: CloudRetryPolicy, max_retries: int = 2, **kwargs: Any) -> None:
        kwargs.setdefault("base_delay", 5.0 * scale)
        kwargs.setdefault("max_delay", 75.0 * scale)
        kwargs.setdefault("max_total_delay", 90.0 * scale)
        kwargs.setdefault("max_rate_limit_delay", 180.0 * scale)
        orig_init(self, max_retries=max_retries, **kwargs)

    monkeypatch.setattr(CloudRetryPolicy, "__init__", _scaled_init)
    monkeypatch.setattr(cloud_retry_mod, "_SLEEP_SLICE_S", 0.002)
    monkeypatch.setattr(PipelineScheduler, "_DECREASE_DEBOUNCE_S", 2.0 * scale)
    monkeypatch.setattr(PipelineScheduler, "_CEILING_HOLD_S", 60.0 * scale)
    monkeypatch.setattr(PipelineScheduler, "_CEILING_HOLD_MAX_S", 1800.0 * scale)
    monkeypatch.setattr(PipelineScheduler, "_GROWTH_PAUSE_S", 30.0 * scale)
    monkeypatch.setattr(PipelineScheduler, "_GATE_ABORT_POLL_S", 0.002)


def _run_branch(
    saved_endpoints,
    monkeypatch,
    *,
    cloud_concurrency: int,
    n_items: int,
    provider_factory,
    pre_seed_fn=None,
) -> SimResult:
    _scale_runtime(monkeypatch)
    ep = {
        "id": "sim",
        "provider": "openai-compatible",
        "url": "https://api.example.com/v1",
        "cloud_concurrency": cloud_concurrency,
    }
    saved_endpoints([ep])
    if pre_seed_fn is not None:
        pre_seed_fn()
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)

    provider = provider_factory()
    # Concepts fanout uses min(n_items, 32) threads feeding the real request gate.
    pool_workers = min(n_items, 32)
    completed = 0
    failed = 0
    errors: list[str] = []
    count_lock = threading.Lock()
    client = LLMClient(
        ep["url"], "m", provider=ep["provider"], endpoint_id=ep["id"], api_key="k",
    )
    monkeypatch.setattr(client._session, "post", lambda *a, **kw: provider.handle())

    def _one(_idx: int) -> None:
        nonlocal completed, failed
        # _session is thread-local in LLMClient; bind post on each worker's session.
        client._session.post = lambda *a, **kw: provider.handle()  # type: ignore[method-assign]
        try:
            text, _ = client.generate(prompt="hi", json_mode=False)
            assert text == "ok"
            with count_lock:
                completed += 1
        except Exception as exc:
            with count_lock:
                failed += 1
                errors.append(type(exc).__name__)

    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=pool_workers) as pool:
        futures = [pool.submit(_one, i) for i in range(n_items)]
        for f in futures:
            f.result()
    elapsed = time.monotonic() - t0
    final_limit = sched._slots["cloud:sim"].current_limit
    return SimResult(
        completed=completed, failed=failed, elapsed_real_s=elapsed,
        final_limit=final_limit, errors=errors,
    )


def _run_base(
    *,
    cloud_concurrency: int,
    n_items: int,
    provider_factory,
    scale: float = SCALE,
) -> SimResult:
    """Pre-153 Base behaviour per handoff: gate of 3 (Auto) or N (Custom N),
    pool of 5, retries of 5 s then 10 s (or Retry-After <= 30 s) holding the gate."""
    gate_size = 3 if cloud_concurrency == 0 else cloud_concurrency
    gate = threading.Semaphore(gate_size)
    provider = provider_factory()
    completed = 0
    failed = 0
    lock = threading.Lock()

    def _one(_idx: int) -> None:
        nonlocal completed, failed
        gate.acquire()
        try:
            for attempt, fallback_wait in enumerate((5.0 * scale, 10.0 * scale, None)):
                resp = provider.handle()
                if resp.status_code < 400:
                    with lock:
                        completed += 1
                    return
                if fallback_wait is None:
                    with lock:
                        failed += 1
                    return
                ra = resp.headers.get("Retry-After")
                if ra is not None:
                    hint = float(ra)
                    if hint > 30.0 * scale:
                        with lock:
                            failed += 1
                        return
                    time.sleep(hint)
                else:
                    time.sleep(fallback_wait)
        finally:
            gate.release()

    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(_one, i) for i in range(n_items)]
        for f in futures:
            f.result()
    return SimResult(completed=completed, failed=failed, elapsed_real_s=time.monotonic() - t0)


@pytest.mark.parametrize(
    "label,setting,n_items,provider_kw",
    [
        ("takes_1_auto", 0, 60, {"max_concurrent": 1, "rpm": None, "retry_after_window": False, "latency_sim_s": 0.4}),
        ("takes_1_custom1", 1, 60, {"max_concurrent": 1, "rpm": None, "retry_after_window": False, "latency_sim_s": 0.4}),
        ("takes_2_auto", 0, 60, {"max_concurrent": 2, "rpm": None, "retry_after_window": False, "latency_sim_s": 0.4}),
        ("20rpm_no_hint_auto", 0, 100, {"max_concurrent": None, "rpm": 20, "retry_after_window": False, "latency_sim_s": 0.2}),
        ("20rpm_with_hint_auto", 0, 100, {"max_concurrent": None, "rpm": 20, "retry_after_window": True, "latency_sim_s": 0.2}),
        ("20rpm_custom1", 1, 100, {"max_concurrent": None, "rpm": 20, "retry_after_window": False, "latency_sim_s": 0.2}),
        ("3rpm_1conc_auto", 0, 15, {"max_concurrent": 1, "rpm": 3, "retry_after_window": True, "latency_sim_s": 0.2}),
        ("3rpm_1conc_custom1", 1, 15, {"max_concurrent": 1, "rpm": 3, "retry_after_window": True, "latency_sim_s": 0.2}),
    ],
)
def test_low_capacity_rows_meet_or_beat_base(
    saved_endpoints, monkeypatch, label, setting, n_items, provider_kw,
) -> None:
    """Every low-capacity row in the 9-row handoff matrix completes at least
    as many items as Base with no more failures (Custom 1 also >= Base)."""
    branch = _run_branch(
        saved_endpoints,
        monkeypatch,
        cloud_concurrency=setting,
        n_items=n_items,
        provider_factory=lambda: InMemoryCloudProvider(**provider_kw),
    )
    base = _run_base(
        cloud_concurrency=setting,
        n_items=n_items,
        provider_factory=lambda: InMemoryCloudProvider(**provider_kw),
    )
    assert branch.completed >= base.completed, f"{label}: branch={branch} vs base={base}"
    assert branch.failed <= base.failed, f"{label}: branch={branch} vs base={base}"


def test_healthy_row_is_clearly_faster_than_base(saved_endpoints, monkeypatch) -> None:
    """Row 9: Healthy endpoint taking 10 concurrent completes all 400 with 0
    failures, clearly faster than Base's fixed 3-at-a-time gate."""
    provider_kw = {
        "max_concurrent": 10,
        "rpm": None,
        "retry_after_window": False,
        "latency_sim_s": 2.0,
    }
    branch = _run_branch(
        saved_endpoints,
        monkeypatch,
        cloud_concurrency=0,
        n_items=400,
        provider_factory=lambda: InMemoryCloudProvider(**provider_kw),
    )
    base = _run_base(
        cloud_concurrency=0,
        n_items=400,
        provider_factory=lambda: InMemoryCloudProvider(**provider_kw),
    )
    assert branch.completed == 400 and branch.failed == 0
    assert base.completed == 400 and base.failed == 0
    assert branch.elapsed_real_s < base.elapsed_real_s * 0.70, (
        f"Expected healthy branch ({branch.elapsed_real_s:.3f}s) clearly faster than base ({base.elapsed_real_s:.3f}s)"
    )


def test_blocker2_pre153_hydrated_320_does_not_flood_takes_10(
    saved_endpoints, monkeypatch,
) -> None:
    """Blocker 2: an unversioned pre-153 limit=320 on Auto is ignored on
    hydration, runs 200 items on 32 threads against takes_10 with 0 failures."""
    res = _run_branch(
        saved_endpoints,
        monkeypatch,
        cloud_concurrency=0,
        n_items=200,
        provider_factory=lambda: InMemoryCloudProvider(
            max_concurrent=10, latency_sim_s=2.0,
        ),
        pre_seed_fn=lambda: concurrency_store().save(
            "cloud:sim", "__default__", ceiling=320, algo_version=0,
        ),
    )
    assert res.completed == 200
    assert res.failed == 0
    assert res.final_limit <= 15


def test_blocker2_oversized_320_converges_downward_on_32_threads(
    saved_endpoints, monkeypatch,
) -> None:
    """Blocker 2 second half: even if an adaptive slot starts oversized at
    320, running 200 items on 32 threads converges current_limit downward."""
    _scale_runtime(monkeypatch)
    ep = {
        "id": "conv",
        "provider": "openai-compatible",
        "url": "https://api.example.com/v1",
        "cloud_concurrency": 0,
    }
    saved_endpoints([ep])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    sched._slots["cloud:conv"].current_limit = 320
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)

    provider = InMemoryCloudProvider(max_concurrent=40, latency_sim_s=0.05)
    client = LLMClient(ep["url"], "m", provider=ep["provider"], endpoint_id=ep["id"], api_key="k")
    completed = 0
    lock = threading.Lock()

    def _one(_idx: int) -> None:
        nonlocal completed
        client._session.post = lambda *a, **kw: provider.handle()  # type: ignore[method-assign]
        client.generate(prompt="hi", json_mode=False)
        with lock:
            completed += 1

    with ThreadPoolExecutor(max_workers=32) as pool:
        for f in [pool.submit(_one, i) for i in range(200)]:
            f.result()

    assert completed == 200
    slot = sched._slots["cloud:conv"]
    assert slot.current_limit < 320
    assert slot.current_limit <= math.ceil(32 * 1.25)
    assert any(ev.get("reason") == "demand_converge" for ev in slot._history)
