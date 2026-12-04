"""The provider-profile resolver: one mapping from an endpoint to behaviour.

The cases live in ``tests/fixtures/provider_profile_cases.json`` and are
asserted by this file and by the dashboard's TypeScript matcher
(``packages/ui/src/components/llm/__tests__/providerProfile.test.ts``), so
the two cannot drift.
"""
from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

import pytest

from prep.services.pipeline import provider_profile as pp
from prep.services.pipeline.provider_profile import (
    ProviderProfile,
    endpoint_host,
    is_local_host,
    load_limits_table,
    resolve_provider_profile,
)

_CASES_PATH = Path(__file__).parent / "fixtures" / "provider_profile_cases.json"
_CASES: list[dict[str, Any]] = json.loads(_CASES_PATH.read_text())["cases"]


@pytest.mark.parametrize("case", _CASES, ids=[c["name"] for c in _CASES])
def test_shared_case(case: dict[str, Any]) -> None:
    profile = resolve_provider_profile(
        case["endpoint"], slot_is_cloud=case.get("slot_is_cloud"),
    )
    got = {
        "table_key": profile.table_key,
        "is_cloud": profile.is_cloud,
        "capacity_model": profile.capacity_model,
    }
    assert got == case["expect"]


def test_case_names_are_unique() -> None:
    names = [c["name"] for c in _CASES]
    assert len(names) == len(set(names))


def test_every_expected_key_is_a_table_entry() -> None:
    providers = load_limits_table()["providers"]
    for case in _CASES:
        assert case["expect"]["table_key"] in providers, case["name"]


def test_resolution_never_touches_the_network(monkeypatch) -> None:
    """Classifying a hostname must not resolve it: a DNS lookup blocks, and
    its answer depends on where the daemon happens to be running."""
    def _fail(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("resolver attempted a DNS lookup")

    monkeypatch.setattr(socket, "gethostbyname", _fail)
    monkeypatch.setattr(socket, "getaddrinfo", _fail)
    for case in _CASES:
        resolve_provider_profile(case["endpoint"])


def test_base_url_is_read_when_url_is_absent() -> None:
    profile = resolve_provider_profile(
        {"provider": "openai-compatible", "base_url": "https://openrouter.ai/api/v1"},
    )
    assert profile.table_key == "openrouter"


def test_missing_provider_reads_as_ollama() -> None:
    """Saved endpoints from before the provider field default to Ollama."""
    assert resolve_provider_profile({"url": "http://localhost:11434"}).table_key == "ollama_local"


def test_profile_carries_the_table_label() -> None:
    profile = resolve_provider_profile(
        {"provider": "openai-compatible", "url": "https://openrouter.ai/api/v1"},
    )
    assert profile.label == "OpenRouter"


def test_only_adaptive_profiles_offer_auto_and_are_cloud_only() -> None:
    adaptive = resolve_provider_profile({"provider": "google", "url": "https://g"})
    fixed = resolve_provider_profile(
        {"provider": "ollama", "url": "http://localhost:11434"}, slot_is_cloud=True,
    )
    local = resolve_provider_profile(
        {"provider": "openai-compatible", "url": "http://localhost:1234"},
    )
    assert (adaptive.offers_auto, adaptive.cloud_only) == (True, True)
    assert (fixed.offers_auto, fixed.cloud_only) == (False, False)
    assert (local.offers_auto, local.cloud_only) == (False, False)


@pytest.mark.parametrize("url,host", [
    ("http://localhost:1234/v1", "localhost"),
    ("localhost:1234/v1", "localhost"),
    ("api.openrouter.ai/api/v1", "api.openrouter.ai"),
    ("http://[::1]:1234/v1", "::1"),
    ("HTTP://Gpu-Box:8000/v1", "gpu-box"),
    ("https://user:secret@api.x.ai/v1", "api.x.ai"),
    ("http://localhost.:1234", "localhost"),
    ("", ""),
    ("   ", ""),
    ("http://[not-an-ip", ""),
])
def test_endpoint_host(url: str, host: str) -> None:
    assert endpoint_host(url) == host


def test_local_host_rules_come_from_the_table() -> None:
    """A suffix removed from the table stops being local: the list is data."""
    table = {"local_hosts": {"exact": [], "suffixes": [".corp"]}}
    assert is_local_host("box.corp", table) is True
    assert is_local_host("box.lan", table) is False
    assert is_local_host("box.lan") is True


# ── The table itself ─────────────────────────────────────────────────


def test_fixed_plan_is_ollama_cloud_only() -> None:
    """Rule 1 and the provider facts: only Ollama Cloud queues over-limit
    requests, so only it keeps a fixed plan ceiling."""
    providers = load_limits_table()["providers"]
    fixed = sorted(k for k, v in providers.items() if v["capacity_model"] == "fixed_plan")
    assert fixed == ["ollama_cloud"]


def test_every_entry_declares_a_capacity_model() -> None:
    for key, entry in load_limits_table()["providers"].items():
        assert entry.get("capacity_model") in ("fixed_plan", "adaptive", "local"), key


def test_auto_detect_agrees_with_capacity_model() -> None:
    """``auto_detect`` is kept for older readers of /llm/plan-limits. For a
    cloud entry it must say the same thing as ``capacity_model``."""
    for key, entry in load_limits_table()["providers"].items():
        if entry["capacity_model"] == "local":
            continue
        assert entry["auto_detect"] is (entry["capacity_model"] == "adaptive"), key


def test_default_entries_exist() -> None:
    table = load_limits_table()
    providers = table["providers"]
    assert providers[table["default_cloud_provider"]]["capacity_model"] == "adaptive"
    assert providers[table["default_local_provider"]]["capacity_model"] == "local"


def test_slot_links_point_at_real_entries() -> None:
    providers = load_limits_table()["providers"]
    for key, entry in providers.items():
        for link in ("cloud_slot", "local_slot"):
            if link in entry:
                assert entry[link] in providers, f"{key}.{link}"


def test_match_rules_are_well_formed() -> None:
    for key, entry in load_limits_table()["providers"].items():
        for rule in entry.get("match", []):
            assert set(rule) <= {"providers", "hosts"}, key
            assert rule["providers"] and all(
                isinstance(p, str) and p == p.lower() for p in rule["providers"]
            ), key
            for host in rule.get("hosts", []):
                assert host == host.lower() and not host.startswith("."), key


def test_ollama_tiers_are_untouched() -> None:
    """Rule 1: the Ollama plan numbers are not this change's to move."""
    providers = load_limits_table()["providers"]
    cloud = [(t["tier_key"], t["concurrent"]) for t in providers["ollama_cloud"]["tiers"]]
    assert cloud == [("free", 1), ("pro", 3), ("max", 10)]
    local = [(t["tier_key"], t["concurrent"]) for t in providers["ollama_local"]["tiers"]]
    assert local == [("default", 4)]


# ── Degraded table ───────────────────────────────────────────────────


def test_unreadable_table_still_classifies_by_host(monkeypatch) -> None:
    monkeypatch.setattr(pp, "load_limits_table", lambda: {})
    cloud = resolve_provider_profile(
        {"provider": "openai-compatible", "url": "https://llm.example.com/v1"},
    )
    local = resolve_provider_profile(
        {"provider": "openai-compatible", "url": "http://127.0.0.1:1234/v1"},
    )
    assert cloud == ProviderProfile("openai_compatible", True, "adaptive", "openai_compatible")
    assert local == ProviderProfile("local_server", False, "local", "local_server")
