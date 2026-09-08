"""Plan 2026-09-08 (T1.3/C4) — archeology clustering module wiring.

Pins the archeology package's single-entry-point contract: clusters load
from the index dir, cluster_id is the canonical identity everywhere
(addendum E3/C5), and the staleness hash (addendum C3) uses the shared
compute_trace_files_hash helper on both writer and reader sides.
"""
from __future__ import annotations

import json
from pathlib import Path

from prep.core.archeology import (
    BLUEPRINTS_FILE,
    DEFAULT_RESOLUTION,
    MANIFEST_FILE,
    PROTOCOLS_FILE,
    REFLEXION_FILE,
    TASK_PROTOCOL,
    TASK_SUBSYSTEM,
)
from prep.core.archeology.clustering import (
    cluster_for_archeology,
    cluster_map,
    compute_trace_files_hash,
    load_edges,
    load_file_paths,
)


def test_output_constants_match_keep_set() -> None:
    """The module constants must name exactly the files ARCHEOLOGY_OUTPUTS
    protects from reset (B3) — a rename here without a matching stages.py
    update would silently break reset survival."""
    from prep.services.pipeline.stages import ARCHEOLOGY_OUTPUTS

    assert ARCHEOLOGY_OUTPUTS.files == {
        BLUEPRINTS_FILE,
        PROTOCOLS_FILE,
        REFLEXION_FILE,
        MANIFEST_FILE,
    }
    assert DEFAULT_RESOLUTION == 0.8
    assert TASK_SUBSYSTEM == "archeology.subsystem"
    assert TASK_PROTOCOL == "archeology.protocol"


def test_load_file_paths_from_manifest(tmp_path: Path) -> None:
    (tmp_path / "trace_manifest.json").write_text(
        json.dumps({"file_hashes": {"src/b.py": "h2", "src/a.py": "h1"}}),
        encoding="utf-8",
    )
    assert load_file_paths(tmp_path) == ["src/a.py", "src/b.py"]


def test_load_file_paths_missing(tmp_path: Path) -> None:
    assert load_file_paths(tmp_path) == []


def test_load_edges(tmp_path: Path) -> None:
    (tmp_path / "trace_edges.jsonl").write_text(
        '{"source":"file:src/a.py","target":"file:src/b.py","kind":"calls"}\n'
        "\n"  # blank lines tolerated
        '{"source":"file:src/b.py","target":"file:src/c.py","kind":"imports"}\n',
        encoding="utf-8",
    )
    edges = load_edges(tmp_path)
    assert len(edges) == 2
    assert edges[0]["kind"] == "calls"


def test_cluster_for_archeology_identity(tmp_path: Path) -> None:
    """cluster_for_archeology returns Cluster objects whose cluster_id is the
    canonical identity (E3). With 3 dir-sibling files + 2 call edges, Louvain
    (or the connected-components fallback) must yield at least one cluster;
    every cluster_id must be unique and non-empty."""
    (tmp_path / "trace_manifest.json").write_text(
        json.dumps(
            {
                "file_hashes": {
                    "src/a.py": "h1",
                    "src/b.py": "h2",
                    "src/c.py": "h3",
                }
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trace_edges.jsonl").write_text(
        '{"source":"file:src/a.py","target":"file:src/b.py","kind":"calls","metadata":{"confidence":0.9}}\n'
        '{"source":"file:src/b.py","target":"file:src/c.py","kind":"calls","metadata":{"confidence":0.9}}\n',
        encoding="utf-8",
    )
    clusters = cluster_for_archeology(tmp_path)
    assert len(clusters) >= 1
    ids = [c.cluster_id for c in clusters]
    assert len(ids) == len(set(ids)), "cluster_id must be unique"
    assert all(ids), "cluster_id must be non-empty"
    # cluster_map keys by cluster_id verbatim
    m = cluster_map(clusters)
    assert set(m.keys()) == set(ids)


def test_compute_trace_files_hash(tmp_path: Path) -> None:
    assert compute_trace_files_hash(tmp_path) is None  # no manifest

    (tmp_path / "trace_manifest.json").write_text(
        json.dumps({"file_hashes": {"a.py": "h1", "b.py": "h2"}}),
        encoding="utf-8",
    )
    h1 = compute_trace_files_hash(tmp_path)
    assert h1 is not None and len(h1) == 64  # sha256 hex

    # Deterministic across key order
    (tmp_path / "trace_manifest.json").write_text(
        json.dumps({"file_hashes": {"b.py": "h2", "a.py": "h1"}}),
        encoding="utf-8",
    )
    assert compute_trace_files_hash(tmp_path) == h1

    # Any changed file hash changes the hash — the staleness signal (C3)
    (tmp_path / "trace_manifest.json").write_text(
        json.dumps({"file_hashes": {"a.py": "h1", "b.py": "changed"}}),
        encoding="utf-8",
    )
    assert compute_trace_files_hash(tmp_path) != h1

    # Any added file changes the hash too
    (tmp_path / "trace_manifest.json").write_text(
        json.dumps({"file_hashes": {"a.py": "h1", "b.py": "h2", "c.py": "h3"}}),
        encoding="utf-8",
    )
    assert compute_trace_files_hash(tmp_path) != h1
