"""
Project build endpoint.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter

from prep.api.envelope import ApiException, ok
from prep.core.project_registry import project_index_dir

from .helpers import _srv, _get_project_globs
from .models import BuildRequest

logger = logging.getLogger(__name__)

router = APIRouter(tags=["projects"])


@router.post("/projects/{project_id}/build")
def build_project(project_id: str, full: bool = False, req: Optional[BuildRequest] = None) -> Dict[str, Any]:
    from prep.services.project_helpers import require_project_writable
    proj = require_project_writable(project_id)
    include_globs, exclude_globs = _get_project_globs(proj, use_defaults=False)
    # Pass None instead of [] so downstream build() applies its own policy defaults
    include_globs = include_globs or None
    exclude_globs = exclude_globs or None
    cfg = proj.config or {}
    max_file_bytes = int((cfg.get("max_file_bytes") or 500_000) if isinstance(cfg, dict) else 500_000)
    hard_limit_bytes = int((cfg.get("hard_limit_bytes") or 100_000_000) if isinstance(cfg, dict) else 100_000_000)

    # A request body with paths is a caller-explicit override. Otherwise the
    # project's scope decides, through the helper every build trigger shares:
    # None for a never-scoped project (embed the repo), [] only for an
    # explicit clear. A [] default would empty the CodeIndex of every freshly
    # imported project while the trace graph indexes all of it.
    included_paths: list[str] | None
    if req is not None and req.included_paths is not None:
        included_paths = req.included_paths
    else:
        from prep.services.project_helpers import resolve_included_paths
        included_paths = resolve_included_paths(
            project_id, cfg if isinstance(cfg, dict) else None,
        )
    logger.info(
        "build_project: req=%s, included_paths=%s",
        req,
        "None (untouched scope → full repo)" if included_paths is None else f"count={len(included_paths)}",
    )

    from prep.core.project_registry import ensure_prep_pointer

    # Self-heal missing pointers on build
    try:
        ensure_prep_pointer(proj)
    except Exception:
        pass

    use_gitignore = bool(cfg.get("use_gitignore", True)) if isinstance(cfg, dict) else True
    # Every in-repo caller of this endpoint (dashboard Build button, `prep
    # build`, the MCP prep_build tool, the VS Code extension) is a person, or
    # an agent acting for one, asking for a build against their own scope, so
    # an empty scope may empty the index here. It is also the way to apply a clear whose scope build never
    # ran: the scope orchestrator keeps pending changes in memory, so a daemon
    # restart inside its debounce window loses them, and automatic builds
    # refuse to empty a populated index (Phase 154, C2).
    started = _srv()._start_project_build(
        proj, None, include_globs, exclude_globs, max_file_bytes, hard_limit_bytes,
        use_gitignore=use_gitignore,
        included_paths=included_paths,
        allow_empty_scope=True,
    )
    if not started:
        raise ApiException(status_code=409, code="BUILD_ALREADY_RUNNING", message="Build already running")

    return ok({"started": True, "building": True, "build_id": None})


