"""Swarm model registry — curated overrides + capability-driven fallback.

Checks model capabilities via ``resolve_caps`` (excluding non-chat models such
as ``subq-snap-*``), consults ``swarm_models.json`` for explicit overrides, and
automatically enables swarm orchestration for non-local chat models whose
resolved context window is ``>= 128_000`` (and marks ``>= 1_000_000`` as
frontier-tier).
"""

import enum
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_REGISTRY_PATH = _DATA_DIR / "swarm_models.json"
_MIN_CAPABILITY_SWARM_WINDOW = 128_000
_MIN_CAPABILITY_FRONTIER_WINDOW = 1_000_000


class SwarmTier(str, enum.Enum):
    """Swarm capability tier for a model."""
    COORDINATOR = "coordinator"
    BOTH = "both"
    WORKER = "worker"
    UNSUITABLE = "unsuitable"

    @property
    def can_coordinate(self) -> bool:
        """Can this model act as a swarm coordinator?"""
        return self in (SwarmTier.COORDINATOR, SwarmTier.BOTH)


def _load_registry() -> Dict[str, Any]:
    """Load the swarm model registry from JSON."""
    try:
        with open(_REGISTRY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        logger.warning("Failed to load swarm registry from %s: %s", _REGISTRY_PATH, exc)
        return {"models": [], "default_tier": "unsuitable", "min_groups_threshold": 3}


@lru_cache(maxsize=1)
def _cached_registry() -> Dict[str, Any]:
    return _load_registry()


def get_swarm_entry(provider: str, model: str) -> Optional[Dict[str, Any]]:
    """The registry entry for a model, or None when it is not listed.

    Matching: provider must be in the entry's providers list, and the
    model name must contain the entry's 'contains' string (case-insensitive).
    First match wins.
    """
    provider_lower = (provider or "").lower().strip()
    model_lower = (model or "").lower().strip()

    for entry in _cached_registry().get("models", []):
        providers: List[str] = entry.get("providers", [])
        contains: str = entry.get("contains", "")
        if provider_lower in [p.lower() for p in providers] and contains.lower() in model_lower:
            return entry
    return None


def _resolve_model_caps(
    provider: str,
    model: str,
    *,
    endpoint_id: Optional[str] = None,
    endpoint_url: str = "",
):
    try:
        from prep.core.model_capabilities import resolve_caps
        return resolve_caps(
            endpoint_id,
            model,
            provider=provider,
            endpoint_url=endpoint_url,
        )
    except Exception:
        return None


def get_swarm_tier(
    provider: str,
    model: str,
    *,
    endpoint_id: Optional[str] = None,
    endpoint_url: str = "",
) -> SwarmTier:
    """Look up swarm tier using capabilities + curated overrides."""
    caps = _resolve_model_caps(
        provider, model, endpoint_id=endpoint_id, endpoint_url=endpoint_url,
    )
    if caps is not None and not caps.is_chat_model:
        return SwarmTier.UNSUITABLE

    entry = get_swarm_entry(provider, model)
    if entry is not None:
        tier_str = entry.get("tier", "unsuitable")
        try:
            return SwarmTier(tier_str)
        except ValueError:
            logger.warning("Unknown swarm tier '%s' for model %s", tier_str, entry.get("id"))
            return SwarmTier.UNSUITABLE

    if (
        caps is not None
        and not caps.is_local
        and caps.is_chat_model
        and caps.structured_output is not False
        and (caps.effective_window or 0) >= _MIN_CAPABILITY_SWARM_WINDOW
    ):
        return SwarmTier.BOTH

    return SwarmTier(_cached_registry().get("default_tier", "unsuitable"))


def is_frontier(
    provider: str,
    model: str,
    *,
    endpoint_id: Optional[str] = None,
    endpoint_url: str = "",
) -> bool:
    """True when the model is frontier tier via registry or >=1M context window."""
    caps = _resolve_model_caps(
        provider, model, endpoint_id=endpoint_id, endpoint_url=endpoint_url,
    )
    if caps is not None and not caps.is_chat_model:
        return False

    entry = get_swarm_entry(provider, model)
    if entry is not None:
        return bool(entry.get("frontier"))

    if (
        caps is not None
        and not caps.is_local
        and caps.is_chat_model
        and (caps.effective_window or 0) >= _MIN_CAPABILITY_FRONTIER_WINDOW
    ):
        return True

    return False


def get_min_groups_threshold() -> int:
    """Minimum number of groups required to activate swarm."""
    registry = _cached_registry()
    return int(registry.get("min_groups_threshold", 3))
