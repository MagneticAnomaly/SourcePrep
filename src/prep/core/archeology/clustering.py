"""Structural clustering for archeology mode (Plan 2026-09-08, T1.3).

``build_clusters_structural()`` (``cluster.py:865``) is the canonical
clustering entry point for archeology. It is deterministic (seed=42, pure
edge-weight Louvain, no LLM tags) and runs before any frontier call —
making it usable as the unit of work for cost estimation, resume
checkpoints, status payloads, and blueprint jsonl keys (addendum C5).

This module provides the archeology-specific wrapper that loads edges and
file paths from the index directory, runs the structural clustering, and
returns clusters keyed by ``Cluster.cluster_id`` (addendum E3).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from prep.core.cluster import Cluster, build_clusters_structural

from . import DEFAULT_RESOLUTION

logger = logging.getLogger(__name__)


def compute_trace_files_hash(idx_dir: Path) -> str | None:
    """Stable hash of the current trace manifest's ``file_hashes`` dict.

    The archeology manifest writer (T3.2) stores this value under
    ``trace_files_hash``; the status endpoint recomputes it on each poll
    to detect staleness (addendum C3 — any changed/added/removed file makes
    the snapshot stale). Returns None when no trace manifest exists.
    """
    tm_path = idx_dir / "trace_manifest.json"
    if not tm_path.exists():
        return None
    try:
        import hashlib

        data = json.loads(tm_path.read_text(encoding="utf-8"))
        file_hashes = data.get("file_hashes") or {}
        return hashlib.sha256(
            json.dumps(file_hashes, sort_keys=True).encode("utf-8")
        ).hexdigest()
    except Exception:
        logger.debug("Failed to hash trace_manifest.json", exc_info=True)
        return None


def load_file_paths(idx_dir: Path) -> list[str]:
    """Load repo-relative file paths from ``trace_manifest.json``.

    The manifest's ``file_hashes`` dict is the canonical source of parsed
    files (one entry per kind:file node). Falls back to ``trace_nodes.jsonl``
    if the manifest is missing.
    """
    manifest_path = idx_dir / "trace_manifest.json"
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            file_hashes = data.get("file_hashes") or {}
            if file_hashes:
                return sorted(file_hashes.keys())
        except Exception:
            logger.debug("Failed to read trace_manifest.json", exc_info=True)

    # Fallback: scan trace_nodes.jsonl for kind:file entries
    nodes_path = idx_dir / "trace_nodes.jsonl"
    if not nodes_path.exists():
        return []
    paths: list[str] = []
    try:
        with open(nodes_path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                entry = json.loads(line)
                if entry.get("kind") == "file":
                    nid = entry.get("id", "")
                    if nid.startswith("file:"):
                        paths.append(nid[5:])
    except Exception:
        logger.debug("Failed to read trace_nodes.jsonl", exc_info=True)
    return sorted(paths)


def load_edges(idx_dir: Path) -> list[dict[str, Any]]:
    """Load trace edges from ``trace_edges.jsonl``.

    Each line is a dict with ``source``, ``target``, ``kind``, and optional
    ``metadata``. These are the parser-extracted AST edges that the Louvain
    partitioner uses.
    """
    edges_path = idx_dir / "trace_edges.jsonl"
    if not edges_path.exists():
        return []
    edges: list[dict[str, Any]] = []
    try:
        with open(edges_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    edges.append(json.loads(line))
    except Exception:
        logger.debug("Failed to read trace_edges.jsonl", exc_info=True)
    return edges


def cluster_for_archeology(
    idx_dir: Path,
    *,
    resolution: float = DEFAULT_RESOLUTION,
    max_cluster_abs: int | None = None,
    min_cluster_size: int = 2,
) -> list[Cluster]:
    """Run structural clustering for an archeology build.

    This is the single entry point that the archeology build path, the
    pre-flight cost estimator, and the status endpoint all call. It loads
    file paths and edges from the index directory and delegates to
    ``build_clusters_structural()``.

    Args:
        idx_dir: Project index directory.
        resolution: Louvain resolution (lower = larger clusters).
            Default 0.8 per addendum D5. The modal exposes this as an
            advanced control.
        max_cluster_abs: Maximum cluster size before splitting. When
            None, uses the default from ``cluster.py`` (50). The modal
            raises this only when the assigned endpoint's context window
            permits (addendum A7, D5).
        min_cluster_size: Merge clusters smaller than this.

    Returns:
        List of ``Cluster`` objects. The ``cluster_id`` is the canonical
        identity everywhere — blueprint jsonl keys, checkpoint keys,
        status payload entries, and the panel (addendum E3, C5).
    """
    file_paths = load_file_paths(idx_dir)
    edges = load_edges(idx_dir)

    kwargs: dict[str, Any] = {
        "min_cluster_size": min_cluster_size,
        "resolution": resolution,
    }
    if max_cluster_abs is not None:
        kwargs["max_cluster_abs"] = max_cluster_abs

    return build_clusters_structural(file_paths, edges, **kwargs)


def cluster_map(clusters: list[Cluster]) -> dict[str, Cluster]:
    """Build a ``cluster_id → Cluster`` map for O(1) lookup.

    The blueprint jsonl, checkpoint, and status payload all key by
    ``cluster_id``. This helper ensures a single lookup path.
    """
    return {c.cluster_id: c for c in clusters}
