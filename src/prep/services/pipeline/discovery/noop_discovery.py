"""Phase 119 Phase B — no-op discovery adapter.

Used for a response that carries no rate-limit header family we can read
(Gemini, OpenRouter on success, most OpenAI-compatible hosts). The
discovery layer must not perturb growth for it.
"""
from __future__ import annotations

from typing import Mapping

from .base import SaturationHint


_NOOP_REASON = "response has no predictive headers"


class NoopDiscoveryAdapter:
    """Returns a neutral ``SaturationHint`` regardless of headers."""

    def from_response(
        self, headers: Mapping[str, str], status: int
    ) -> SaturationHint:
        return SaturationHint(score=0.0, suggested_max=None, reason=_NOOP_REASON)
