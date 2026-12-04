"""Phase 119 Phase B — header-driven concurrency discovery.

Public API:
    from prep.services.pipeline.discovery import predict_saturation, SaturationHint

``predict_saturation(provider, headers, status)`` reads whichever
rate-limit header family the response carries and returns a normalized
``SaturationHint``. The parser is chosen by the headers, never by the
provider: an OpenAI-compatible host that sends ``x-ratelimit-*`` is read
like OpenAI, and one that sends nothing gets a neutral hint. Predictive
headers are a bonus that slows growth before a rejection; no endpoint
needs them.

See ``base.SaturationHint`` for the wire shape and
``docs/Phase119_ConcurrencyStability/05_Cross_Provider_Concurrency_Design.md``
for the original design.
"""
from __future__ import annotations

from typing import Mapping

from .anthropic_discovery import AnthropicDiscoveryAdapter
from .base import DiscoveryAdapter, SaturationHint
from .noop_discovery import NoopDiscoveryAdapter
from .openai_discovery import OpenAIDiscoveryAdapter

__all__ = [
    "DiscoveryAdapter",
    "SaturationHint",
    "predict_saturation",
]


_NOOP = NoopDiscoveryAdapter()

# Header-name prefix -> the adapter that reads that family. Checked in
# order; the first family present in the response wins.
_FAMILIES: tuple[tuple[str, DiscoveryAdapter], ...] = (
    ("anthropic-ratelimit-", AnthropicDiscoveryAdapter()),
    ("x-ratelimit-", OpenAIDiscoveryAdapter()),
)


def predict_saturation(
    provider: str,
    headers: Mapping[str, str],
    status: int,
) -> SaturationHint:
    """Read a response's rate-limit headers into a ``SaturationHint``.

    ``provider`` is accepted for the callers that pass it and plays no
    part: the adapter is picked by which header family is present. A
    response with no family, or with one too incomplete to read, gets the
    neutral hint.
    """
    _ = provider
    headers = headers or {}
    status = status if status else 200
    names = [str(name).lower() for name in headers]
    for prefix, adapter in _FAMILIES:
        if any(name.startswith(prefix) for name in names):
            hint = adapter.from_response(headers, status)
            if hint.family is None and status != 429:
                break
            return hint
    return _NOOP.from_response(headers, status)
