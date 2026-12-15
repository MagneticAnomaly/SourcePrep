"""
Project CRUD endpoints — list, add, get, update, delete, path_weights, included_paths.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks

from prep.api.envelope import ApiException, ok
from prep.core.feature_gate import Tier, get_license
from prep.core.project_registry import (
    Project,
    ProjectAlreadyExists,
    ProjectNotFound,
    ProjectPointerMismatch,
    ProjectRegistryError,
    ProjectUnverified,
    project_index_dir,
)
from prep.core.repo_policy import (
    load_repo_policy, policy_path_for_index, write_repo_policy,
    _normalize_path_weights,
)
from prep.core.repo_profile import scan_for_presets, STACK_PRESETS
from prep.core.vendor_sniffer import scan_for_vendor_dirs
from prep.core.vendor_sniffer.models import VendorScanResult

from .helpers import _srv, _get_project_globs
from .models import (
    AddProjectRequest,
    UpdateProjectRequest,
    PathWeightsRequest,
    IncludedPathsRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["projects"])


@router.get("/projects")
def list_projects() -> Dict[str, Any]:
    reg = _srv()._get_registry()
    projects: List[Dict[str, Any]] = []
    
    # We need to use project_to_dict to ensure activity_status is injected correctly
    for p in reg.list_projects():
        projects.append(_srv()._project_to_dict(p))
        
    return ok({"projects": projects, "total": len(projects)})


@router.post("/projects")
def add_project(req: AddProjectRequest, background: BackgroundTasks) -> Dict[str, Any]:
    if req.mode not in ("standalone", "embedded", "custom"):
        raise ApiException(status_code=400, code="VALIDATION_ERROR", message=f"Invalid mode: {req.mode}")

    p = Path(str(req.path)).expanduser().resolve()
    if not p.exists() or not p.is_dir():
        raise ApiException(
            status_code=400,
            code="VALIDATION_ERROR",
            message=f"Path does not exist: {p}",
        )

    # Validate index_path for custom mode
    custom_index_path: Optional[str] = None
    if req.mode == "custom":
        if not req.index_path:
            raise ApiException(
                status_code=400,
                code="VALIDATION_ERROR",
                message="index_path is required for custom mode",
            )
        try:
            ip = Path(req.index_path).expanduser().resolve()
            # We don't necessarily require it to exist yet (we can create it), 
            # but maybe we should ensure parent exists or it's a valid path.
            # For now just resolving it is enough check for basic validity.
            custom_index_path = str(ip)
        except Exception as e:
            raise ApiException(
                status_code=400,
                code="VALIDATION_ERROR",
                message=f"Invalid index_path: {e}",
            )

    reg = _srv()._get_registry()
    default_cfg: Dict[str, Any] = {
        "include_globs": list(_srv()._default_ui_config().get("include_globs") or []),
        "exclude_globs": list(_srv()._default_ui_config().get("exclude_globs") or []),
        "max_file_bytes": int(_srv()._default_ui_config().get("max_file_bytes") or 500_000),
        "hard_limit_bytes": int(_srv()._default_ui_config().get("hard_limit_bytes") or 100_000_000),
        "trace": {"enabled": True},  # Cross-reference on by default for all tiers
        # S4/B7: the shape of the pipeline, not the location of the index.
        # `mode` above already means standalone/embedded/custom.
        "pipeline_mode": "production",
        "auto_rebuild": {
            "enabled": True,  # the same default on every tier
            "debounce_ms": 5000,
        },
    }
    
    if req.mode == "embedded":
        if "**/.sourceprep/**" not in default_cfg["exclude_globs"]:
            default_cfg["exclude_globs"].append("**/.sourceprep/**")
    
    # Store custom index path in config if applicable
    if custom_index_path:
        default_cfg["index_path"] = custom_index_path

    if (_srv()._default_ui_config().get("auto_rebuild") or {}).get("debounce_ms") is not None:
        default_cfg["auto_rebuild"]["debounce_ms"] = int(
            (_srv()._default_ui_config().get("auto_rebuild") or {}).get("debounce_ms")
        )

    # Auto-detect stack presets to populate include_globs
    preset_scan_error: Optional[str] = None
    try:
        detected = scan_for_presets(p)
        if detected:
            logger.info(f"Auto-detected stack presets for {p.name}: {detected}")
            detected_globs = []
            for preset in detected:
                detected_globs.extend(STACK_PRESETS.get(preset, []))

            # Merge unique into include_globs
            current_globs = set(default_cfg["include_globs"])
            for g in detected_globs:
                if g not in current_globs:
                    default_cfg["include_globs"].append(g)
                    current_globs.add(g)
    except Exception as e:
        preset_scan_error = f"{type(e).__name__}: {e}"
        logger.warning("Failed to auto-detect stack presets: %s", e)

    if preset_scan_error is not None:
        default_cfg["preset_scan_error"] = preset_scan_error

    # Initialize vendor_scan as pending so the response carries a known state
    # immediately; the background task will fill in the real result.
    pending_scan = VendorScanResult(
        auto_excluded=[],
        proposed=[],
        gitignore_gaps=[],
        scanned_at=0.0,
        status="pending",
        error=None,
    )
    default_cfg["vendor_scan"] = pending_scan.to_dict()

    # Detect existing index directory — reuse it, never overwrite
    existing_index = False
    existing_index_files: List[str] = []
    if req.mode == "embedded":
        prep_dir = p / ".sourceprep"
        if prep_dir.is_dir():
            existing_index_files = [f.name for f in prep_dir.iterdir() if not f.name.startswith(".")]
            existing_index = len(existing_index_files) > 0
            logger.info(
                "Reusing existing .prep directory at %s (%d files: %s)",
                prep_dir, len(existing_index_files),
                ", ".join(existing_index_files[:10]),
            )
    elif req.mode == "custom" and custom_index_path:
        cp = Path(custom_index_path)
        if cp.is_dir() and any(cp.iterdir()):
            existing_index = True
            logger.info("Reusing existing custom index directory at %s", cp)

    try:
        proj = reg.add_project(path=str(p), name=req.name, mode=req.mode, config=default_cfg)
    except ProjectAlreadyExists:
        raise ApiException(
            status_code=409,
            code="PROJECT_ALREADY_EXISTS",
            message=f"A project already exists at '{p}'",
            hint="Use a different path or remove the existing project first.",
        )

    # Schedule background vendor scan now that we have a project ID.
    background.add_task(_run_vendor_scan, proj.id, p, reg)

    result: Dict[str, Any] = {"project": _srv()._project_to_dict(proj)}
    if existing_index:
        result["existing_index"] = {
            "reused": True,
            "files": existing_index_files[:20] if existing_index_files else [],
        }

    warning_msg = None
    from prep.services.config_manager import load_ui_config
    ui_cfg = load_ui_config(_srv()._config)
    max_active = ui_cfg.get("max_active_projects", "infinite")
    if max_active != "infinite":
        max_active_int = int(max_active)
        active_count = 0
        for p_reg in reg.list_projects():
            pcfg = p_reg.config if isinstance(p_reg.config, dict) else {}
            if "active" in pcfg and pcfg["active"] is True:
                active_count += 1
        
        if active_count > max_active_int:
            lic = get_license()
            if lic.tier not in (Tier.TEAM, Tier.ENTERPRISE):
                warning_msg = f"It is recommended to use {max_active_int} or fewer active projects because it can be performance invasive."

    if warning_msg:
        result["warning"] = warning_msg

    return ok(result)


def _run_vendor_scan(project_id: str, root: Path, reg: Any) -> None:
    """Background task: run vendor scan and merge results into project config.

    On scan crash, writes a `status="failed"` VendorScanResult to the project
    config so consumers polling for `status != "pending"` (Task 10's endpoints,
    Gate-state UI) never hang on an immortal pending state.
    """
    import time

    try:
        result = scan_for_vendor_dirs(root)
    except Exception as e:  # noqa: BLE001 — last-resort safety net
        logger.warning("Background vendor scan crashed for %s: %s", project_id, e)
        failed = VendorScanResult(
            auto_excluded=[],
            proposed=[],
            gitignore_gaps=[],
            scanned_at=time.time(),
            status="failed",
            error=str(e),
        )
        try:
            reg.mutate_config(
                project_id,
                lambda cfg: {**cfg, "vendor_scan": failed.to_dict()},
            )
        except Exception as e2:  # noqa: BLE001
            logger.warning(
                "Could not record failed vendor_scan state for %s: %s", project_id, e2
            )
        return

    def _merge(cfg: dict) -> dict:
        new_cfg = dict(cfg)
        new_cfg["vendor_scan"] = result.to_dict()
        existing = list(new_cfg.get("exclude_globs", []))
        seen = set(existing)
        # Mechanism (2) "Vendor Pre-Exclude": merge BOTH Tier-1 auto-excluded
        # globs AND Tier-2 proposed candidates into exclude_globs at scan time.
        # The file tree renders them as excluded; the user reviews and unchecks
        # any false positives. No modal interruption. Distinct from Gate 1's
        # "Force Exclude in SourcePrep" button (mechanism 3), which only fires
        # if the user explicitly clicks it.
        new_globs = list(result.auto_excluded)
        for cand in result.proposed:
            new_globs.append(f"**/{cand.rel_path}/**")
        for g in new_globs:
            if g not in seen:
                existing.append(g)
                seen.add(g)
        new_cfg["exclude_globs"] = existing
        return new_cfg

    try:
        reg.mutate_config(project_id, _merge)
    except Exception as e:  # noqa: BLE001
        logger.warning("mutate_config failed for vendor scan on %s: %s", project_id, e)


@router.get("/projects/{project_id}")
def get_project(project_id: str) -> Dict[str, Any]:
    proj = _srv()._require_project(project_id)
    return ok({"project": _srv()._project_to_dict(proj)})


@router.put("/projects/{project_id}")
def update_project(project_id: str, req: UpdateProjectRequest) -> Dict[str, Any]:
    reg = _srv()._get_registry()

    warning_msg = None

    # Detect activity toggle: compare old config.active with new config.active
    old_proj = _srv()._require_project(project_id)
    relinked: Optional[Dict[str, str]] = None
    if req.path is not None:
        from prep.services.pipeline_orchestrator import pipeline_orchestrator

        srv = _srv()
        if (
            srv._is_project_building(project_id)
            or srv._is_project_trace_building(project_id)
            or pipeline_orchestrator.has_active_run(project_id)
        ):
            raise ApiException(
                status_code=409,
                code="BUILD_IN_PROGRESS",
                message="Cannot relink project while a build or pipeline run is active.",
                hint="Wait for or stop the active build before changing the project path.",
            )

        old_path_before_relink = old_proj.path
        old_watcher = srv._project_watchers.pop(project_id, None)
        if old_watcher is not None:
            try:
                old_watcher.stop()
            except Exception:
                pass

        def _restore_old_watcher_if_alive() -> None:
            if old_watcher is not None and Path(old_path_before_relink).expanduser().is_dir():
                try:
                    from .watch import start_project_watch

                    start_project_watch(project_id, debounce_ms=5000, min_gap_ms=2000)
                except Exception as exc:
                    logger.debug("Could not restore old watcher on %s after refused relink: %s", project_id, exc)

        try:
            rel_updated = reg.set_path(
                project_id,
                req.path,
                confirm=req.confirm,
                touch=req.touch,
            )
        except ProjectPointerMismatch as exc:
            _restore_old_watcher_if_alive()
            foreign = reg.get_project(exc.foreign_id)
            owner_desc = f"'{foreign.name}' ({exc.foreign_id})" if foreign is not None else exc.foreign_id
            raise ApiException(
                status_code=409,
                code="POINTER_MISMATCH",
                message=f"Target directory carries a .sourceprep/project.json marker owned by {owner_desc}.",
                hint="Choose the folder belonging to this project or remove the foreign marker if copied accidentally.",
            )
        except ProjectUnverified:
            _restore_old_watcher_if_alive()
            raise ApiException(
                status_code=409,
                code="UNVERIFIED",
                message="Target directory has no .sourceprep/project.json marker matching this project.",
                hint="Resubmit with confirm=true to relink anyway.",
            )
        except ProjectAlreadyExists:
            _restore_old_watcher_if_alive()
            owner = reg.get_project_by_path(req.path)
            owner_desc = f"'{owner.name}' ({owner.id})" if owner is not None else req.path
            raise ApiException(
                status_code=409,
                code="PATH_IN_USE",
                message=f"Target directory is already registered to project {owner_desc}.",
                hint="Remove or relink the other project first.",
            )
        except ProjectRegistryError as exc:
            _restore_old_watcher_if_alive()
            raise ApiException(
                status_code=400,
                code="VALIDATION_ERROR",
                message=str(exc),
                hint="Provide an existing directory path on disk.",
            )

        try:
            bm = srv.build_manager
            bm.project_indexes.pop(project_id, None)
            bm.project_trace_indexes.pop(project_id, None)
            bm.project_knowledge_indexes.pop(project_id, None)
            bm._layered_indexes.pop(project_id, None)
        except Exception:
            pass

        if old_watcher is not None:
            try:
                from .watch import start_project_watch

                start_project_watch(project_id, debounce_ms=5000, min_gap_ms=2000)
            except Exception as exc:
                logger.warning("Failed to restart watcher after relinking %s: %s", project_id, exc)

        relinked = {"old_path": old_path_before_relink, "new_path": rel_updated.path}
        old_proj = rel_updated

    old_active = (old_proj.config or {}).get("active", True)
    new_active = old_active  # default: unchanged
    if req.config and "active" in req.config:
        new_active = bool(req.config["active"])

    # Enforce max_active_projects
    if not old_active and new_active:
        from prep.services.config_manager import load_ui_config
        ui_cfg = load_ui_config(_srv()._config)
        max_active = ui_cfg.get("max_active_projects", "infinite")
        
        if max_active != "infinite":
            max_active_int = int(max_active)
            active_count = 0
            for p in reg.list_projects():
                if p.id == project_id:
                    continue
                # Only count projects explicitly toggled ON by the user.
                # Projects without the "active" field in config default to True
                # for backward compat but should NOT count against the limit.
                pcfg = p.config if isinstance(p.config, dict) else {}
                if "active" in pcfg and pcfg["active"] is True:
                    active_count += 1
            
            if active_count >= max_active_int:
                lic = get_license()
                if lic.tier in (Tier.TEAM, Tier.ENTERPRISE):
                    raise ApiException(
                        status_code=400,
                        code="MAX_ACTIVE_PROJECTS_REACHED",
                        message=f"You already have {max_active_int} active project(s). This limit is enforced for performance.",
                        hint="Deactivate another project first.",
                    )
                else:
                    warning_msg = f"It is recommended to use {max_active_int} or fewer active projects because it can be performance invasive."

    # F-63/F-69/F-86: Merge incoming config with existing config atomically.
    #
    # The dashboard fires PUT /projects/{id} frequently with a partial
    # snapshot of its cached projectConfig (auto_config changes, active
    # toggle, etc.). Without an atomic merge, two problems happen:
    #   1. Partial updates would wipe fields the client didn't send.
    #   2. The client's cached `trace.ignore_patterns` is stale relative
    #      to whatever POST /trace/ignore (the dedicated endpoint that
    #      owns that field) just wrote — so accepting it here would
    #      silently revert the user's just-added exclude.
    #
    # Strategy: route the whole merge through ProjectRegistry.mutate_config
    # so the read+write happens inside a single SQLite transaction with
    # BEGIN IMMEDIATE. trace.ignore_patterns is treated as authoritative
    # in the DB — incoming values for that key are dropped on the floor.
    # Any other trace fields (enabled, paused) are deep-merged.
    incoming_config = req.config
    incoming_name = req.name

    # ── S4/B6: reverse-engineering projects do not rebuild themselves ──
    #
    # Archeology is expensive and its consent is recorded per run. A watcher
    # firing a frontier build off a `git pull` is exactly the surprise the
    # consent gate exists to prevent. The check reads the *incoming* mode as
    # well as the stored one, so enabling both in a single request is refused
    # rather than racing the merge.
    if incoming_config:
        requested_mode = incoming_config.get("pipeline_mode")
        if requested_mode is not None and requested_mode not in ("production", "reverse_engineer"):
            raise ApiException(
                status_code=400, code="VALIDATION_ERROR",
                message=f"Invalid pipeline_mode: {requested_mode}",
                hint="Use 'production' or 'reverse_engineer'.",
            )
        effective_mode = requested_mode or (old_proj.config or {}).get("pipeline_mode", "production")
        turning_on = bool((incoming_config.get("auto_rebuild") or {}).get("enabled"))
        if effective_mode == "reverse_engineer" and turning_on:
            raise ApiException(
                status_code=400, code="AUTO_REBUILD_NOT_ALLOWED",
                message="A reverse-engineering project does not rebuild itself.",
                hint="Switch pipeline_mode back to 'production' first, or re-run "
                     "archeology explicitly from the pre-flight.",
            )
        if effective_mode == "reverse_engineer":
            # Switching into the mode turns the watcher off rather than
            # leaving a live watcher on a project that must not auto-build.
            incoming_config = {
                **incoming_config,
                "auto_rebuild": {
                    **((old_proj.config or {}).get("auto_rebuild") or {}),
                    **(incoming_config.get("auto_rebuild") or {}),
                    "enabled": False,
                },
            }

    def _merge(old_cfg: Dict[str, Any]) -> Dict[str, Any]:
        if incoming_config is None:
            return old_cfg
        old_dict = old_cfg if isinstance(old_cfg, dict) else {}
        merged = {**old_dict, **incoming_config}
        if "trace" in incoming_config:
            old_trace = old_dict.get("trace") or {}
            new_trace = dict(incoming_config.get("trace") or {})
            # ignore_patterns is owned by POST /trace/ignore — never let a
            # generic PUT clobber it with a stale snapshot.
            new_trace.pop("ignore_patterns", None)
            merged["trace"] = {**old_trace, **new_trace}
        if "auto_config" in incoming_config:
            # 2026-06-08: deep-merge auto_config so a partial update from
            # the dashboard (e.g. queue-X-button "Switch to Manual" sending
            # just {deepEnrichment: "manual"}) does not silently drop
            # fastSync / finalize / other keys the user previously set.
            old_auto = old_dict.get("auto_config") or {}
            new_auto = dict(incoming_config.get("auto_config") or {})
            merged["auto_config"] = {**old_auto, **new_auto}
        if "advanced" in incoming_config:
            # Phase 145 review (dash-3): the trace limits too. Trace &
            # Indexing sent only the limit it edited (the dashboard's load
            # had dropped `advanced`), and the replace wiped the other two,
            # so the next trace build stopped at the defaults.
            old_adv = old_dict.get("advanced") or {}
            new_adv = dict(incoming_config.get("advanced") or {})
            merged["advanced"] = {**old_adv, **new_adv}
        if "auto_rebuild" in incoming_config:
            # Phase 145 review (dash-6): and auto_rebuild. The dashboard's
            # auto-run toggle writes only what it changes; with a replace,
            # {auto_rebuild: {enabled}} from any client dropped debounce_ms.
            old_rebuild = old_dict.get("auto_rebuild") or {}
            new_rebuild = dict(incoming_config.get("auto_rebuild") or {})
            merged["auto_rebuild"] = {**old_rebuild, **new_rebuild}
        return merged

    try:
        if incoming_config is not None:
            updated = reg.mutate_config(project_id, _merge, touch=req.touch)
            if incoming_name is not None:
                updated = reg.update_project(project_id, name=incoming_name, touch=req.touch)
        else:
            updated = reg.update_project(
                project_id,
                name=incoming_name,
                touch=req.touch,
            )
    except ProjectNotFound:
        raise ApiException(
            status_code=404,
            code="PROJECT_NOT_FOUND",
            message=f"Project with ID '{project_id}' not found",
            hint="Add the project first or select an existing project.",
        )

    if req.path_weights is not None:
        updated = _persist_path_weights(updated, req.path_weights)

    # ── Invalidate cached indexes when config changes ─────────────
    if req.config:
        try:
            srv = _srv()
            bm = srv.build_manager
            bm.project_indexes.pop(project_id, None)
            bm.project_knowledge_indexes.pop(project_id, None)
            bm._layered_indexes.pop(project_id, None)
        except Exception:
            pass

    # ── Serve over MCP is exposure only ───────────────────────────
    # The toggle no longer starts or stops the watcher, pipelines or
    # scheduler priority; automation is owned by auto_rebuild.enabled.
    if not old_active and new_active:
        try:
            from prep.core.project_registry import write_active_project_signal
            write_active_project_signal(project_id)
        except Exception as e:
            logger.warning(f"Failed to write active project signal: {e}")

    # ── React to priority change ───────────────────────────────────
    if req.config and ("priority_level" in req.config or "is_starred" in req.config):
        old_cfg = old_proj.config or {}
        old_level = old_cfg.get("priority_level", "boost" if old_cfg.get("is_starred") else "none")
        new_level = (req.config.get("priority_level")
                     or ("boost" if req.config.get("is_starred") else None)
                     or old_level)
        if new_level != old_level:
            try:
                from prep.services.pipeline.scheduler import pipeline_scheduler
                pipeline_scheduler.set_priority(project_id, new_level)
                logger.info("Priority for %s changed: %s → %s", project_id, old_level, new_level)
            except Exception as exc:
                logger.warning("Failed to update scheduler priority: %s", exc)

    response_data: Dict[str, Any] = {"project": _srv()._project_to_dict(updated)}
    if relinked is not None:
        response_data["relinked"] = relinked
    if warning_msg:
        response_data["warning"] = warning_msg
    return ok(response_data)


@router.put("/projects/{project_id}/path_weights")
def update_path_weights(project_id: str, req: PathWeightsRequest) -> Dict[str, Any]:
    proj = _srv()._require_project(project_id)
    updated = _persist_path_weights(proj, req.path_weights)
    return ok({"project": _srv()._project_to_dict(updated), "path_weights": updated.config.get("path_weights", {})})


@router.get("/projects/{project_id}/path_weights")
def get_path_weights(project_id: str) -> Dict[str, Any]:
    proj = _srv()._require_project(project_id)
    pw = proj.config.get("path_weights", {})
    return ok({"path_weights": pw})


def _serialize_trust_evaluation(config_path: Path, verdict: Any) -> Dict[str, Any]:
    return {
        "config_path": str(config_path),
        "exists": config_path.is_file(),
        "status": verdict.status,
        "action": verdict.action,
        "digest": verdict.digest,
        "gated": {
            "has_items": verdict.gated.has_items,
            "hooks": [list(x) for x in verdict.gated.hooks],
            "outside_paths": [list(x) for x in verdict.gated.outside_paths],
            "endpoints": [list(x) for x in verdict.gated.endpoints],
            "models": [list(x) for x in verdict.gated.models],
            "security_relaxations": [list(x) for x in verdict.gated.security_relaxations],
        },
    }


@router.get("/config-trust")
def list_trusted_configs() -> Dict[str, Any]:
    """List all approved project-local configuration digests."""
    from prep.core.config_trust import list_trusted

    return ok({"trusted": list_trusted()})


@router.get("/projects/{project_id}/config-trust")
def get_project_config_trust(project_id: str) -> Dict[str, Any]:
    """Inspect the digest-gated trust status of a project's local team_config.json."""
    from prep.core.team_config import evaluate_team_config_trust, team_config_path

    proj = _srv()._require_project(project_id)
    root = Path(proj.path).expanduser().resolve()
    cfg_path = team_config_path(root)
    verdict = evaluate_team_config_trust(root, is_interactive=False)
    return ok(_serialize_trust_evaluation(cfg_path, verdict))


@router.post("/projects/{project_id}/config-trust/approve")
def approve_project_config_trust(project_id: str) -> Dict[str, Any]:
    """Approve the current SHA-256 sensitive digest of a project's local team_config.json."""
    from prep.core.config_trust import record_trust
    from prep.core.team_config import (
        _read_confined_team_config_json,
        evaluate_team_config_trust,
    )

    proj = _srv()._require_project(project_id)
    root = Path(proj.path).expanduser().resolve()
    present, cfg_path, raw, err = _read_confined_team_config_json(root)
    if not present:
        raise ApiException(
            status_code=404,
            code="CONFIG_NOT_FOUND",
            message=f"No local team_config.json found at {cfg_path}",
            hint="Only projects with a .sourceprep/team_config.json file require config approval.",
        )
    if err is not None or raw is None:
        raise ApiException(
            status_code=400,
            code="VALIDATION_ERROR",
            message=f"Cannot approve invalid or symlinked team_config.json: {err}",
            hint="Replace any symlink with a regular JSON file inside .sourceprep/ before approving.",
        )
    before = evaluate_team_config_trust(root, is_interactive=False)
    rec = record_trust(cfg_path, before.digest)
    after = evaluate_team_config_trust(root, is_interactive=False)
    return ok({**_serialize_trust_evaluation(cfg_path, after), "trusted_at": rec.trusted_at})


@router.delete("/projects/{project_id}/config-trust")
def revoke_project_config_trust(project_id: str) -> Dict[str, Any]:
    """Revoke trust approval for a project's local team_config.json."""
    from prep.core.config_trust import revoke_trust
    from prep.core.team_config import evaluate_team_config_trust, team_config_path

    proj = _srv()._require_project(project_id)
    root = Path(proj.path).expanduser().resolve()
    cfg_path = team_config_path(root)
    revoked = revoke_trust(cfg_path)
    after = evaluate_team_config_trust(root, is_interactive=False)
    return ok({"revoked": revoked, **_serialize_trust_evaluation(cfg_path, after)})


def _deactivate_project(project_id: str) -> None:
    """Serve over MCP is exposure only.

    Turning a project off no longer stops its watcher, cancels its
    pipelines or clears its scheduler priority — automation is owned by
    ``config.auto_rebuild.enabled`` (prep.services.auto_run). Kept as the
    archive endpoint's hook.
    """
    logger.info("Project %s: Serve over MCP off (automation unchanged)", project_id)


def _activate_project(proj: Project) -> None:
    """Counterpart of ``_deactivate_project``; starts nothing."""
    logger.info("Project %s: Serve over MCP on (automation unchanged)", proj.id)


def _persist_path_weights(proj: Project, raw_weights: Dict[str, float]) -> Project:
    """Normalize and persist path_weights to project config AND repo_policy.json."""
    normalized = _normalize_path_weights(raw_weights)

    # Update project config in SQLite
    reg = _srv()._get_registry()
    new_config = dict(proj.config)
    new_config["path_weights"] = normalized
    updated = reg.update_project(proj.id, config=new_config)

    # Also persist to repo_policy.json on disk so next build picks it up
    idx_dir = project_index_dir(proj)
    pp = policy_path_for_index(idx_dir)
    policy = load_repo_policy(pp)
    if policy is not None:
        policy["path_weights"] = normalized
        write_repo_policy(pp, policy)

    # Hot-update the in-memory manifest so searches use new weights immediately
    idx = _srv()._project_indexes.get(proj.id)
    if idx is not None and idx._manifest:
        cfg = idx._manifest.get("config")
        if isinstance(cfg, dict):
            cfg["path_weights"] = normalized

    return updated


# ── Included Paths (Knowledge Scope) ─────────────────────────

@router.put("/projects/{project_id}/included_paths")
def update_included_paths(project_id: str, req: IncludedPathsRequest) -> Dict[str, Any]:
    proj = _srv()._require_project(project_id)
    updated = _persist_included_paths(proj, req.included_paths)
    return ok({
        "project": _srv()._project_to_dict(updated),
        "included_paths": updated.config.get("included_paths", []),
    })


@router.get("/projects/{project_id}/included_paths")
def get_included_paths(project_id: str) -> Dict[str, Any]:
    proj = _srv()._require_project(project_id)
    paths = proj.config.get("included_paths", [])
    return ok({"included_paths": paths})


def _notify_scope_orchestrator(project_id: str, before: set, after: set) -> None:
    """Any change to the RAG scope schedules its own debounced scoped build,
    whichever client made it (dashboard PUT, VS Code extension, MCP).

    The dashboard also calls /scope/add and /scope/remove for the same
    toggle; the orchestrator coalesces the duplicate notification.
    """
    added = sorted(after - before)
    removed = sorted(before - after)
    if not added and not removed:
        return
    try:
        from prep.api.routers.scope import _ensure_build_fn_registered
        from prep.services.scope_orchestrator import scope_orchestrator

        _ensure_build_fn_registered(project_id)
        if added:
            scope_orchestrator.on_files_added(project_id, added)
        if removed:
            scope_orchestrator.on_files_removed(project_id, removed)
    except Exception:
        logger.debug("scope orchestrator notification failed (non-fatal)", exc_info=True)


def _persist_included_paths(proj, paths: List[str]):
    """Persist included_paths to project config in SQLite.

    Uses mutate_config for atomic read-modify-write so concurrent writers
    (e.g. POST /trace/ignore racing on an exclude-click that also triggers
    a mutual-exclusion un-include) cannot clobber each other's fields.

    Bug 6.1 defense at the write path (review fix): paths that don't
    resolve to real files inside this project's root are dropped before
    storage — any client (VS Code extension, plugin, curl) can push
    focus areas, and cross-project paths stored here reach every
    consumer (MCP resources, scope filtering, hot scope reload), not
    just rules generation.

    If a pipeline is running, triggers a hot scope reload so the new
    include/exclude scope takes effect immediately.
    """
    from prep.core.rules_generator import _validate_included_paths

    validated = _validate_included_paths(Path(proj.path), list(paths or [])) or []
    # Deduplicate and sort for deterministic storage
    normalized = sorted(set(str(p) for p in validated if p))

    before = set((proj.config or {}).get("included_paths") or [])
    reg = _srv()._get_registry()
    updated = reg.mutate_config(
        proj.id,
        lambda cfg: {**cfg, "included_paths": normalized},
    )
    _notify_scope_orchestrator(proj.id, before, set(normalized))

    # P48-F34: Hot scope reload if pipeline is running
    try:
        from prep.services.pipeline_orchestrator import pipeline_orchestrator
        pipeline_orchestrator.hot_scope_reload(proj.id)
    except Exception:
        pass  # Non-fatal — patterns saved, will take effect on next run

    return updated


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, purge: bool = False) -> Dict[str, Any]:
    reg = _srv()._get_registry()

    try:
        reg.remove_project(project_id, purge=bool(purge))
    except ProjectNotFound:
        raise ApiException(
            status_code=404,
            code="PROJECT_NOT_FOUND",
            message=f"Project with ID '{project_id}' not found",
            hint="Add the project first or select an existing project.",
        )

    _srv()._project_indexes.pop(project_id, None)
    _srv()._project_trace_indexes.pop(project_id, None)
    with _srv()._project_build_lock:
        _srv()._project_build_threads.pop(project_id, None)
        _srv()._project_last_build_result.pop(project_id, None)
        _srv()._project_last_build_error.pop(project_id, None)
    with _srv()._project_trace_build_lock:
        _srv()._project_trace_build_threads.pop(project_id, None)

    return ok({"removed": True, "purged": bool(purge)})


@router.post("/projects/{project_id}/archive")
def archive_project(project_id: str) -> Dict[str, Any]:
    """Archive a project: it stays registered but is read-only until unarchived."""
    proj = _srv()._require_project(project_id)
    reg = _srv()._get_registry()
    
    new_config = dict(proj.config)
    new_config["archived"] = True
    new_config["active"] = False
    
    updated = reg.update_project(proj.id, config=new_config)
    _deactivate_project(project_id)
    
    return ok({"project": _srv()._project_to_dict(updated)})


@router.post("/projects/{project_id}/unarchive")
def unarchive_project(project_id: str) -> Dict[str, Any]:
    """Unarchive a project, making it active and writable again."""
    proj = _srv()._require_project(project_id)
    reg = _srv()._get_registry()

    new_config = dict(proj.config)
    new_config["archived"] = False
    new_config["active"] = True
    
    updated = reg.update_project(proj.id, config=new_config)
    _activate_project(updated)
    
    return ok({"project": _srv()._project_to_dict(updated)})


@router.post("/projects/validate-pointers")
def validate_pointers() -> Dict[str, Any]:
    """Validate and heal .sourceprep/project.json pointers for all projects.

    Checks every registered project and ensures its pointer file
    exists with the correct project ID. Heals mismatches automatically.

    Returns:
        - healed: projects whose pointers were created/fixed
        - stale: projects whose paths no longer exist on disk
        - ok: projects that were already correct
    """
    reg = _srv()._get_registry()
    report = reg.validate_and_heal_pointers()
    return ok(report)

