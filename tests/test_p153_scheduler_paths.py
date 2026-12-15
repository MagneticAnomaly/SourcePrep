"""Phase 153: the scheduler paths the review found wrong outside the AIMD.

* finding 7 (C) — the report path for a client with no resolved node
  released a lock it never took;
* finding 3 (A) — which OpenAI-compatible endpoints are cloud;
* finding 10 (A) — callers that know a provider but not an endpoint were
  handed a local slot's budget for a cloud endpoint;
* finding 5 (A) — the reset button pinned an Auto slot at 1;
* finding 11 (G) — what a settings change resets, through every save path.

Real scheduler, real settings store, real request gate throughout.
"""
from __future__ import annotations

import threading
import time
from typing import Any

import pytest

from prep.core.llm_client import LLMClient
from prep.services.pipeline import scheduler as sched_mod
from prep.services.pipeline.concurrency_store import concurrency_store
from prep.services.pipeline.scheduler import PipelineScheduler, endpoint_fingerprint
from prep.services.pipeline.stages import StageId

OLLAMA = {"id": "oll", "provider": "ollama", "url": "http://localhost:11434",
          "local_concurrency": 4, "cloud_concurrency": 3}
ROUTER = {"id": "router", "provider": "openai-compatible",
          "url": "https://openrouter.ai/api/v1", "cloud_concurrency": 0}
OPENAI = {"id": "oai", "provider": "openai", "url": "https://api.openai.com/v1",
          "cloud_concurrency": 0}


def _scheduler(saved_endpoints, *endpoints: dict) -> PipelineScheduler:
    saved_endpoints(list(endpoints))
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    return sched


def _learn(slot: Any, limit: int = 24) -> None:
    """Put a slot in a state only experience produces."""
    slot.current_limit = limit
    slot.mode = "congestion_avoidance"
    slot.discovered_ceiling = limit
    slot.ceiling_locked_until = time.time() + 600
    slot.ceiling_confirmations = 2
    concurrency_store().save("cloud:" + slot.node_id.split(":", 1)[1], "__default__",
                             ceiling=limit)


# ── Finding 7: the legacy report path and the lock ──────────────────


def test_report_without_a_node_takes_the_lock_it_releases() -> None:
    """Reviewer probe P1: this raised ``RuntimeError: cannot release
    un-acquired lock`` after mutating the slot unlocked. Every Ollama call
    hit it, and the client swallowed it at debug level."""
    sched = PipelineScheduler()
    sched.configure_node("local:x", 4)
    slot = sched._slots["local:x"]
    slot.in_flight_requests = 4

    sched.record_throughput_for_provider("ollama", "llama3:8b", is_429_or_timeout=True)

    assert slot.current_limit == 3
    # The lock is free afterwards: another thread can take it at once.
    taken = []
    thread = threading.Thread(target=lambda: taken.append(sched._lock.acquire(timeout=1)))
    thread.start()
    thread.join()
    assert taken == [True]


def test_report_without_a_node_does_not_release_a_callers_hold() -> None:
    """Reviewer probe P1b: called by a thread that already held the RLock,
    the draft released the caller's hold, and the caller's own ``with``
    exit then raised."""
    sched = PipelineScheduler()
    sched.configure_node("local:x", 4)
    with sched._lock:
        sched.record_throughput_for_provider("ollama", "llama3:8b")
        assert sched._lock._is_owned()  # type: ignore[attr-defined]


def test_client_report_failure_is_not_hidden(saved_endpoints, monkeypatch, caplog) -> None:
    """A report that raises is a scheduler bug. It is logged where someone
    will see it."""
    sched = _scheduler(saved_endpoints, OLLAMA)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)

    def _boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("scheduler bug")

    monkeypatch.setattr(sched, "record_throughput_for_provider", _boom)
    client = LLMClient("http://localhost:11434", "llama3:8b", provider="ollama",
                       endpoint_id="oll")
    with caplog.at_level("WARNING"):
        client._record_throughput(is_429_or_timeout=True)
    assert any("scheduler bug" in rec.getMessage() for rec in caplog.records)


def test_blocking_reports_do_not_deadlock_with_status_polling(saved_endpoints) -> None:
    """Reviewer probe P11. F-74 made the report path skip when the lock was
    busy, to break a circular wait under a plain Lock. With an RLock and
    the broadcast outside it, blocking is safe, and no report is dropped."""
    sched = _scheduler(saved_endpoints, ROUTER, OLLAMA)
    stop = threading.Event()

    def poll() -> None:
        while not stop.is_set():
            sched.status()
            sched.available_batch_workers("cloud:router", project_id="p")

    def adaptive_work() -> None:
        for i in range(200):
            with sched.acquire_request_ctx("cloud:router", timeout=5):
                sched.record_throughput(
                    "cloud:router",
                    outcome="rate_limited" if i % 17 == 0 else "success",
                )

    def legacy_work() -> None:
        for i in range(200):
            sched.record_throughput_for_provider(
                "ollama", "llama3:8b", is_429_or_timeout=(i % 13 == 0),
            )

    pollers = [threading.Thread(target=poll, daemon=True) for _ in range(4)]
    workers = [threading.Thread(target=adaptive_work, daemon=True) for _ in range(6)]
    workers += [threading.Thread(target=legacy_work, daemon=True) for _ in range(4)]
    for thread in pollers + workers:
        thread.start()
    for thread in workers:
        thread.join(timeout=60)
    stop.set()
    assert not [t for t in workers if t.is_alive()]
    assert sched._slots["cloud:router"].in_flight_requests == 0


# ── Finding 3: which OpenAI-compatible endpoints are cloud ──────────


@pytest.mark.parametrize("url", [
    "http://localhost:1234/v1",
    "http://127.0.0.1:1234/v1",
    "http://[::1]:1234/v1",
    "http://192.168.1.20:8000/v1",
    "http://host.docker.internal:1234/v1",
    "http://gpu-box.lan:8000/v1",
    "http://gpu-box:8000/v1",
    "http://studio.local:1234/v1",
    "http://lmstudio.localhost:1234/v1",
    "http://100.64.1.2:8000/v1",
    "http://box.tailnet-1234.ts.net:8000/v1",
    "http://[::ffff:127.0.0.1]:1234/v1",
    "localhost:1234/v1",
])
def test_self_hosted_compatible_endpoint_is_scheduled_as_local(saved_endpoints, url) -> None:
    """Reviewer probe P8 / differential S6: the draft put every one of
    these but ``localhost`` and the private IP literals on a cloud slot on
    Auto."""
    endpoint = {"id": "box", "provider": "openai-compatible", "url": url,
                "local_concurrency": 2, "cloud_concurrency": 0}
    sched = _scheduler(saved_endpoints, endpoint)
    assert sched.resolve_node_for_model("openai-compatible", "m", "box") == "local:box"
    local, twin = sched._slots["local:box"], sched._slots["cloud:box"]
    assert (local.capacity_model, local.dynamic_capacity) == ("local", 2)
    # The cloud twin is what it was before Phase 153: a static 3.
    assert (twin.capacity_model, twin.max_concurrent, twin.dynamic_capacity) == ("local", 3, 3)


@pytest.mark.parametrize("url", [
    "https://openrouter.ai/api/v1",
    "api.openrouter.ai/api/v1",
    "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "https://api.moonshot.ai/v1",
    "https://api.moonshot.cn/v1",
    "https://api.deepseek.com/v1",
    "https://api.groq.com/openai/v1",
    "https://some-provider-nobody-has-heard-of.example/v1",
])
def test_public_compatible_endpoint_is_one_adaptive_cloud_slot(
    saved_endpoints, monkeypatch, url,
) -> None:
    """Rule 3: any OpenAI-compatible host works with no code and no table
    entry of its own."""
    endpoint = {"id": "pub", "provider": "openai-compatible", "url": url,
                "cloud_concurrency": 0}
    sched = _scheduler(saved_endpoints, endpoint)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    assert sched.resolve_node_for_model("openai-compatible", "m", "pub") == "cloud:pub"
    assert "local:pub" not in sched._slots
    slot = sched._slots["cloud:pub"]
    assert (slot.capacity_model, slot.max_concurrent, slot.current_limit) == ("adaptive", 0, 5)
    client = LLMClient(url, "m", provider="openai-compatible", endpoint_id="pub")
    assert client._resolve_scheduler_node_id() == "cloud:pub"


def test_client_node_resolution_does_no_dns(saved_endpoints, monkeypatch) -> None:
    """A client without an endpoint id used to call ``gethostbyname`` on
    the endpoint host, on the request path."""
    import socket

    def _fail(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("DNS lookup on the request path")

    monkeypatch.setattr(socket, "gethostbyname", _fail)
    monkeypatch.setattr(socket, "getaddrinfo", _fail)
    sched = _scheduler(saved_endpoints, ROUTER, OLLAMA)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    assert LLMClient("https://openrouter.ai/api/v1", "m",
                     provider="openai-compatible")._resolve_scheduler_node_id() == "cloud:router"
    assert LLMClient("http://gpu-box:11434", "llama3:8b",
                     provider="ollama")._resolve_scheduler_node_id() == "local:oll"
    assert LLMClient("http://gpu-box:11434", "kimi-k2.5:cloud",
                     provider="ollama")._resolve_scheduler_node_id() == "cloud:oll"


# ── Finding 10: budgets for callers that know only a provider ───────


def test_provider_fallback_gives_a_compatible_cloud_endpoint_its_own_budget(
    saved_endpoints,
) -> None:
    """Reviewer probe M1: with a local Ollama endpoint and OpenRouter
    configured, ``full_budget_for_swarm("openai-compatible", ...)`` with no
    project (what group reasoning, clustering and atlas call) returned 4:
    the local Ollama slot."""
    sched = _scheduler(saved_endpoints, OLLAMA, ROUTER)
    sched._slots["cloud:router"].current_limit = 20

    assert sched.full_budget_for_swarm("openai-compatible", "anthropic/claude-x") == 20
    assert sched.available_batch_workers_for_provider(
        "openai-compatible", "anthropic/claude-x",
    ) == 20
    # And the Ollama calls still read Ollama's slots.
    assert sched.full_budget_for_swarm("ollama", "llama3:8b") == 4
    assert sched.full_budget_for_swarm("ollama", "kimi-k2.5:cloud") == 3


def test_an_endpoint_id_picks_the_adaptive_endpoint_exactly(saved_endpoints) -> None:
    other = dict(ROUTER, id="other", url="https://api.groq.com/openai/v1")
    sched = _scheduler(saved_endpoints, ROUTER, other)
    sched._slots["cloud:router"].current_limit = 20
    sched._slots["cloud:other"].current_limit = 7
    assert sched.full_budget_for_swarm("openai-compatible", "m", endpoint_id="other") == 7
    assert sched.full_budget_for_swarm("openai-compatible", "m", endpoint_id="router") == 20
    assert sched.available_batch_workers_for_provider(
        "openai-compatible", "m", endpoint_id="other",
    ) == 7


def test_report_for_a_compatible_cloud_client_reaches_only_its_node(
    saved_endpoints, monkeypatch,
) -> None:
    """The third prefix path: a compatible client's outcome used to be
    fanned out to every ``local:`` slot."""
    sched = _scheduler(saved_endpoints, OLLAMA, ROUTER)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    router = sched._slots["cloud:router"]
    router.in_flight_requests = 5
    before = {nid: s.current_limit for nid, s in sched._slots.items()}

    LLMClient(ROUTER["url"], "m", provider="openai-compatible",
              endpoint_id="router")._record_throughput(status=429, outcome="rate_limited")

    after = {nid: s.current_limit for nid, s in sched._slots.items()}
    assert after["cloud:router"] == 4
    assert {k: v for k, v in after.items() if k != "cloud:router"} == \
        {k: v for k, v in before.items() if k != "cloud:router"}


def test_ollama_traffic_does_not_move_an_adaptive_slot(saved_endpoints, monkeypatch) -> None:
    sched = _scheduler(saved_endpoints, OLLAMA, OPENAI)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    openai = sched._slots["cloud:oai"]
    openai.in_flight_requests = 5
    client = LLMClient("http://localhost:11434", "kimi-k2.5:cloud", provider="ollama",
                       endpoint_id="oll")
    client._record_throughput(is_429_or_timeout=True)
    assert openai.current_limit == 5
    assert openai._growth_paused_until == 0.0
    assert len(openai._history) == 0


# ── Finding 5: the reset button ─────────────────────────────────────


@pytest.mark.parametrize("endpoint,expected_limit", [
    (ROUTER, 5),
    (OPENAI, 5),
    (dict(ROUTER, cloud_concurrency=3), 3),
    (dict(OPENAI, cloud_concurrency=40), 40),
])
def test_reset_button_restarts_adaptive_discovery(
    saved_endpoints, monkeypatch, endpoint, expected_limit,
) -> None:
    """Reviewer probe M2: POST /compute/concurrency/clear on an Auto slot
    seeded it from ``max_concurrent`` (0) and pinned it at 1 in
    congestion_avoidance."""
    from prep.api.routers import compute as compute_router

    sched = _scheduler(saved_endpoints, endpoint)
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    node = f"cloud:{endpoint['id']}"
    slot = sched._slots[node]
    _learn(slot, min(24, endpoint["cloud_concurrency"] or 24))
    slot._growth_paused_until = time.time() + 30

    out = compute_router.clear_concurrency_lock(node)

    assert (out["new_limit"], out["new_mode"]) == (expected_limit, "jumpstart")
    assert slot.dynamic_capacity == expected_limit
    assert slot.discovered_ceiling is None
    assert slot.ceiling_confirmations == 0
    assert slot._growth_paused_until == 0.0
    assert concurrency_store().load_full(node, "__default__") is None
    assert slot._history[-1]["reason"] == "reset"


# ── Finding 11: what a settings change resets ───────────────────────


def _sync_paths() -> list[Any]:
    """Every path that applies saved settings to the scheduler."""
    def via_global_config(sched: PipelineScheduler) -> None:
        sched.sync_endpoint_concurrency()

    def via_settings_router(sched: PipelineScheduler) -> None:
        # /settings/llm saves, then calls sync with no arguments.
        sched.sync_endpoint_concurrency()

    def via_compute_sync(sched: PipelineScheduler) -> None:
        sched.load_from_settings()

    return [via_global_config, via_settings_router, via_compute_sync]


@pytest.mark.parametrize("apply", _sync_paths(), ids=lambda f: f.__name__)
@pytest.mark.parametrize("change,resets", [
    ({"cloud_concurrency": 0}, True),                       # explicit -> Auto
    ({"url": "https://api.groq.com/openai/v1"}, True),      # another host
    ({"api_key": "sk-another-account"}, True),              # another account
    ({"provider": "openai", "url": "https://api.openai.com/v1"}, True),
    ({"name": "renamed"}, False),
    ({"cloud_concurrency": 40}, False),                     # a higher ceiling
    ({"cloud_concurrency": 30}, False),                     # ceiling to ceiling
    ({}, False),
])
def test_learned_state_resets_exactly_when_it_stops_applying(
    saved_endpoints, apply, change, resets,
) -> None:
    """Reviewer probe P10. The draft reset only through the global-config
    save, never on an API-key change, and (P10e) not at all when the
    caller did not pass the previous config."""
    before = dict(ROUTER, cloud_concurrency=32, api_key="sk-first-account")
    sched = _scheduler(saved_endpoints, before)
    slot = sched._slots["cloud:router"]
    _learn(slot, 24)

    saved_endpoints([dict(before, **change)])
    apply(sched)

    if resets:
        expected_start = (
            PipelineScheduler._ADAPTIVE_INITIAL_LIMIT
            if slot.max_concurrent == 0
            else slot.max_concurrent
        )
        assert slot.current_limit == expected_start
        assert slot.mode == "jumpstart"
        assert slot.discovered_ceiling is None
        assert slot.ceiling_confirmations == 0
        assert concurrency_store().load_full("cloud:router", "__default__") is None
    else:
        assert slot.current_limit == 24
        assert slot.discovered_ceiling == 24
        assert slot.ceiling_confirmations == 2


def test_real_save_handlers_call_the_sync(monkeypatch, saved_endpoints) -> None:
    """The two HTTP save paths really end in the scheduler sync."""
    from prep.api.routers import settings as settings_router

    sched = _scheduler(saved_endpoints, dict(ROUTER, cloud_concurrency=32))
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    slot = sched._slots["cloud:router"]
    _learn(slot, 24)

    settings_router._save_llm_config({"saved_endpoints": [ROUTER]})     # -> Auto

    assert (slot.max_concurrent, slot.current_limit) == (0, 5)
    assert slot.discovered_ceiling is None


def test_auto_to_auto_and_a_restart_keep_what_was_learned(saved_endpoints) -> None:
    sched = _scheduler(saved_endpoints, ROUTER)
    slot = sched._slots["cloud:router"]
    slot.current_limit = 17
    for _ in range(3):
        sched.sync_endpoint_concurrency()
        sched.load_from_settings()
    assert slot.current_limit == 17


def test_url_moving_a_compatible_endpoint_to_localhost_retires_the_cloud_role(
    saved_endpoints,
) -> None:
    """Reviewer probe P10c: public -> localhost left ``cloud:router`` an
    Auto slot at whatever it had learned."""
    sched = _scheduler(saved_endpoints, ROUTER)
    cloud = sched._slots["cloud:router"]
    _learn(cloud, 24)

    saved_endpoints([dict(ROUTER, url="http://localhost:1234/v1", local_concurrency=2)])
    sched.sync_endpoint_concurrency()

    assert sched.resolve_node_for_model("openai-compatible", "m", "router") == "local:router"
    assert sched._slots["local:router"].dynamic_capacity == 2
    # cloud:router is now the local server's twin, as a fresh one would be.
    assert (cloud.capacity_model, cloud.max_concurrent, cloud.dynamic_capacity) == ("local", 3, 3)
    assert cloud.discovered_ceiling is None
    assert concurrency_store().load_full("cloud:router", "__default__") is None


def test_url_moving_a_compatible_endpoint_to_a_public_host_retires_the_local_slot(
    saved_endpoints,
) -> None:
    """Reviewer probe P10d: localhost -> public left a stale ``local:``
    slot behind."""
    local = dict(ROUTER, url="http://localhost:1234/v1", local_concurrency=2)
    sched = _scheduler(saved_endpoints, local)
    assert "local:router" in sched._slots

    saved_endpoints([ROUTER])
    sched.sync_endpoint_concurrency()

    assert "local:router" not in sched._slots
    assert "local:router" not in sched._queues
    cloud = sched._slots["cloud:router"]
    assert (cloud.capacity_model, cloud.max_concurrent, cloud.current_limit) == ("adaptive", 0, 5)
    assert cloud.mode == "jumpstart"


def test_a_busy_slot_is_retired_when_its_last_stage_lets_go(saved_endpoints) -> None:
    local = dict(ROUTER, url="http://localhost:1234/v1", local_concurrency=2)
    sched = _scheduler(saved_endpoints, local)
    assert sched.acquire("proj", StageId.CONCEPTS, "local:router")
    token = sched.acquire_request("local:router", timeout=1)

    saved_endpoints([ROUTER])
    sched.sync_endpoint_concurrency()

    slot = sched._slots["local:router"]
    assert slot.retired is True, "kept while a stage and a request hold it"
    # It is no longer offered to anyone new.
    assert sched.full_budget_for_swarm("openai-compatible", "m") == 5
    client = LLMClient(ROUTER["url"], "m", provider="openai-compatible", endpoint_id="router")
    sched_before = sched_mod.pipeline_scheduler
    sched_mod.pipeline_scheduler = sched
    try:
        assert client._resolve_scheduler_node_id() == "cloud:router"
    finally:
        sched_mod.pipeline_scheduler = sched_before

    sched.release_request(token)
    assert "local:router" in sched._slots, "the stage still holds it"
    sched.release("proj", StageId.CONCEPTS, "local:router")
    assert "local:router" not in sched._slots


def test_a_waiter_on_a_retired_slot_is_let_go(saved_endpoints) -> None:
    local = dict(ROUTER, url="http://localhost:1234/v1", local_concurrency=1)
    sched = _scheduler(saved_endpoints, local)
    held = sched.acquire_request("local:router", timeout=1)
    result: list[Any] = []
    waiter = threading.Thread(
        target=lambda: result.append(sched.acquire_request("local:router", timeout=30)),
    )
    waiter.start()
    deadline = time.monotonic() + 5
    while sched._slots["local:router"].waiting_requests == 0:
        assert time.monotonic() < deadline
        time.sleep(0.005)

    saved_endpoints([ROUTER])
    sched.sync_endpoint_concurrency()

    waiter.join(timeout=5)
    assert not waiter.is_alive()
    assert result == [None]
    sched.release_request(held)


def test_ollama_url_edit_resets_nothing(saved_endpoints) -> None:
    """Reviewer probe P10a: a URL edit on an Ollama endpoint reset the
    cloud slot to jumpstart and logged ``auto_transition``."""
    sched = _scheduler(saved_endpoints, OLLAMA)
    cloud = sched._slots["cloud:oll"]
    cloud._history.clear()
    before = (cloud.mode, cloud.current_limit, cloud.max_concurrent)

    saved_endpoints([dict(OLLAMA, url="http://127.0.0.1:11434", api_key="k")])
    sched.sync_endpoint_concurrency()

    assert (cloud.mode, cloud.current_limit, cloud.max_concurrent) == before
    assert list(cloud._history) == []


def test_fingerprint_hides_the_key_and_sees_each_part() -> None:
    base = {"provider": "openai", "url": "https://api.openai.com/v1", "api_key": "sk-secret"}
    fingerprint = endpoint_fingerprint(base)
    assert "sk-secret" not in fingerprint and len(fingerprint) == 16
    assert endpoint_fingerprint(dict(base)) == fingerprint
    assert endpoint_fingerprint(dict(base, url="https://api.openai.com/v1/")) == fingerprint
    for change in ({"provider": "anthropic"}, {"url": "https://x.example/v1"},
                   {"api_key": "sk-other"}):
        assert endpoint_fingerprint(dict(base, **change)) != fingerprint
    assert endpoint_fingerprint(dict(base, name="n", cloud_concurrency=9)) == fingerprint
