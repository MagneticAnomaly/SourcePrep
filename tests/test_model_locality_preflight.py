"""Preflight: refuse to start a build that would send a project's content off-machine.

Per-call enforcement alone is not enough here. The enrichment stages fan out
across worker threads, and a build that fails on call 30 of 85 has already
sent 29 payloads to a vendor. So a project that requires local models has its
configured model slots checked once, before the run starts, and the run is
refused if any slot cannot be proven local.

Embedding is checked alongside the generation slots: embedding a config file
sends its text to whatever serves the embedding model.
"""

from __future__ import annotations

from prep.core.model_locality import find_nonlocal_slot_targets
from prep.core.team_config import AdminPolicy, ModelPolicy

_LOCAL_ENDPOINT = {
    "id": "default_ollama",
    "provider": "ollama",
    "url": "http://localhost:11434",
}
_CLOUD_ENDPOINT = {
    "id": "router",
    "provider": "openai-compatible",
    "url": "https://openrouter.ai/api/v1",
}


def _policy(*, require_local: bool = True) -> AdminPolicy:
    return AdminPolicy(model=ModelPolicy(require_local_models=require_local))


def _config(**slots) -> dict:
    return {"saved_endpoints": [_LOCAL_ENDPOINT, _CLOUD_ENDPOINT], **slots}


def test_cloud_tagged_slot_on_local_endpoint_is_reported():
    cfg = _config(
        small_model={"enabled": True, "endpoint_id": "default_ollama", "model": "flash:cloud"}
    )
    violations = find_nonlocal_slot_targets(cfg, _policy())
    assert len(violations) == 1
    assert "small_model" in violations[0]
    assert "flash:cloud" in violations[0]


def test_slot_on_cloud_endpoint_is_reported():
    cfg = _config(
        large_model={"enabled": True, "endpoint_id": "router", "model": "some-model"}
    )
    assert len(find_nonlocal_slot_targets(cfg, _policy())) == 1


def test_genuinely_local_slot_is_not_reported():
    cfg = _config(
        large_model={"enabled": True, "endpoint_id": "default_ollama", "model": "qwen3.5:27b"}
    )
    assert find_nonlocal_slot_targets(cfg, _policy()) == []


def test_disabled_slot_is_ignored():
    cfg = _config(
        code_model={"enabled": False, "endpoint_id": "router", "model": "some-model"}
    )
    assert find_nonlocal_slot_targets(cfg, _policy()) == []


def test_embedding_slot_is_checked_too():
    """Embedding a config file sends its text to whoever serves the model."""
    cfg = _config(
        embedding={"endpoint_id": "router", "model": "text-embed-3"}
    )
    violations = find_nonlocal_slot_targets(cfg, _policy())
    assert len(violations) == 1
    assert "embedding" in violations[0]


def test_slot_with_unknown_endpoint_is_reported():
    """An unresolvable endpoint cannot be proven local, so it fails closed."""
    cfg = _config(
        small_model={"enabled": True, "endpoint_id": "does-not-exist", "model": "qwen3.5:27b"}
    )
    assert len(find_nonlocal_slot_targets(cfg, _policy())) == 1


def test_nothing_reported_when_policy_does_not_require_local():
    cfg = _config(
        small_model={"enabled": True, "endpoint_id": "router", "model": "flash:cloud"},
        embedding={"endpoint_id": "router", "model": "text-embed-3"},
    )
    assert find_nonlocal_slot_targets(cfg, _policy(require_local=False)) == []


def test_every_offending_slot_is_listed():
    cfg = _config(
        small_model={"enabled": True, "endpoint_id": "default_ollama", "model": "a:cloud"},
        large_model={"enabled": True, "endpoint_id": "router", "model": "b"},
        code_model={"enabled": True, "endpoint_id": "default_ollama", "model": "c"},
    )
    violations = find_nonlocal_slot_targets(cfg, _policy())
    assert len(violations) == 2
    assert not any("code_model" in v for v in violations)
