"""Prep Archeology Router (plan O4).

Endpoints:
  GET  /projects/{id}/archeology/preflight  — cluster sizes, fit against the window
  POST /projects/{id}/archeology/run        — authorise and launch the snapshot
  POST /projects/{id}/archeology/discard    — delete the four output files

The pre-flight is the consent surface: it is the only place that says how much
the run will cost before anything is spent, so it must never lie by omission.
When the endpoint's context window is unknown the run is refused rather than
guessed at (F1) — the modal asks the user for the figure and passes it back.

Vendor model names never appear in a response (A1). The endpoint block carries
the endpoint's own id, its display name, and its window; the estimate is
computed, never quoted from a price list.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from prep.api.envelope import ApiException, ok
from prep.core.archeology import (
    BLUEPRINTS_FILE,
    DEFAULT_RESOLUTION,
    MANIFEST_FILE,
    PROTOCOLS_FILE,
    REFLEXION_FILE,
    TASK_PROTOCOL,
    TASK_REDTEAM,
    TASK_SUBSYSTEM,
)
from prep.core.archeology.bundle import member_paths, neighbour_ids
from prep.core.archeology.clustering import cluster_for_archeology, cluster_map
from prep.core.archeology.estimator import estimate_run
from prep.core.archeology.models import ConsentRecord

logger = logging.getLogger(__name__)

router = APIRouter(tags=["archeology"])

FEATURE = "archeology"
ARCHEOLOGY_FILES = (BLUEPRINTS_FILE, PROTOCOLS_FILE, REFLEXION_FILE, MANIFEST_FILE)


# ── seams (kept module-level so tests can substitute them) ───────────

def _require_project(project_id: str):
    from prep.server import _require_project as rp
    return rp(project_id)


def _index_dir(proj) -> Path:
    from prep.core.project_registry import project_index_dir
    return Path(project_index_dir(proj))


def _client_for_task(task_id: str):
    from prep.server import _get_llm_client_for_task
    return _get_llm_client_for_task(task_id)


def _ui_config() -> Dict[str, Any]:
    from prep.server import _load_ui_config
    return _load_ui_config()


def _save_ui_config(cfg: Dict[str, Any]) -> None:
    from prep.server import _save_ui_config as save
    save(cfg)


# ── helpers ──────────────────────────────────────────────────────────

def _gate() -> Dict[str, Any]:
    from prep.core.feature_gate import FEATURE_TIERS, License, Tier, check_feature, get_license
    req = FEATURE_TIERS.get(FEATURE)
    tier = License._display_tier(req) if isinstance(req, Tier) else "pro"
    return {"allowed": bool(check_feature(FEATURE)), "tier": tier,
            "current_tier": License._display_tier(get_license().tier)}


def _endpoint_record(endpoint_id: str) -> Optional[Dict[str, Any]]:
    llm_cfg = (_ui_config().get("llm_config") or {})
    for e in llm_cfg.get("saved_endpoints") or []:
        if isinstance(e, dict) and e.get("id") == endpoint_id:
            return e
    return None


def _window_tokens(endpoint: Optional[Dict[str, Any]], model: str) -> Optional[int]:
    """Window resolution order (F1): listed model, then endpoint, then unknown.

    Nothing is inferred from the model's name — an unknown window is reported
    as unknown so the modal can ask.
    """
    if not endpoint:
        return None
    for m in endpoint.get("models") or []:
        if not isinstance(m, dict):
            continue
        if model and str(m.get("name") or m.get("model") or m.get("id") or "") != model:
            continue
        for key in ("context_window", "context_length"):
            val = m.get(key)
            if isinstance(val, (int, float)) and val > 0:
                return int(val)
    for key in ("context_window", "context_length"):
        val = endpoint.get(key)
        if isinstance(val, (int, float)) and val > 0:
            return int(val)
    return None


def _locality(repo_root: Path, clients: Dict[str, Any]) -> Dict[str, Any]:
    """Whether this project requires local inference, and whether it has it.

    Surfaced in the pre-flight so the modal can say why it will not offer
    Authorize, rather than letting the user read a cost estimate for a run
    that is going to be refused.
    """
    from prep.core.model_locality import is_local_model_target
    from prep.core.team_config import load_admin_policy

    try:
        required = bool(load_admin_policy(Path(repo_root)).model.require_local_models)
    except Exception:
        logger.debug("[Archeology] could not read the admin policy", exc_info=True)
        return {"required": False, "satisfied": True, "detail": "", "tasks": []}
    if not required:
        return {"required": False, "satisfied": True, "detail": "", "tasks": []}

    # The message is composed here rather than reused from
    # ``CloudModelBlockedError``, whose text names the model — fine for the
    # log, but this one is rendered in the modal, and no response from this
    # router names a vendor model (A1). The endpoint is what the user changes.
    offenders = [
        task_id for task_id, client in sorted(clients.items())
        if client is not None
        and not is_local_model_target(
            str(getattr(client, "provider", "") or ""),
            str(getattr(client, "model", "") or ""),
            endpoint_url=str(getattr(client, "endpoint_url", "") or ""),
        )
    ]
    if not offenders:
        return {"required": True, "satisfied": True, "detail": "", "tasks": []}
    return {
        "required": True,
        "satisfied": False,
        "tasks": offenders,
        "detail": (
            "This project requires models that run on this machine. The endpoint "
            f"assigned to {', '.join(offenders)} cannot be proven local — it must "
            "be a local runtime on a loopback address, with no cloud tag."
        ),
    }


def _file_sizes(repo_root: Path, paths: List[str]) -> Dict[str, int]:
    """``trace_manifest.json`` records hashes, not sizes, so stat the tree."""
    out: Dict[str, int] = {}
    for p in paths:
        try:
            out[p] = os.stat(repo_root / p).st_size
        except OSError:
            out[p] = 0
    return out


def _clusters(idx_dir: Path, resolution: float):
    from prep.core.trace.loaders import load_all_build_edges
    clusters = cluster_map(cluster_for_archeology(idx_dir, resolution=resolution))
    paths = {cid: member_paths(c.member_node_ids) for cid, c in clusters.items()}
    names = {cid: c.primary_tag for cid, c in clusters.items()}
    return paths, names, load_all_build_edges(idx_dir)


# ── GET preflight ────────────────────────────────────────────────────

@router.get("/projects/{project_id}/archeology/preflight")
def archeology_preflight(
    project_id: str,
    resolution: float = DEFAULT_RESOLUTION,
    window_tokens: Optional[int] = None,
) -> Dict[str, Any]:
    proj = _require_project(project_id)
    idx_dir = _index_dir(proj)
    repo_root = Path(proj.path)

    paths, names, edges = _clusters(idx_dir, resolution)
    if not paths:
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_NO_CLUSTERS",
            message="This project has no structural clusters yet.",
            hint="Run the trace build first, then retry the pre-flight.",
        )

    neighbours = {
        cid: [p for n in neighbour_ids(cid, paths, edges) for p in paths[n]]
        for cid in paths
    }
    sizes = _file_sizes(repo_root, sorted({p for ps in paths.values() for p in ps}))

    client = _client_for_task(TASK_SUBSYSTEM)
    endpoint_id = str(getattr(client, "endpoint_id", "") or "")
    record = _endpoint_record(endpoint_id) if endpoint_id else None
    window = window_tokens or _window_tokens(record, str(getattr(client, "model", "") or ""))

    est = estimate_run(paths, sizes, window, neighbours)
    locality = _locality(repo_root, {
        TASK_SUBSYSTEM: client,
        TASK_PROTOCOL: _client_for_task(TASK_PROTOCOL),
        TASK_REDTEAM: _client_for_task(TASK_REDTEAM),
    })
    fits = est.fits and locality["satisfied"]
    reason = (
        "this project requires models that run on this machine"
        if not locality["satisfied"] else est.reason
    )
    return ok({
        "clusters": [
            {"cluster_id": c.cluster_id, "name": names.get(c.cluster_id, c.cluster_id),
             "file_count": c.file_count, "prompt_tokens": c.prompt_tokens,
             "output_tokens": c.output_tokens, "parts_needed": c.parts_needed}
            for c in est.clusters
        ],
        "largest_prompt_tokens": est.largest_prompt_tokens,
        "total_input_tokens": est.total_input_tokens,
        "total_output_tokens": est.total_output_tokens,
        "window_tokens": window,
        "fits": fits,
        "reason": reason,
        "locality": locality,
        "resolution": resolution,
        "endpoint": None if client is None else {
            "id": endpoint_id,
            "display_name": (record or {}).get("name") or endpoint_id or "assigned endpoint",
            "context_window": window,
        },
        "gate": _gate(),
    })


# ── GET snapshot (the panel's data) ──────────────────────────────────

@router.get("/projects/{project_id}/archeology/snapshot")
def archeology_snapshot(
    project_id: str,
    include_narrative: bool = False,
) -> Dict[str, Any]:
    """The blueprint store, the protocols and the audit, for the panel.

    No endpoint served the index directory — ``getProjectFileContent`` reads
    the *repo*, not the index — so the panel reads through here rather than
    reaching into files it has no path to.

    Narratives (L3) are excluded by default: they run to thousands of words
    per subsystem and the panel only needs them when a reader opens one.

    The manifest's model identity is deliberately not returned. The snapshot
    records which model produced it for provenance, but nothing that reaches a
    rendering surface needs it (A1), and not sending it is simpler than
    trusting every consumer not to print it.
    """
    from prep.mcp.archeology_lod import _read_dossiers, is_stale

    proj = _require_project(project_id)
    idx_dir = _index_dir(proj)

    by_id = _read_dossiers(idx_dir)
    dossiers = []
    for cid in sorted(by_id):
        d = dict(by_id[cid])
        if not include_narrative:
            d.pop("narrative", None)
        dossiers.append(d)

    protocols: List[Dict[str, Any]] = []
    proto_path = idx_dir / PROTOCOLS_FILE
    if proto_path.is_file():
        for line in proto_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    protocols.append(json.loads(line))
                except json.JSONDecodeError:
                    logger.warning("[Archeology] unreadable protocol line")

    audit: Optional[Dict[str, Any]] = None
    audit_path = idx_dir / REFLEXION_FILE
    if audit_path.is_file():
        try:
            audit = json.loads(audit_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            logger.warning("[Archeology] unreadable audit file")

    manifest: Dict[str, Any] = {}
    m_path = idx_dir / MANIFEST_FILE
    if m_path.is_file():
        try:
            raw = json.loads(m_path.read_text(encoding="utf-8"))
            manifest = {
                k: raw.get(k)
                for k in ("started", "finished", "resolution", "token_ceiling",
                          "tokens_in_total", "tokens_out_total", "executive",
                          "consent", "version")
            }
        except json.JSONDecodeError:
            logger.warning("[Archeology] unreadable manifest")

    return ok({
        "dossiers": dossiers,
        "protocols": protocols,
        "audit": audit,
        "manifest": manifest,
        "stale": is_stale(idx_dir) if manifest else False,
    })


# ── POST run ─────────────────────────────────────────────────────────

class Consent(BaseModel):
    origin: str = Field(..., min_length=1)
    acknowledged: bool = False


class RunRequest(BaseModel):
    consent: Optional[Consent] = None
    token_ceiling: int = Field(0, ge=0)
    resolution: float = DEFAULT_RESOLUTION
    window_tokens: Optional[int] = None


@router.post("/projects/{project_id}/archeology/run")
def archeology_run(project_id: str, req: RunRequest) -> Dict[str, Any]:
    from datetime import datetime, timezone

    from prep.core.archeology.build import make_archeology_worker
    from prep.services.build_orchestrator import BuildType, build_orchestrator

    gate = _gate()
    if not gate["allowed"]:
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_GATED",
            message="Deep Codebase Archeology is not available on this licence tier.",
            hint=f"Requires the {gate['tier']} tier.", details=gate,
        )
    if req.consent is None or not req.consent.acknowledged or not req.consent.origin.strip():
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_CONSENT_REQUIRED",
            message="Archeology sends this project's source to the assigned endpoint.",
            hint="Record where the code came from and acknowledge before launching.",
        )
    if req.token_ceiling <= 0:
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_CEILING_REQUIRED",
            message="A token ceiling is required.",
            hint="The pre-flight suggests one from the estimated total.",
        )

    proj = _require_project(project_id)
    idx_dir = _index_dir(proj)
    repo_root = Path(proj.path)

    worker_client = _client_for_task(TASK_SUBSYSTEM)
    coordinator_client = _client_for_task(TASK_PROTOCOL)
    if worker_client is None or coordinator_client is None:
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_NO_MODEL",
            message="No model is assigned to the archeology tasks, or admin policy blocks it.",
            hint="Assign the archeology worker and coordinator tasks, then retry.",
        )

    # The build enforces this again before its first call; refusing here turns
    # a background failure into an answer the caller can act on. The detail is
    # the router's own wording, not CloudModelBlockedError's — that names the
    # model, and no response from this router does (A1).
    locality = _locality(repo_root, {
        TASK_SUBSYSTEM: worker_client,
        TASK_PROTOCOL: coordinator_client,
        TASK_REDTEAM: _client_for_task(TASK_REDTEAM),
    })
    if not locality["satisfied"]:
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_NONLOCAL_MODEL",
            message=locality["detail"],
            hint="Assign a local endpoint to the archeology tasks, or clear "
                 "require_local_models in the project's team_config.json.",
            details={"tasks": locality["tasks"]},
        )

    if req.window_tokens:
        _store_window(str(getattr(worker_client, "endpoint_id", "") or ""), req.window_tokens)

    paths, _names, edges = _clusters(idx_dir, req.resolution)
    if not paths:
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_NO_CLUSTERS",
            message="This project has no structural clusters yet.",
            hint="Run the trace build first.",
        )
    neighbours = {
        cid: [p for n in neighbour_ids(cid, paths, edges) for p in paths[n]]
        for cid in paths
    }
    sizes = _file_sizes(repo_root, sorted({p for ps in paths.values() for p in ps}))
    record = _endpoint_record(str(getattr(worker_client, "endpoint_id", "") or ""))
    window = req.window_tokens or _window_tokens(record, str(getattr(worker_client, "model", "") or ""))
    est = estimate_run(paths, sizes, window, neighbours)
    if not est.fits:
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_DOES_NOT_FIT",
            message=est.reason,
            hint="Lower the resolution to merge clusters, or assign an endpoint with a larger window.",
            details={"oversize": est.oversize, "window_tokens": window},
        )

    consent = ConsentRecord(
        acknowledged_at=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        origin=req.consent.origin.strip(), by="local",
    )
    worker = make_archeology_worker(
        idx_dir=idx_dir, repo_root=repo_root,
        worker_client_factory=lambda: _client_for_task(TASK_SUBSYSTEM),
        coordinator_client_factory=lambda: _client_for_task(TASK_PROTOCOL),
        redteam_client_factory=lambda: _client_for_task(TASK_REDTEAM),
        token_ceiling=req.token_ceiling, resolution=req.resolution, consent=consent,
    )
    started = build_orchestrator.start(project_id, BuildType.ARCHEOLOGY, worker)
    if not started:
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_ALREADY_RUNNING",
            message="An archeology build is already running for this project.",
        )
    return ok({"started": True, "clusters": len(paths), "token_ceiling": req.token_ceiling,
               "estimated_input_tokens": est.total_input_tokens})


def _store_window(endpoint_id: str, window_tokens: int) -> None:
    """Remember a window the user supplied, so the next pre-flight knows it."""
    if not endpoint_id:
        return
    cfg = _ui_config()
    llm_cfg = cfg.get("llm_config") or {}
    changed = False
    for e in llm_cfg.get("saved_endpoints") or []:
        if isinstance(e, dict) and e.get("id") == endpoint_id:
            e["context_window"] = int(window_tokens)
            changed = True
    if changed:
        cfg["llm_config"] = llm_cfg
        _save_ui_config(cfg)


# ── POST discard ─────────────────────────────────────────────────────

@router.post("/projects/{project_id}/archeology/discard")
def archeology_discard(project_id: str) -> Dict[str, Any]:
    """The only path that removes the archeology outputs (B3).

    They are in every reset scope's keep set precisely so a pipeline rebuild
    cannot take them; discarding is always an explicit act.
    """
    from prep.services.build_orchestrator import BuildType, build_orchestrator

    proj = _require_project(project_id)
    if build_orchestrator.is_active(project_id, BuildType.ARCHEOLOGY):
        raise ApiException(
            status_code=409, code="ARCHEOLOGY_RUNNING",
            message="An archeology build is running; it would rewrite these files.",
            hint="Cancel the build first, then discard.",
        )
    idx_dir = _index_dir(proj)
    removed: List[str] = []
    for name in ARCHEOLOGY_FILES:
        path = idx_dir / name
        try:
            if path.is_file():
                path.unlink()
                removed.append(name)
        except OSError as exc:
            logger.warning("[Archeology] could not remove %s: %s", path, exc)
    return ok({"removed": removed})
