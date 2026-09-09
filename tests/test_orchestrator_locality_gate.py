"""The pipeline refuses LLM groups for a project that requires local models.

The two gated groups are the ones that carry project content to a model:
deep_enrichment (enrichment, group_reasoning, clustering) and finalize
(atlas and friends). fast_sync stays ungated so a locality-restricted project
can still index and embed locally.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.core.team_config import AdminPolicy, ModelPolicy
from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline.orchestrator import PipelineOrchestrator

_CLOUD_CONFIG = {
    "saved_endpoints": [
        {"id": "local", "provider": "ollama", "url": "http://localhost:11434"}
    ],
    "large_model": {"enabled": True, "endpoint_id": "local", "model": "big:cloud"},
}
_LOCAL_CONFIG = {
    "saved_endpoints": [
        {"id": "local", "provider": "ollama", "url": "http://localhost:11434"}
    ],
    "large_model": {"enabled": True, "endpoint_id": "local", "model": "big:27b"},
}


@pytest.fixture
def orchestrator() -> PipelineOrchestrator:
    return PipelineOrchestrator(BuildOrchestrator())


def _with_policy(require_local: bool, llm_config, *, config_raises: bool = False):
    """Patch the project lookup, its policy, and the daemon LLM config."""
    policy = AdminPolicy(model=ModelPolicy(require_local_models=require_local))

    def _load_ui_config():
        if config_raises:
            raise RuntimeError("settings store unavailable")
        return {"llm_config": llm_config}

    return (
        patch(
            "prep.services.project_helpers.require_project",
            return_value=SimpleNamespace(path="/tmp/some-project", id="p1"),
        ),
        patch("prep.core.team_config.load_admin_policy", return_value=policy),
        patch("prep.server._load_ui_config", _load_ui_config),
    )


def test_restricted_project_with_a_cloud_slot_is_blocked(orchestrator):
    lookup, policy, cfg = _with_policy(True, _CLOUD_CONFIG)
    with lookup, policy, cfg:
        assert orchestrator._locality_gate_blocks("p1", "deep_enrichment") is True


def test_restricted_project_with_only_local_slots_runs(orchestrator):
    lookup, policy, cfg = _with_policy(True, _LOCAL_CONFIG)
    with lookup, policy, cfg:
        assert orchestrator._locality_gate_blocks("p1", "deep_enrichment") is False


def test_unrestricted_project_is_never_blocked(orchestrator):
    """A cloud slot is fine for a project that has not opted in."""
    lookup, policy, cfg = _with_policy(False, _CLOUD_CONFIG)
    with lookup, policy, cfg:
        assert orchestrator._locality_gate_blocks("p1", "deep_enrichment") is False


def test_restricted_project_is_blocked_when_the_config_cannot_be_read(orchestrator):
    """Unverifiable means blocked: the gate fails closed once a project opts in."""
    lookup, policy, cfg = _with_policy(True, None, config_raises=True)
    with lookup, policy, cfg:
        assert orchestrator._locality_gate_blocks("p1", "deep_enrichment") is True


def test_unknown_project_does_not_block(orchestrator):
    """A project we cannot even resolve has not opted in, so builds proceed."""
    with patch(
        "prep.services.project_helpers.require_project",
        side_effect=KeyError("no such project"),
    ):
        assert orchestrator._locality_gate_blocks("ghost", "deep_enrichment") is False


def test_deep_enrichment_refuses_to_start_when_gated(orchestrator):
    with patch.object(orchestrator, "_check_project_active", return_value=True), patch.object(
        orchestrator, "_locality_gate_blocks", return_value=True
    ):
        assert orchestrator.run_deep_enrichment("p1") is False


def test_finalize_refuses_to_start_when_gated(orchestrator):
    with patch.object(orchestrator, "_check_project_active", return_value=True), patch.object(
        orchestrator, "_locality_gate_blocks", return_value=True
    ):
        assert orchestrator.run_finalize("p1") is False


def test_gate_reads_a_real_team_config_file(tmp_path, orchestrator):
    """End to end from the file Halbert writes, with no policy mocking.

    Pins the on-disk shape a host project opts in with, so a rename or a
    parser change breaks here rather than silently disabling the gate.
    """
    import json

    from prep.core.team_config import team_config_path

    config_file = team_config_path(tmp_path)
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        json.dumps(
            {
                "format_version": 1,
                "admin_policy": {"model": {"require_local_models": True}},
            }
        ),
        encoding="utf-8",
    )

    with patch(
        "prep.services.project_helpers.require_project",
        return_value=SimpleNamespace(path=str(tmp_path), id="host"),
    ), patch("prep.server._load_ui_config", lambda: {"llm_config": _CLOUD_CONFIG}):
        assert orchestrator._locality_gate_blocks("host", "deep_enrichment") is True

    with patch(
        "prep.services.project_helpers.require_project",
        return_value=SimpleNamespace(path=str(tmp_path), id="host"),
    ), patch("prep.server._load_ui_config", lambda: {"llm_config": _LOCAL_CONFIG}):
        assert orchestrator._locality_gate_blocks("host", "deep_enrichment") is False


def test_deepening_only_is_gated_at_the_choke_point(orchestrator):
    """run_deepening_only bypasses run_deep_enrichment, so _start_group must gate."""
    with patch.object(orchestrator, "_locality_gate_blocks", return_value=True) as gate:
        assert orchestrator.run_deepening_only("p1") is False
    assert gate.called


def test_start_group_exempts_fast_sync(orchestrator):
    """fast_sync must stay runnable for a restricted project."""
    with patch.object(orchestrator, "_locality_gate_blocks", return_value=True) as gate:
        # Reaches past the gate and fails later for unrelated reasons; what
        # matters is that the gate was never consulted for this group.
        try:
            orchestrator._start_group("p1", "fast_sync", [])
        except Exception:
            pass
    assert not gate.called


def test_resume_is_gated(orchestrator):
    """swap_model pauses and resumes to pick up a new model config."""
    with patch.object(orchestrator, "_locality_gate_blocks", return_value=True) as gate:
        assert orchestrator.resume_paused("p1", "deep_enrichment") is False
    assert gate.called


def test_resume_of_fast_sync_is_not_gated(orchestrator):
    with patch.object(orchestrator, "_locality_gate_blocks", return_value=True) as gate:
        orchestrator.resume_paused("p1", "fast_sync")
    assert not gate.called


# ── the refusal must be visible to the API, not only the log ─────────


def test_a_blocked_gate_records_a_reason_the_route_can_surface(orchestrator):
    lookup, policy, cfg = _with_policy(True, _CLOUD_CONFIG)
    with lookup, policy, cfg:
        assert orchestrator._locality_gate_blocks("p1", "deep_enrichment") is True

    reason = orchestrator.consume_gate_refusal("p1")
    assert reason is not None
    assert "cannot be proven local" in reason
    assert "large_model" in reason
    # Consumed once: a later, unrelated refusal must not replay this reason.
    assert orchestrator.consume_gate_refusal("p1") is None


def test_an_allowed_project_records_no_reason(orchestrator):
    lookup, policy, cfg = _with_policy(True, _LOCAL_CONFIG)
    with lookup, policy, cfg:
        assert orchestrator._locality_gate_blocks("p1", "deep_enrichment") is False
    assert orchestrator.consume_gate_refusal("p1") is None
