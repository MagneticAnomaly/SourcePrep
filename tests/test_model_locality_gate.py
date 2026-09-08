"""Model-locality gate: refuse cloud inference for projects that require local models.

Background (Halbert dogfood review, 2026-09-08). SourcePrep's host-scope
projects index a machine's own configuration tree. Their enrichment content
must never leave the machine. The existing policy helpers treat the provider
name as the locality signal -- ``ollama`` counts as local -- but an Ollama
model tagged ``:cloud`` is proxied to a vendor at inference time, and an
``ollama`` endpoint can point at another host. Both are cloud calls wearing a
local provider name.

The gate here inverts the burden of proof: a target is local only when the
provider is a known on-device runtime AND the model tag is not a cloud tag
AND (when the endpoint is known) the endpoint is loopback. Anything unknown
is treated as cloud, so a missing signal fails closed.
"""

from __future__ import annotations

import pytest

from prep.core.llm_client import LLMClient
from prep.core.model_locality import (
    CloudModelBlockedError,
    enforce_model_locality,
    is_local_model_target,
)
from prep.core.team_config import (
    AdminPolicy,
    ModelPolicy,
    parse_admin_policy,
)


def _policy(*, require_local: bool) -> AdminPolicy:
    return AdminPolicy(model=ModelPolicy(require_local_models=require_local))


# ── is_local_model_target ────────────────────────────────────────────


def test_plain_ollama_model_on_loopback_is_local():
    assert is_local_model_target(
        "ollama", "qwen3.5:27b", endpoint_url="http://localhost:11434"
    )


def test_cloud_tagged_model_is_not_local_despite_local_provider():
    """The Ollama daemon proxies ``:cloud`` tags to a vendor at inference time."""
    assert not is_local_model_target(
        "ollama", "deepseek-v4-flash:cloud", endpoint_url="http://localhost:11434"
    )


def test_cloud_tag_detection_ignores_case_and_whitespace():
    assert not is_local_model_target(
        "ollama", "  Some-Model:CLOUD  ", endpoint_url="http://127.0.0.1:11434"
    )


def test_remote_endpoint_is_not_local_even_for_local_provider():
    """A provider named ollama can still point at another machine."""
    assert not is_local_model_target(
        "ollama", "qwen3.5:27b", endpoint_url="http://10.0.0.5:11434"
    )


def test_cloud_provider_is_not_local():
    assert not is_local_model_target(
        "openai-compatible", "some-model", endpoint_url="https://openrouter.ai/api/v1"
    )


def test_unknown_provider_fails_closed():
    assert not is_local_model_target("", "qwen3.5:27b", endpoint_url="http://localhost:11434")


def test_missing_model_fails_closed():
    assert not is_local_model_target("ollama", "", endpoint_url="http://localhost:11434")


def test_unknown_endpoint_fails_closed():
    """Locality is never assumed from a provider name alone."""
    assert not is_local_model_target("ollama", "qwen3.5:27b", endpoint_url=None)


# ── enforce_model_locality ───────────────────────────────────────────


def test_enforce_raises_for_cloud_target_when_policy_requires_local():
    with pytest.raises(CloudModelBlockedError) as exc:
        enforce_model_locality(
            _policy(require_local=True),
            provider="ollama",
            model="deepseek-v4-flash:cloud",
            endpoint_url="http://localhost:11434",
        )
    assert "deepseek-v4-flash:cloud" in str(exc.value)


def test_enforce_allows_local_target_when_policy_requires_local():
    enforce_model_locality(
        _policy(require_local=True),
        provider="ollama",
        model="qwen3.5:27b",
        endpoint_url="http://localhost:11434",
    )


def test_enforce_is_noop_when_policy_does_not_require_local():
    enforce_model_locality(
        _policy(require_local=False),
        provider="openai-compatible",
        model="some-model",
        endpoint_url="https://openrouter.ai/api/v1",
    )


def test_enforce_names_the_context_in_the_error():
    """The error has to say which project tripped the gate."""
    with pytest.raises(CloudModelBlockedError) as exc:
        enforce_model_locality(
            _policy(require_local=True),
            provider="ollama",
            model="glm-5.2:cloud",
            endpoint_url="http://localhost:11434",
            context="host project 735a592e",
        )
    assert "host project 735a592e" in str(exc.value)


# ── policy parsing ───────────────────────────────────────────────────


def test_require_local_models_parsed_from_team_config():
    policy = parse_admin_policy(
        {"admin_policy": {"model": {"require_local_models": True}}}
    )
    assert policy.model.require_local_models is True


def test_require_local_models_defaults_to_false():
    assert parse_admin_policy({"admin_policy": {}}).model.require_local_models is False


# ── LLMClient enforcement ────────────────────────────────────────────


def test_generate_refuses_cloud_model_when_client_requires_local():
    """The refusal happens before any network call is attempted."""
    client = LLMClient(
        endpoint_url="http://localhost:11434",
        model="deepseek-v4-flash:cloud",
        provider="ollama",
        require_local_models=True,
    )
    with pytest.raises(CloudModelBlockedError):
        client.generate("summarize this config")


def test_generate_does_not_gate_when_requirement_is_off():
    """Default clients keep working; the gate is opt-in per project."""
    client = LLMClient(
        endpoint_url="http://localhost:11434",
        model="deepseek-v4-flash:cloud",
        provider="ollama",
    )
    assert client.require_local_models is False
