"""Auto-run (config.auto_rebuild.enabled) is the single automation authority.

Spec: docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md
"""
from types import SimpleNamespace

import pytest

from prep.services.pipeline.orchestrator import PipelineOrchestrator


def _set_config(project, config: dict) -> None:
    # Project is a frozen dataclass; tests bypass the guard the same way
    # tests/conftest.py's _FakeRegistry does.
    object.__setattr__(project, "config", config)


def test_gates_follow_auto_rebuild_enabled_and_ignore_auto_config(dummy_project):
    _set_config(dummy_project, {
        "auto_rebuild": {"enabled": True},
        "auto_config": {"fastSync": False, "deepEnrichment": "manual", "finalize": "manual"},
    })
    assert PipelineOrchestrator._is_fast_sync_auto("proj-test") is True
    assert PipelineOrchestrator._is_deep_enrichment_auto("proj-test") is True
    assert PipelineOrchestrator._is_finalize_auto("proj-test") is True

    _set_config(dummy_project, {
        "auto_rebuild": {"enabled": False},
        "auto_config": {"fastSync": True, "deepEnrichment": "auto", "finalize": "auto"},
    })
    assert PipelineOrchestrator._is_fast_sync_auto("proj-test") is False
    assert PipelineOrchestrator._is_deep_enrichment_auto("proj-test") is False
    assert PipelineOrchestrator._is_finalize_auto("proj-test") is False


def test_missing_auto_rebuild_key_means_off(dummy_project):
    _set_config(dummy_project, {"auto_config": {"fastSync": True}})
    assert PipelineOrchestrator._is_fast_sync_auto("proj-test") is False


def test_is_auto_run_enabled_unknown_project_is_off(monkeypatch):
    from prep.services import project_helpers as ph
    from prep.services.auto_run import is_auto_run_enabled

    def _missing(pid):
        raise RuntimeError("not found")

    monkeypatch.setattr(ph, "require_project", _missing)
    assert is_auto_run_enabled("nope") is False
