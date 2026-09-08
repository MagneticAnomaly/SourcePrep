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

from typing import TYPE_CHECKING
from urllib.parse import urlparse

from prep.core.team_config import _LOCAL_PROVIDERS

if TYPE_CHECKING:  # pragma: no cover - typing only
    from prep.core.team_config import AdminPolicy

__all__ = [
    "CloudModelBlockedError",
    "assert_local_model_target",
    "enforce_model_locality",
    "is_local_model_target",
]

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
