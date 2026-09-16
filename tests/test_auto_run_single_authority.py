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


def _proj(pid: str, config: dict) -> SimpleNamespace:
    return SimpleNamespace(id=pid, name=pid, path=f"/repos/{pid}", config=config)


def test_startup_selection_ignores_serve_and_follows_auto_run():
    from prep.services.auto_run import select_startup_auto_run_projects

    off_but_served = _proj("served-off", {"trace": {"enabled": True}, "active": True,
                                         "auto_rebuild": {"enabled": False}})
    on_but_unserved = _proj("unserved-on", {"trace": {"enabled": True}, "active": False,
                                           "auto_rebuild": {"enabled": True}})
    no_trace = _proj("no-trace", {"trace": {"enabled": False}, "auto_rebuild": {"enabled": True}})

    picked = select_startup_auto_run_projects([off_but_served, on_but_unserved, no_trace])
    assert [p.id for p in picked] == ["unserved-on"]


class _Registry:
    def __init__(self, projects):
        self.projects = {p.id: p for p in projects}

    def list_projects(self):
        return list(self.projects.values())

    def mutate_config(self, project_id, mutator, *, touch=True):
        p = self.projects[project_id]
        p.config = mutator(p.config or {}) or {}
        return p


def test_migration_enables_auto_run_from_legacy_fast_sync_once():
    from prep.services.auto_run import migrate_auto_rebuild_from_auto_config

    legacy_on = _proj("legacy-on", {"auto_config": {"fastSync": True}})
    legacy_off = _proj("legacy-off", {"auto_config": {"fastSync": False}})
    explicit_off = _proj("explicit-off", {"auto_rebuild": {"enabled": False}, "auto_config": {"fastSync": True}})
    untouched = _proj("untouched", {})
    reg = _Registry([legacy_on, legacy_off, explicit_off, untouched])

    assert migrate_auto_rebuild_from_auto_config(reg) == 1
    assert legacy_on.config["auto_rebuild"]["enabled"] is True
    assert "auto_rebuild" not in legacy_off.config
    assert explicit_off.config["auto_rebuild"]["enabled"] is False
    assert "auto_rebuild" not in untouched.config
    # Second run is a no-op.
    assert migrate_auto_rebuild_from_auto_config(reg) == 0
