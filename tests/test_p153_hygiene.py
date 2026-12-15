"""Phase 153 (H): guards that keep the phase's rules from eroding.

* No module on the concurrency path decides for itself which providers
  are cloud. That is the provider-profile resolver's job, and a second
  list is how the draft came to disagree with itself.
* The live tests are opt-in.
* An explicit ceiling of 1 is covered (the draft moved about twenty tests
  from ``max_concurrent=1`` to ``0`` to get them past the new ceiling).
"""
from __future__ import annotations

import ast
import importlib.util
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from prep.services.pipeline.concurrency_store import ADAPTIVE_ALGO_VERSION, concurrency_store
from prep.services.pipeline.scheduler import PipelineScheduler

_REPO = Path(__file__).resolve().parent.parent
_CONCURRENCY_PATH = [
    "src/prep/services/pipeline/scheduler.py",
    "src/prep/core/llm_client.py",
    "src/prep/services/pipeline/workers/__init__.py",
    "src/prep/api/routers/system.py",
]
_PROVIDER_IDS = frozenset({
    "ollama", "lm-studio", "openai", "openai-compatible", "anthropic", "google",
    "azure-openai", "kimi", "moonshot", "openrouter", "groq", "mistral", "deepseek",
    "dashscope", "xai", "together",
})
# The one place a pair of provider ids may sit together on this path: the
# client choosing which wire protocol to speak. It decides nothing about
# capacity or cloud-ness.
_WIRE_PROTOCOL_DISPATCH = {
    "src/prep/core/llm_client.py": {frozenset({"openai", "openai-compatible"})},
}


def _provider_ids_in(node: ast.AST) -> frozenset[str]:
    return frozenset(
        child.value for child in ast.walk(node)
        if isinstance(child, ast.Constant) and isinstance(child.value, str)
        and child.value in _PROVIDER_IDS
    )


def _collections(tree: ast.AST) -> list[ast.AST]:
    found: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Set, ast.List, ast.Tuple, ast.Dict)):
            found.append(node)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in ("set", "frozenset", "tuple", "list", "dict"):
            found.append(node)
    return found


@pytest.mark.parametrize("relative", _CONCURRENCY_PATH)
def test_no_provider_set_on_the_concurrency_path(relative: str) -> None:
    source = (_REPO / relative).read_text()
    tree = ast.parse(source)
    allowed = _WIRE_PROTOCOL_DISPATCH.get(relative, set())
    offenders = []
    for node in _collections(tree):
        ids = _provider_ids_in(node)
        if len(ids) >= 2 and ids not in allowed:
            offenders.append(f"{relative}:{node.lineno}: {sorted(ids)}")
    assert not offenders, (
        "provider ids grouped outside the provider-profile resolver "
        "(use prep.services.pipeline.provider_profile):\n  " + "\n  ".join(offenders)
    )


@pytest.mark.parametrize("relative", _CONCURRENCY_PATH)
def test_no_provider_set_names_on_the_concurrency_path(relative: str) -> None:
    source = (_REPO / relative).read_text()
    tree = ast.parse(source)
    pattern = re.compile(r"(cloud|local|frontier|byok)_?providers?", re.IGNORECASE)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and pattern.search(node.id):
            names.add(f"{node.id} (line {node.lineno})")
        elif isinstance(node, ast.alias) and pattern.search(node.name):
            names.add(f"import {node.name} (line {node.lineno})")
        elif isinstance(node, ast.Attribute) and pattern.search(node.attr):
            names.add(f".{node.attr} (line {node.lineno})")
    assert not names, f"{relative} names its own provider set: {sorted(names)}"


def test_the_guard_catches_what_it_is_for() -> None:
    """The guard itself: the draft's three forms are all offenders."""
    for snippet in (
        'CLOUD_PROVIDERS = {"openai", "anthropic", "google", "azure-openai"}',
        '_CLOUD_PROVIDERS = frozenset(("openai", "anthropic", "google"))',
        'x = provider in {"openai", "anthropic", "openai-compatible"}',
        '_MAP = {"openai": "openai", "google": "google_gemini"}',
    ):
        tree = ast.parse(snippet)
        assert any(len(_provider_ids_in(n)) >= 2 for n in _collections(tree)), snippet


# ── Live tests are opt-in ───────────────────────────────────────────


def _load_swarm_stress(monkeypatch, enabled: bool):
    """Import tests/test_swarm_stress.py afresh, with any HTTP forbidden
    unless the live tests are enabled."""
    import socket
    import requests

    calls: list[str] = []

    def _get(url: str, *args: Any, **kwargs: Any):
        calls.append(url)
        raise requests.exceptions.ConnectionError("no network in this test")

    def _no_socket(*args: Any, **kwargs: Any):
        raise AssertionError("no network in this test")

    monkeypatch.setattr(requests, "get", _get)
    monkeypatch.setattr(socket, "create_connection", _no_socket)
    if enabled:
        monkeypatch.setenv("PREP_LIVE_TESTS", "1")
    else:
        monkeypatch.delenv("PREP_LIVE_TESTS", raising=False)
    spec = importlib.util.spec_from_file_location(
        "p153_swarm_stress_under_test", _REPO / "tests" / "test_swarm_stress.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module, calls


def _skip_reasons(cls: type) -> list[str]:
    return [
        mark.kwargs.get("reason", "") for mark in getattr(cls, "pytestmark", [])
        if mark.name == "skipif" and mark.args and mark.args[0]
    ]


def test_live_cloud_tests_are_skipped_and_ollama_is_not_probed_by_default(monkeypatch) -> None:
    """With Ollama up on the developer's machine, ``pytest tests/`` used to
    run ``TestLiveCloud`` and send real requests."""
    module, calls = _load_swarm_stress(monkeypatch, enabled=False)
    assert calls == [], "collecting the file must not touch the network"
    reasons = _skip_reasons(module.TestLiveCloud)
    assert any("PREP_LIVE_TESTS=1" in reason for reason in reasons), reasons


def test_live_cloud_tests_still_need_ollama_when_opted_in(monkeypatch) -> None:
    module, calls = _load_swarm_stress(monkeypatch, enabled=True)
    assert calls, "opted in, the existing availability probes run"
    reasons = _skip_reasons(module.TestLiveCloud)
    assert not any("PREP_LIVE_TESTS" in reason for reason in reasons)
    assert any("Ollama not running" in reason for reason in reasons)


# ── An explicit ceiling of 1 ────────────────────────────────────────

ONE = {"id": "one", "provider": "openai-compatible",
       "url": "https://api.moonshot.ai/v1", "cloud_concurrency": 1}


@pytest.fixture
def one(saved_endpoints) -> PipelineScheduler:
    """Kimi's lowest tier allows one request at a time: Custom 1."""
    saved_endpoints([ONE])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    return sched


def _slot(sched: PipelineScheduler):
    return sched._slots["cloud:one"]


def test_ceiling_of_one_seeds_at_one(one) -> None:
    slot = _slot(one)
    assert (slot.max_concurrent, slot.current_limit, slot.dynamic_capacity) == (1, 1, 1)
    assert slot.min_limit == 1
    assert slot.mode == "jumpstart"


def test_ceiling_of_one_admits_one_request_at_a_time(one) -> None:
    first = one.acquire_request("cloud:one", timeout=0.5)
    assert first is not None
    assert one.acquire_request("cloud:one", timeout=0.05) is None
    admitted = threading.Event()

    def _second() -> None:
        token = one.acquire_request("cloud:one", timeout=5)
        admitted.set()
        one.release_request(token)

    waiter = threading.Thread(target=_second)
    waiter.start()
    time.sleep(0.05)
    assert not admitted.is_set()
    assert _slot(one).waiting_requests == 1
    one.release_request(first)
    waiter.join(timeout=5)
    assert admitted.is_set()
    assert _slot(one).in_flight_requests == 0


def test_ceiling_of_one_never_grows(one) -> None:
    slot = _slot(one)
    token = one.acquire_request("cloud:one", timeout=0.5)
    slot.waiting_requests = 5                # a long queue behind it
    for _ in range(200):
        one.record_throughput("cloud:one", outcome="success")
    slot.waiting_requests = 0
    assert (slot.current_limit, slot.dynamic_capacity) == (1, 1)
    assert concurrency_store().load("cloud:one", "__default__") in (None, 1)
    one.release_request(token)


@pytest.mark.parametrize("outcome", ["rate_limited", "transient", "neutral"])
def test_ceiling_of_one_survives_every_failure(one, outcome) -> None:
    slot = _slot(one)
    token = one.acquire_request("cloud:one", timeout=0.5)
    for _ in range(5):
        slot._last_backoff_time = 0.0
        one.record_throughput("cloud:one", outcome=outcome)
    assert (slot.current_limit, slot.dynamic_capacity) == (1, 1)
    one.release_request(token)
    assert one.acquire_request("cloud:one", timeout=0.5) is not None


def test_ceiling_of_one_recovers_after_its_hold(one) -> None:
    """A rate limit at a ceiling of 1 learns "1" and holds it; nothing is
    stuck afterwards."""
    slot = _slot(one)
    clock = {"now": 2_000_000_000.0}
    one._now = lambda: clock["now"]  # type: ignore[method-assign]
    token = one.acquire_request("cloud:one", timeout=0.5)
    one.record_throughput("cloud:one", outcome="rate_limited")
    assert slot.discovered_ceiling == 1
    assert slot.ceiling_locked_until == clock["now"] + 60.0
    one.release_request(token)
    clock["now"] += 61
    assert one.acquire_request("cloud:one", timeout=0.5) is not None
    assert slot.dynamic_capacity == 1


def test_ceiling_of_one_clamps_what_an_earlier_run_learned(saved_endpoints) -> None:
    concurrency_store().save(
        "cloud:one", "__default__", ceiling=40, algo_version=ADAPTIVE_ALGO_VERSION,
    )
    saved_endpoints([ONE])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    assert (_slot(sched).current_limit, _slot(sched).dynamic_capacity) == (1, 1)


def test_legacy_unversioned_learned_ceiling_is_ignored_on_adaptive(saved_endpoints) -> None:
    concurrency_store().save("cloud:one", "__default__", ceiling=40, algo_version=0)
    saved_endpoints([dict(ONE, cloud_concurrency=0)])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    assert _slot(sched).current_limit == PipelineScheduler._ADAPTIVE_INITIAL_LIMIT
    assert concurrency_store().load("cloud:one", "__default__") is None


def test_moving_from_auto_to_a_ceiling_of_one_clamps_at_once(saved_endpoints) -> None:
    saved_endpoints([dict(ONE, cloud_concurrency=0)])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    _slot(sched).current_limit = 40
    saved_endpoints([ONE])
    sched.sync_endpoint_concurrency()
    slot = _slot(sched)
    assert (slot.max_concurrent, slot.current_limit, slot.dynamic_capacity) == (1, 1, 1)
    assert slot.min_limit == 1
    assert concurrency_store().load("cloud:one", "__default__") == 1


def test_ceiling_of_one_reset_stays_at_one(one, monkeypatch) -> None:
    from prep.api.routers import compute as compute_router
    from prep.services.pipeline import scheduler as sched_mod

    monkeypatch.setattr(sched_mod, "pipeline_scheduler", one)
    out = compute_router.clear_concurrency_lock("cloud:one")
    assert out["new_limit"] == 1
    assert _slot(one).dynamic_capacity == 1


def test_ceiling_of_one_budgets(one) -> None:
    assert one.available_batch_workers("cloud:one") == 1
    assert one.available_batch_workers_for_provider("openai-compatible", "kimi-k2") == 1
    assert one.max_llm_budget() == 1
    # Below the three workers swarm fan-out needs: callers fall back.
    assert one.full_budget_for_swarm("openai-compatible", "kimi-k2") is None
    node = one.status()["nodes"]["cloud:one"]
    assert (node["max_concurrent"], node["dynamic_capacity"], node["current_limit"]) == (1, 1, 1)


def test_ollama_cloud_free_plan_is_one_and_stays_one(saved_endpoints) -> None:
    saved_endpoints([{"id": "oll", "provider": "ollama", "url": "http://localhost:11434",
                      "local_concurrency": 1, "cloud_concurrency": 1}])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    slot = sched._slots["cloud:oll"]
    assert (slot.capacity_model, slot.dynamic_capacity) == ("fixed_plan", 1)
    token = sched.acquire_request("cloud:oll", timeout=0.5)
    assert sched.acquire_request("cloud:oll", timeout=0.05) is None
    sched.record_throughput("cloud:oll", is_429_or_timeout=True)
    assert slot.dynamic_capacity == 1
    sched.release_request(token)


def test_local_slot_of_one_stays_one(saved_endpoints) -> None:
    saved_endpoints([{"id": "oll", "provider": "ollama", "url": "http://localhost:11434",
                      "local_concurrency": 1, "cloud_concurrency": 3}])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    slot = sched._slots["local:oll"]
    for _ in range(50):
        sched.record_throughput("local:oll")
    sched.record_throughput("local:oll", is_429_or_timeout=True)
    assert (slot.current_limit, slot.dynamic_capacity, slot.min_limit) == (1, 1, 1)
