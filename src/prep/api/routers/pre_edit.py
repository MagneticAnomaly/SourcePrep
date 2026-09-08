"""Pre-edit brief — the passive safety net experiment (Phase 151 §6).

One endpoint, one line of context: when an agent (or a PreToolUse hook
acting for one) is about to edit a file, this returns the structural
facts the edit should not surprise — direct dependents, hub status,
active concepts anchored to the file, and anchored observations.

This is the delivery mechanism the Halbert review (§2, §4.1) asked for:
knowledge injected at the moment of need, without the agent asking for
it. The hook layer calls this; humans can too. When there is nothing
notable, ``brief`` is empty and the caller stays silent (the "quiet
mode" is just an empty brief).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query

from prep.api.envelope import ok

logger = logging.getLogger(__name__)

router = APIRouter(tags=["pre-edit"])

# A file at or above this in-degree is flagged as a hub. Roughly the
# knee of a real repo's in-degree curve — the live trace API reports
# hubs as a top-k list; this is the one-shot threshold equivalent.
_HUB_IN_DEGREE = 10

# Keep the brief tight: this is injected into a prompt, not a report.
_MAX_CONCEPT_TITLES = 3
_MAX_DEPENDENT_NAMES = 4
_MAX_OBS_SNIPPET = 90

# Edge kinds that are documentation, not dependency (bug-6.2 class):
# counting them as "direct dependents" would have docs dominate the
# brief — and the HUB threshold — in a 46%-markdown corpus.
_NON_DEPENDENCY_EDGE_KINDS = {"references", "links_to", "contains"}

# Cap for the neighbor query; counts above this are reported as N+ ("50+
# direct dependents") rather than traversed further.
_MAX_DEPENDENT_SCAN = 200


def _relativize(proj_path: str, requested: str) -> str:
    """Normalize an absolute-or-relative path to project-relative."""
    p = Path(requested)
    if p.is_absolute():
        try:
            p = p.resolve().relative_to(Path(proj_path).resolve())
        except ValueError:
            return requested  # outside the project root — leave as-is
    return str(p)


def _anchored_concepts(project_id: str, rel_path: str) -> list[dict[str, Any]]:
    """Active concepts whose anchors cover this file (exact or directory)."""
    from prep.services.concept_store import concept_store

    try:
        concepts = concept_store.list_concepts(project_id, status="active")
    except Exception as e:
        logger.debug("pre-edit brief: concept store unavailable: %s", e)
        return []

    anchored = []
    for c in concepts:
        for anchor in c.anchors or []:
            if anchor == rel_path or rel_path.startswith(anchor.rstrip("/") + "/"):
                anchored.append({"title": c.title, "category": c.category})
                break
    return anchored[:_MAX_CONCEPT_TITLES]


def _anchored_observations(project_id: str, rel_path: str) -> dict[str, Any]:
    """Fresh observations anchored to this file: count + newest snippet."""
    from prep.services.observation_store import observation_store

    try:
        obs = observation_store.get_for_file(project_id, rel_path, include_stale=False)
    except Exception as e:
        logger.debug("pre-edit brief: observation store unavailable: %s", e)
        return {"count": 0, "newest": ""}
    if not obs:
        return {"count": 0, "newest": ""}
    newest = (obs[0].content or "").strip().replace("\n", " ")
    if len(newest) > _MAX_OBS_SNIPPET:
        newest = newest[: _MAX_OBS_SNIPPET - 1] + "…"
    return {"count": len(obs), "newest": newest}


def _direct_dependents(project_id: str, rel_path: str) -> dict[str, Any]:
    """In-edge count and a sample of names from the trace graph."""
    from prep.core.ids import stable_file_node_id
    from prep.server import _get_project_trace_index
    from prep.services.project_helpers import require_project

    proj = require_project(project_id)
    trace_idx = _get_project_trace_index(proj)
    if not trace_idx.exists():
        return {"count": 0, "names": [], "hub": False}

    node_id = stable_file_node_id(rel_path)
    trace_idx.load()  # mtime-gated; cheap when unchanged
    node = trace_idx.get_node(node_id)
    if node is None:
        return {"count": 0, "names": [], "hub": False}

    neighbors = trace_idx.get_neighbors(
        node_id, direction="in", max_nodes=_MAX_DEPENDENT_SCAN
    )
    sources = []
    for edge in neighbors.get("in_edges", []):
        # Doc cross-references and intra-file containment are not
        # dependencies (bug-6.2 class — a live corpus has thousands of
        # doc->code 'references' edges).
        if edge.get("kind", "") in _NON_DEPENDENCY_EDGE_KINDS:
            continue
        src = edge.get("source", "")
        # Only file-level sources are actionable dependents.
        if src.startswith("file:"):
            sources.append(src[5:])
    count = min(len(sources), _MAX_DEPENDENT_SCAN)
    return {
        "count": count,
        "capped": len(sources) >= _MAX_DEPENDENT_SCAN,
        "names": sources[:_MAX_DEPENDENT_NAMES],
        "hub": count >= _HUB_IN_DEGREE,
    }


@router.get("/projects/{project_id}/pre-edit-brief")
def pre_edit_brief(
    project_id: str,
    path: str = Query(..., description="File path (absolute or project-relative)"),
) -> dict[str, Any]:
    """One-line structural brief for a file about to be edited."""
    from prep.services.project_helpers import require_project

    proj = require_project(project_id)
    rel_path = _relativize(proj.path, path)

    deps = _direct_dependents(project_id, rel_path)
    concepts = _anchored_concepts(project_id, rel_path)
    obs = _anchored_observations(project_id, rel_path)

    # Nothing notable → empty brief → the caller stays silent.
    if not deps["count"] and not concepts and not obs["count"]:
        return ok({
            "brief": "",
            "path": rel_path,
            "direct_dependents": 0,
            "hub": False,
            "dependent_sample": [],
            "concepts": [],
            "observations": 0,
        })

    bits = []
    if deps["hub"]:
        suffix = "+" if deps["capped"] else ""
        bits.append(f"HUB file — {deps['count']}{suffix} direct dependents")
    elif deps["count"]:
        names = ", ".join(deps["names"])
        more = f" (+{deps['count'] - len(deps['names'])})" if deps["count"] > len(deps["names"]) else ""
        bits.append(f"{deps['count']} direct dependents: {names}{more}")
    if concepts:
        titles = "; ".join(c["title"] for c in concepts)
        bits.append(f"{len(concepts)} active concept(s) anchored: {titles}")
    if obs["count"]:
        bits.append(f"{obs['count']} observation(s) anchored (newest: {obs['newest']})")

    brief = f"{rel_path}: " + ". ".join(bits) + "."
    return ok({
        "brief": brief,
        "path": rel_path,
        "direct_dependents": deps["count"],
        "hub": deps["hub"],
        "dependent_sample": deps["names"],
        "concepts": concepts,
        "observations": obs["count"],
    })
