"""Archeology levels of detail for the MCP layer (plan O5).

The snapshot is large and an agent's first read is small, so it is served in
four levels (addendum G3):

* **L0** — the executive plus one line per cluster. Goes into ``prep()``, so it
  has a hard 3,000-character budget inside that tool's 12,000 (A9).
* **L1** — one cluster's dossier without its claims or its narrative.
* **L2** — one cluster's claims, each carrying the verifier's verdict.
* **L3** — one cluster's narrative.

``attach_to_hits`` is the search-time slice: a hit's file is mapped to its
cluster and up to five claims that actually cite that file are attached, with
their verdicts. It runs on the assembled hits, never inside ``index.search()``
(E5, F3) — retrieval stays retrieval.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from prep.core.archeology import BLUEPRINTS_FILE, MANIFEST_FILE, REFLEXION_FILE

logger = logging.getLogger(__name__)

L0_MAX_CHARS = 3_000
MAX_CLAIMS_PER_HIT = 5


def resolve_idx_dir(project_id: str) -> Optional[Path]:
    """Project id → index directory, or None when it cannot be resolved."""
    try:
        from prep.core.project_registry import project_index_dir
        from prep.services.project_helpers import require_project
        return Path(project_index_dir(require_project(project_id)))
    except Exception:
        logger.debug("could not resolve idx_dir for %s", project_id, exc_info=True)
        return None


def has_snapshot(idx_dir: Optional[Path]) -> bool:
    return bool(idx_dir) and (Path(idx_dir) / MANIFEST_FILE).is_file()


# ── readers ──────────────────────────────────────────────────────────

def _read_json(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _read_dossiers(idx_dir: Path) -> Dict[str, Dict[str, Any]]:
    path = Path(idx_dir) / BLUEPRINTS_FILE
    if not path.is_file():
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            if isinstance(d, dict) and d.get("cluster_id"):
                out[d["cluster_id"]] = d
    except (OSError, json.JSONDecodeError):
        logger.warning("[Archeology] blueprint file is unreadable at %s", path)
    return out


def is_stale(idx_dir: Path) -> bool:
    """True when the tree has moved since the snapshot was taken (C3)."""
    manifest = _read_json(Path(idx_dir) / MANIFEST_FILE)
    recorded = manifest.get("trace_files_hash")
    if not recorded:
        return False
    try:
        from prep.core.archeology.clustering import compute_trace_files_hash
        current = compute_trace_files_hash(Path(idx_dir))
    except Exception:
        return False
    return bool(current) and current != recorded


# ── L0 ───────────────────────────────────────────────────────────────

def load_l0(idx_dir: Path, max_chars: int = L0_MAX_CHARS) -> str:
    """Executive plus one line per cluster. Empty string when no snapshot."""
    idx_dir = Path(idx_dir)
    manifest = _read_json(idx_dir / MANIFEST_FILE)
    if not manifest:
        return ""
    dossiers = _read_dossiers(idx_dir)
    per_cluster = (_read_json(idx_dir / REFLEXION_FILE).get("per_cluster") or {})

    lines: List[str] = ["## Archeology"]
    if is_stale(idx_dir):
        lines.append("_Stale — the tree has changed since this snapshot was taken._")
    if not manifest.get("finished"):
        lines.append("_Partial — this snapshot did not finish._")

    executive = str(manifest.get("executive") or "").strip()
    # Cluster lines are the part an agent navigates by, so they get the
    # budget first and the executive takes whatever is left.
    cluster_lines: List[str] = []
    for cid in sorted(dossiers):
        d = dossiers[cid]
        counts = per_cluster.get(cid) or {}
        verdicts = ", ".join(
            f"{counts.get(k, 0)} {label}"
            for k, label in (("convergences", "verified"), ("plausible", "plausible"),
                             ("absences", "absent"), ("divergences", "uncovered"))
            if counts.get(k)
        )
        state = d.get("state", "")
        suffix = f" — {verdicts}" if verdicts else ""
        if state and state != "complete":
            suffix += f" [{state}]"
        cluster_lines.append(f"- **{d.get('name') or cid}** (`{cid}`){suffix}")

    tail = "Use the `prep-archeology` prompt for one cluster's detail."
    # Everything but the executive is fixed cost, and the executive takes what
    # is left: the cluster lines are what an agent navigates by, so a long
    # executive must never be what crowds them out.
    fixed = "\n".join([*lines, "", *cluster_lines, "", tail])
    room = max_chars - len(fixed) - 2  # the blank line the executive adds

    body = [*lines]
    if executive and room > 120:
        body.append("")
        body.append(
            executive if len(executive) <= room
            else executive[:room - 1].rstrip() + "…"
        )
    body.extend(["", *cluster_lines, "", tail])
    text = "\n".join(body)
    return text if len(text) <= max_chars else text[:max_chars - 1].rstrip() + "…"


# ── L1 / L2 / L3 ─────────────────────────────────────────────────────

def load_l1(idx_dir: Path, cluster_id: str) -> Optional[Dict[str, Any]]:
    """One dossier without its claims (L2) or narrative (L3)."""
    d = _read_dossiers(idx_dir).get(cluster_id)
    if d is None:
        return None
    view = dict(d)
    view.pop("claims", None)
    view.pop("narrative", None)
    return view


def load_l2(idx_dir: Path, cluster_id: str, kind: Optional[str] = None) -> List[Dict[str, Any]]:
    """One cluster's claims, optionally filtered by claim kind."""
    d = _read_dossiers(idx_dir).get(cluster_id) or {}
    claims = [c for c in (d.get("claims") or []) if isinstance(c, dict)]
    if kind:
        claims = [c for c in claims if c.get("kind") == kind]
    return claims


def load_l3(idx_dir: Path, cluster_id: str) -> str:
    d = _read_dossiers(idx_dir).get(cluster_id) or {}
    return str(d.get("narrative") or "")


# ── search-time attachment ───────────────────────────────────────────

def _hit_path(hit: Dict[str, Any]) -> str:
    return str(hit.get("source_path") or hit.get("file_path") or hit.get("path") or "")


def attach_to_hits(idx_dir: Path, hits: List[Any]) -> int:
    """Attach up to five citing claims to each hit. Returns how many it touched.

    Mutates the hit dicts in place, which is what the callers already hold.
    A hit whose file is in no cluster is left untouched.
    """
    dossiers = _read_dossiers(idx_dir)
    if not dossiers or not hits:
        return 0

    owner: Dict[str, str] = {}
    for cid, d in dossiers.items():
        for f in d.get("member_files") or []:
            owner[str(f)] = cid

    touched = 0
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        path = _hit_path(hit)
        cid = owner.get(path)
        if not cid:
            continue
        d = dossiers[cid]
        citing = [
            {"statement": c.get("statement", ""), "kind": c.get("kind", ""),
             "verdict": c.get("verdict", "unchecked")}
            for c in (d.get("claims") or [])
            if isinstance(c, dict) and _cites(c, path)
        ][:MAX_CLAIMS_PER_HIT]
        if not citing:
            continue
        hit["archeology"] = {
            "cluster_id": cid,
            "cluster_name": d.get("name") or cid,
            "claims": citing,
        }
        touched += 1
    return touched


def _cites(claim: Dict[str, Any], path: str) -> bool:
    if claim.get("source") == path or claim.get("target") == path:
        return True
    return any(
        isinstance(e, dict) and e.get("file") == path
        for e in (claim.get("evidence") or [])
    )


def render_attachments(hits: List[Any], limit: int = 6) -> str:
    """Markdown for whatever ``attach_to_hits`` put on the hits."""
    blocks: List[str] = []
    for hit in hits:
        if not isinstance(hit, dict) or "archeology" not in hit:
            continue
        a = hit["archeology"]
        lines = [f"- `{_hit_path(hit)}` — subsystem **{a['cluster_name']}**"]
        for c in a["claims"]:
            lines.append(f"    - [{c['verdict']}] {c['statement']}")
        blocks.append("\n".join(lines))
        if len(blocks) >= limit:
            break
    if not blocks:
        return ""
    return "\n\n### Archeology claims for these files\n" + "\n".join(blocks) + "\n"
