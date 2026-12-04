"""Phase 136 Part 14 regression — cloud slot's dynamic_capacity must
respect the user's stated max_concurrent when the slot's capacity model
is unknown (None).

Pre-Phase-136 the fixed-plan short-circuit at
``ComputeSlot.dynamic_capacity`` fired only when the slot was explicitly
marked.  But the dataclass default is ``None``, and a slot whose endpoint
had not been resolved yet returned
``min(max_concurrent, current_limit) = min(10, 5) = 5`` — silently
halving the user's plan tier.

Observed dogfood 2026-05-18: swarm stages stuck at 5/10 even though
the user picked Ollama Cloud "Max" (10 concurrent).

The fix: only a slot known to be adaptive is bounded by its
``current_limit``.  Conservative default — when we don't know, the
user's stated cap is authoritative.  (Phase 153 replaced the
``supports_auto_detect`` flag with ``capacity_model``; the three cases
are the same.)
"""
from __future__ import annotations

from prep.services.pipeline.scheduler import ComputeSlot


def _slot(capacity_model: object) -> ComputeSlot:
    return ComputeSlot(
        node_id="cloud:default_ollama",
        max_concurrent=10,
        current_limit=5,  # AIMD jumpstart seed
        min_limit=1,
        capacity_model=capacity_model,  # type: ignore[arg-type]
    )


class TestDynamicCapacityRespectsUserMax:
    """For cloud slots with a stated max_concurrent, dynamic_capacity
    must return max_concurrent unless we KNOW (True) that AIMD
    auto-detection is supported."""

    def test_fixed_plan_returns_max(self):
        slot = _slot("fixed_plan")
        assert slot.dynamic_capacity == 10

    def test_unknown_model_returns_max(self):
        # The Phase 136 Part 14 fix: None must behave like a fixed plan,
        # not like an adaptive slot.
        slot = _slot(None)
        assert slot.dynamic_capacity == 10, (
            "When the capacity model is unknown (None) the user's "
            "max_concurrent must still be honored, not silently halved "
            "by the AIMD jumpstart seed."
        )

    def test_adaptive_returns_the_discovered_limit(self):
        # For an adaptive endpoint the discovered limit bounds capacity
        # under the user's ceiling.  Don't regress that behavior.
        slot = _slot("adaptive")
        assert slot.dynamic_capacity == 5

    def test_local_slot_unaffected(self):
        # Local slots are VRAM-bound; the capacity model doesn't matter.
        slot = ComputeSlot(
            node_id="local:gpu-0",
            max_concurrent=4,
            current_limit=4,
            min_limit=1,
        )
        assert slot.dynamic_capacity == 4

    def test_cloud_zero_max_concurrent_unbounded(self):
        # max_concurrent=0 ("Auto" sentinel): the discovered limit is the
        # only bound, whatever the model.
        for model in (None, "adaptive"):
            slot = ComputeSlot(
                node_id="cloud:ep",
                max_concurrent=0,
                current_limit=42,
                min_limit=1,
                capacity_model=model,
            )
            assert slot.dynamic_capacity == 42
