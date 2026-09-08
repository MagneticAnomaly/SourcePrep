"""Source bundle and boundary surface for one cluster (plan O1).

The worker needs three things per cluster: the complete source of its own
members, a signature-only view of the clusters it touches (addendum G2 —
the neighbour's *interface*, never its body), and a content hash that lets
a resumed run tell "already analysed" from "the source moved under us".
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Dict, Iterable, List

from prep.core.archeology.reflexion_verifier import node_file

# Declaration lines across the languages the parser handles. Bodies are
# deliberately excluded: a neighbour contributes its surface, not its logic.
_SIG = re.compile(
    r"^\s*(export\s+)?(async\s+)?"
    r"(def|class|fn|pub fn|func|function|interface|type|struct|enum|impl)\b.*$"
)


def member_paths(member_node_ids: Iterable[str]) -> List[str]:
    """Reduce ``Cluster.member_node_ids`` to sorted, unique file paths."""
    return sorted({node_file(n) for n in member_node_ids if n.startswith("file:")})


def read_files(repo_root: Path, paths: List[str], max_chars_per_file: int = 400_000) -> Dict[str, str]:
    """Read *paths* under *repo_root*, skipping anything unreadable."""
    out: Dict[str, str] = {}
    for p in paths:
        fp = repo_root / p
        try:
            out[p] = fp.read_text(encoding="utf-8", errors="replace")[:max_chars_per_file]
        except OSError:
            continue
    return out


def input_hash(files: Dict[str, str]) -> str:
    """Content hash of a bundle — the checkpoint's "is this still current?"."""
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.encode())
        h.update(b"\0")
        h.update(files[p].encode())
        h.update(b"\0")
    return h.hexdigest()


def boundary_surface(neighbour_files: Dict[str, str], max_lines_per_file: int = 60) -> str:
    """Signature-only view of neighbouring clusters (addendum G2)."""
    parts: List[str] = []
    for p in sorted(neighbour_files):
        sigs = [ln.rstrip() for ln in neighbour_files[p].splitlines() if _SIG.match(ln)]
        sigs = sigs[:max_lines_per_file]
        if sigs:
            parts.append(f"--- {p} ---\n" + "\n".join(sigs))
    return "\n".join(parts) if parts else "(none)"


def neighbour_ids(cluster_id: str, clusters: Dict[str, List[str]], edges: Iterable[dict]) -> List[str]:
    """Cluster ids sharing at least one edge with *cluster_id*."""
    owner = {p: cid for cid, paths in clusters.items() for p in paths}
    mine = set(clusters.get(cluster_id) or ())
    hits = set()
    for e in edges:
        s = node_file(str(e.get("source", "")))
        t = node_file(str(e.get("target", "")))
        if s in mine and t in owner and owner[t] != cluster_id:
            hits.add(owner[t])
        if t in mine and s in owner and owner[s] != cluster_id:
            hits.add(owner[s])
    return sorted(hits)


def cluster_edges(member_files: Iterable[str], edges: Iterable[dict]) -> List[dict]:
    """Edges with at least one endpoint inside *member_files*.

    Matching is on the whole reduced path, never a suffix: a cluster owning
    ``a.py`` must not absorb the edges of ``data.py``.
    """
    mine = set(member_files)
    return [
        e for e in edges
        if node_file(str(e.get("source", ""))) in mine
        or node_file(str(e.get("target", ""))) in mine
    ]
