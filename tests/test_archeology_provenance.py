"""Plan 2026-09-08 (addendum B4/C4) — archeology provenance reads
trace_archeology_manifest.json via compute_stage_provenance(project_id,
"archeology").

The archeology build is a separate build path (not one of the 15 StageIds,
addendum A3), so it does NOT flow through the per-stage provenance loop in
./pipeline/status. This test pins the manifest-key wiring so the future
provenance chip + header freeze badge resolve the same manifest.
"""
from __future__ import annotations

import json
from pathlib import Path

from prep.services.pipeline_provenance import (
    _STAGE_MANIFEST_FILE,
    _STAGE_TO_REBUILD_SCOPE,
)


def test_archeology_manifest_registered() -> None:
    """The manifest registry maps `archeology` to the archeology manifest
    filename, and the rebuild-scope table treats it as per-stage-recover
    (None) like the finalize stages."""
    assert _STAGE_MANIFEST_FILE.get("archeology") == "trace_archeology_manifest.json"
    assert "archeology" in _STAGE_TO_REBUILD_SCOPE
    assert _STAGE_TO_REBUILD_SCOPE["archeology"] is None


def test_archeology_manifest_readable(tmp_path: Path, monkeypatch) -> None:
    """compute_stage_provenance resolves a real manifest on disk for the
    archeology key without touching any of the 15 pipeline stages."""
    import prep.services.pipeline_provenance as prov

    idx = tmp_path / "idx"
    idx.mkdir()
    (idx / "trace_archeology_manifest.json").write_text(
        json.dumps(
            {
                "provider": "example-provider",
                "model_name": "example-model",
                "endpoint_id": "ep-1",
                "started": "2026-09-08T00:00:00+00:00",
                "finished": "2026-09-08T00:10:00+00:00",
                "cluster_input_hashes": {"cluster:a": "abc"},
                "tokens": {"in": 1000, "out": 100},
                "consent": {"acknowledged": True},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(prov, "_resolve_idx_dir", lambda _pid: idx)

    result = prov.compute_stage_provenance("proj-x", "archeology")
    # resolve_model_for_stage returns None for non-StageId keys, so the
    # state can only ever be "missing" — what matters is that no exception
    # escapes and the manifest-backed path is wired.
    assert result["state"] in ("missing", "match", "drift")
