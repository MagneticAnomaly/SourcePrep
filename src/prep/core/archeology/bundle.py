"""Source bundle and boundary surface for one cluster (plan O1).

Re-exports shared primitives from ``prep.core.source_bundle`` so Archeology
callers and tests keep their existing import paths while regular pipeline
stages share the same implementation.
"""
from __future__ import annotations

from prep.core.source_bundle import (  # noqa: F401
    _SIG,
    boundary_surface,
    cluster_edges,
    input_hash,
    member_paths,
    neighbour_ids,
    read_files,
)
