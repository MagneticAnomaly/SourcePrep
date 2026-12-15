"""Model-locality gate for projects whose content must not leave the machine.

A host-scope project indexes a machine's own configuration tree. Its content
may not be sent to a vendor, so its enrichment stages must run on a model that
executes on this machine.

Provider name alone cannot answer that question. An Ollama model tagged
``:cloud`` is proxied to a vendor at inference time, and an ``ollama`` endpoint
can point at another host; both are cloud calls wearing a local provider name.
So locality is proven, never assumed: the provider must be a known on-device
runtime, the model tag must not be a cloud tag, and the endpoint must be
loopback. A missing or unrecognized signal means "not local".

The gate is opt-in per project via ``admin_policy.model.require_local_models``
in ``team_config.json``. Projects without it are unaffected.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional
from urllib.parse import urlparse

from prep.core.team_config import _LOCAL_PROVIDERS

if TYPE_CHECKING:  # pragma: no cover - typing only
    from prep.core.team_config import AdminPolicy

__all__ = [
    "CloudModelBlockedError",
    "arm_client_locality_gate",
    "assert_local_model_target",
    "enforce_model_locality",
    "find_nonlocal_slot_targets",
    "is_local_model_target",
]

# Generation slots in the daemon's llm_config, plus embedding: embedding a
# file sends its text to whoever serves the embedding model, so it belongs in
# the same check as the generation slots.
_GENERATION_SLOT_SUFFIX = "_model"
_EMBEDDING_SLOT = "embedding"

# Hosts that can only be this machine. A name that merely resolves to a
# loopback address does not qualify: resolution is not proof at review time.
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "[::1]"})

# Ollama marks vendor-proxied models with a ``cloud`` tag segment
# (``some-model:cloud``). The daemon still answers on loopback, so the tag is
# the only local signal that it is not a local model.
_CLOUD_TAG = "cloud"


class CloudModelBlockedError(RuntimeError):
    """Raised when a locality-restricted project would call a cloud model."""


def _is_loopback_endpoint(endpoint_url: str | None) -> bool:
    if not endpoint_url or not endpoint_url.strip():
        return False
    parsed = urlparse(endpoint_url.strip())
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False
    return host in _LOOPBACK_HOSTS


def _has_cloud_tag(model: str) -> bool:
    return any(part.strip() == _CLOUD_TAG for part in model.lower().split(":"))


def is_local_model_target(
    provider: str,
    model: str,
    *,
    endpoint_url: str | None = None,
) -> bool:
    """Return True only when inference provably runs on this machine.

    All three conditions must hold: a known on-device provider, a model tag
    that is not a vendor-proxy tag, and a loopback endpoint. Any unknown or
    missing signal returns False, so the caller fails closed.
    """
    normalized_model = (model or "").strip()
    if not normalized_model:
        return False
    if (provider or "").strip().lower() not in _LOCAL_PROVIDERS:
        return False
    if _has_cloud_tag(normalized_model):
        return False
    return _is_loopback_endpoint(endpoint_url)


def assert_local_model_target(
    provider: str,
    model: str,
    *,
    endpoint_url: str | None = None,
    context: str = "",
) -> None:
    """Raise :class:`CloudModelBlockedError` unless the target is provably local."""
    if is_local_model_target(provider, model, endpoint_url=endpoint_url):
        return
    where = f" for {context}" if context else ""
    raise CloudModelBlockedError(
        f"Refusing to call model {model!r} on provider {provider or '(unset)'!r} "
        f"at {endpoint_url or '(unset)'}{where}: this project requires models that "
        f"run on this machine, and locality could not be proven. Cloud-tagged "
        f"models and non-loopback endpoints are refused even when the provider "
        f"is a local runtime."
    )


def enforce_model_locality(
    policy: AdminPolicy,
    *,
    provider: str,
    model: str,
    endpoint_url: str | None = None,
    context: str = "",
) -> None:
    """Raise when ``policy`` requires local models and the target is not one.

    A no-op for policies that do not set ``require_local_models``, which is
    every project that has not opted in.
    """
    if not policy.model.require_local_models:
        return
    assert_local_model_target(
        provider, model, endpoint_url=endpoint_url, context=context
    )


def arm_client_locality_gate(
    client: Any,
    repo_root: Optional[Path],
    *,
    context: str = "",
) -> None:
    """Verify and arm per-call locality refusal on *client* when opted in.

    If ``repo_root`` configures ``admin_policy.model.require_local_models``,
    validates *client* immediately and sets ``client.require_local_models = True``
    so mid-run model swaps are refused on the wire before transport.
    """
    if client is None or repo_root is None:
        return
    try:
        from prep.core.team_config import load_admin_policy
        policy = load_admin_policy(Path(repo_root))
    except Exception:
        return
    if not policy.model.require_local_models:
        return
    enforce_model_locality(
        policy,
        provider=str(getattr(client, "provider", "") or ""),
        model=str(getattr(client, "model", "") or ""),
        endpoint_url=str(getattr(client, "endpoint_url", "") or ""),
        context=context,
    )
    try:
        client.require_local_models = True
    except AttributeError:
        pass


def find_nonlocal_slot_targets(
    llm_config: dict,
    policy: AdminPolicy,
) -> list[str]:
    """Return one description per configured slot that is not provably local.

    Checked once before a build starts. Per-call enforcement cannot stand
    alone: the enrichment stages fan out across worker threads, so a run that
    trips on a later call has already sent earlier payloads to a vendor.

    An empty list means every enabled slot resolves to a model running on this
    machine, or that ``policy`` does not require local models.
    """
    if not policy.model.require_local_models:
        return []

    endpoints = {
        str(ep.get("id")): ep
        for ep in (llm_config.get("saved_endpoints") or [])
        if isinstance(ep, dict) and ep.get("id")
    }

    violations: list[str] = []
    for slot_name, slot_cfg in sorted(llm_config.items()):
        if not isinstance(slot_cfg, dict):
            continue
        is_generation = slot_name.endswith(_GENERATION_SLOT_SUFFIX)
        if not is_generation and slot_name != _EMBEDDING_SLOT:
            continue
        # Generation slots carry an explicit switch; embedding is always on.
        if is_generation and not slot_cfg.get("enabled", False):
            continue
        model = str(slot_cfg.get("model") or "")
        if not model:
            continue

        endpoint = endpoints.get(str(slot_cfg.get("endpoint_id") or ""))
        if endpoint is None:
            violations.append(
                f"{slot_name}: model {model!r} has no resolvable endpoint "
                f"(endpoint_id={slot_cfg.get('endpoint_id')!r}), so it cannot be "
                f"proven to run on this machine"
            )
            continue

        provider = str(endpoint.get("provider") or "")
        url = str(endpoint.get("url") or "")
        if not is_local_model_target(provider, model, endpoint_url=url):
            violations.append(
                f"{slot_name}: model {model!r} on provider {provider or '(unset)'!r} "
                f"at {url or '(unset)'} is not provably local"
            )

    return violations
