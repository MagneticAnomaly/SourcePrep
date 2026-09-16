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


from unittest.mock import MagicMock, patch  # noqa: E402


def test_writable_guard_accepts_inactive_project(dummy_project_in_registry, monkeypatch):
    from prep.services import project_helpers as ph

    monkeypatch.setattr(ph, "get_project_activity_status", lambda pid: "inactive")
    assert ph.require_project_writable("proj-test").id == "proj-test"


def test_turning_serve_off_cancels_nothing_and_stops_no_watcher():
    from prep.api.routers.projects import crud

    fake_srv = MagicMock()
    fake_srv._project_watchers = {"p1": MagicMock()}
    fake_po = MagicMock()
    with patch.object(crud, "_srv", return_value=fake_srv), \
         patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", fake_po):
        crud._deactivate_project("p1")

    fake_po.cancel_fast_sync.assert_not_called()
    fake_po.cancel_deep_enrichment.assert_not_called()
    fake_srv._project_watchers["p1"].stop.assert_not_called()


def test_turning_serve_on_starts_nothing():
    from prep.api.routers.projects import crud

    proj = SimpleNamespace(id="p1", config={"trace": {"enabled": True}, "fast_sync_auto": True})
    fake_po = MagicMock()
    with patch("prep.api.routers.projects.crud.start_project_watch", create=True) as start_watch, \
         patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", fake_po):
        crud._activate_project(proj)

    start_watch.assert_not_called()
    fake_po.run_fast_sync.assert_not_called()


def test_included_paths_diff_notifies_scope_orchestrator():
    from prep.api.routers.projects import crud

    fake_orch = MagicMock()
    with patch("prep.api.routers.scope._ensure_build_fn_registered") as ensure, \
         patch("prep.services.scope_orchestrator.scope_orchestrator", fake_orch):
        crud._notify_scope_orchestrator("p1", {"a.py", "b.py"}, {"b.py", "c.py"})

    ensure.assert_called_once_with("p1")
    fake_orch.on_files_added.assert_called_once_with("p1", ["c.py"])
    fake_orch.on_files_removed.assert_called_once_with("p1", ["a.py"])


def test_included_paths_no_diff_is_silent():
    from prep.api.routers.projects import crud

    fake_orch = MagicMock()
    with patch("prep.api.routers.scope._ensure_build_fn_registered") as ensure, \
         patch("prep.services.scope_orchestrator.scope_orchestrator", fake_orch):
        crud._notify_scope_orchestrator("p1", {"a.py"}, {"a.py"})

    ensure.assert_not_called()
    fake_orch.on_files_added.assert_not_called()


# ── Only archived (locked) projects block pipelines; sweeps follow auto-run ──


def _activity(monkeypatch, status: str) -> None:
    from prep.services import project_helpers as ph
    monkeypatch.setattr(ph, "get_project_activity_status", lambda pid: status)


def test_orchestrator_gate_blocks_only_locked(monkeypatch):
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    _activity(monkeypatch, "inactive")
    assert pipeline_orchestrator._check_project_active("p1") is True
    _activity(monkeypatch, "locked")
    assert pipeline_orchestrator._check_project_active("p1") is False


def test_start_guard_blocks_only_locked(monkeypatch):
    from prep.services.pipeline.state_machine import ActiveProjectGuard, Event

    sm = SimpleNamespace(project_id="p1")
    _activity(monkeypatch, "inactive")
    assert ActiveProjectGuard().check(sm, Event.START) is None
    _activity(monkeypatch, "locked")
    assert "locked" in (ActiveProjectGuard().check(sm, Event.START) or "")


def test_automation_allowed_requires_auto_run_and_not_locked(dummy_project, monkeypatch):
    from prep.services.auto_run import automation_allowed

    _set_config(dummy_project, {"auto_rebuild": {"enabled": True}})
    _activity(monkeypatch, "inactive")
    assert automation_allowed("proj-test") is True
    _activity(monkeypatch, "locked")
    assert automation_allowed("proj-test") is False
    _activity(monkeypatch, "active")
    _set_config(dummy_project, {"auto_rebuild": {"enabled": False}})
    assert automation_allowed("proj-test") is False


def test_after_deep_code_index_build_runs_for_unserved_project(monkeypatch):
    from prep.services import project_helpers as ph
    from prep.services.pipeline.post_flight import PostFlightActions

    fake_bm = MagicMock(); fake_bm.start_project_build.return_value = True
    monkeypatch.setattr("prep.services.build_manager.build_manager", fake_bm)
    monkeypatch.setattr(ph, "require_project", lambda pid: SimpleNamespace(config={}))
    monkeypatch.setattr(ph, "compute_index_membership", lambda pid: set())
    _activity(monkeypatch, "inactive")
    PostFlightActions.trigger_code_index_build("p1")
    assert fake_bm.start_project_build.call_count == 1
    _activity(monkeypatch, "locked")
    PostFlightActions.trigger_code_index_build("p1")
    assert fake_bm.start_project_build.call_count == 1
