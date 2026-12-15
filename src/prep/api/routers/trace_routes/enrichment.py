"""
Trace enrichment pipeline endpoints — augment, deep-analysis, epistemic,
modules, deepening, destroy.
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from prep.api.envelope import ApiException, ok

# Both substrings must be present to identify an "object not yet initialized" RuntimeError
# (e.g. "X not initialized. Call X.init() first").  Requiring *both* prevents accidentally
# swallowing unrelated RuntimeErrors that happen to contain only one of the markers.
_NOT_INIT_MARKERS = ("not initialized", "Call ")
from prep.core.events import get_event_bus, get_progress_manager
from prep.core.project_registry import project_index_dir
from prep.services.pipeline import build_keep_set

from .shared import (
    _deep_analysis_state,
    _epistemic_state,
    _cluster_state,
    _deepening_state,
    TRACE_FILES,
    INDEX_FILES,
    ALL_DATA_FILES,
    AugmentRequest,
    DeepAnalysisRequest,
    EpistemicRunRequest,
    DeepeningRunRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["trace"])


@router.get("/projects/{project_id}/augment/status")
def augment_status_project(project_id: str) -> Dict[str, Any]:
    """Get augmentation status for a project.
    
    When augmentation is actively running, includes live progress from
    the build slot so the UI can show a real progress bar.
    """
    from prep.server import _require_project, _project_augment_status
    proj = _require_project(project_id)
    status = _project_augment_status(proj)

    # Overlay live build-slot progress when the catalogue stage is running.
    # The manifest-based augmented_nodes only updates on completion, so
    # the UI would otherwise see 0% for the entire run.
    try:
        from prep.services.build_orchestrator import build_orchestrator, BuildType, BuildPhase
        slot = build_orchestrator.status(project_id, BuildType.AUGMENT)
        if slot.phase == BuildPhase.RUNNING and slot.progress_total > 0:
            status["enabled"] = True
            status["augmented_nodes"] = slot.progress_current
            status["total_nodes"] = slot.progress_total
    except Exception:
        pass  # Non-fatal: fall back to manifest data

    return ok(status)


@router.post("/projects/{project_id}/augment/run")
def augment_run_project(project_id: str, req: AugmentRequest) -> Dict[str, Any]:
    """Run LLM augmentation on trace nodes (Phase 1, Step 2)."""
    from prep.server import _require_project_writable, _get_llm_client_for_task
    proj = _require_project_writable(project_id)

    llm_client = _get_llm_client_for_task("augmentation")
    if not llm_client:
        raise ApiException(
            status_code=409,
            code="NO_SMALL_MODEL",
            message="No model configured for augmentation",
            hint="Configure a model in AI Models settings.",
        )

    if not llm_client.is_available():
        raise ApiException(
            status_code=503,
            code="MODEL_UNAVAILABLE",
            message=f"Small model endpoint not reachable: {llm_client.endpoint_url}",
        )

    idx_dir = project_index_dir(proj)
    from prep.core import TraceAugmenter

    augmenter = TraceAugmenter(
        index_dir=idx_dir,
        repo_root=proj.path,
        llm_client=llm_client,
        project_id=project_id,
    )

    bus = get_event_bus()
    pm = get_progress_manager()
    task_id = f"augment_{project_id}"

    def progress_cb(phase: str, current: int, total: int):
        pm.update(task_id, f"Augmenting: {phase}", current, total)

    pm.update(task_id, "Starting augmentation...", 0, 1)

    def _run():
        try:
            result = augmenter.run(
                progress_callback=progress_cb,
                max_items=req.max_items,
            )
            pm.update(task_id, f"Augmentation complete: {result.augmented} nodes", 1, 1)
            bus.emit("task", {"task_id": task_id, "status": "completed"})
        except Exception as e:
            logger.error("Augmentation failed: %s", e)
            pm.update(task_id, f"Augmentation failed: {e}", 0, 1)
            bus.emit("task", {"task_id": task_id, "status": "failed"})

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return ok({"started": True, "task_id": task_id})


# ═════════════════════════════════════════════════════════════════
# Deep Analysis (Pass 2)
# ═════════════════════════════════════════════════════════════════

@router.get("/projects/{project_id}/deep-analysis/status")
def deep_analysis_status_project(project_id: str, full: bool = False) -> Dict[str, Any]:
    """Get deep analysis status for a project.

    By default returns fast manifest-only status.
    Pass ?full=true to recompute live queue stats (slower — reads all trace files).
    """
    from prep.server import _require_project, _load_ui_config
    proj = _require_project(project_id)
    idx_dir = project_index_dir(proj)

    ui_cfg = _load_ui_config()
    schedule_cfg = ui_cfg.get("deep_analysis") or {}

    from prep.core import DeepAnalysisOrchestrator, DeepAnalysisSchedule
    schedule = DeepAnalysisSchedule.from_dict(schedule_cfg)
    orchestrator = DeepAnalysisOrchestrator(
        index_dir=idx_dir,
        repo_root=proj.path,
        schedule=schedule,
    )
    result = orchestrator.status(include_queue=full)

    # Inject live running state
    state = _deep_analysis_state.get(project_id)
    if state and state.get("thread") and state["thread"].is_alive():
        result["running"] = True
        result["progress_current"] = state.get("current", 0)
        result["progress_total"] = state.get("total", 0)
        pct = (state.get("current", 0) / state["total"] * 100) if state.get("total", 0) > 0 else 0
        result["progress_pct"] = round(pct, 1)
    else:
        result["running"] = False

    return ok(result)


@router.post("/projects/{project_id}/deep-analysis/run")
def deep_analysis_run_project(project_id: str, req: DeepAnalysisRequest) -> Dict[str, Any]:
    """Run deep analysis validation (Phase 2, Step 4). Uses Tier 0 evidence only."""
    from prep.server import _require_project_writable, _get_llm_client_for_task, _load_ui_config
    proj = _require_project_writable(project_id)

    # Prevent double-run
    state = _deep_analysis_state.get(project_id)
    if state and state.get("thread") and state["thread"].is_alive():
        raise ApiException(
            status_code=409,
            code="ALREADY_RUNNING",
            message="Deep analysis is already running for this project",
        )

    llm_client = _get_llm_client_for_task("enrichment")
    if not llm_client:
        raise ApiException(
            status_code=409,
            code="NO_MODEL",
            message="No model configured for deep analysis",
            hint="Configure a model in AI Models settings.",
        )

    if not llm_client.is_available():
        raise ApiException(
            status_code=503,
            code="MODEL_UNAVAILABLE",
            message=f"Large model endpoint not reachable: {llm_client.endpoint_url}",
        )

    idx_dir = project_index_dir(proj)
    ui_cfg = _load_ui_config()
    schedule_cfg = ui_cfg.get("deep_analysis") or {}

    from prep.core import DeepAnalysisOrchestrator, DeepAnalysisSchedule
    schedule = DeepAnalysisSchedule.from_dict(schedule_cfg)

    # Apply request overrides
    if req.max_items is not None:
        schedule.budget_max_items = req.max_items
    if req.max_tokens is not None:
        schedule.budget_max_tokens = req.max_tokens
    if req.max_minutes is not None:
        schedule.budget_max_minutes = req.max_minutes

    orchestrator = DeepAnalysisOrchestrator(
        index_dir=idx_dir,
        repo_root=proj.path,
        schedule=schedule,
    )

    bus = get_event_bus()
    pm = get_progress_manager()
    task_id = f"deep_analysis_{project_id}"

    # Set up cancel flag and running state
    cancel_event = threading.Event()
    run_state: Dict[str, Any] = {"thread": None, "cancel": cancel_event, "current": 0, "total": 0}
    _deep_analysis_state[project_id] = run_state

    def progress_cb(phase: str, current: int, total: int):
        run_state["current"] = current
        run_state["total"] = total
        pm.update(task_id, f"Deep analysis: {phase}", current, total)

    pm.update(task_id, "Starting deep analysis (Tier 0 evidence)...", 0, 1)

    def _run():
        try:
            result = orchestrator.run(
                llm_client=llm_client,
                progress_callback=progress_cb,
                cancel_event=cancel_event,
            )
            msg = (
                f"Deep analysis complete: {result.items_validated} validated "
                f"({result.items_confirmed} confirmed, {result.items_corrected} corrected, "
                f"{result.items_rejected} rejected)"
            )
            pm.update(task_id, msg, 1, 1)
            bus.emit("task", {"task_id": task_id, "status": "completed"})
        except Exception as e:
            logger.error("Deep analysis failed: %s", e)
            pm.update(task_id, f"Deep analysis failed: {e}", 0, 1)
            bus.emit("task", {"task_id": task_id, "status": "failed"})
        finally:
            # Clean up state so status() reports running=False
            if _deep_analysis_state.get(project_id) is run_state:
                _deep_analysis_state.pop(project_id, None)

    t = threading.Thread(target=_run, daemon=True)
    run_state["thread"] = t
    t.start()
    return ok({"started": True, "task_id": task_id})


@router.post("/projects/{project_id}/deep-analysis/cancel")
def deep_analysis_cancel_project(project_id: str) -> Dict[str, Any]:
    """Cancel a running deep analysis."""
    from prep.server import _require_project_writable
    _require_project_writable(project_id)
    state = _deep_analysis_state.get(project_id)
    if not state or not state.get("thread") or not state["thread"].is_alive():
        raise ApiException(
            status_code=409,
            code="NOT_RUNNING",
            message="No deep analysis is currently running for this project",
        )
    state["cancel"].set()
    logger.info("Deep analysis cancel requested for project %s", project_id)
    return ok({"cancelled": True})


# ═════════════════════════════════════════════════════════════════
# Epistemic Enrichment (Pass 2b)
# ═════════════════════════════════════════════════════════════════

@router.get("/projects/{project_id}/epistemic/status")
def epistemic_status_project(project_id: str) -> Dict[str, Any]:
    """Get epistemic enrichment status for a project."""
    from prep.server import _require_project
    proj = _require_project(project_id)
    idx_dir = project_index_dir(proj)
    epistemic_path = idx_dir / "trace_epistemic.jsonl"
    manifest_path = idx_dir / "trace_epistemic_manifest.json"

    def _fast_count(path: Path, pattern: str = None) -> int:
        if not path.exists(): return 0
        try:
            if pattern is None:
                with open(path, "rb") as f:
                    return sum(1 for _ in f)
            else:
                pat_bytes = pattern.encode("utf-8")
                with open(path, "rb") as f:
                    return sum(1 for line in f if pat_bytes in line)
        except Exception: return 0

    total_file_nodes = 0
    total_nodes = 0
    nodes_manifest = idx_dir / "trace_nodes_manifest.json"
    if nodes_manifest.exists():
        try:
            with open(nodes_manifest, "r", encoding="utf-8") as f:
                data = json.load(f)
                total_file_nodes = data.get("quality", {}).get("total_items", 0)
        except Exception: pass

    # Total nodes (all kinds) — the denominator for enrichment percentage
    total_nodes = _fast_count(idx_dir / "trace_nodes.jsonl")

    # Canonical fallback: trace_manifest.json["file_hashes"] has one entry
    # per parsed file = one kind:file node. The previous fallback grepped
    # the jsonl for '"kind":"file"' (compact JSON only); pretty-printed
    # output ("kind": "file") returned 0 and made the panel show absurd
    # ratios when total_nodes leaked into the denominator.
    if total_file_nodes == 0:
        trace_manifest_path = idx_dir / "trace_manifest.json"
        if trace_manifest_path.exists():
            try:
                with open(trace_manifest_path, "r", encoding="utf-8") as f:
                    tm = json.load(f)
                    file_hashes = tm.get("file_hashes") or {}
                    if file_hashes:
                        total_file_nodes = len(file_hashes)
            except Exception: pass

    if not epistemic_path.exists():
        result: Dict[str, Any] = {
            "enabled": False,
            "enriched_nodes": 0,
            "total_file_nodes": total_file_nodes,
            "total_nodes": total_nodes,
            "avg_confidence": 0.0,
        }
    else:
        avg_conf = 0.0
        if manifest_path.exists():
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    avg_conf = data.get("quality", {}).get("avg_confidence", 0.0)
            except Exception: pass

        # GS-4: derive enriched count from disk, not manifest counter.
        # The manifest's "processed" is a monotonic running total that
        # includes orphan entries for files no longer in the graph.
        disk_count = _fast_count(epistemic_path)
        display_count = min(disk_count, total_file_nodes) if total_file_nodes > 0 else disk_count

        result = {
            "enabled": True,
            "enriched_nodes": display_count,
            "total_file_nodes": total_file_nodes,
            "total_nodes": total_nodes,
            "avg_confidence": round(avg_conf, 3),
        }

    # Inject live running state — check legacy threads first
    state = _epistemic_state.get(project_id)
    if state and state.get("thread") and state["thread"].is_alive():
        result["running"] = True
        result["progress_current"] = state.get("current", 0)
        result["progress_total"] = state.get("total", 0)
    else:
        result["running"] = False

    # Two running signals:
    # - "running": True only when Stage 5 (Epistemic) specifically is active
    #   (used by computeEpistemicState for the stage row icon)
    # - "pipeline_running": True when ANY deep enrichment stage (5-8) is active
    #   (used by DeepCoverageBar to keep the bar spinning)
    result["pipeline_running"] = False

    try:
        from prep.services.pipeline_orchestrator import pipeline_orchestrator
        pipe_status = pipeline_orchestrator.status(project_id)
        deep_run = pipe_status.get("deep_enrichment")

        if deep_run and deep_run.get("phase") == "running":
            # The overall deep pipeline is running
            result["pipeline_running"] = True
            current_stage = deep_run.get("current_stage")

            # Only mark Stage 5 as "running" if we are specifically on that stage
            if current_stage == "enrichment":
                result["running"] = True
                stages = pipe_status.get("stages", {})
                slot = stages.get("enrichment") or {}
                prog = slot.get("progress")
                if prog:
                    result["progress_current"] = prog.get("current", 0)
                    result["progress_total"] = prog.get("total", 0)

    except Exception:
        # Fallback to just checking the single slot if pipeline check fails
        try:
            from prep.services.build_orchestrator import build_orchestrator, BuildType, BuildPhase
            slot = build_orchestrator.status(project_id, BuildType.EPISTEMIC)
            if slot.phase == BuildPhase.RUNNING:
                result["running"] = True
                result["pipeline_running"] = True
                if slot.progress_total > 0:
                    result["progress_current"] = slot.progress_current
                    result["progress_total"] = slot.progress_total
        except Exception:
            pass

    return ok(result)


@router.post("/projects/{project_id}/epistemic/run")
def epistemic_run_project(project_id: str, req: EpistemicRunRequest) -> Dict[str, Any]:
    """Run epistemic enrichment (Pass 2) using the large model."""
    from prep.server import _require_project_writable, _get_llm_client_for_task
    proj = _require_project_writable(project_id)

    state = _epistemic_state.get(project_id)
    if state and state.get("thread") and state["thread"].is_alive():
        raise ApiException(status_code=409, code="ALREADY_RUNNING", message="Epistemic enrichment already running")

    llm_client = _get_llm_client_for_task("enrichment")
    if not llm_client:
        raise ApiException(status_code=409, code="NO_MODEL", message="No model configured", hint="Configure a model in AI Models settings.")
    if not llm_client.is_available():
        raise ApiException(status_code=503, code="MODEL_UNAVAILABLE", message=f"Model endpoint not reachable: {llm_client.endpoint_url}")

    idx_dir = project_index_dir(proj)
    from prep.core import EpistemicEnricher

    enricher = EpistemicEnricher(
        llm=llm_client,
        repo_root=Path(proj.path),
        index_dir=idx_dir,
        project_id=project_id,
    )

    bus = get_event_bus()
    pm = get_progress_manager()
    task_id = f"epistemic_{project_id}"
    run_state: Dict[str, Any] = {"thread": None, "current": 0, "total": 0}
    _epistemic_state[project_id] = run_state

    def progress_cb(phase: str, current: int, total: int):
        run_state["current"] = current
        run_state["total"] = total
        pm.update(task_id, f"Epistemic enrichment: {phase}", current, total)

    pm.update(task_id, "Starting epistemic enrichment (14b)...", 0, 1)

    def _run():
        try:
            result = enricher.run(progress_callback=progress_cb, max_items=req.max_items)
            pm.update(task_id, f"Epistemic enrichment complete: {result.get('enriched_this_run', 0)} nodes", 1, 1)
            bus.emit("task", {"task_id": task_id, "status": "completed"})
        except Exception as e:
            logger.error("Epistemic enrichment failed: %s", e)
            pm.update(task_id, f"Epistemic enrichment failed: {e}", 0, 1)
            bus.emit("task", {"task_id": task_id, "status": "failed"})
        finally:
            if _epistemic_state.get(project_id) is run_state:
                _epistemic_state.pop(project_id, None)

    t = threading.Thread(target=_run, daemon=True)
    run_state["thread"] = t
    t.start()
    return ok({"started": True, "task_id": task_id})


# ═════════════════════════════════════════════════════════════════
# Cluster / Module Synthesis (Pass 3)
# ═════════════════════════════════════════════════════════════════

@router.get("/projects/{project_id}/modules/status")
def modules_status_project(project_id: str) -> Dict[str, Any]:
    """Get cluster/module synthesis status for a project."""
    from prep.server import _require_project
    proj = _require_project(project_id)
    idx_dir = project_index_dir(proj)
    modules_path = idx_dir / "trace_modules.jsonl"

    if not modules_path.exists():
        result: Dict[str, Any] = {"enabled": False, "module_count": 0, "total_files_clustered": 0, "last_run_at": None}
    else:
        manifest_path = idx_dir / "trace_modules_manifest.json"
        count = 0
        total_files = 0
        last_run = None
        if manifest_path.exists():
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    last_run = data.get("finished_at")
                    # Modules manifest might not have internal stats, so we fast-count
            except Exception: pass
            
        try:
            with open(modules_path, "rb") as f:
                count = sum(1 for _ in f)
        except Exception: pass
        result = {"enabled": True, "module_count": count, "total_files_clustered": count, "last_run_at": last_run}

    state = _cluster_state.get(project_id)
    if state and state.get("thread") and state["thread"].is_alive():
        result["running"] = True
    else:
        result["running"] = False

    # Overlay pipeline build-slot progress (pipeline-managed runs)
    try:
        from prep.services.build_orchestrator import build_orchestrator, BuildType, BuildPhase
        slot = build_orchestrator.status(project_id, BuildType.CLUSTER)
        if slot.phase == BuildPhase.RUNNING:
            result["running"] = True
            if slot.progress_total > 0:
                result["progress_current"] = slot.progress_current
                result["progress_total"] = slot.progress_total
    except Exception:
        pass  # Non-fatal

    return ok(result)


@router.post("/projects/{project_id}/modules/run")
def modules_run_project(project_id: str) -> Dict[str, Any]:
    """Run cluster synthesis (Pass 3) using the large model."""
    from prep.server import _require_project_writable, _get_llm_client_for_task
    proj = _require_project_writable(project_id)

    state = _cluster_state.get(project_id)
    if state and state.get("thread") and state["thread"].is_alive():
        raise ApiException(status_code=409, code="ALREADY_RUNNING", message="Cluster synthesis already running")

    llm_client = _get_llm_client_for_task("clustering")
    if not llm_client:
        raise ApiException(status_code=409, code="NO_MODEL", message="No model configured")
    if not llm_client.is_available():
        raise ApiException(status_code=503, code="MODEL_UNAVAILABLE", message=f"Model endpoint not reachable: {llm_client.endpoint_url}")

    idx_dir = project_index_dir(proj)
    from prep.core import ClusterSynthesizer

    synthesizer = ClusterSynthesizer(llm=llm_client, index_dir=idx_dir, project_id=project_id)

    bus = get_event_bus()
    pm = get_progress_manager()
    task_id = f"cluster_{project_id}"
    run_state: Dict[str, Any] = {"thread": None}
    _cluster_state[project_id] = run_state

    pm.update(task_id, "Starting cluster synthesis...", 0, 1)

    def _run():
        try:
            result = synthesizer.run()
            pm.update(task_id, f"Cluster synthesis complete: {result.get('synthesized', 0)} modules", 1, 1)
            bus.emit("task", {"task_id": task_id, "status": "completed"})
        except Exception as e:
            logger.error("Cluster synthesis failed: %s", e)
            pm.update(task_id, f"Cluster synthesis failed: {e}", 0, 1)
            bus.emit("task", {"task_id": task_id, "status": "failed"})
        finally:
            if _cluster_state.get(project_id) is run_state:
                _cluster_state.pop(project_id, None)

    t = threading.Thread(target=_run, daemon=True)
    run_state["thread"] = t
    t.start()
    return ok({"started": True, "task_id": task_id})


# ═════════════════════════════════════════════════════════════════
# Deepening Loop (Pass 4+)
# ═════════════════════════════════════════════════════════════════

@router.get("/projects/{project_id}/deepening/status")
def deepening_status_project(project_id: str) -> Dict[str, Any]:
    """Get deepening loop status for a project."""
    from prep.server import _require_project
    proj = _require_project(project_id)
    idx_dir = project_index_dir(proj)

    # Compute epistemic scores to get convergence info — but only if
    # clustering has produced modules.  Without modules, deepening hasn't
    # meaningfully run and showing epistemic scores here is misleading.
    # Coerce NaN/inf → 0.0. Python's json.dump emits literal NaN (non-standard
    # JSON); browsers' JSON.parse accepts it and passes NaN through to React,
    # where `Math.round(NaN * 100)` renders as "NaN% settled · avg NaN%".
    # Seen after an aborted deepening run left quality stats partially written.
    def _finite(value: Any, default: float = 0.0) -> float:
        try:
            f = float(value)
        except (TypeError, ValueError):
            return default
        if f != f or f == float("inf") or f == float("-inf"):
            return default
        return f

    result: Dict[str, Any] = {"running": False}
    try:
        manifest_path = idx_dir / "deepening_manifest.json"
        if manifest_path.exists():
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                quality = data.get("quality", {})
                result["total_scored"] = int(_finite(quality.get("total_items", 0)))
                result["settled_count"] = int(_finite(quality.get("processed", 0)))
                result["settled_ratio"] = _finite(quality.get("success_rate", 0.0))
                result["avg_score"] = _finite(quality.get("avg_confidence", 0.0))
                result["min_score"] = _finite(quality.get("min_confidence", 0.0))
                result["max_score"] = _finite(quality.get("max_confidence", 0.0))
        else:
            result["total_scored"] = 0
            result["settled_count"] = 0
            result["settled_ratio"] = 0.0
            result["avg_score"] = 0.0
            result["min_score"] = 0.0
            result["max_score"] = 0.0
    except Exception:
        result["total_scored"] = 0

    state = _deepening_state.get(project_id)
    if state and state.get("thread") and state["thread"].is_alive():
        result["running"] = True
        result["iteration"] = state.get("iteration", 0)
        result["max_iterations"] = state.get("max_iterations", 10)
    else:
        result["running"] = False

    # Overlay pipeline build-slot progress (pipeline-managed runs)
    try:
        from prep.services.build_orchestrator import build_orchestrator, BuildType, BuildPhase
        slot = build_orchestrator.status(project_id, BuildType.DEEPENING)
        if slot.phase == BuildPhase.RUNNING:
            result["running"] = True
            if slot.progress_total > 0:
                result["progress_current"] = slot.progress_current
                result["progress_total"] = slot.progress_total
                result["iteration"] = slot.progress_current
                result["max_iterations"] = slot.progress_total
    except Exception:
        pass  # Non-fatal

    return ok(result)


@router.post("/projects/{project_id}/deepening/run")
def deepening_run_project(project_id: str, req: DeepeningRunRequest) -> Dict[str, Any]:
    """Run continuous deepening loop (Pass 4+)."""
    from prep.server import _require_project_writable, _get_llm_client_for_task
    proj = _require_project_writable(project_id)

    state = _deepening_state.get(project_id)
    if state and state.get("thread") and state["thread"].is_alive():
        raise ApiException(status_code=409, code="ALREADY_RUNNING", message="Deepening loop already running")

    llm_client = _get_llm_client_for_task("deepening")
    if not llm_client:
        raise ApiException(status_code=409, code="NO_MODEL", message="No model configured")
    if not llm_client.is_available():
        raise ApiException(status_code=503, code="MODEL_UNAVAILABLE", message=f"Model endpoint not reachable: {llm_client.endpoint_url}")

    idx_dir = project_index_dir(proj)
    from prep.core import EpistemicEnricher, DeepeningLoop

    enricher = EpistemicEnricher(
        llm=llm_client,
        repo_root=Path(proj.path),
        index_dir=idx_dir,
        project_id=project_id,
    )

    loop = DeepeningLoop(
        enricher=enricher,
        index_dir=idx_dir,
        max_iterations=req.max_iterations or 10,
        batch_size=req.batch_size or 20,
        project_id=project_id,
    )

    bus = get_event_bus()
    pm = get_progress_manager()
    task_id = f"deepening_{project_id}"
    run_state: Dict[str, Any] = {"thread": None, "iteration": 0, "max_iterations": req.max_iterations or 10}
    _deepening_state[project_id] = run_state

    pm.update(task_id, "Starting deepening loop...", 0, 1)

    def progress_cb(phase: str, current: int, total: int):
        run_state["iteration"] = current
        pm.update(task_id, f"Deepening: {phase}", current, total)

    def _run():
        try:
            result = loop.run(progress_callback=progress_cb)
            conv = result.convergence or {}
            reason = conv.get("reason", "unknown")
            pm.update(task_id, f"Deepening complete: {result.iterations} iterations, {reason}", 1, 1)
            bus.emit("task", {"task_id": task_id, "status": "completed"})
        except Exception as e:
            logger.error("Deepening loop failed: %s", e)
            pm.update(task_id, f"Deepening failed: {e}", 0, 1)
            bus.emit("task", {"task_id": task_id, "status": "failed"})
        finally:
            if _deepening_state.get(project_id) is run_state:
                _deepening_state.pop(project_id, None)

    t = threading.Thread(target=_run, daemon=True)
    run_state["thread"] = t
    t.start()
    return ok({"started": True, "task_id": task_id})


# ═════════════════════════════════════════════════════════════════
# Destroy (full reset only — Reset Graph removed, see index/destroy)
# ═════════════════════════════════════════════════════════════════
# Reset Graph was a strict subset of Reset All and made selfheal
# harder to reason about. Use DELETE /projects/{id}/index/destroy
# for a clean wipe; it now also writes a reset barrier that blocks
# selfheal resurrection until the next finalize completes.


# ── Selective Reset (Developer Tools — Phase 47) ─────────────────

ATLAS_FILES = [
    "atlas.json",
    "atlas_prev.json",
    "atlas_manifest.json",
    "atlas_segments_manifest.json",
    "atlas_routing.json",
    "atlas_routing_embeddings.npy",
    "atlas_updated.signal",
]

ATLAS_DIRS = ["atlas_roles"]

GROUP_REASONING_FILES = [
    "trace_group_reasoning.jsonl",
    "group_reasoning_manifest.json",
]

DEEP_ENRICHMENT_FILES = [
    # Deep Reasoning (Epistemic)
    "trace_epistemic.jsonl",
    "trace_epistemic_manifest.json",
    # Group Reasoning
    "trace_group_reasoning.jsonl",
    "group_reasoning_manifest.json",
    # Module Synthesis
    "trace_modules.jsonl",
    "trace_modules_manifest.json",
    # Atlas Building
    "atlas.json",
    "atlas_prev.json",
    "atlas_manifest.json",
    "atlas_segments_manifest.json",
    "atlas_routing.json",
    "atlas_routing_embeddings.npy",
    "atlas_updated.signal",
    # Deepening
    "deepening_manifest.json",
    # Deep Knowledge
    "deep_knowledge_manifest.json",
    # Pipeline run metadata (prevents stale resume decisions)
    "pipeline_run_metadata.json",
    # NOTE: Knowledge Embedding files (knowledge_documents.json, knowledge_embeddings.npy,
    # knowledge_manifest.json) are intentionally NOT deleted here because they are shared
    # with Fast Sync stage 5. The Deep Knowledge Embedding stage will rebuild them
    # automatically from the new enrichment data when it runs.
]

DEEP_ENRICHMENT_DIRS = ["atlas_roles"]


def _backup_files_if_debug(idx_dir, file_list: list, label: str) -> Optional[str]:
    """If developer_debug_mode is enabled, copy affected files to a timestamped backup dir.

    Returns the backup directory path (relative) if created, None otherwise.
    """
    import shutil
    from datetime import datetime
    try:
        from prep.server import _load_ui_config
        ui_cfg = _load_ui_config()
        debug_on = ui_cfg.get("developer_debug_mode", False)
        logger.info("_backup_files_if_debug: developer_debug_mode=%s", debug_on)
        if not debug_on:
            return None
    except Exception as e:
        logger.warning("_backup_files_if_debug: failed to read config: %s", e)
        return None

    # Check if any files actually exist to backup
    existing = [idx_dir / f for f in file_list if (idx_dir / f).exists()]
    if not existing:
        return None

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = idx_dir / "backups" / f"{label.replace(' ', '_')}_{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    for fp in existing:
        try:
            shutil.copy2(fp, backup_dir / fp.name)
        except Exception as e:
            logger.warning("Backup failed for %s: %s", fp.name, e)

    logger.info("Debug backup: saved %d files to %s", len(existing), backup_dir.relative_to(idx_dir))
    return str(backup_dir.relative_to(idx_dir))


def _selective_delete(project_id: str, file_list: list, label: str, dirs: list | None = None) -> Dict[str, Any]:
    """Delete specific files (and optionally directories) for a project.

    Uses _require_project (not _require_project_writable) so developer tools
    can reset data on inactive projects too.
    """
    from prep.server import (
        _require_project, _is_project_trace_building, _project_trace_indexes,
    )
    proj = _require_project(project_id)

    if _is_project_trace_building(project_id):
        raise ApiException(status_code=409, code="PIPELINE_RUNNING", message=f"Cannot reset {label} while pipeline is running")

    for state_map, state_label in [
        (_deep_analysis_state, "deep analysis"),
        (_epistemic_state, "epistemic enrichment"),
        (_cluster_state, "cluster synthesis"),
        (_deepening_state, "deepening loop"),
    ]:
        state = state_map.get(project_id)
        if state and state.get("thread") and state["thread"].is_alive():
            raise ApiException(status_code=409, code="PIPELINE_RUNNING", message=f"Cannot reset {label} while {state_label} is running")

    idx_dir = project_index_dir(proj)

    # Backup before delete when debug mode is on
    backup_path = _backup_files_if_debug(idx_dir, file_list, label)

    deleted: list[str] = []
    errors: list[str] = []

    for fname in file_list:
        fp = idx_dir / fname
        if fp.exists():
            try:
                fp.unlink()
                deleted.append(fname)
            except Exception as e:
                errors.append(f"{fname}: {e}")

    # Clean up directories if specified
    if dirs:
        import shutil
        for dirname in dirs:
            dp = idx_dir / dirname
            if dp.is_dir():
                try:
                    shutil.rmtree(dp)
                    deleted.append(f"{dirname}/")
                except Exception as e:
                    errors.append(f"{dirname}/: {e}")

    # Invalidate in-memory trace cache so next load picks up the change
    _project_trace_indexes.pop(project_id, None)

    logger.info("Selective reset (%s) for %s: deleted %d files, %d errors", label, project_id, len(deleted), len(errors))
    result: Dict[str, Any] = {"deleted": deleted, "errors": errors}
    if backup_path:
        result["backup"] = backup_path
    return ok(result)


def _raise_if_rollback_in_progress(project_id: str) -> None:
    from prep.api.routers.pipeline import _raise_if_rollback_in_progress as check

    check(project_id)


def _raise_rollback_in_progress(message: str | None = None) -> None:
    from prep.api.routers.pipeline import _raise_rollback_in_progress as refuse

    refuse(message)


def _selective_reset_with_barrier(
    project_id: str,
    *,
    file_list: list,
    label: str,
    dirs: list | None = None,
    barrier_reason: str,
    barrier_scope: str,
    clear_antibodies: bool = False,
) -> Dict[str, Any]:
    """Run pre-flight checks, write a reset barrier, clear antibodies if requested, then delete."""
    from prep.server import _is_project_trace_building, _require_project
    from prep.services.pipeline.recovery import write_reset_barrier

    _require_project(project_id)
    _raise_if_rollback_in_progress(project_id)

    if _is_project_trace_building(project_id):
        raise ApiException(
            status_code=409,
            code="PIPELINE_RUNNING",
            message=f"Cannot reset {label} while pipeline is running",
        )

    for state_map, state_label in [
        (_deep_analysis_state, "deep analysis"),
        (_epistemic_state, "epistemic enrichment"),
        (_cluster_state, "cluster synthesis"),
        (_deepening_state, "deepening loop"),
    ]:
        state = state_map.get(project_id)
        if state and state.get("thread") and state["thread"].is_alive():
            raise ApiException(
                status_code=409,
                code="PIPELINE_RUNNING",
                message=f"Cannot reset {label} while {state_label} is running",
            )

    if not write_reset_barrier(project_id, reason=barrier_reason, scope=barrier_scope):
        raise ApiException(
            status_code=500,
            code="BARRIER_WRITE_FAILED",
            message="Could not write reset barrier — refusing to proceed",
        )
    if clear_antibodies:
        try:
            from prep.services.antibody_store import antibody_store
            antibody_store.clear_project(project_id)
        except Exception:
            logger.debug("antibody_store.clear_project failed (non-fatal)", exc_info=True)
    return _selective_delete(project_id, file_list, label, dirs=dirs)


@router.delete("/projects/{project_id}/atlas/destroy")
def atlas_destroy(project_id: str) -> Dict[str, Any]:
    """Delete only the atlas data for a project.

    Writes a finalize-scope reset barrier so selfheal will not resurrect
    deleted atlas outputs with stub manifests on the next pipeline run.
    """
    return _selective_reset_with_barrier(
        project_id,
        label="atlas",
        file_list=ATLAS_FILES,
        dirs=ATLAS_DIRS,
        barrier_reason="atlas_reset",
        barrier_scope="finalize",
        clear_antibodies=False,
    )


@router.delete("/projects/{project_id}/group-reasoning/destroy")
def group_reasoning_destroy(project_id: str) -> Dict[str, Any]:
    """Delete only group reasoning data for a project."""
    return _selective_reset_with_barrier(
        project_id,
        label="group reasoning",
        file_list=GROUP_REASONING_FILES,
        dirs=[],
        barrier_reason="group_reasoning_reset",
        barrier_scope="enrichment",
        clear_antibodies=False,
    )


@router.delete("/projects/{project_id}/deep-enrichment/destroy")
def deep_enrichment_destroy(project_id: str) -> Dict[str, Any]:
    """Delete all 6 deep enrichment stages for a project (dev-tool surgical reset).

    Removes: epistemic, group reasoning, modules, atlas, deepening, and deep
    knowledge manifests. Preserves: structural graph, augmentation, inferred
    edges (fast sync stages), concepts and observations.

    Writes a reset barrier + clears derived antibodies (finalize data
    will be stale once deep enrichment re-runs, so the antibodies that
    were derived from the old concepts are no longer meaningful).

    For a full Danger-Zone "Reset Enrichment" (which ALSO wipes finalize
    stages 11-15 and clears concept_store), use
    DELETE /projects/{id}/enrichment/full-reset.
    """
    return _selective_reset_with_barrier(
        project_id,
        label="deep enrichment",
        file_list=DEEP_ENRICHMENT_FILES,
        dirs=DEEP_ENRICHMENT_DIRS,
        barrier_reason="deep_enrichment_reset",
        barrier_scope="enrichment",
        clear_antibodies=True,
    )


# ═════════════════════════════════════════════════════════════════
# Scoped Danger-Zone resets (stages 6-15 or 11-15 only)
# ═════════════════════════════════════════════════════════════════
# Same safety level as index/destroy (watcher stop, SQLite cleanup,
# reset barrier) but leave fast-sync (stages 1-5) untouched so the
# next pipeline run picks up from the beginning of the reset group.
#
# FINALIZE_FILES / FINALIZE_DIRS / ENRICHMENT_FULL_FILES / ENRICHMENT_FULL_DIRS
# were removed in Phase 120: enrichment_full_reset and finalize_full_reset now
# use build_keep_set(scope) + an allowlist wipe instead of explicit file lists.
# See _scoped_full_reset below.

# CodeIndex (Knowledge Scope) — the RAG embedding database for verbatim source.
# These four canonical files are the on-disk footprint of
# `prep.core.index.CodeIndex` (src/prep/core/index.py:134-137), plus their
# SQLite WAL/SHM/journal companions (only present when fts.sqlite3 is in WAL
# mode). Resetting them is independent of the trace pipeline, atlas, concepts,
# observations, audit, antibodies, watcher, and project config.
CODE_INDEX_FILES = [
    "documents.json",
    "embeddings.npy",
    "manifest.json",
    "fts.sqlite3",
    "fts.sqlite3-wal",
    "fts.sqlite3-shm",
    "fts.sqlite3-journal",
]

# Subdirectories that hold parallel CodeIndex copies for team-sync mode (Phase
# 06). `remote/` is the shared team index downloaded from object storage;
# `local_deltas/` is the local-edit override layer that LayeredCodeIndex merges
# on top of `remote/`. A CodeIndex reset wipes both. Embedded-mode projects
# don't have these directories; iteration safely no-ops.
CODE_INDEX_DIRS = ["local_deltas", "remote"]


def _scoped_full_reset(
    project_id: str,
    *,
    label: str,
    scope: str,
    barrier_reason: str,
    journal_groups: set[str],
    knowledge_invalidate_scope: str,
) -> Dict[str, Any]:
    """Scoped clean-slate reset.

    Wipes everything in the project index dir except the allowlist for the
    given scope (stages 1-5 outputs for "enrichment", 1-10 for "finalize"),
    plus PROJECT_META. Cleans associated SQLite stores, in-memory caches,
    and the pipeline journal. Writes a reset barrier so selfheal cannot
    resurrect cleared data and stage-internal reuse paths skip prior outputs.

    Cleanup failures (store wipes, journal delete, KnowledgeIndex invalidate)
    are FATAL -- the endpoint returns 500 with detail and the barrier remains
    so partial state can't be misinterpreted as clean. Per-file unlink errors
    during the disk wipe are collected; if any occur, the response is
    returned with HTTP 207 Multi-Status.
    """
    import shutil

    from prep.server import (
        _require_project_writable, _is_project_trace_building,
        _project_trace_indexes,
    )
    proj = _require_project_writable(project_id)
    # Before any write: never under a rebuild rollback's restore.
    _raise_if_rollback_in_progress(project_id)

    # ── 1. PRE-FLIGHT ──────────────────────────────────────────────
    if _is_project_trace_building(project_id):
        raise ApiException(
            status_code=409, code="PIPELINE_RUNNING",
            message=f"Cannot reset {label} while pipeline is running",
        )
    for state_map, state_label in [
        (_deep_analysis_state, "deep analysis"),
        (_epistemic_state, "epistemic enrichment"),
        (_cluster_state, "cluster synthesis"),
        (_deepening_state, "deepening loop"),
    ]:
        state = state_map.get(project_id)
        if state and state.get("thread") and state["thread"].is_alive():
            raise ApiException(
                status_code=409, code="PIPELINE_RUNNING",
                message=f"Cannot reset {label} while {state_label} is running",
            )

    idx_dir = project_index_dir(proj)

    # ── 2. WRITE BARRIER FIRST (atomicity primitive) ───────────────
    from prep.services.pipeline.recovery import write_reset_barrier
    if not write_reset_barrier(project_id, reason=barrier_reason, scope=scope):
        raise ApiException(
            status_code=500, code="BARRIER_WRITE_FAILED",
            message="Could not write reset barrier — refusing to proceed",
        )

    # Phase 128: Invalidate the build-success marker BEFORE wiping outputs.
    # If the wipe fails partway, the marker is already gone — the safe
    # direction. Without this, a partial reset could leave the marker on
    # disk pointing at incomplete data and Phase 61B would skip recovery
    # despite the corruption.
    from prep.services.pipeline.recovery import RecoveryManager
    RecoveryManager.invalidate_build_success_marker(project_id)

    # ── 3. STOP IN-FLIGHT WORK ─────────────────────────────────────
    from prep.services.pipeline.orchestrator import RebuildRollbackInProgress

    try:
        from prep.services.pipeline_orchestrator import pipeline_orchestrator
        pipeline_orchestrator.clear_project(project_id)
    except RebuildRollbackInProgress as exc:
        # A rollback took the fence after the check above and outlasted the
        # wait: refuse before the wipe rather than wipe under its restore.
        _raise_rollback_in_progress(str(exc))
    except Exception as e:
        logger.warning(
            "orchestrator.clear_project failed (continuing): %s", e, exc_info=True,
        )
    _project_trace_indexes.pop(project_id, None)

    # ── 4. DEBUG BACKUP (best-effort) ──────────────────────────────
    keep_set = build_keep_set(scope)
    deleted: list[str] = []
    errors: list[str] = []
    backup_path: Optional[str] = None
    try:
        delete_targets = []
        if idx_dir.is_dir():
            delete_targets = [
                p.name for p in idx_dir.iterdir()
                if p.is_file() and p.name not in keep_set and p.name != ".reset_barrier"
            ]
        backup_path = _backup_files_if_debug(idx_dir, delete_targets, barrier_reason)
    except Exception as e:
        logger.warning(
            "Debug backup failed (continuing without backup): %s", e, exc_info=True,
        )

    # ── 5. WIPE DISK (allowlist) ───────────────────────────────────
    if idx_dir.is_dir():
        for entry in idx_dir.iterdir():
            if entry.name in keep_set:
                continue
            if entry.name == ".reset_barrier":
                continue  # don't wipe the barrier we just wrote
            if entry.name == ".checkpoints":
                continue  # handled separately at the end
            try:
                if entry.is_dir():
                    shutil.rmtree(entry)
                    deleted.append(entry.name + "/")
                else:
                    entry.unlink()
                    deleted.append(entry.name)
            except Exception as e:
                errors.append(f"{entry.name}: {e}")

    # ── 6. WIPE STORES (FATAL on failure) ──────────────────────────
    # An uninitialized store means no data to clear — treat as no-op, not
    # fatal. Fatal = store is initialized but the clear operation fails (DB
    # corruption, lock contention, etc.).
    cleanup_errors: dict[str, str] = {}

    try:
        from prep.services.pipeline_journal import journal
        journal.delete_runs(project_id, groups=journal_groups)
    except RuntimeError as e:
        if all(m in str(e) for m in _NOT_INIT_MARKERS):
            logger.debug("pipeline_journal not initialized, skipping delete_runs")
        else:
            cleanup_errors["pipeline_journal"] = repr(e)
            logger.error("journal.delete_runs failed", exc_info=True)
    except Exception as e:
        cleanup_errors["pipeline_journal"] = repr(e)
        logger.error("journal.delete_runs failed", exc_info=True)

    try:
        from prep.services.concept_store import concept_store
        concept_store.clear_project(project_id)
    except RuntimeError as e:
        if all(m in str(e) for m in _NOT_INIT_MARKERS):
            logger.debug("concept_store not initialized, skipping clear_project")
        else:
            cleanup_errors["concept_store"] = repr(e)
            logger.error("concept_store.clear_project failed", exc_info=True)
    except Exception as e:
        cleanup_errors["concept_store"] = repr(e)
        logger.error("concept_store.clear_project failed", exc_info=True)

    try:
        from prep.services.antibody_store import antibody_store
        antibody_store.clear_project(project_id)
    except RuntimeError as e:
        if all(m in str(e) for m in _NOT_INIT_MARKERS):
            logger.debug("antibody_store not initialized, skipping clear_project")
        else:
            cleanup_errors["antibody_store"] = repr(e)
            logger.error("antibody_store.clear_project failed", exc_info=True)
    except Exception as e:
        cleanup_errors["antibody_store"] = repr(e)
        logger.error("antibody_store.clear_project failed", exc_info=True)

    if knowledge_invalidate_scope == "enrichment":
        try:
            from prep.core import KnowledgeIndex
            from prep.services.embedder_factory import create_embedder
            ki = KnowledgeIndex(idx_dir, create_embedder(), project_id=project_id)
            ki.invalidate()
        except Exception as e:
            cleanup_errors["knowledge_index"] = repr(e)
            logger.error("KnowledgeIndex.invalidate failed", exc_info=True)

    if cleanup_errors:
        raise ApiException(
            status_code=500, code="RESET_CLEANUP_FAILED",
            message="Reset cleanup failed; barrier remains active. Retry the reset.",
            details={"errors": cleanup_errors, "deleted_count": len(deleted)},
        )

    # ── 7. WIPE CHECKPOINTS ────────────────────────────────────────
    cp_dir = idx_dir / ".checkpoints"
    if cp_dir.is_dir():
        try:
            shutil.rmtree(cp_dir)
            deleted.append(".checkpoints/")
        except Exception as e:
            errors.append(f".checkpoints/: {e}")

    logger.info(
        "Scoped reset (%s) complete for %s: deleted=%d, errors=%d, barrier=active",
        label, project_id, len(deleted), len(errors),
    )

    result: Dict[str, Any] = {"deleted": deleted, "errors": errors}
    if backup_path:
        result["backup"] = backup_path
    if errors:
        return JSONResponse(content=ok(result), status_code=207)
    return ok(result)


@router.delete("/projects/{project_id}/enrichment/full-reset")
def enrichment_full_reset(project_id: str) -> Dict[str, Any]:
    """Clean-slate reset for stages 6-15 (enrichment + finalize).

    Wipes every artifact produced by deep enrichment and finalize from disk
    AND from concept/antibody/journal stores AND from in-memory caches. Writes
    a reset barrier (scope='enrichment') so selfheal and stage-internal reuse
    paths cannot resurrect or reuse pre-reset data until the next finalize
    completes legitimately. Stages 1-5 (fast sync) outputs are preserved.
    """
    return _scoped_full_reset(
        project_id,
        label="enrichment + finalize",
        scope="enrichment",
        barrier_reason="enrichment_reset",
        journal_groups={"deep_enrichment", "finalize"},
        knowledge_invalidate_scope="enrichment",
    )


@router.delete("/projects/{project_id}/finalize/full-reset")
def finalize_full_reset(project_id: str) -> Dict[str, Any]:
    """Clean-slate reset for stages 11-15 (finalize only).

    Wipes atlas / rules / concepts / audit / antibodies artifacts from disk,
    clears the concept and antibody stores, deletes finalize-group rows from
    the pipeline journal, and writes a reset barrier (scope='finalize'). Fast
    sync (1-5) and deep enrichment (6-10) outputs are preserved.
    """
    return _scoped_full_reset(
        project_id,
        label="finalize",
        scope="finalize",
        barrier_reason="finalize_reset",
        journal_groups={"finalize"},
        knowledge_invalidate_scope="finalize",
    )


@router.delete("/projects/{project_id}/code-index/destroy")
def code_index_destroy(project_id: str, force: bool = False) -> Dict[str, Any]:
    """Danger-Zone reset for the CodeIndex (RAG verbatim-source embeddings) only.

    Wipes the on-disk footprint of ``prep.core.index.CodeIndex``:
      - Top-level files: ``documents.json``, ``embeddings.npy``,
        ``manifest.json``, ``fts.sqlite3`` (+ WAL/SHM/journal siblings)
      - Team-sync directories: ``local_deltas/``, ``remote/`` (Phase 06,
        usually absent in embedded mode)

    Drops the in-memory CodeIndex and the LayeredCodeIndex caches so the next
    /search or /context call re-loads from disk (empty).

    Preserved (NOT touched):
      - Trace graph and all trace_* artifacts
      - Atlas, concepts, observations, audit, antibodies, knowledge_* embeddings
      - Project config: ``include_globs``, ``exclude_globs``, ``included_paths``
        (FolderTree / Knowledge Scope selections), ``trace.ignore_patterns``
      - Watcher state, pipeline orchestrator state, reset barriers
      - .checkpoints/, .branch_snapshots/, pipeline logs

    DESIGN NOTES — what this endpoint deliberately does NOT do, and why:

    1. It does **not** sweep ``idx_dir.parent`` for ``.index_build_*`` /
       ``.index_backup_*`` stragglers. The atomic-swap inside
       ``CodeIndex._swap_index_dir`` creates a ``.index_backup_<uuid>``
       in that parent for milliseconds during every normal build; sweeping
       it would race with in-flight builds and could destroy live backups.
       Stale stragglers are cleaned by ``CodeIndex._cleanup_stale_builds``
       on next instantiation (which has crash-recovery logic anyway).

    2. With ``force=true`` and a build still running after a 10s wait,
       it returns 409 instead of proceeding to delete. Proceeding would
       race the worker's atomic swap against the file deletion and could
       corrupt either the new or the old state. The user can retry, or
       restart the daemon to forcibly stop the worker.

    No reset barrier is written — barriers gate the trace pipeline; this
    endpoint never touches trace.
    """
    import shutil

    from prep.server import (
        _require_project_writable,
        _project_build_lock, _project_build_threads, _project_indexes,
    )
    from prep.services.build_manager import build_manager

    proj = _require_project_writable(project_id)
    idx_dir = project_index_dir(proj)

    # Refuse (or force-cancel) a running CodeIndex build. Trace builds are
    # not gated — the CodeIndex is independent of trace.
    with _project_build_lock:
        thread = _project_build_threads.get(project_id)
        is_running = bool(thread and thread.is_alive())

    if is_running:
        if not force:
            raise ApiException(
                status_code=409,
                code="BUILD_RUNNING",
                message="Cannot reset CodeIndex while an index build is running",
                hint="Cancel from the queue, or pass force=true to override.",
            )
        # Force path: cancel the worker for any CodeIndex-writing task type.
        # The worker raises BuildCancelledError on its next progress callback
        # — no atomic swap happens after cancel, so the in-progress temp dir
        # is abandoned and never overwrites the on-disk files we delete.
        from prep.core.events import get_progress_manager
        pm = get_progress_manager()
        pm.request_cancel(project_id, task_type="index_build")
        pm.request_cancel(project_id, task_type="delta_build")

        # Wait for the worker to actually unwind. If it doesn't unwind in
        # time, REFUSE to delete (P3). Proceeding would race the worker's
        # atomic swap against our deletion. The user can retry once the
        # worker has hit a progress callback, or restart the daemon.
        if thread is not None:
            thread.join(timeout=10.0)
        if thread is not None and thread.is_alive():
            raise ApiException(
                status_code=409,
                code="BUILD_NOT_CANCELLED",
                message=(
                    "force-cancel did not complete within 10 seconds; the build "
                    "is still running. Refusing to delete index files because "
                    "the worker could atomic-swap stale data over the deletion."
                ),
                hint="Try again in a moment, or restart the daemon.",
            )
        with _project_build_lock:
            cur = _project_build_threads.get(project_id)
            if cur is not None and (not cur.is_alive() or cur is thread):
                _project_build_threads.pop(project_id, None)

    backup_path = _backup_files_if_debug(idx_dir, CODE_INDEX_FILES, "code_index_reset")

    deleted: list[str] = []
    errors: list[str] = []

    # 1. Top-level CodeIndex files (and FTS WAL/SHM/journal siblings).
    for fname in CODE_INDEX_FILES:
        fp = idx_dir / fname
        if fp.exists():
            try:
                fp.unlink()
                deleted.append(fname)
            except Exception as e:
                errors.append(f"{fname}: {e}")

    # 2. Team-sync subdirectories.
    for dirname in CODE_INDEX_DIRS:
        dp = idx_dir / dirname
        if dp.is_dir():
            try:
                shutil.rmtree(dp)
                deleted.append(f"{dirname}/")
            except Exception as e:
                errors.append(f"{dirname}/: {e}")

    # NOTE: see docstring (1) — this endpoint deliberately does NOT sweep
    # idx_dir.parent for `.index_build_*` / `.index_backup_*` stragglers.

    # 3. Drop the in-memory CodeIndex AND LayeredCodeIndex caches. Next
    # /search call re-instantiates from disk (now empty/wiped).
    _project_indexes.pop(project_id, None)
    try:
        build_manager.invalidate_layered_cache(project_id)
    except Exception:
        logger.debug("invalidate_layered_cache failed (non-fatal)", exc_info=True)

    # 4. Invalidate the mtime-based stale cache so /status reflects the reset.
    try:
        from prep.services.project_helpers import invalidate_stale_cache
        invalidate_stale_cache(project_id)
    except Exception:
        logger.debug("invalidate_stale_cache failed (non-fatal)", exc_info=True)

    logger.info(
        "CodeIndex reset for %s: deleted %d items, %d errors (force=%s)",
        project_id, len(deleted), len(errors), force,
    )
    result: Dict[str, Any] = {"deleted": deleted, "errors": errors}
    if backup_path:
        result["backup"] = backup_path
    return ok(result)


@router.delete("/projects/{project_id}/index/destroy")
def index_destroy_project(project_id: str, force: bool = False) -> Dict[str, Any]:
    """Nuclear reset: delete ALL project data and recovery artifacts.

    Removes everything produced by building, tracing, augmenting,
    enriching, clustering, and knowledge embedding.  Also removes
    checkpoints, golden snapshots, debug backups, pipeline logs,
    atlas subdirectories, orphaned temp files, and journal entries
    so the project returns to a true blank-slate state.

    Phase 76: Previously this only deleted files from ALL_DATA_FILES,
    leaving .checkpoints/_golden/ intact.  The self-healing system
    would then restore data from the golden checkpoint on next startup,
    making the reset appear to fail.

    `force=true` bypasses the "build is running" gate. Used as the user's
    last-resort escape hatch when the running detection is wrong (e.g. a
    zombie thread that ignored cancellation). The destructive deletes
    below still run; any background worker that survives the cancel
    request will simply error out on the next file write — its findings
    are discarded.
    """
    import shutil

    from prep.server import (
        _require_project_writable, _is_project_trace_building, _is_project_building,
        _project_build_lock, _project_build_threads,
        _project_indexes, _project_trace_indexes, _project_knowledge_indexes,
    )
    proj = _require_project_writable(project_id)
    # Before any write: never under a rebuild rollback's restore.
    _raise_if_rollback_in_progress(project_id)

    if not force:
        # Refuse if anything is running
        if _is_project_trace_building(project_id):
            raise ApiException(
                status_code=409,
                code="PIPELINE_RUNNING",
                message="Cannot reset while trace build is running",
                hint="Cancel it from the queue, or pass force=true to override.",
            )

        # Check if a code-index build is running
        with _project_build_lock:
            thread = _project_build_threads.get(project_id)
            if thread and thread.is_alive():
                raise ApiException(
                    status_code=409,
                    code="PIPELINE_RUNNING",
                    message="Cannot reset while index build is running",
                    hint="Cancel it from the queue, or pass force=true to override.",
                )

        for state_map, label in [
            (_deep_analysis_state, "deep analysis"),
            (_epistemic_state, "epistemic enrichment"),
            (_cluster_state, "cluster synthesis"),
            (_deepening_state, "deepening loop"),
        ]:
            state = state_map.get(project_id)
            if state and state.get("thread") and state["thread"].is_alive():
                raise ApiException(
                    status_code=409,
                    code="PIPELINE_RUNNING",
                    message=f"Cannot reset while {label} is running",
                    hint="Cancel it from the queue, or pass force=true to override.",
                )
    else:
        # Force path: best-effort cancel everything we know about so the
        # workers unwind before we start deleting their output files.
        from prep.core.events import get_progress_manager
        get_progress_manager().request_cancel(project_id)
        try:
            # The project's live runs, whichever groups hold them: cancelling
            # fast_sync first reverted and dropped a live deep run after a
            # restart mid-Rebuild-All, uncancelled (integration review BACK-1).
            # No F-84 revert: the wipe below replaces the outputs (BACK-2).
            from prep.services.pipeline_orchestrator import pipeline_orchestrator
            pipeline_orchestrator.cancel_live_runs(project_id, revert=False)
        except Exception:
            logger.debug("force reset: orchestrator cancel raised", exc_info=True)
        for state_map in (_deep_analysis_state, _epistemic_state, _cluster_state, _deepening_state):
            state = state_map.get(project_id)
            if state and "cancel" in state:
                try:
                    state["cancel"].set()
                except Exception:
                    pass
        # Drop legacy thread registrations so the queue clears immediately.
        # The underlying threads are daemon=True and will exit when their
        # next progress callback raises BuildCancelledError or, in the
        # worst case, when the process exits.
        with _project_build_lock:
            _project_build_threads.pop(project_id, None)

    idx_dir = project_index_dir(proj)

    # The deletions below precede this route's clear_project: a rollback
    # that took the fence since the check above finishes first (bounded).
    from prep.services.pipeline_orchestrator import pipeline_orchestrator as _po
    if not _po.wait_for_rollback_fence(project_id, timeout=60.0):
        _raise_rollback_in_progress()

    # Phase 128: Invalidate the build-success marker BEFORE the watcher /
    # data wipe. If anything below fails, the marker is already gone — the
    # safe direction. Otherwise a partial nuke could leave the marker on
    # disk pointing at incomplete data and Phase 61B would skip recovery
    # despite the corruption.
    from prep.services.pipeline.recovery import RecoveryManager
    RecoveryManager.invalidate_build_success_marker(project_id)

    # 0. Stop the file watcher BEFORE deleting anything.
    # If the watcher is running, it will detect file changes and immediately
    # trigger run_fast_sync(), which calls try_restore_from_backup() and
    # resurrects the data we're about to delete.
    watcher_was_running = False
    try:
        from prep.server import _project_watchers
        watcher = _project_watchers.pop(project_id, None)
        if watcher:
            watcher.stop()
            watcher_was_running = True
            logger.info("Full reset: stopped watcher for %s", project_id)
    except Exception:
        pass

    # Backup before delete when debug mode is on
    backup_path = _backup_files_if_debug(idx_dir, ALL_DATA_FILES, "full_reset")

    deleted: list[str] = []
    errors: list[str] = []

    # 1. Delete all known data files
    for fname in ALL_DATA_FILES:
        fp = idx_dir / fname
        if fp.exists():
            try:
                fp.unlink()
                deleted.append(fname)
            except Exception as e:
                errors.append(f"{fname}: {e}")

    # 2. Remove subdirectories that contain recovery/cache artifacts
    # F-78: Added .branch_snapshots (selfheal's 3rd backup source) and
    # audit/ (stores persisted audit findings). Without these, a "full
    # reset" leaves data that selfheal or the audit system can resurrect.
    # Phase 105: git_evidence/ holds the on-disk churn/signature cache;
    # must be removed so stale evidence doesn't survive a full reset.
    SUBDIRS_TO_WIPE = [
        ".checkpoints", ".branch_snapshots", "backups", "logs",
        "atlas_segments", "atlas_roles", "audit", "git_evidence",
    ]
    for subdir_name in SUBDIRS_TO_WIPE:
        subdir = idx_dir / subdir_name
        if subdir.is_dir():
            try:
                shutil.rmtree(subdir)
                deleted.append(f"{subdir_name}/")
            except Exception as e:
                errors.append(f"{subdir_name}/: {e}")

    # 2b. Phase 118 F-NEW-2 hardening: a racing watcher / SSE handler /
    # audit subsystem can recreate a directory in the gap between our
    # rmtree and the rest of the cleanup. Re-check each subdir; if it
    # exists again, retry rmtree once. If it survives both attempts,
    # surface that to errors[] so the caller sees the failure instead
    # of receiving a misleading success response.
    for subdir_name in SUBDIRS_TO_WIPE:
        subdir = idx_dir / subdir_name
        if subdir.is_dir():
            try:
                shutil.rmtree(subdir)
                deleted.append(f"{subdir_name}/ (retry)")
                logger.warning(
                    "Full reset: %s/ was recreated mid-wipe and required a second rmtree (project=%s)",
                    subdir_name, project_id,
                )
            except Exception as e:
                errors.append(f"{subdir_name}/ (retry): {e}")

    # 3. Clean up orphaned temp files (.tmp*) and F-67 pending-rename
    # manifest backups (*.f67_pending). The backups are created by the
    # orchestrator at stage start (F-67 manifest-invalidation block in
    # orchestrator.py) and are named per-manifest, so they can't live in
    # the static ALL_DATA_FILES list. If
    # they survive a full reset, a future selfheal pass can restore them
    # and the next run resumes from the wrong stage.
    if idx_dir.is_dir():
        for pattern in ("*.tmp*", "*.f67_pending"):
            for tmp_file in idx_dir.glob(pattern):
                try:
                    tmp_file.unlink()
                    deleted.append(tmp_file.name)
                except Exception as e:
                    errors.append(f"{tmp_file.name}: {e}")

    # 4. Clear pipeline orchestrator state machines
    try:
        from prep.services.pipeline_orchestrator import pipeline_orchestrator
        pipeline_orchestrator.clear_project(project_id)
    except Exception:
        pass

    # 5. Clear journal entries (prevents crash recovery from reviving the project)
    try:
        from prep.services.pipeline_journal import journal
        journal.clear_project(project_id)
    except Exception:
        pass

    # F-78: Clear project rows from all SQLite stores. Previously only
    # the pipeline_journal was cleared, so concepts, observations,
    # historical runs, and antibodies survived a "full reset" and caused
    # phantom finalize manifest regeneration on the next pipeline run.
    try:
        from prep.services.concept_store import concept_store
        concept_store.clear_project(project_id)
    except Exception:
        logger.debug("concept_store.clear_project failed (non-fatal)", exc_info=True)
    try:
        from prep.services.observation_store import observation_store
        observation_store.clear_project(project_id)
    except Exception:
        logger.debug("observation_store.clear_project failed (non-fatal)", exc_info=True)
    try:
        from prep.services.pipeline_history import pipeline_history
        pipeline_history.clear_project(project_id)
    except Exception:
        logger.debug("pipeline_history.clear_project failed (non-fatal)", exc_info=True)
    try:
        from prep.services.antibody_store import antibody_store
        antibody_store.clear_project(project_id)
    except Exception:
        logger.debug("antibody_store.clear_project failed (non-fatal)", exc_info=True)
    try:
        from prep.services.scope_orchestrator import scope_orchestrator
        scope_orchestrator.clear_project(project_id)
    except Exception:
        logger.debug("scope_orchestrator.clear_project failed (non-fatal)", exc_info=True)
    try:
        from prep.services.build_orchestrator import NON_ARCHEOLOGY_BUILD_TYPES, build_orchestrator
        build_orchestrator.clear_project(project_id, build_types=NON_ARCHEOLOGY_BUILD_TYPES)
    except Exception:
        logger.debug("build_orchestrator.clear_project failed (non-fatal)", exc_info=True)
    try:
        from prep.services.build_manager import build_manager
        build_manager.clear_project(project_id)
    except Exception:
        logger.debug("build_manager.clear_project failed (non-fatal)", exc_info=True)

    # 6. Clear all in-memory caches
    _project_indexes.pop(project_id, None)
    _project_trace_indexes.pop(project_id, None)
    _project_knowledge_indexes.pop(project_id, None)

    # Phase 105: git_evidence service holds a module-level singleton per
    # project root. Drop it so the next call re-resolves against the (now
    # empty) cache directory.
    try:
        from prep.services.git_evidence_service import reset_cache as _reset_git_evidence_cache
        _reset_git_evidence_cache()
    except Exception:
        logger.debug("git_evidence_service.reset_cache failed (non-fatal)", exc_info=True)

    # Reset barrier: selfheal and per-stage backup restore refuse to run
    # until the next finalize group completes. Prevents orphan output files
    # left by aborted prior runs from being resurrected with stub manifests
    # that make downstream stages skip real work (the morning-bug that
    # starved deep reasoning of real epistemic data).
    try:
        from prep.services.pipeline.recovery import write_reset_barrier
        write_reset_barrier(project_id, reason="full_reset")
    except Exception:
        logger.debug("Reset barrier write failed (non-fatal)", exc_info=True)

    logger.info(
        "Full reset for %s: deleted %d items, %d errors",
        project_id, len(deleted), len(errors),
    )
    result: Dict[str, Any] = {"deleted": deleted, "errors": errors}
    if backup_path:
        result["backup"] = backup_path
    return ok(result)
