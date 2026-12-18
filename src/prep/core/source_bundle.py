"""Shared source-bundle primitives for pipeline stages and Archeology.

Promoted from ``prep.core.archeology.bundle`` and
``prep.core.archeology.prompts`` so regular pipeline stages can inspect
line-numbered source files, boundary signatures, and content hashes under
explicit character budgets.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

# Declaration lines across the languages the parser handles. Bodies are
# deliberately excluded: a neighbour contributes its surface, not its logic.
_SIG = re.compile(
    r"^\s*(export\s+)?(async\s+)?"
    r"(def|class|fn|pub fn|func|function|interface|type|struct|enum|impl)\b.*$"
)


def node_file(node_id: str) -> str:
    """Reduce a graph node id to its repo-relative file path.

    ``file:src/a.py`` -> ``src/a.py``; ``sym:foo@src/a.py:12`` -> ``src/a.py``;
    anything else is returned unchanged.
    """
    if node_id.startswith("file:"):
        return node_id[5:]
    if node_id.startswith("sym:") and "@" in node_id:
        tail = node_id.split("@", 1)[1]
        return tail.rsplit(":", 1)[0] if ":" in tail else tail
    return node_id


def member_paths(member_node_ids: Iterable[str]) -> List[str]:
    """Reduce ``Cluster.member_node_ids`` to sorted, unique file paths."""
    return sorted({node_file(n) for n in member_node_ids if n.startswith("file:")})


def read_files(
    repo_root: Path,
    paths: Iterable[str],
    max_chars_per_file: int = 400_000,
) -> Dict[str, str]:
    """Read *paths* under *repo_root*, skipping anything unreadable or binary."""
    out: Dict[str, str] = {}
    root = Path(repo_root)
    for p in paths:
        if not p or p in out:
            continue
        fp = root / p
        try:
            if not fp.is_file():
                continue
            text = fp.read_text(encoding="utf-8", errors="replace")[:max_chars_per_file]
        except OSError:
            continue
        if "\x00" in text:
            continue
        out[p] = text
    return out


def input_hash(files: Dict[str, str]) -> str:
    """Content hash of a bundle — the checkpoint's 'is this still current?'."""
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.encode("utf-8", errors="replace"))
        h.update(b"\0")
        h.update(files[p].encode("utf-8", errors="replace"))
        h.update(b"\0")
    return h.hexdigest()


def boundary_surface(
    neighbour_files: Dict[str, str],
    max_lines_per_file: int = 60,
) -> str:
    """Signature-only view of neighbouring clusters."""
    parts: List[str] = []
    for p in sorted(neighbour_files):
        sigs = [ln.rstrip() for ln in neighbour_files[p].splitlines() if _SIG.match(ln)]
        sigs = sigs[:max_lines_per_file]
        if sigs:
            parts.append(f"--- {p} ---\n" + "\n".join(sigs))
    return "\n".join(parts) if parts else "(none)"


def neighbour_ids(
    cluster_id: str,
    clusters: Dict[str, List[str]],
    edges: Iterable[dict],
) -> List[str]:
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


def _format_block(path: str, content: str, *, line_numbered: bool = True) -> str:
    lines = content.splitlines()
    if line_numbered:
        body = "\n".join(f"{i + 1:5d}| {ln}" for i, ln in enumerate(lines))
    else:
        body = content
    return f"=== {path} ({len(lines)} lines) ===\n{body}"


def source_bundle(files: Dict[str, str], *, line_numbered: bool = True) -> str:
    """Render ``{path: text}`` as deterministic blocks sorted by path."""
    parts: List[str] = [
        _format_block(path, files[path], line_numbered=line_numbered)
        for path in sorted(files)
    ]
    return "\n\n".join(parts)


def edge_summary(edges: Iterable[Dict[str, Any]], limit: int = 200) -> str:
    """One line per edge: ``kind  source -> target``."""
    out: List[str] = []
    for e in edges:
        out.append(f"{e.get('kind', '?'):<10} {e.get('source', '?')} -> {e.get('target', '?')}")
        if len(out) >= limit:
            out.append(f"... ({limit} shown)")
            break
    return "\n".join(out) if out else "(no edges)"


def build_budgeted_source_bundle(
    repo_root: Path,
    file_paths: Sequence[str],
    *,
    max_total_chars: int,
    max_chars_per_file: int | None = 40_000,
    line_numbered: bool = True,
) -> Tuple[str, List[str]]:
    """Select files in priority order within *max_total_chars*, then render sorted.

    Files are chosen in the caller's priority order (e.g., hub centrality or
    hotspot severity) until adding another formatted block would exceed
    *max_total_chars*. The selected subset is then rendered sorted by path so
    identical sets yield byte-identical prompt-cache prefixes.

    Each file is cut at *max_chars_per_file* characters; ``None`` keeps it whole.
    """
    if max_total_chars <= 0 or not file_paths:
        return "", []

    root = Path(repo_root)
    selected: Dict[str, str] = {}
    used_chars = 0

    for raw_path in file_paths:
        rel = str(raw_path or "").strip()
        if not rel or rel in selected:
            continue
        fp = root / rel
        try:
            if not fp.is_file():
                continue
            text = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if max_chars_per_file is not None:
            text = text[:max_chars_per_file]
        if "\x00" in text:
            continue

        block = _format_block(rel, text, line_numbered=line_numbered)
        sep_cost = 2 if selected else 0
        if used_chars + sep_cost + len(block) > max_total_chars:
            remaining = max_total_chars - used_chars - sep_cost
            if not selected and remaining >= 200:
                header_est = len(rel) + 40
                clip = max(80, remaining - header_est)
                clipped_text = text[:clip] + "\n... [truncated]"
                block = _format_block(rel, clipped_text, line_numbered=line_numbered)
                if len(block) <= max_total_chars:
                    selected[rel] = clipped_text
                    used_chars += len(block)
            continue
        selected[rel] = text
        used_chars += sep_cost + len(block)

    if not selected:
        return "", []
    rendered = source_bundle(selected, line_numbered=line_numbered)
    if len(rendered) > max_total_chars:
        rendered = rendered[:max_total_chars]
    return rendered, sorted(selected.keys())
