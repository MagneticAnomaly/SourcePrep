"""F-87c: preserve actual pre-rebuild bytes for the existing F-84 backup selector.

Only the project registration and external derived-store cleanup are replaced.
The real PipelineOrchestrator, journal and checkpoint module are used. These
tests do not define a new rollback policy or modify rebuild/cancel semantics.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline_checkpoint import (
    CHECKPOINT_STAGES,
    create_checkpoint,
    create_pre_rebuild_checkpoint,
)
from prep.services.pipeline_orchestrator import PipelineOrchestrator


def test_pre_rebuild_checkpoint_copies_trace_files(tmp_path: Path):
    (tmp_path / "trace_nodes.jsonl").write_text('{"id":"before"}\n')

    path = create_pre_rebuild_checkpoint(tmp_path, "pre_rebuild_42")

    assert path is not None
    copied = Path(path) / "trace_nodes.jsonl"
    assert copied.read_text() == '{"id":"before"}\n'
    (tmp_path / "trace_nodes.jsonl").write_text("after\n")
    assert copied.read_text() == '{"id":"before"}\n'


def test_existing_rebuild_call_uses_pre_rebuild_entry_point(tmp_path: Path):
    (tmp_path / "trace_nodes.jsonl").write_text('{"id":"before"}\n')

    # This is the existing orchestrator call, including its F-87c namespace.
    path = create_checkpoint(tmp_path, "pre_rebuild_42", "pre_rebuild")

    assert path == str(tmp_path / ".checkpoints" / "pre_rebuild_42")
    assert (Path(path) / "trace_nodes.jsonl").exists()
    assert "pre_rebuild" not in CHECKPOINT_STAGES
    assert create_checkpoint(tmp_path, "run-unknown", "unknown_stage") is None
    assert not (tmp_path / ".checkpoints" / "run-unknown").exists()


def test_empty_pre_rebuild_checkpoint_leaves_no_empty_directory(tmp_path: Path):
    assert create_pre_rebuild_checkpoint(tmp_path, "pre_rebuild_42") is None
    assert not (tmp_path / ".checkpoints" / "pre_rebuild_42").exists()


def test_pre_rebuild_entry_point_rejects_other_namespaces(tmp_path: Path):
    with pytest.raises(ValueError, match="pre_rebuild_"):
        create_pre_rebuild_checkpoint(tmp_path, "run-abc")


@pytest.fixture
def rebuild_pipeline(tmp_path: Path):
    from prep.services import pipeline_journal as pj_mod
    from prep.services.pipeline_journal import PipelineJournal

    idx_dir = tmp_path / ".sourceprep"
    idx_dir.mkdir()
    (idx_dir / "trace_nodes.jsonl").write_text('{"id":"before"}\n')
    (idx_dir / "trace_augmented.jsonl").write_text('{"id":"before"}\n')
    project = SimpleNamespace(
        id="pre-rebuild-project", path=str(tmp_path), mode="embedded", config={},
    )
    journal = PipelineJournal()
    journal.init(tmp_path / "journal.db")
    with patch.object(pj_mod, "journal", journal), patch(
        "prep.services.project_helpers.require_project", return_value=project,
    ), patch(
        "prep.core.project_registry.project_index_dir", return_value=idx_dir,
    ), patch(
        "prep.services.project_helpers.get_project_activity_status", return_value="active",
    ), patch("prep.services.concept_store.concept_store.clear_project"), patch(
        "prep.services.antibody_store.antibody_store.clear_project",
    ):
        pipeline = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield pipeline, idx_dir
        for slot in pipeline._orchestrator.all_slots():
            if slot.thread is not None:
                slot.thread.join(timeout=5)
        pipeline._runs.clear()
        pipeline._force_from_start_runs.clear()
    journal.close()


def test_rebuild_start_saves_trace_before_existing_stage_wipe(rebuild_pipeline):
    pipeline, idx_dir = rebuild_pipeline

    # Rebuild setup takes its checkpoint before U15's deferred per-stage wipe.
    # Calling these two existing methods directly avoids dispatching workers.
    pipeline._wipe_rebuild_caches("pre-rebuild-project", scope="fast_sync")
    snapshots = list((idx_dir / ".checkpoints").glob("pre_rebuild_*"))
    assert len(snapshots) == 1
    assert (snapshots[0] / "trace_nodes.jsonl").read_text() == '{"id":"before"}\n'
    pipeline._wipe_stage_files_for_rebuild("pre-rebuild-project", "catalogue")

    # Structural keeps its atomic-overwrite output; catalogue is wiped per-stage.
    assert (idx_dir / "trace_nodes.jsonl").read_text() == '{"id":"before"}\n'
    assert not (idx_dir / "trace_augmented.jsonl").exists()
    assert (snapshots[0] / "trace_augmented.jsonl").read_text() == '{"id":"before"}\n'


def test_f84_selects_newest_actual_pre_rebuild_over_golden(
    rebuild_pipeline, monkeypatch,
):
    pipeline, idx_dir = rebuild_pipeline
    root = idx_dir / ".checkpoints"
    for name, value in (("_golden", "golden"), ("pre_rebuild_10", "older"), ("pre_rebuild_20", "newest")):
        directory = root / name
        directory.mkdir(parents=True)
        (directory / "trace_nodes.jsonl").write_text(value)
    (idx_dir / "trace_nodes.jsonl").write_text("rebuild")
    monkeypatch.setattr(pipeline, "_cancel_running_runs_for_revert", lambda pid: None)
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda pid: None)

    pipeline._revert_rebuild_to_backup("pre-rebuild-project")

    assert (idx_dir / "trace_nodes.jsonl").read_text() == "newest"
