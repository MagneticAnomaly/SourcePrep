"""Auto-run: the single automation authority.

``config.auto_rebuild.enabled`` (the sidebar "Auto-run incremental builds"
toggle) decides whether a project builds itself: the file watcher, the
fast-sync trigger, the deep and finalize chains, and the daemon startup
catch-up all read it through here. Nothing reads ``auto_config`` any more.

Spec: docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md
"""
from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

logger = logging.getLogger(__name__)


def auto_run_flag(config: Any) -> bool:
    """Pure read of ``auto_rebuild.enabled`` from a project config. Missing means off."""
    cfg = config if isinstance(config, dict) else {}
    auto_rebuild = cfg.get("auto_rebuild")
    if not isinstance(auto_rebuild, dict):
        return False
    return bool(auto_rebuild.get("enabled", False))


def is_auto_run_enabled(project_id: str) -> bool:
    """Whether the project builds itself. Unknown project or lookup error means off."""
    try:
        from prep.services.project_helpers import require_project

        proj = require_project(project_id)
    except Exception:
        return False
    return auto_run_flag(getattr(proj, "config", None))


def select_startup_auto_run_projects(projects: Iterable[Any]) -> list[Any]:
    """Projects the daemon catches up at startup: trace enabled and auto-run on.

    Serve over MCP is deliberately not consulted — it is exposure only.
    """
    selected: list[Any] = []
    for p in projects:
        cfg = p.config if isinstance(p.config, dict) else {}
        trace_cfg = cfg.get("trace") if isinstance(cfg.get("trace"), dict) else {}
        if not trace_cfg.get("enabled"):
            continue
        if not auto_run_flag(cfg):
            continue
        selected.append(p)
    return selected


def migrate_auto_rebuild_from_auto_config(registry: Any) -> int:
    """One-time upgrade: a project with no ``auto_rebuild.enabled`` but a legacy
    ``auto_config.fastSync == true`` was auto-running before this change and
    must keep doing so. Never overwrites an explicit value. Returns the count
    migrated.
    """
    migrated = 0
    for proj in registry.list_projects():
        cfg = proj.config if isinstance(proj.config, dict) else {}
        auto_rebuild = cfg.get("auto_rebuild")
        if isinstance(auto_rebuild, dict) and "enabled" in auto_rebuild:
            continue
        legacy = cfg.get("auto_config")
        if not isinstance(legacy, dict):
            continue
        if not bool(legacy.get("fastSync", legacy.get("fast_sync", False))):
            continue

        def _enable(c: dict, _ar: Any = auto_rebuild) -> dict:
            base = dict(_ar) if isinstance(_ar, dict) else {}
            base["enabled"] = True
            return {**c, "auto_rebuild": base}

        registry.mutate_config(proj.id, _enable)
        migrated += 1
        logger.info("auto-run migration: %s enabled from legacy auto_config.fastSync", proj.id)
    return migrated


def is_project_locked(project_id: str) -> bool:
    """Archived (locked) projects have their builds disabled. Serve over MCP never does."""
    try:
        from prep.services.project_helpers import get_project_activity_status

        return get_project_activity_status(project_id) == "locked"
    except Exception:
        return False


def automation_allowed(project_id: str) -> bool:
    """Whether background automation (startup sweeps, schedules, auto-recovery)
    may touch the project: auto-run on and not archived."""
    return is_auto_run_enabled(project_id) and not is_project_locked(project_id)
