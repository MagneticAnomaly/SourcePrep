"""Swarm model registry — finite list of validated swarm-capable models.

Loads swarm_models.json and exposes get_swarm_tier() for the pipeline
to check if the current model supports agent swarm orchestration.

The list is intentionally small and curated. Models not in the list
default to UNSUITABLE and use standard concurrent batching.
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
    provider_lower = provider.lower().strip()
    model_lower = model.lower().strip()

    for entry in _cached_registry().get("models", []):
        providers: List[str] = entry.get("providers", [])
        contains: str = entry.get("contains", "")
        if provider_lower in [p.lower() for p in providers] and contains.lower() in model_lower:
            return entry
    return None


def get_swarm_tier(provider: str, model: str) -> SwarmTier:
    """Look up swarm tier for a model. Returns UNSUITABLE if not in list."""
    entry = get_swarm_entry(provider, model)
    if entry is None:
        return SwarmTier(_cached_registry().get("default_tier", "unsuitable"))
    tier_str = entry.get("tier", "unsuitable")
    try:
        return SwarmTier(tier_str)
    except ValueError:
        logger.warning("Unknown swarm tier '%s' for model %s", tier_str, entry.get("id"))
        return SwarmTier.UNSUITABLE


def is_frontier(provider: str, model: str) -> bool:
    """True when the registry marks this model as frontier tier (H4.3).

    A frontier coordinator is capable enough that synthesis is worth doing
    over a single stale group, so it lowers the swarm's group threshold to 1.
    """
    entry = get_swarm_entry(provider, model)
    return bool(entry and entry.get("frontier"))


def get_min_groups_threshold() -> int:
    """Minimum number of groups required to activate swarm."""
    registry = _cached_registry()
    return int(registry.get("min_groups_threshold", 3))
