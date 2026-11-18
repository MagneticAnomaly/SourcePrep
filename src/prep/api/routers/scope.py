"""
Prep Scope Router — Phase 24 (SM-8: Knowledge Scope Pipeline)
================================================================

Exposes the scope orchestrator via HTTP endpoints for the FolderTree panel.

**Endpoints:**
  - GET  /projects/{id}/scope/status    — scope pipeline status
  - POST /projects/{id}/scope/add       — add files to knowledge scope
  - POST /projects/{id}/scope/remove    — remove files from knowledge scope
  - POST /projects/{id}/scope/rebuild   — manually trigger scope rebuild (Free tier)
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List

from fastapi import APIRouter
from pydantic import BaseModel

from prep.api.envelope import ApiException, ok

logger = logging.getLogger(__name__)

router = APIRouter(tags=["scope"])

_registered_projects: set = set()


def _ensure_build_fn_registered(project_id: str) -> None:
    """Lazily register a CodeIndex build function for the scope orchestrator."""
    if project_id in _registered_projects:
        return

    from prep.services.scope_orchestrator import scope_orchestrator
    from prep.services.build_manager import build_manager
    from prep.services.project_helpers import require_project, resolve_included_paths

    def _build_fn(added, removed, changed) -> bool:
        try:
            timeout = 600  # 10 minutes max for each wait below
            slot_wait_start = time.monotonic()
            while True:
                # Read the project inside the loop: the scope can change
                # while this waits for the build slot.
                project = require_project(project_id)
                cfg = project.config or {}
                # The same tri-state every build trigger uses: [] after a
                # user clears the scope (embed nothing), None if no scope
                # remains set at all (embed the repo), otherwise the global
                # and named-scope union (Phase 154, C2).
                included_paths = resolve_included_paths(project_id, cfg)
                use_gitignore = bool(cfg.get("use_gitignore", True))
                # Every route into this function is a user's scope edit (the
                # /scope and /scopes endpoints, DELETE /scopes/{id} and PUT
                # included_paths), so an empty result is the user's choice
                # and may empty the index. Automatic triggers never pass this.
                started = build_manager.start_project_build(
                    project,
                    None,
                    cfg.get("include_globs") or None,
                    cfg.get("exclude_globs") or None,
                    int(cfg.get("max_file_bytes") or 500_000),
                    int(cfg.get("hard_limit_bytes") or 100_000_000),
                    use_gitignore=use_gitignore,
                    included_paths=included_paths,
                    allow_empty_scope=True,
                )
                logger.info("Scope build for %s: started=%s (included_paths=%s)",
                            project_id, started,
                            "unset" if included_paths is None else len(included_paths))
                if started:
                    break
                # Another CodeIndex build (post-flight, the watcher, a manual
                # build) holds the slot. Wait for it rather than give up: the
                # orchestrator has already taken this change off its pending
                # set, and automatic builds refuse to apply an empty scope to
                # a populated index, so giving up would leave a clear
                # unapplied (Phase 154, C2).
                while True:
                    if time.monotonic() - slot_wait_start > timeout:
                        logger.warning(
                            "Scope build for %s gave up after waiting %ds for the build slot",
                            project_id, timeout,
                        )
                        return False
                    time.sleep(0.5)
                    if not build_manager.is_project_building(project_id):
                        break

            # Wait for the build thread to actually finish so the scope
            # orchestrator doesn't transition to IDLE while still building.
            # The build runs in build_manager's thread; poll until done.
            start_t = time.monotonic()
            while build_manager.is_project_building(project_id):
                if time.monotonic() - start_t > timeout:
                    logger.warning("Scope build for %s timed out after %ds", project_id, timeout)
                    return False
                time.sleep(0.5)

            # Check if the build succeeded (no error recorded)
            last_err = build_manager.last_build_error.get(project_id)
            if last_err:
                logger.error("Scope build for %s finished with error: %s", project_id, last_err)
                return False

            return True
        except Exception as e:
            logger.error("Scope build failed for %s: %s", project_id, e)
            return False

    scope_orchestrator.register_build_fn(project_id, _build_fn)
    _registered_projects.add(project_id)


# ── Request models ───────────────────────────────────────────────

class ScopeFilesRequest(BaseModel):
    paths: List[str]


# ── Endpoints ────────────────────────────────────────────────────

@router.get("/projects/{project_id}/scope/status")
def scope_status(project_id: str) -> Dict[str, Any]:
    """Get the Knowledge Scope pipeline status for a project."""
    from prep.server import _require_project
    proj = _require_project(project_id)

    from prep.services.scope_orchestrator import scope_orchestrator
    status = scope_orchestrator.status(project_id)
    # Include the persisted included_paths so MCP tools can read them
    status["included_paths"] = list(proj.config.get("included_paths", []))
    return ok(status)


@router.post("/projects/{project_id}/scope/add")
def scope_add_files(project_id: str, req: ScopeFilesRequest) -> Dict[str, Any]:
    """Add files to the Knowledge Scope.

    Persists the updated included_paths set to project config (SQLite),
    then triggers a debounced CodeIndex rebuild (Pro) or marks as stale (Free).
    """
    from prep.server import _require_project
    _require_project(project_id)

    if not req.paths:
        raise ApiException(
            status_code=400,
            code="EMPTY_PATHS",
            message="No file paths provided",
        )

    from prep.services.project_helpers import mutate_global_scope
    new_paths = mutate_global_scope(project_id, "add", req.paths)

    from prep.services.scope_orchestrator import scope_orchestrator
    _ensure_build_fn_registered(project_id)
    scope_orchestrator.on_files_added(project_id, req.paths)
    return ok({
        "added": len(req.paths),
        "included_paths": new_paths,
        "status": scope_orchestrator.status(project_id),
    })


@router.post("/projects/{project_id}/scope/remove")
def scope_remove_files(project_id: str, req: ScopeFilesRequest) -> Dict[str, Any]:
    """Remove files from the Knowledge Scope.

    Persists the updated included_paths set to project config (SQLite),
    then triggers a debounced CodeIndex rebuild (Pro) or marks as stale (Free).
    """
    from prep.server import _require_project
    _require_project(project_id)

    if not req.paths:
        raise ApiException(
            status_code=400,
            code="EMPTY_PATHS",
            message="No file paths provided",
        )

    from prep.services.project_helpers import mutate_global_scope
    new_paths = mutate_global_scope(project_id, "remove", req.paths)

    from prep.services.scope_orchestrator import scope_orchestrator
    _ensure_build_fn_registered(project_id)
    scope_orchestrator.on_files_removed(project_id, req.paths)
    return ok({
        "removed": len(req.paths),
        "included_paths": new_paths,
        "status": scope_orchestrator.status(project_id),
    })


@router.post("/projects/{project_id}/scope/rebuild")
def scope_trigger_rebuild(project_id: str) -> Dict[str, Any]:
    """Manually trigger a Knowledge Scope rebuild.

    Used by Free-tier users who see a "stale" indicator and click Rebuild.
    Also useful for Pro users who want to force a rebuild immediately.
    """
    from prep.server import _require_project
    _require_project(project_id)

    from prep.services.scope_orchestrator import scope_orchestrator
    started = scope_orchestrator.trigger_rebuild(project_id)

    if not started:
        status = scope_orchestrator.status(project_id)
        if status["state"] == "building":
            raise ApiException(
                status_code=409,
                code="SCOPE_ALREADY_BUILDING",
                message="Scope rebuild is already in progress",
            )
        raise ApiException(
            status_code=409,
            code="NO_PENDING_CHANGES",
            message="No pending scope changes to rebuild",
        )

    return ok({
        "started": True,
        "status": scope_orchestrator.status(project_id),
    })
