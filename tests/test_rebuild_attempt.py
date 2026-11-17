"""Attempt-scoped rollback: preserve unrelated and externally changed work."""
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services.build_orchestrator import BuildOrchestrator, BuildType
from prep.services.pipeline.rebuild_attempt import RebuildAttempt
from prep.services.pipeline.recovery import (
    RecoveryManager,
    read_reset_barrier,
    write_reset_barrier,
)
from prep.services.pipeline.stages import StageId
from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine
from prep.services.pipeline_orchestrator import PipelineOrchestrator
from tests import test_phase145_p1_pausing_and_slot_reset as p1


def test_restore_only_attempt_owned_files(tmp_path: Path):
    checkpoint = tmp_path / ".checkpoints" / "pre_rebuild_test"
    checkpoint.mkdir(parents=True)
    (checkpoint / "changed.jsonl").write_text("before")
    (tmp_path / "changed.jsonl").write_text("before")
    (tmp_path / "unrelated.jsonl").write_text("keep")
    attempt = RebuildAttempt("attempt-1", "all", "pre_rebuild_test")
    attempt.record(tmp_path / "changed.jsonl", tmp_path)
    attempt.record(tmp_path / "created.jsonl", tmp_path)
    (tmp_path / "changed.jsonl").write_text("after")
    attempt.record_write(tmp_path / "changed.jsonl", tmp_path)
    (tmp_path / "created.jsonl").write_text("created")
    attempt.record_write(tmp_path / "created.jsonl", tmp_path)
    result = attempt.restore(tmp_path)
    assert set(result["restored"]) == {"changed.jsonl", "created.jsonl"}
    assert (tmp_path / "changed.jsonl").read_text() == "before"
    assert not (tmp_path / "created.jsonl").exists()
    assert (tmp_path / "unrelated.jsonl").read_text() == "keep"
    assert result["complete"] is True


def test_external_edit_is_preserved_and_reported(tmp_path: Path):
    (tmp_path / "changed.jsonl").write_text("before")
    checkpoint = tmp_path / ".checkpoints" / "pre_rebuild_test"
    checkpoint.mkdir(parents=True)
    (checkpoint / "changed.jsonl").write_text("before")
    attempt = RebuildAttempt("attempt-2", "all", "pre_rebuild_test")
    attempt.record(tmp_path / "changed.jsonl", tmp_path, checkpoint=checkpoint)
    (tmp_path / "changed.jsonl").write_text("attempt")
    attempt.record_write(tmp_path / "changed.jsonl", tmp_path)
    (tmp_path / "changed.jsonl").write_text("external")
    result = attempt.restore(tmp_path)
    assert (tmp_path / "changed.jsonl").read_text() == "external"
    assert result["preserved_conflicts"] == ["changed.jsonl"]
    assert result["complete"] is False


def test_missing_checkpoint_blocks_restore(tmp_path: Path):
    (tmp_path / "changed.jsonl").write_text("before")
    attempt = RebuildAttempt("attempt-3", "all", "pre_rebuild_missing")
    attempt.record(tmp_path / "changed.jsonl", tmp_path)
    result = attempt.restore(tmp_path)
    assert (tmp_path / "changed.jsonl").read_text() == "before"
    assert result["missing_evidence"] == ["changed.jsonl"]
    assert result["complete"] is False


def test_created_file_external_edit_is_preserved(tmp_path: Path):
    """Row 7, created half: bytes changed after the attempt's recorded write
    are preserved and reported as a conflict."""
    attempt = _attempt_with_checkpoint(tmp_path, "attempt-4")
    attempt.record(tmp_path / "created.jsonl", tmp_path)
    (tmp_path / "created.jsonl").write_text("created")
    attempt.record_write(tmp_path / "created.jsonl", tmp_path)
    (tmp_path / "created.jsonl").write_text("external")
    result = attempt.restore(tmp_path)
    assert (tmp_path / "created.jsonl").read_text() == "external"
    assert result["preserved_conflicts"] == ["created.jsonl"]


def test_missing_checkpoint_directory_preserves_preexisting_file(tmp_path: Path):
    (tmp_path / "changed.jsonl").write_text("attempt")
    attempt = RebuildAttempt("attempt-5", "all", "pre_rebuild_missing")
    attempt.files["changed.jsonl"] = {
        "existed": True, "created_by_attempt": False,
        "checkpoint": ".checkpoints/pre_rebuild_missing/changed.jsonl",
        "last_write_sha256": None,
    }

    result = attempt.restore(tmp_path)

    assert (tmp_path / "changed.jsonl").read_text() == "attempt"
    assert result["missing_evidence"] == ["changed.jsonl"]
    assert result["complete"] is False


def test_unknown_external_change_is_preserved_without_a_recorded_write(tmp_path: Path):
    checkpoint = tmp_path / ".checkpoints" / "pre_rebuild_test"
    checkpoint.mkdir(parents=True)
    (checkpoint / "changed.jsonl").write_text("before")
    (tmp_path / "changed.jsonl").write_text("before")
    attempt = RebuildAttempt("attempt-6", "all", "pre_rebuild_test")
    attempt.record(tmp_path / "changed.jsonl", tmp_path)
    (tmp_path / "changed.jsonl").write_text("external")

    result = attempt.restore(tmp_path)

    assert (tmp_path / "changed.jsonl").read_text() == "external"
    assert result["preserved_conflicts"] == ["changed.jsonl"]


@pytest.fixture
def attempt_pipeline(tmp_path: Path):
    idx_dir = tmp_path / ".sourceprep"
    idx_dir.mkdir()
    project = SimpleNamespace(id="attempt-project", path=str(tmp_path), mode="embedded", config={})
    with patch(
        "prep.services.project_helpers.require_project", return_value=project,
    ), patch(
        "prep.core.project_registry.project_index_dir", return_value=idx_dir,
    ), patch(
        "prep.services.project_helpers.get_project_activity_status", return_value="active",
    ), patch("prep.services.concept_store.concept_store.clear_project", return_value=0), patch(
        "prep.services.antibody_store.antibody_store.clear_project", return_value=0,
    ):
        pipeline = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield pipeline, idx_dir


def test_confirming_rollback_after_failure_needs_no_live_run(attempt_pipeline):
    pipeline, idx_dir = attempt_pipeline
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    attempt = pipeline._rebuild_attempts["attempt-project"]
    pipeline._wipe_stage_files_for_rebuild(
        "attempt-project", "catalogue", attempt=pipeline._rebuild_attempts["attempt-project"],
    )
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    attempt.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    (idx_dir / "trace_augment_manifest.json").write_text("after-manifest")
    attempt.record_write(idx_dir / "trace_augment_manifest.json", idx_dir)
    attempt.save(idx_dir)

    result = pipeline.confirm_rebuild_rollback("attempt-project", attempt.attempt_id)

    assert result["complete"] is True
    assert (idx_dir / "trace_augmented.jsonl").read_text() == "before"


def test_rollback_records_actual_checkpoint_and_persists(attempt_pipeline):
    pipeline, idx_dir = attempt_pipeline
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    pipeline._wipe_stage_files_for_rebuild(
        "attempt-project", "catalogue", attempt=pipeline._rebuild_attempts["attempt-project"],
    )

    restored = RebuildAttempt.load(idx_dir)
    assert restored is not None
    assert restored.preview(idx_dir)["missing_checkpoint"] is False
    assert restored.preview(idx_dir)["missing_evidence"] == []


def test_attempt_stage_outputs_include_checkpointed_shared_stores(attempt_pipeline):
    pipeline, idx_dir = attempt_pipeline
    (idx_dir / "knowledge_embeddings.npy").write_bytes(b"before")
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    attempt = pipeline._rebuild_attempts["attempt-project"]

    attempt.record_stage_outputs(idx_dir, "knowledge")

    assert attempt.preview(idx_dir)["missing_evidence"] == []
    assert "knowledge_embeddings.npy" in attempt.files


def test_confirming_rollback_cancels_and_drains_the_same_attempt(attempt_pipeline):
    pipeline, idx_dir = attempt_pipeline
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    attempt = pipeline._rebuild_attempts["attempt-project"]
    pipeline._runs[("attempt-project", "fast_sync")] = SimpleNamespace(
        project_id="attempt-project", group="fast_sync",
        is_active=True, is_paused=False,
        rebuild_attempt_id=attempt.attempt_id,
    )
    calls = []

    def cancel(project_id, *, revert=True, rebuild_attempt_id=None):
        assert rebuild_attempt_id == attempt.attempt_id
        calls.append((project_id, revert))
        pipeline._runs.clear()
        return True

    pipeline.cancel_live_runs = cancel
    pipeline._orchestrator.all_slots = lambda project_id: [SimpleNamespace(
        project_id=project_id, cancel_token=SimpleNamespace(attempt_id=attempt.attempt_id),
        thread=None,
    )]

    result = pipeline.confirm_rebuild_rollback("attempt-project", attempt.attempt_id)

    assert calls == [("attempt-project", False)]
    assert result["complete"] is True


def test_rollback_refuses_to_restore_while_attempt_worker_is_alive(attempt_pipeline):
    pipeline, idx_dir = attempt_pipeline
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    attempt = pipeline._rebuild_attempts["attempt-project"]
    pipeline._revert_rebuild_to_backup = lambda project_id: pytest.fail("whole-index restore")
    pipeline._runs[("attempt-project", "fast_sync")] = SimpleNamespace(
        project_id="attempt-project", group="fast_sync",
        is_active=True, is_paused=False,
        rebuild_attempt_id=attempt.attempt_id,
    )
    pipeline.cancel_live_runs = lambda project_id, **kwargs: pipeline._runs.clear() or True
    worker_started = threading.Event()
    worker_release = threading.Event()
    worker = threading.Thread(target=lambda: (worker_started.set(), worker_release.wait()))
    worker.start()
    worker_started.wait(timeout=2)
    pipeline._orchestrator.all_slots = lambda project_id: [SimpleNamespace(
        project_id=project_id, cancel_token=SimpleNamespace(attempt_id=attempt.attempt_id),
        thread=worker,
    )]

    try:
        with patch("prep.services.pipeline.orchestrator.time.monotonic", side_effect=[0, 31, 31, 31]):
            with pytest.raises(RuntimeError, match="worker"):
                pipeline.confirm_rebuild_rollback("attempt-project", attempt.attempt_id)
    finally:
        worker_release.set()
        worker.join(timeout=2)

    assert pipeline._rebuild_attempts["attempt-project"] is attempt


def test_confirming_new_attempt_does_not_cancel_old_attempt(attempt_pipeline):
    pipeline, idx_dir = attempt_pipeline
    first = RebuildAttempt.create("all")
    second = RebuildAttempt.create("all")
    pipeline._rebuild_attempts["attempt-project"] = second
    pipeline.cancel_live_runs = lambda project_id, *, revert=True: pytest.fail("stale confirmation cancelled a run")
    (idx_dir / "rebuild_attempt.json").write_text("{}")

    with pytest.raises(ValueError, match="no longer current"):
        pipeline.confirm_rebuild_rollback("attempt-project", first.attempt_id)


def test_shared_store_evidence_survives_restart_and_retains_attempt(attempt_pipeline):
    pipeline, idx_dir = attempt_pipeline
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    attempt = pipeline._rebuild_attempts["attempt-project"]
    attempt.shared_store_evidence.append("concepts: no pre-rebuild snapshot")
    attempt.save(idx_dir)
    reloaded = RebuildAttempt.load(idx_dir)
    pipeline._rebuild_attempts.clear()

    assert reloaded is not None
    assert reloaded.preview(idx_dir)["missing_evidence"] == ["concepts: no pre-rebuild snapshot"]
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline):
        from fastapi.testclient import TestClient

        from prep.server import app
        with patch("prep.services.project_helpers.require_project_writable"):
            with TestClient(app) as client:
                response = client.post(
                    "/projects/attempt-project/pipeline/rebuild/stop",
                    json={"confirm_attempt_id": attempt.attempt_id},
                )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REBUILD_ROLLBACK_INCOMPLETE"
    assert RebuildAttempt.load(idx_dir) is not None


def test_restored_manifests_map_to_actual_stages():
    attempt = RebuildAttempt("attempt-7", "all", "pre_rebuild_test")

    assert attempt.restored_stages(["trace_augment_manifest.json"]) == ["catalogue"]
    assert attempt.restored_stages(["knowledge_embeddings.npy"]) == ["deep_knowledge", "knowledge"]


def test_confirmed_restore_marks_the_attempt_stages_restored(attempt_pipeline):
    pipeline, idx_dir = attempt_pipeline
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    attempt = pipeline._rebuild_attempts["attempt-project"]
    pipeline._wipe_stage_files_for_rebuild(
        "attempt-project", "catalogue", attempt=pipeline._rebuild_attempts["attempt-project"],
    )
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    attempt.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    (idx_dir / "trace_augment_manifest.json").write_text("after-manifest")
    attempt.record_write(idx_dir / "trace_augment_manifest.json", idx_dir)
    attempt.save(idx_dir)
    pipeline._emit_pipeline_status = lambda project_id: None
    from prep.services.pipeline.state_machine import Event
    run = PipelineGroupStateMachine(project_id="attempt-project", group="fast_sync", stages=["catalogue"])
    run.transition(Event.START)
    run.transition(Event.STAGE_FAILED)
    pipeline._runs[("attempt-project", "fast_sync")] = run

    result = pipeline.confirm_rebuild_rollback("attempt-project", attempt.attempt_id)

    assert result["complete"] is True
    assert run.stage_results["catalogue"] == "restored_from_backup"
    assert RebuildAttempt.load(idx_dir) is None


def test_explicit_checkpoint_supersedes_incomplete_created_record(tmp_path: Path):
    path = tmp_path / "output.jsonl"
    attempt = RebuildAttempt("checkpoint-ownership", "all", "pre_rebuild_present")
    attempt.record(path, tmp_path)
    checkpoint = tmp_path / attempt.checkpoint_path
    checkpoint.mkdir(parents=True)
    (checkpoint / "output.jsonl").write_text("before")
    path.write_text("before")
    attempt.record(path, tmp_path, checkpoint=checkpoint)
    path.write_text("after")
    attempt.record_write(path, tmp_path)

    result = attempt.restore(tmp_path)

    assert result["complete"] is True
    assert path.read_text() == "before"


@pytest.mark.parametrize("checkpoint", ["present", "missing"])
def test_created_file_without_recorded_write_is_preserved(tmp_path: Path, checkpoint):
    """Row 4: a file created externally after the attempt's initial record()
    and never passed through record_write() is preserved. With the
    attempt's checkpoint it is a conflict; without it, missing evidence.
    Either way the result is incomplete and preview agrees with restore."""
    if checkpoint == "present":
        attempt = _attempt_with_checkpoint(tmp_path, "unrecorded-create")
    else:
        attempt = RebuildAttempt("unrecorded-create", "all", "pre_rebuild_missing")
    attempt.record(tmp_path / "external.jsonl", tmp_path)
    (tmp_path / "external.jsonl").write_text("external")

    preview = attempt.preview(tmp_path)
    result = attempt.restore(tmp_path)

    reported = "preserved_conflicts" if checkpoint == "present" else "missing_evidence"
    assert result[reported] == ["external.jsonl"]
    assert preview["conflicts"] == result["preserved_conflicts"]
    assert preview["missing_evidence"] == result["missing_evidence"]
    assert result["restored"] == []
    assert result["complete"] is False
    assert (tmp_path / "external.jsonl").read_text() == "external"


def test_deleted_preexisting_file_with_missing_checkpoint_is_not_restored(tmp_path: Path):
    (tmp_path / "output.jsonl").write_text("before")
    attempt = RebuildAttempt("deleted-output", "all", "pre_rebuild_missing")
    attempt.record(tmp_path / "output.jsonl", tmp_path)
    (tmp_path / "output.jsonl").unlink()

    result = attempt.restore(tmp_path)

    assert not (tmp_path / "output.jsonl").exists()
    assert result["restored"] == []
    assert result["missing_evidence"] == ["output.jsonl"]
    assert result["complete"] is False


def test_deleted_preexisting_file_with_checkpoint_is_a_conflict(tmp_path: Path):
    (tmp_path / "output.jsonl").write_text("before")
    attempt = RebuildAttempt("deleted-output-known", "all", "pre_rebuild_present")
    checkpoint = tmp_path / ".checkpoints" / "pre_rebuild_present"
    checkpoint.mkdir(parents=True)
    (checkpoint / "output.jsonl").write_text("before")
    attempt.record(tmp_path / "output.jsonl", tmp_path)
    (tmp_path / "output.jsonl").unlink()

    result = attempt.restore(tmp_path)

    assert not (tmp_path / "output.jsonl").exists()
    assert result["preserved_conflicts"] == ["output.jsonl"]
    assert result["complete"] is False


def _live_run(project_id: str, group: str, attempt_id: str | None):
    run = PipelineGroupStateMachine(
        project_id=project_id, group=group, stages=["catalogue"],
        rebuild_attempt_id=attempt_id,
    )
    assert run.transition(Event.START)
    return run


@pytest.mark.parametrize("ownership", [None, "another-attempt"])
def test_confirmation_refuses_unowned_or_different_live_run(
    attempt_pipeline, monkeypatch, ownership,
):
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    attempt = pipeline._rebuild_attempts["attempt-project"]
    assert write_reset_barrier("attempt-project", "rebuild", "all")
    pipeline._force_from_start_runs.add("attempt-project")
    run = _live_run("attempt-project", "fast_sync", ownership)
    pipeline._runs[("attempt-project", "fast_sync")] = run
    cancelled = []
    monkeypatch.setattr(
        pipeline, "cancel_live_runs",
        lambda *args, **kwargs: cancelled.append((args, kwargs)),
    )

    with pytest.raises(RuntimeError, match="unknown or different attempt ownership"):
        pipeline.confirm_rebuild_rollback("attempt-project", attempt.attempt_id)

    assert cancelled == []
    assert pipeline._runs[("attempt-project", "fast_sync")] is run
    assert run.state.value == "running"
    assert run.rebuild_attempt_id == ownership
    assert RebuildAttempt.load(idx_dir).attempt_id == attempt.attempt_id
    # The other run's barrier and rebuild flag are untouched as well.
    assert read_reset_barrier("attempt-project") is not None
    assert "attempt-project" in pipeline._force_from_start_runs


@pytest.mark.parametrize("revert", [False, True], ids=["infrastructure", "user"])
def test_cancel_cleanup_preserves_other_attempt_terminal_history(
    attempt_pipeline, monkeypatch, revert,
):
    """Row 3: cancelling an attempt's run retires only that attempt's
    terminal runs. Another attempt's failed run and a historical run no
    attempt owns stay registered with their history and pause markers."""
    from prep.services.pipeline.recovery import write_reset_barrier
    from prep.services.pipeline.state_machine import Event

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    attempt = RebuildAttempt.create("all")
    pipeline._rebuild_attempts[pid] = attempt
    attempt.save(idx_dir)
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._force_from_start_runs.add(pid)
    cancelled = _live_run(pid, "fast_sync", attempt.attempt_id)
    unrelated = _live_run(pid, "deep_enrichment", "another-attempt")
    unrelated.transition(Event.STAGE_FAILED)
    historical = _live_run(pid, "finalize", None)
    historical.transition(Event.ALL_STAGES_DONE)
    unrelated_history = list(unrelated.history)
    historical_history = list(historical.history)
    pipeline._runs[(pid, "fast_sync")] = cancelled
    pipeline._runs[(pid, "deep_enrichment")] = unrelated
    pipeline._runs[(pid, "finalize")] = historical
    retired = []
    monkeypatch.setattr(
        pipeline, "_retire_dropped_run",
        lambda project_id, group, run: retired.append((group, run)),
    )
    cleared_markers = []
    monkeypatch.setattr(
        RecoveryManager, "clear_user_pause_marker",
        staticmethod(lambda project_id, group: cleared_markers.append(group)),
    )

    assert pipeline._cancel_group(pid, "fast_sync", revert=revert)

    assert cancelled.state.value == "cancelled"
    assert (pid, "fast_sync") not in pipeline._runs
    assert pipeline._runs[(pid, "deep_enrichment")] is unrelated
    assert pipeline._runs[(pid, "finalize")] is historical
    assert unrelated.history == unrelated_history
    assert historical.history == historical_history
    assert [(group, run) for group, run in retired] == [("fast_sync", cancelled)]
    assert "deep_enrichment" not in cleared_markers
    assert "finalize" not in cleared_markers


def test_confirmation_cleanup_preserves_other_attempt_terminal_history(
    attempt_pipeline, monkeypatch,
):
    """Row 3, confirmation path: the same ownership predicate retires the
    confirmed attempt's terminal run and nothing else."""
    from prep.services.pipeline.state_machine import Event

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    pipeline._wipe_rebuild_caches(pid, scope="all")
    attempt = pipeline._rebuild_attempts[pid]
    owned = _live_run(pid, "fast_sync", attempt.attempt_id)
    owned.transition(Event.STAGE_FAILED)
    unrelated = _live_run(pid, "deep_enrichment", "another-attempt")
    unrelated.transition(Event.STAGE_FAILED)
    historical = _live_run(pid, "finalize", None)
    historical.transition(Event.ALL_STAGES_DONE)
    pipeline._runs[(pid, "fast_sync")] = owned
    pipeline._runs[(pid, "deep_enrichment")] = unrelated
    pipeline._runs[(pid, "finalize")] = historical
    retired = []
    monkeypatch.setattr(
        pipeline, "_retire_dropped_run",
        lambda project_id, group, run: retired.append((group, run)),
    )
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)

    pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert (pid, "fast_sync") not in pipeline._runs
    assert pipeline._runs[(pid, "deep_enrichment")] is unrelated
    assert pipeline._runs[(pid, "finalize")] is historical
    assert [group for group, _run in retired] == ["fast_sync"]


def test_hydration_restores_only_persisted_run_ownership(
    attempt_pipeline, monkeypatch,
):
    from prep.services.pipeline.recovery import RecoveryManager, write_reset_barrier
    from prep.services.pipeline.stages import DEEP_ENRICHMENT_STAGES

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    attempt = RebuildAttempt.create("all")
    attempt.bind_run("deep_enrichment", "paused-run-id")
    attempt.save(idx_dir)
    assert write_reset_barrier(pid, "rebuild", "all")
    RecoveryManager.write_user_pause_marker(
        pid, "deep_enrichment", "clustering", run_id="paused-run-id",
    )
    from prep.services.project_helpers import require_project
    project = require_project(pid)
    registry = SimpleNamespace(list_projects=lambda: [project])
    monkeypatch.setattr("prep.services.project_helpers.get_registry", lambda: registry)
    monkeypatch.setattr(
        "prep.services.settings_store.settings", SimpleNamespace(get=lambda key: {}),
    )
    monkeypatch.setattr(
        pipeline, "_detect_resume_point",
        lambda project_id, stages, skip_mtime_cascade=False: (
            2 if stages == DEEP_ENRICHMENT_STAGES else len(stages)
        ),
    )

    pipeline._hydrate_paused_runs_from_disk()
    hydrated = pipeline._runs[(pid, "deep_enrichment")]

    assert hydrated.rebuild_attempt_id == attempt.attempt_id
    result = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)
    assert result["complete"] is True
    assert (pid, "deep_enrichment") not in pipeline._runs
    assert RebuildAttempt.load(idx_dir) is None


@pytest.mark.parametrize("manifest", ["missing", "corrupt"])
def test_hydration_with_missing_or_corrupt_manifest_cannot_be_adopted(
    attempt_pipeline, monkeypatch, manifest,
):
    from prep.services.pipeline.recovery import RecoveryManager
    from prep.services.pipeline.stages import DEEP_ENRICHMENT_STAGES

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    attempt = RebuildAttempt.create("all")
    attempt.save(idx_dir)
    if manifest == "corrupt":
        (idx_dir / "rebuild_attempt.json").write_text("{not json")
    else:
        (idx_dir / "rebuild_attempt.json").unlink()
    RecoveryManager.write_user_pause_marker(
        pid, "deep_enrichment", "clustering", run_id="paused-run-id",
    )
    from prep.services.project_helpers import require_project
    project = require_project(pid)
    monkeypatch.setattr(
        "prep.services.project_helpers.get_registry",
        lambda: SimpleNamespace(list_projects=lambda: [project]),
    )
    monkeypatch.setattr(
        "prep.services.settings_store.settings", SimpleNamespace(get=lambda key: {}),
    )
    monkeypatch.setattr(
        pipeline, "_detect_resume_point",
        lambda project_id, stages, skip_mtime_cascade=False: (
            2 if stages == DEEP_ENRICHMENT_STAGES else len(stages)
        ),
    )

    pipeline._hydrate_paused_runs_from_disk()
    hydrated = pipeline._runs[(pid, "deep_enrichment")]
    assert hydrated.rebuild_attempt_id is None
    with pytest.raises(ValueError, match="manifest is unreadable"):
        pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)
    assert pipeline._runs[(pid, "deep_enrichment")] is hydrated


def test_current_attempt_scope_completion_retires_owned_barrier_and_manifest(
    attempt_pipeline,
):
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    attempt = RebuildAttempt.create("sync")
    pipeline._rebuild_attempts[pid] = attempt
    attempt.save(idx_dir)
    run = PipelineGroupStateMachine(
        project_id=pid, group="fast_sync", stages=["catalogue"],
        rebuild_attempt_id=attempt.attempt_id,
    )
    pipeline._runs[(pid, "fast_sync")] = run
    assert write_reset_barrier(pid, "rebuild", "sync")

    assert pipeline._complete_rebuild_scope(run) is True
    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx_dir) is None
    assert pid not in pipeline._rebuild_attempts


def test_old_attempt_completion_cannot_clear_newer_attempt_or_barrier(
    attempt_pipeline, monkeypatch,
):
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier
    from prep.services.pipeline.state_machine import Event

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    old = RebuildAttempt.create("all")
    new = RebuildAttempt.create("all")
    old.save(idx_dir)
    old_run = PipelineGroupStateMachine(
        project_id=pid, group="finalize", stages=["atlas"],
        rebuild_attempt_id=old.attempt_id,
    )
    old_run.transition(Event.START)
    old_run.transition(Event.ALL_STAGES_DONE)
    new_run = PipelineGroupStateMachine(
        project_id=pid, group="finalize", stages=["atlas"],
        rebuild_attempt_id=new.attempt_id,
    )
    pipeline._runs[(pid, "finalize")] = new_run
    pipeline._rebuild_attempts[pid] = new
    new.save(idx_dir)
    assert write_reset_barrier(pid, "rebuild", "all")
    retire_calls = []
    monkeypatch.setattr(
        pipeline, "_finish_rebuild_attempt",
        lambda *args, **kwargs: retire_calls.append((args, kwargs)) or True,
    )

    assert pipeline._complete_rebuild_scope(old_run) is False

    assert retire_calls == []
    assert read_reset_barrier(pid) is not None
    assert RebuildAttempt.load(idx_dir).attempt_id == new.attempt_id
    assert pipeline._runs[(pid, "finalize")] is new_run

    monkeypatch.setattr(pipeline, "_get_file_logger", lambda project_id: None)
    monkeypatch.setattr(pipeline, "_journal_run_completed", lambda run: pytest.fail("old completion journaled"))
    pipeline._finish_completed_run(old_run, continue_pipeline=False)
    assert read_reset_barrier(pid) is not None
    assert RebuildAttempt.load(idx_dir).attempt_id == new.attempt_id
    assert pipeline._runs[(pid, "finalize")] is new_run



def test_attempt_replaced_during_barrier_clear_keeps_new_barrier(
    attempt_pipeline, monkeypatch,
):
    from prep.services.pipeline.recovery import (
        clear_reset_barrier, read_reset_barrier, write_reset_barrier,
    )

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    old = RebuildAttempt.create("all")
    old.save(idx_dir)
    old_run = PipelineGroupStateMachine(
        project_id=pid, group="finalize", stages=["atlas"],
        rebuild_attempt_id=old.attempt_id,
    )
    pipeline._runs[(pid, "finalize")] = old_run
    pipeline._rebuild_attempts[pid] = old
    assert write_reset_barrier(pid, "rebuild", "all")

    def replace_attempt_before_clear(project_id, **kwargs):
        new = RebuildAttempt.create("all")
        new.save(idx_dir)
        pipeline._rebuild_attempts[pid] = new
        assert read_reset_barrier(pid) is not None
        return False

    monkeypatch.setattr(
        "prep.services.pipeline.recovery.clear_reset_barrier",
        replace_attempt_before_clear,
    )

    assert pipeline._complete_rebuild_scope(old_run) is False
    current = RebuildAttempt.load(idx_dir)
    assert current is not None and current.attempt_id != old.attempt_id
    assert clear_reset_barrier(pid, expected_attempt_id=old.attempt_id) is False
    assert read_reset_barrier(pid) is not None


def test_old_attempt_cancel_cannot_discard_newer_rebuild_flag(
    attempt_pipeline, monkeypatch,
):
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    old = RebuildAttempt.create("all")
    new = RebuildAttempt.create("all")
    pipeline._rebuild_attempts[pid] = new
    new.save(idx_dir)
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._force_from_start_runs.add(pid)
    old_run = _live_run(pid, "fast_sync", old.attempt_id)
    pipeline._runs[(pid, "fast_sync")] = old_run
    monkeypatch.setattr(pipeline, "_retire_dropped_run", lambda *args: None)

    assert pipeline._cancel_group(pid, "fast_sync", revert=False)

    assert pid in pipeline._force_from_start_runs
    assert read_reset_barrier(pid) is not None
    assert RebuildAttempt.load(idx_dir).attempt_id == new.attempt_id


def test_old_attempt_manifest_writer_cannot_claim_new_attempt(
    attempt_pipeline, monkeypatch,
):
    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    old = RebuildAttempt.create("all")
    old.save(idx_dir)
    new = RebuildAttempt.create("all")
    pipeline._rebuild_attempts[pid] = new
    new.save(idx_dir)
    old_run = PipelineGroupStateMachine(
        project_id=pid, group="fast_sync", stages=["catalogue"],
        rebuild_attempt_id=old.attempt_id,
    )
    pipeline._runs[(pid, "fast_sync")] = old_run
    called = []
    monkeypatch.setattr(old, "record_write", lambda *args: called.append(args))
    monkeypatch.setattr(new, "record_write", lambda *args: called.append(args))

    assert pipeline._attempt_for_run(old_run) is None
    assert called == []
    assert RebuildAttempt.load(idx_dir).attempt_id == new.attempt_id


# ── Review rows on the real orchestrator, journal and build slots ─────────
# ``live_pipeline`` is the P1 suite's fixture: a temporary project and
# PipelineJournal, a real BuildOrchestrator, stub workers only.


@pytest.fixture
def live_pipeline(tmp_path: Path, monkeypatch):
    yield from p1.pipeline.__wrapped__(tmp_path, monkeypatch)


def _seed_index(project) -> Path:
    """An indexed project: the pre-rebuild checkpoint has bytes to hold."""
    idx = Path(project.path) / ".sourceprep"
    idx.mkdir(parents=True, exist_ok=True)
    (idx / "trace_nodes.jsonl").write_text("BEFORE-NODES")
    return idx


def _fail_at(stage_value: str):
    """Stub workers that return at once, except ``stage_value``'s, which raises."""
    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value == stage_value:
                raise RuntimeError(f"{stage_value} failed")
            return {"ok": True}
        return worker
    return worker_factory


def _settle(po, pid, group, phases=("failed",), timeout=10.0):
    import time as _time

    deadline = _time.monotonic() + timeout
    while _time.monotonic() < deadline:
        g = po.status(pid).get(group)
        if g and g["phase"] in phases:
            break
        _time.sleep(0.05)
    for slot in po._orchestrator.all_slots():
        if slot.thread is not None:
            slot.thread.join(timeout=5)
    return po.status(pid).get(group)


def _real_restart(po, project, monkeypatch, detected: dict[str, int]) -> None:
    """A daemon restart: every in-memory run, flag and attempt is gone. The
    real startup steps run: journal crash detection, U22's manifest-checked
    re-mark, and ``hydrate_paused_runs_from_disk``."""
    from prep.services import pipeline_journal as pj_mod

    po._runs.clear()
    po._force_from_start_runs.clear()
    po._rebuild_attempts.clear()
    one = p1._OneProject(project)
    monkeypatch.setattr("prep.services.project_helpers.get_registry", lambda: one)
    monkeypatch.setattr("prep.services.settings_store.settings", one)
    monkeypatch.setattr(
        po, "_detect_resume_point",
        lambda pid, stages, skip_mtime_cascade=False: detected[stages[0].value],
    )
    pj_mod.journal.recover_crashed_runs(timeout_s=0)
    monkeypatch.setattr(
        "prep.services.pipeline.recovery.RecoveryManager.startup_recovery",
        staticmethod(lambda hydrate_fn, **kwargs: hydrate_fn() or []),
    )
    po.startup_recovery()


def _failed_deep_rebuild(po, project, monkeypatch) -> tuple[RebuildAttempt, str]:
    """A forced deep rebuild whose third stage fails, on an indexed project.
    Returns its attempt and its journal row."""
    pid = project.id
    _seed_index(project)
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    p1._use_workers(monkeypatch, _fail_at(p1.DEEP[2]))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    run = po._runs[(pid, "deep_enrichment")]
    assert _settle(po, pid, "deep_enrichment")["phase"] == "failed"
    attempt = po._rebuild_attempts[pid]
    assert run.rebuild_attempt_id == attempt.attempt_id
    assert attempt.owns_run("deep_enrichment", run.journal_run_id)
    return attempt, run.journal_run_id


def test_restart_after_a_failed_rebuild_restores_the_hydrated_runs_ownership(
    live_pipeline, monkeypatch,
):
    """Row 8, failed/crashed variant: no pause marker records the run, so
    only the journal row the manifest names proves the hydrated run is the
    attempt's. Ownership is restored from that identity, and confirmation
    cancels only that run before restoring."""
    po, project, j = live_pipeline
    pid = project.id
    attempt, row = _failed_deep_rebuild(po, project, monkeypatch)
    assert RecoveryManager.read_user_pause_marker(pid, "deep_enrichment") is None

    _real_restart(po, project, monkeypatch, detected={
        p1.FAST[0]: len(p1.FAST), p1.DEEP[0]: 2, p1.FINALIZE[0]: 0,
    })

    hydrated = po._runs[(pid, "deep_enrichment")]
    assert hydrated.is_paused
    assert hydrated.rebuild_attempt_id == attempt.attempt_id
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert hydrated.state.value == "cancelled"
    assert (pid, "deep_enrichment") not in po._runs
    # The attempt wrote its first two stages' manifests and nothing else;
    # the outputs it never wrote are absent as before, not conflicts.
    assert result["complete"] is True, result
    assert sorted(result["restored"]) == [
        "group_reasoning_manifest.json", "trace_epistemic_manifest.json",
    ]
    idx = Path(project.path) / ".sourceprep"
    assert not (idx / "trace_epistemic_manifest.json").exists()
    assert RebuildAttempt.load(idx) is None
    assert (idx / "trace_nodes.jsonl").read_text() == "BEFORE-NODES"


def test_restart_does_not_give_an_unrecorded_journal_row_the_attempt(
    live_pipeline, monkeypatch,
):
    """Row 8/1 negative: the group's latest journal row is not the run the
    manifest recorded (a later, ordinary run). The hydrated run stays
    unowned and confirmation refuses without touching it."""
    po, project, j = live_pipeline
    pid = project.id
    attempt, row = _failed_deep_rebuild(po, project, monkeypatch)
    other_row = j.start_run(pid, "deep_enrichment", p1.DEEP)

    _real_restart(po, project, monkeypatch, detected={
        p1.FAST[0]: len(p1.FAST), p1.DEEP[0]: 2, p1.FINALIZE[0]: 0,
    })

    hydrated = po._runs[(pid, "deep_enrichment")]
    assert hydrated.is_paused and hydrated.rebuild_attempt_id is None
    with pytest.raises(RuntimeError, match="unknown or different attempt ownership"):
        po.confirm_rebuild_rollback(pid, attempt.attempt_id)
    assert po._runs[(pid, "deep_enrichment")] is hydrated and hydrated.is_paused
    assert hydrated.rebuild_attempt_id is None
    assert j.get_run(other_row).status in {"running", "crashed"}
    assert RebuildAttempt.load(Path(project.path) / ".sourceprep").attempt_id == attempt.attempt_id
    assert read_reset_barrier(pid) is not None


def test_confirmation_refuses_a_live_worker_of_unknown_ownership(live_pipeline, monkeypatch):
    """Row 1, worker half: a failed attempt's manifest sits beside a live
    build on the same project that no attempt dispatched. Confirmation
    refuses before cancelling anything: the worker keeps running on its own
    token, and the manifest and barrier stay for a later retry."""
    po, project, j = live_pipeline
    pid = project.id
    attempt, _row = _failed_deep_rebuild(po, project, monkeypatch)
    started, release = threading.Event(), threading.Event()

    def unrelated_worker(slot, progress_cb):
        started.set()
        release.wait(timeout=10)
        return {"ok": True}

    assert po._orchestrator.start(pid, BuildType.ARCHEOLOGY, unrelated_worker)
    assert started.wait(timeout=5)
    slot = po._orchestrator.status(pid, BuildType.ARCHEOLOGY)
    assert slot.cancel_token.attempt_id is None
    try:
        with pytest.raises(RuntimeError, match="worker has unknown or different attempt"):
            po.confirm_rebuild_rollback(pid, attempt.attempt_id)
        assert slot.thread.is_alive()
        assert not slot.cancel_token.is_cancelled
        assert slot.cancel_token.attempt_id is None
    finally:
        release.set()
        slot.thread.join(timeout=5)
    idx = Path(project.path) / ".sourceprep"
    assert RebuildAttempt.load(idx).attempt_id == attempt.attempt_id
    assert read_reset_barrier(pid) is not None
    assert po._runs[(pid, "deep_enrichment")].state.value == "failed"


# ── File evidence: deletion and restoration need complete evidence ─────────


def _attempt_with_checkpoint(root: Path, name: str = "evidence") -> RebuildAttempt:
    """An attempt whose pre-rebuild checkpoint exists, as F-87c leaves it on
    an indexed project (it holds at least one pre-attempt file)."""
    attempt = RebuildAttempt(name, "all", f"pre_rebuild_{name}")
    checkpoint = root / attempt.checkpoint_path
    checkpoint.mkdir(parents=True)
    (root / "trace_nodes.jsonl").write_text("nodes")
    (checkpoint / "trace_nodes.jsonl").write_text("nodes")
    return attempt


def test_created_file_is_not_deleted_without_the_attempts_checkpoint(tmp_path: Path):
    """P1c: a recorded write and a matching hash are not enough. Without the
    attempt's checkpoint nothing corroborates that the file was absent when
    the attempt began, so the file is preserved and the result incomplete."""
    attempt = RebuildAttempt("no-checkpoint", "all", "pre_rebuild_never_taken")
    path = tmp_path / "trace_modules.jsonl"
    attempt.record(path, tmp_path)
    path.write_text("attempt")
    attempt.record_write(path, tmp_path)

    preview = attempt.preview(tmp_path)
    result = attempt.restore(tmp_path)

    assert path.read_text() == "attempt"
    assert result["restored"] == []
    assert result["complete"] is False
    assert "trace_modules.jsonl" in result["missing_evidence"]
    assert preview["missing_evidence"] == result["missing_evidence"]
    assert preview["missing_checkpoint"] is True


def test_created_file_the_checkpoint_contradicts_is_not_deleted(tmp_path: Path):
    """P1c: the record says the file did not exist, but the attempt's own
    checkpoint holds it (something removed it before the record). Deleting
    it would not restore the pre-attempt state, so it is preserved."""
    attempt = _attempt_with_checkpoint(tmp_path, "contradiction")
    path = tmp_path / "trace_modules.jsonl"
    (tmp_path / attempt.checkpoint_path / "trace_modules.jsonl").write_text("before")
    attempt.record(path, tmp_path)
    path.write_text("attempt")
    attempt.record_write(path, tmp_path)

    result = attempt.restore(tmp_path)

    assert path.read_text() == "attempt"
    assert result["complete"] is False
    assert "trace_modules.jsonl" in result["missing_evidence"]


def test_created_file_with_complete_evidence_is_removed(tmp_path: Path):
    """The positive half: recorded write, matching bytes, a checkpoint that
    exists and lacks the file. Only then is the attempt's file removed."""
    attempt = _attempt_with_checkpoint(tmp_path, "created")
    path = tmp_path / "trace_modules.jsonl"
    attempt.record(path, tmp_path)
    path.write_text("attempt")
    attempt.record_write(path, tmp_path)

    result = attempt.restore(tmp_path)

    assert not path.exists()
    assert result == {
        "restored": ["trace_modules.jsonl"], "preserved_conflicts": [],
        "missing_evidence": [], "restore_failures": [], "rerun_stages": [], "complete": True,
    }


def test_an_absent_output_the_attempt_never_wrote_is_not_a_conflict(tmp_path: Path):
    """A stage's declared output recorded absent at dispatch and still
    absent is already in its pre-attempt state: nothing to restore, and no
    other actor touched it. Reporting it as a conflict made every rollback
    of a stage that failed before writing all its outputs incomplete."""
    attempt = _attempt_with_checkpoint(tmp_path, "absent")
    attempt.record(tmp_path / "trace_modules.jsonl", tmp_path)

    preview = attempt.preview(tmp_path)
    result = attempt.restore(tmp_path)

    assert preview["conflicts"] == [] and preview["missing_evidence"] == []
    assert result["complete"] is True
    assert result["restored"] == []


def test_retry_after_an_incomplete_restore_completes_once_the_conflict_is_resolved(
    tmp_path: Path,
):
    """Plan 2.4: an incomplete restore keeps the manifest so the operation
    can be retried. The first pass's restorations must not turn into
    conflicts on the retry: files already back in their pre-attempt state
    need no action."""
    attempt = _attempt_with_checkpoint(tmp_path, "retry")
    checkpoint = tmp_path / attempt.checkpoint_path
    changed = tmp_path / "trace_epistemic.jsonl"
    changed.write_text("before")
    (checkpoint / "trace_epistemic.jsonl").write_text("before")
    created = tmp_path / "trace_modules.jsonl"
    foreign = tmp_path / "trace_group_reasoning.jsonl"
    for path in (changed, created, foreign):
        attempt.record(path, tmp_path)
    changed.write_text("attempt")
    attempt.record_write(changed, tmp_path)
    created.write_text("attempt")
    attempt.record_write(created, tmp_path)
    foreign.write_text("someone else")

    first = attempt.restore(tmp_path)
    assert first["complete"] is False
    assert first["preserved_conflicts"] == ["trace_group_reasoning.jsonl"]
    assert sorted(first["restored"]) == ["trace_epistemic.jsonl", "trace_modules.jsonl"]
    assert changed.read_text() == "before" and not created.exists()

    foreign.unlink()  # the user resolves the conflict
    second = attempt.restore(tmp_path)

    assert second["complete"] is True, second
    assert second["preserved_conflicts"] == [] and second["restored"] == []
    assert attempt.preview(tmp_path)["conflicts"] == []


def test_a_preexisting_file_unchanged_since_the_checkpoint_needs_no_action(tmp_path: Path):
    attempt = _attempt_with_checkpoint(tmp_path, "unchanged")
    path = tmp_path / "trace_epistemic.jsonl"
    path.write_text("before")
    (tmp_path / attempt.checkpoint_path / "trace_epistemic.jsonl").write_text("before")
    attempt.record(path, tmp_path)

    result = attempt.restore(tmp_path)

    assert result["complete"] is True and result["restored"] == []
    assert path.read_text() == "before"


def test_preexisting_file_changed_before_its_record_is_not_reported_unchanged(
    tmp_path: Path,
):
    """A file whose bytes differ from the attempt's checkpoint but were
    never recorded as an attempt write is uncertain work: preserved and
    reported, never silently counted as already restored."""
    attempt = _attempt_with_checkpoint(tmp_path, "drift")
    path = tmp_path / "trace_epistemic.jsonl"
    (tmp_path / attempt.checkpoint_path / "trace_epistemic.jsonl").write_text("before")
    path.write_text("changed after the checkpoint")
    attempt.record(path, tmp_path)

    result = attempt.restore(tmp_path)

    assert path.read_text() == "changed after the checkpoint"
    assert result["complete"] is False
    assert result["preserved_conflicts"] == ["trace_epistemic.jsonl"]


@pytest.mark.parametrize("stage", list(StageId))
def test_every_file_an_attempt_records_is_in_its_checkpoint(tmp_path: Path, stage):
    """A pre-existing file restores only from the attempt's checkpoint, and a
    created file's absence is corroborated by it. A recorded file the
    checkpoint never copies is permanent missing evidence."""
    from prep.services.pipeline.orchestrator import PipelineOrchestrator as PO
    from prep.services.pipeline_checkpoint import PRE_REBUILD_FILES

    attempt = RebuildAttempt("coverage", "all", "pre_rebuild_coverage")
    attempt.record_stage_outputs(tmp_path, stage.value)
    for filename in PO._STAGE_WIPE_FILES_BY_STAGE.get(stage.value, []):
        attempt.record(tmp_path / filename, tmp_path)

    assert sorted(set(attempt.files) - set(PRE_REBUILD_FILES)) == []


def test_incomplete_confirmation_keeps_manifest_and_barrier_and_retry_completes(
    live_pipeline, monkeypatch,
):
    """Rows 13/2.4 on the real orchestrator and route: an incomplete restore
    answers 409 with its report, keeps the manifest and the barrier, and
    leaves the stage it did restore restored. After the user resolves the
    conflict, a retry completes, marks every restored stage (the first
    pass's too), clears the barrier and retires the manifest."""
    from fastapi.testclient import TestClient

    from prep.server import app

    po, project, j = live_pipeline
    pid = project.id
    attempt, row = _failed_deep_rebuild(po, project, monkeypatch)
    idx = Path(project.path) / ".sourceprep"
    # Enrichment's output, which the attempt's completed enrichment stage
    # left absent. (The failed clustering stage's own files are the
    # attempt's: confirmation records what an interrupted stage left.)
    foreign = idx / "trace_epistemic.jsonl"
    foreign.write_text("another actor's bytes")
    monkeypatch.setattr("prep.services.pipeline_orchestrator.pipeline_orchestrator", po)
    monkeypatch.setattr(
        "prep.services.embedder_factory.close_shared_embedders",
        lambda active_project_id=None: 0,
    )

    # No lifespan: the app's shutdown would close this test's journal.
    client = TestClient(app)
    with patch("prep.services.project_helpers.require_project_writable"):
        first = client.post(
            f"/projects/{pid}/pipeline/rebuild/stop",
            json={"confirm_attempt_id": attempt.attempt_id},
        )
        assert first.status_code == 409
        body = first.json()["error"]
        assert body["code"] == "REBUILD_ROLLBACK_INCOMPLETE"
        report = body["details"]["rollback"]
        assert report["complete"] is False
        assert report["preserved_conflicts"] == ["trace_epistemic.jsonl"]
        assert "trace_epistemic_manifest.json" in report["restored"]
        assert read_reset_barrier(pid) is not None
        kept = RebuildAttempt.load(idx)
        assert kept is not None and kept.attempt_id == attempt.attempt_id
        assert foreign.read_text() == "another actor's bytes"
        assert j.get_run(row).stage_results.get(p1.DEEP[0]) == "completed"

        foreign.unlink()  # the user resolves the conflict
        second = client.post(
            f"/projects/{pid}/pipeline/rebuild/stop",
            json={"confirm_attempt_id": attempt.attempt_id},
        )

    assert second.status_code == 200, second.json()
    assert second.json()["data"]["rollback"]["complete"] is True
    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx) is None
    # Both stages the first pass restored are recorded restored.
    results = j.get_run(row).stage_results
    assert results.get(p1.DEEP[0]) == "restored_from_backup", results
    assert results.get(p1.DEEP[1]) == "restored_from_backup", results


def test_preexisting_file_missing_from_an_existing_checkpoint_is_preserved(tmp_path: Path):
    """Row 5: the checkpoint was taken but lacks this file's pre-attempt
    bytes. The attempt's current bytes stay and the file is reported as
    missing evidence; nothing else substitutes for the snapshot."""
    attempt = _attempt_with_checkpoint(tmp_path, "partial-checkpoint")
    path = tmp_path / "trace_epistemic.jsonl"
    path.write_text("before")
    attempt.record(path, tmp_path)
    golden = tmp_path / ".checkpoints" / "_golden"
    golden.mkdir(parents=True)
    (golden / "trace_epistemic.jsonl").write_text("golden")
    path.write_text("attempt")
    attempt.record_write(path, tmp_path)

    result = attempt.restore(tmp_path)

    assert path.read_text() == "attempt"
    assert result["missing_evidence"] == ["trace_epistemic.jsonl"]
    assert result["restored"] == [] and result["complete"] is False


def test_cleared_shared_store_rows_make_the_rollback_incomplete(attempt_pipeline, monkeypatch):
    """Row 14 through the real rebuild setup: when rebuild setup clears
    concept and antibody rows, the attempt records that it has no snapshot
    of them. Every file can be restored and the rollback is still
    incomplete: the barrier and manifest stay (Phase 4 is out of scope)."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    from prep.services.antibody_store import antibody_store
    from prep.services.concept_store import concept_store

    # Configure the fixture's mocks rather than monkeypatching over them:
    # an autouse fixture creates monkeypatch before attempt_pipeline, so its
    # undo ran after the fixture's patch exit and left the fixture's mock on
    # the store singletons for every later test (the reset-zombie tests then
    # purged nothing).
    concept_store.clear_project.return_value = 4
    antibody_store.clear_project.return_value = 2
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="all")
    attempt = pipeline._rebuild_attempts[pid]
    pipeline._wipe_stage_files_for_rebuild(
        pid, "catalogue", attempt=pipeline._rebuild_attempts[pid],
    )
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    attempt.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    attempt.save(idx_dir)

    preview = pipeline.rebuild_rollback_preview(pid)
    result = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert len(preview["missing_evidence"]) == 2
    assert result["complete"] is False
    assert result["preserved_conflicts"] == []
    assert sorted(result["missing_evidence"]) == sorted(preview["missing_evidence"])
    assert all("not snapshotted" in item for item in result["missing_evidence"])
    assert (idx_dir / "trace_augmented.jsonl").read_text() == "before"
    assert RebuildAttempt.load(idx_dir).attempt_id == attempt.attempt_id
    assert read_reset_barrier(pid) is not None


def test_a_rebuild_admitted_as_confirmation_retires_its_attempt_keeps_its_barrier(
    attempt_pipeline, monkeypatch,
):
    """Plan 1.5 on the confirmation path: the confirmed attempt's barrier
    clear is fenced by that attempt, and a newer attempt admitted the moment
    the old manifest is retired keeps its barrier, manifest and rebuild
    flag. The route cleared the barrier unconditionally after retirement,
    and confirmation discarded the flag unconditionally."""
    from fastapi.testclient import TestClient

    from prep.server import app
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="all")
    old = pipeline._rebuild_attempts[pid]
    pipeline._force_from_start_runs.add(pid)
    pipeline._wipe_stage_files_for_rebuild(
        pid, "catalogue", attempt=pipeline._rebuild_attempts[pid],
    )
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    old.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    old.save(idx_dir)
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)
    newer: list[RebuildAttempt] = []
    real_finish = pipeline._finish_rebuild_attempt

    def finish_then_admit_a_new_rebuild(project_id, *, attempt_id):
        retired = real_finish(project_id, attempt_id=attempt_id)
        # A forced start's admission, as run_fast_sync performs it: its own
        # barrier unless one is up, a fresh attempt, its rebuild flag.
        if not pipeline._rebuild_barrier_up(project_id):
            assert write_reset_barrier(project_id, "rebuild", "sync")
        attempt = RebuildAttempt.create("fast_sync")
        attempt.save(idx_dir)
        pipeline._rebuild_attempts[project_id] = attempt
        pipeline._force_from_start_runs.add(project_id)
        newer.append(attempt)
        return retired

    monkeypatch.setattr(pipeline, "_finish_rebuild_attempt", finish_then_admit_a_new_rebuild)

    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ):
        response = TestClient(app).post(
            f"/projects/{pid}/pipeline/rebuild/stop",
            json={"confirm_attempt_id": old.attempt_id},
        )

    assert response.status_code == 200, response.json()
    assert response.json()["data"]["rollback"]["complete"] is True
    assert (idx_dir / "trace_augmented.jsonl").read_text() == "before"
    assert len(newer) == 1
    assert read_reset_barrier(pid) is not None, "the newer rebuild lost its barrier"
    assert pid in pipeline._force_from_start_runs, "the newer rebuild lost its flag"
    assert RebuildAttempt.load(idx_dir).attempt_id == newer[0].attempt_id


def test_a_failed_barrier_clear_keeps_the_attempt_and_a_retry_completes(
    attempt_pipeline, monkeypatch,
):
    """Files restored but the barrier stayed: the manifest is kept (a later
    confirmation must still find the attempt), and the retry, which finds
    every file already restored, clears the barrier and retires it."""
    from prep.services.pipeline import recovery
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="all")
    attempt = pipeline._rebuild_attempts[pid]
    pipeline._wipe_stage_files_for_rebuild(
        pid, "catalogue", attempt=pipeline._rebuild_attempts[pid],
    )
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    attempt.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    attempt.save(idx_dir)
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)
    real_clear = recovery.clear_reset_barrier
    monkeypatch.setattr(recovery, "clear_reset_barrier", lambda *a, **k: False)

    first = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert first["complete"] is True and first["barrier_cleared"] is False
    assert (idx_dir / "trace_augmented.jsonl").read_text() == "before"
    assert read_reset_barrier(pid) is not None
    assert RebuildAttempt.load(idx_dir).attempt_id == attempt.attempt_id

    monkeypatch.setattr(recovery, "clear_reset_barrier", real_clear)
    second = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert second["complete"] is True and second["barrier_cleared"] is True
    assert second["restored"] == []
    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx_dir) is None


def test_confirmation_leaves_another_operations_barrier_alone(attempt_pipeline, monkeypatch):
    """A reset that replaced the rebuild's barrier owns it: the rollback
    completes for its attempt and leaves that barrier in place."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="all")
    attempt = pipeline._rebuild_attempts[pid]
    assert write_reset_barrier(pid, "full_reset", "all")
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)

    result = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True and result["barrier_cleared"] is True
    assert read_reset_barrier(pid)["reason"] == "full_reset"
    assert RebuildAttempt.load(idx_dir) is None


# ── DEC-8's main case: Stop after a stage failed mid-rebuild ──────────────


def _writing_workers(idx: Path, writes: dict[str, dict[str, str]], fail: str):
    """Stub workers: each stage writes ``writes[stage]`` (filename -> bytes),
    as a real worker's atomic swap leaves them; ``fail``'s worker raises."""
    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value == fail:
                raise RuntimeError(f"{fail} failed")
            for filename, text in writes.get(stage.value, {}).items():
                (idx / filename).write_text(text)
            return {"ok": True}
        return worker
    return worker_factory


def test_stop_after_a_failed_stage_restores_the_outputs_its_wipe_deleted(
    live_pipeline, monkeypatch,
):
    """DEC-8's primary case. The failing stage's per-stage wipe deleted its
    pre-existing outputs and the worker failed before writing new ones.
    The attempt's own deletion is a recorded write: Stop restores those
    outputs from the attempt's checkpoint instead of calling them conflicts
    and leaving the stage empty."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    before = {
        "trace_modules.jsonl": "BEFORE-MODULES",
        "trace_modules_manifest.json": "BEFORE-MODULES-MANIFEST",
        "trace_cluster_swarm_synthesis.json": "BEFORE-SYNTHESIS",
    }
    for filename, text in before.items():
        (idx / filename).write_text(text)
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    p1._use_workers(monkeypatch, _writing_workers(idx, {}, fail=p1.DEEP[2]))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert _settle(po, pid, "deep_enrichment")["phase"] == "failed"
    attempt = po._rebuild_attempts[pid]
    assert not (idx / "trace_modules.jsonl").exists(), "the stage's wipe did not run"
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    preview = po.rebuild_rollback_preview(pid)
    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert preview["conflicts"] == [] and preview["missing_evidence"] == []
    assert result["complete"] is True, result
    for filename, text in before.items():
        assert (idx / filename).read_text() == text
    assert read_reset_barrier(pid) is None


def test_stop_restores_every_output_a_completed_stage_rewrote(live_pipeline, monkeypatch):
    """A stage writes more than its one STAGE_OUTPUT_FILE: clustering also
    rewrites its swarm synthesis, which only the wipe map lists. Each file
    a completed stage leaves in its declared set is the attempt's recorded
    write, so Stop restores it rather than reporting the attempt's own
    bytes as another actor's conflict."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    before = {
        "trace_modules.jsonl": "BEFORE-MODULES",
        "trace_cluster_swarm_synthesis.json": "BEFORE-SYNTHESIS",
    }
    for filename, text in before.items():
        (idx / filename).write_text(text)
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    p1._use_workers(monkeypatch, _writing_workers(idx, {
        p1.DEEP[2]: {
            "trace_modules.jsonl": "NEW-MODULES",
            "trace_cluster_swarm_synthesis.json": "NEW-SYNTHESIS",
        },
    }, fail=p1.DEEP[3]))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert _settle(po, pid, "deep_enrichment")["phase"] == "failed"
    assert (idx / "trace_cluster_swarm_synthesis.json").read_text() == "NEW-SYNTHESIS"
    attempt = po._rebuild_attempts[pid]
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True, result
    for filename, text in before.items():
        assert (idx / filename).read_text() == text


def test_recording_a_write_makes_no_copy_of_the_file(tmp_path: Path):
    """Restore reads the attempt's checkpoint, never a copy of its writes.
    record_write copied every recorded file under .rebuild_attempt/<id>/,
    which nothing read or removed: a full copy of each rebuild's outputs
    leaked into the index directory."""
    attempt = _attempt_with_checkpoint(tmp_path, "no-copies")
    path = tmp_path / "knowledge_embeddings.npy"
    attempt.record(path, tmp_path)
    path.write_bytes(b"x" * 1024)
    attempt.record_write(path, tmp_path)

    assert not (tmp_path / ".rebuild_attempt").exists()
    assert attempt.files["knowledge_embeddings.npy"]["last_write_sha256"]


def test_checkpoint_pruning_keeps_the_live_attempts_checkpoint(tmp_path: Path):
    """The pre-rebuild checkpoint is the only evidence restore accepts. The
    generic prune (each group completion, every daemon start) kept the three
    newest checkpoint directories, so failed runs' run-* checkpoints pushed
    the attempt's out and its rollback was permanently incomplete. The
    checkpoint the current manifest names is never pruned and does not
    count against the kept ones; a retired attempt's is pruned as before."""
    import os

    from prep.services.pipeline_checkpoint import prune_old_checkpoints

    attempt = RebuildAttempt.create("all")
    (tmp_path / attempt.checkpoint_path).mkdir(parents=True)
    changed = tmp_path / "trace_epistemic.jsonl"
    changed.write_text("before")
    (tmp_path / attempt.checkpoint_path / "trace_epistemic.jsonl").write_text("before")
    attempt.record(changed, tmp_path)
    changed.write_text("attempt")
    attempt.record_write(changed, tmp_path)
    attempt.save(tmp_path)
    cp_root = tmp_path / ".checkpoints"
    os.utime(cp_root / attempt.checkpoint_id, (1, 1))
    for n in range(4):
        run_dir = cp_root / f"run-{n}"
        run_dir.mkdir()
        (run_dir / "trace_nodes.jsonl").write_text(str(n))
        os.utime(run_dir, (100 + n, 100 + n))

    removed = prune_old_checkpoints(tmp_path, keep=3)

    assert removed == 1
    assert (cp_root / attempt.checkpoint_id).is_dir()
    assert sorted(d.name for d in cp_root.iterdir()) == sorted([
        attempt.checkpoint_id, "run-1", "run-2", "run-3",
    ])
    result = attempt.restore(tmp_path)
    assert result["complete"] is True and changed.read_text() == "before"

    (tmp_path / "rebuild_attempt.json").unlink()
    assert prune_old_checkpoints(tmp_path, keep=3) == 1
    assert not (cp_root / attempt.checkpoint_id).exists()


def test_a_later_record_keeps_the_first_pre_attempt_observation(tmp_path: Path):
    """deepening records enrichment's manifest, which the attempt created
    and wrote earlier. That second record must not turn the attempt's file
    into a 'pre-existing' one with the attempt's bytes as its pre-attempt
    hash and no checkpoint (permanent missing evidence)."""
    attempt = _attempt_with_checkpoint(tmp_path, "rerecord")
    path = tmp_path / "trace_epistemic_manifest.json"
    attempt.record(path, tmp_path)
    path.write_text("attempt manifest")
    attempt.record_write(path, tmp_path)
    first = dict(attempt.files["trace_epistemic_manifest.json"])

    attempt.record_stage_outputs(tmp_path, "deepening")

    assert attempt.files["trace_epistemic_manifest.json"] == first
    result = attempt.restore(tmp_path)
    assert result["complete"] is True and not path.exists()


def test_a_file_recreated_after_the_attempts_deletion_is_a_conflict(tmp_path: Path):
    attempt = _attempt_with_checkpoint(tmp_path, "recreated")
    path = tmp_path / "trace_modules.jsonl"
    path.write_text("before")
    (tmp_path / attempt.checkpoint_path / "trace_modules.jsonl").write_text("before")
    attempt.record(path, tmp_path)
    path.unlink()
    attempt.record_deletion(path, tmp_path)
    path.write_text("another actor")

    result = attempt.restore(tmp_path)

    assert path.read_text() == "another actor"
    assert result["preserved_conflicts"] == ["trace_modules.jsonl"]


def test_a_deletion_the_attempt_did_not_record_is_still_a_conflict(tmp_path: Path):
    """record_deletion only marks a file the attempt recorded and that is
    actually gone; an unrecorded deletion stays a conflict."""
    attempt = _attempt_with_checkpoint(tmp_path, "unrecorded-delete")
    path = tmp_path / "trace_modules.jsonl"
    path.write_text("before")
    (tmp_path / attempt.checkpoint_path / "trace_modules.jsonl").write_text("before")
    attempt.record(path, tmp_path)
    attempt.record_deletion(path, tmp_path)  # still present: not a deletion
    path.unlink()

    result = attempt.restore(tmp_path)

    assert not path.exists()
    assert result["preserved_conflicts"] == ["trace_modules.jsonl"]


def test_stop_of_an_active_rebuild_drains_its_worker_then_restores(
    live_pipeline, monkeypatch,
):
    """The active Stop row: the running stage's worker is cancelled and
    drained before any file is restored, the stage's wiped outputs come
    back, and the run, barrier and manifest are retired."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_modules.jsonl").write_text("BEFORE-MODULES")
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    started = threading.Event()
    p1._use_workers(monkeypatch, p1._blocks_until_cancelled(started, only=p1.DEEP[2]))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert started.wait(timeout=5)
    run = po._runs[(pid, "deep_enrichment")]
    attempt = po._rebuild_attempts[pid]
    slot = po._orchestrator.status(pid, BuildType.CLUSTER)
    assert slot.cancel_token.attempt_id == attempt.attempt_id
    assert not (idx / "trace_modules.jsonl").exists()
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert slot.cancel_token.is_cancelled
    assert not slot.thread.is_alive()
    assert run.state.value == "cancelled"
    assert result["complete"] is True and result["barrier_cleared"] is True, result
    assert (idx / "trace_modules.jsonl").read_text() == "BEFORE-MODULES"
    assert (pid, "deep_enrichment") not in po._runs
    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx) is None
    assert j.get_run(run.journal_run_id).status == "cancelled"


def test_a_worker_sees_its_attempt_from_its_first_line():
    """start() binds the attempt to the new cancel token before the worker
    thread runs. The pipeline bound it after start() returned, so a Stop in
    between saw the attempt's worker as unowned and refused."""
    bo = BuildOrchestrator()
    seen: list = []
    done = threading.Event()

    def worker(slot, progress_cb):
        seen.append(slot.cancel_token.attempt_id)
        done.set()
        return {"ok": True}

    assert bo.start("p", BuildType.CLUSTER, worker, attempt_id="attempt-1")
    assert done.wait(timeout=5)
    assert seen == ["attempt-1"]


def test_a_force_reset_retry_keeps_the_workers_attempt(live_pipeline, monkeypatch):
    """_dispatch's stuck-slot retry starts the stage on a fresh cancel
    token. That token belongs to the same attempt, so Stop still drains the
    worker and rolls back; before, the retried worker was unowned and
    confirmation refused for as long as it ran."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_modules.jsonl").write_text("BEFORE-MODULES")
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    started = threading.Event()
    p1._use_workers(monkeypatch, p1._blocks_until_cancelled(started, only=p1.DEEP[2]))
    real_start = po._orchestrator.start
    cluster_calls: list = []

    def start(project_id, build_type, worker, **kwargs):
        if build_type == BuildType.CLUSTER:
            cluster_calls.append(kwargs.get("attempt_id"))
            if len(cluster_calls) == 1:
                return False  # a stuck slot: _dispatch force-resets and retries
        return real_start(project_id, build_type, worker, **kwargs)

    monkeypatch.setattr(po._orchestrator, "start", start)
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert started.wait(timeout=5)
    attempt = po._rebuild_attempts[pid]
    assert cluster_calls == [attempt.attempt_id, attempt.attempt_id]
    slot = po._orchestrator.status(pid, BuildType.CLUSTER)
    assert slot.cancel_token.attempt_id == attempt.attempt_id
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert not slot.thread.is_alive()
    assert result["complete"] is True, result
    assert (idx / "trace_modules.jsonl").read_text() == "BEFORE-MODULES"


@pytest.mark.parametrize("manifest", ["missing", "corrupt"])
def test_restart_without_a_readable_manifest_refuses_without_any_fallback(
    live_pipeline, monkeypatch, manifest,
):
    """Row 9 through the real startup: U22 does not re-mark the rebuild,
    the hydrated run stays unowned, preview offers no attempt, confirmation
    refuses, and no _golden or run-* checkpoint is overlaid."""
    po, project, j = live_pipeline
    pid = project.id
    attempt, _row = _failed_deep_rebuild(po, project, monkeypatch)
    idx = Path(project.path) / ".sourceprep"
    if manifest == "missing":
        (idx / "rebuild_attempt.json").unlink()
    else:
        (idx / "rebuild_attempt.json").write_text("{not json")
    for name in ("_golden", "run-older"):
        fallback = idx / ".checkpoints" / name
        fallback.mkdir(parents=True, exist_ok=True)
        (fallback / "trace_nodes.jsonl").write_text(f"FALLBACK-{name}")
    (idx / "trace_nodes.jsonl").write_text("CURRENT-NODES")

    _real_restart(po, project, monkeypatch, detected={
        p1.FAST[0]: len(p1.FAST), p1.DEEP[0]: 2, p1.FINALIZE[0]: 0,
    })

    assert pid not in po._force_from_start_runs
    hydrated = po._runs[(pid, "deep_enrichment")]
    assert hydrated.is_paused and hydrated.rebuild_attempt_id is None
    assert po.rebuild_rollback_preview(pid)["attempt_id"] is None
    with pytest.raises(ValueError, match="manifest is unreadable"):
        po.confirm_rebuild_rollback(pid, attempt.attempt_id)
    assert po._runs[(pid, "deep_enrichment")] is hydrated and hydrated.is_paused
    assert (idx / "trace_nodes.jsonl").read_text() == "CURRENT-NODES"
    assert read_reset_barrier(pid) is not None


def test_a_solo_regenerate_after_a_failed_rebuild_is_not_the_attempts(
    live_pipeline, monkeypatch,
):
    """A forced Regenerate registers with rebuild=True, and registration
    bound every such run to whatever attempt the project held. A
    Regenerate the user started after a Rebuild All failed then belonged
    to that attempt: confirming its rollback cancelled the Regenerate and
    rolled its stage back. It is not the attempt's run: it stays unowned,
    records nothing into the attempt, and confirmation refuses while it
    runs."""
    from prep.services.pipeline.stages import StageId as Stage

    po, project, j = live_pipeline
    pid = project.id
    attempt, _row = _failed_deep_rebuild(po, project, monkeypatch)
    files_before = {name: dict(entry) for name, entry in attempt.files.items()}
    started = threading.Event()
    p1._use_workers(monkeypatch, p1._blocks_until_cancelled(started, only="atlas"))

    assert po.run_single_stage(pid, Stage.ATLAS, force=True)
    assert started.wait(timeout=5)
    solo = po._runs[(pid, "atlas")]
    slot = po._orchestrator.status(pid, BuildType.ATLAS)
    try:
        assert solo.rebuild_attempt_id is None
        assert slot.cancel_token.attempt_id is None
        assert "atlas.json" not in attempt.files
        with pytest.raises(RuntimeError, match="unknown or different attempt ownership"):
            po.confirm_rebuild_rollback(pid, attempt.attempt_id)
        assert solo.is_active and not slot.cancel_token.is_cancelled
    finally:
        po._cancel_group(pid, "atlas", revert=False)
        slot.thread.join(timeout=5)
    persisted = RebuildAttempt.load(Path(project.path) / ".sourceprep")
    assert persisted.attempt_id == attempt.attempt_id
    assert persisted.files == files_before


# ── Round 2: the rollback fence ───────────────────────────────────────────


def test_no_start_is_admitted_while_confirmation_restores(live_pipeline, monkeypatch):
    """Review round 2, finding 3: once confirmation has cancelled the
    attempt's runs, nothing fenced new starts. A watcher's plain fast_sync
    (or a user's Run, or a new Rebuild) registered and dispatched while the
    rollback was copying files over the index. A start decided during the
    rollback is refused, at every entry: the starters, _start_blocker,
    rebuild_blocker and _start_group itself."""
    from prep.services.pipeline.orchestrator import PipelineStart

    po, project, j = live_pipeline
    pid = project.id
    attempt, _row = _failed_deep_rebuild(po, project, monkeypatch)
    p1._no_post_completion_side_work(po, monkeypatch)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    dispatched: list[str] = []

    def factory(project_id, stage):
        dispatched.append(stage.value)
        return lambda slot, progress_cb: {"ok": True}

    p1._use_workers(monkeypatch, factory)
    real_restore = RebuildAttempt.restore
    seen: dict = {}

    def restore_with_concurrent_starts(self, root):
        seen["fast"] = po.run_fast_sync(pid)
        seen["forced"] = po.run_fast_sync(pid, force_from_start=True)
        seen["deep"] = po.run_deep_enrichment(pid)
        seen["blocker"] = po._start_blocker(pid)
        seen["rebuild_blocker"] = po.rebuild_blocker(pid, "fast_sync")
        seen["start_pipeline"] = po.start_pipeline(pid)
        seen["registered"] = po._start_group(pid, "fast_sync", p1.FAST_SYNC_STAGES)
        seen["attempt"] = po._rebuild_attempts.get(pid)
        return real_restore(self, root)

    monkeypatch.setattr(RebuildAttempt, "restore", restore_with_concurrent_starts)

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True, result
    assert seen["fast"] is False and seen["forced"] is False and seen["deep"] is False
    assert seen["registered"] is False
    assert seen["blocker"] == PipelineStart("rollback", None, seen["blocker"].detail)
    assert seen["rebuild_blocker"].outcome == "rollback"
    assert seen["start_pipeline"].outcome == "rollback"
    assert seen["attempt"] is attempt, "a forced start replaced the attempt mid-rollback"
    assert dispatched == []
    assert (pid, "fast_sync") not in po._runs
    # The fence is released once the rollback has finished.
    assert po._start_blocker(pid) is None


def test_a_second_confirmation_during_a_rollback_is_a_typed_refusal(
    live_pipeline, monkeypatch,
):
    from prep.services.pipeline.orchestrator import RebuildRollbackInProgress

    po, project, j = live_pipeline
    pid = project.id
    attempt, _row = _failed_deep_rebuild(po, project, monkeypatch)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    real_restore = RebuildAttempt.restore
    seen: dict = {}

    def restore_with_a_second_confirm(self, root):
        try:
            po.confirm_rebuild_rollback(pid, attempt.attempt_id)
        except RebuildRollbackInProgress as exc:
            seen["refused"] = exc
        return real_restore(self, root)

    monkeypatch.setattr(RebuildAttempt, "restore", restore_with_a_second_confirm)

    assert po.confirm_rebuild_rollback(pid, attempt.attempt_id)["complete"] is True
    assert isinstance(seen.get("refused"), RebuildRollbackInProgress)


def test_rebuild_routes_answer_a_typed_409_during_a_rollback_before_any_barrier_write(
    attempt_pipeline, monkeypatch,
):
    """The rebuild route writes its barrier before the orchestrator runs.
    During a rollback that write would replace the rolled-back attempt's
    barrier, so the route refuses first, with its own code."""
    from fastapi.testclient import TestClient

    from prep.server import app
    from prep.services.pipeline import recovery

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    writes = []
    monkeypatch.setattr(recovery, "write_reset_barrier", lambda *a, **k: writes.append(a) or True)
    pipeline._rollback_fences.add(pid)
    client = TestClient(app)
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ):
        responses = {
            "fast": client.post(f"/projects/{pid}/pipeline/fast", json={"force_from_start": True}),
            "deep": client.post(f"/projects/{pid}/pipeline/deep", json={"force_from_start": True}),
            "all": client.post(f"/projects/{pid}/pipeline/rebuild"),
            "run": client.post(f"/projects/{pid}/pipeline/all"),
            "stop": client.post(f"/projects/{pid}/pipeline/rebuild/stop"),
            "confirm": client.post(
                f"/projects/{pid}/pipeline/rebuild/stop", json={"confirm_attempt_id": "x" * 32},
            ),
            "discard": client.post(
                f"/projects/{pid}/pipeline/rebuild/stop", json={"discard_attempt_id": "x" * 32},
            ),
            "clear": client.delete(f"/projects/{pid}/pipeline/reset-barrier"),
        }
    for name, response in responses.items():
        assert response.status_code == 409, (name, response.json())
        assert response.json()["error"]["code"] == "REBUILD_ROLLBACK_IN_PROGRESS", name
    assert writes == []


# ── Round 2: an interrupted copy ──────────────────────────────────────────


@pytest.mark.parametrize("failure", ["copy", "replace"])
def test_an_interrupted_restore_leaves_the_file_whole_and_a_retry_completes(
    tmp_path: Path, monkeypatch, failure,
):
    """Review round 2, finding 5: restore copied the checkpoint over the
    file in place. A copy that died midway (disk full) left a truncated
    file matching neither the checkpoint nor the attempt's write, a
    conflict no retry could repair, and raised out of the rollback. The
    copy now goes to a temporary file beside the target and replaces it
    atomically. A failure leaves the attempt's bytes, is reported as
    incomplete, and a retry completes."""
    import shutil

    attempt = _attempt_with_checkpoint(tmp_path, "interrupted")
    path = tmp_path / "trace_epistemic.jsonl"
    path.write_text("BEFORE" * 100)
    (tmp_path / attempt.checkpoint_path / "trace_epistemic.jsonl").write_text("BEFORE" * 100)
    attempt.record(path, tmp_path)
    path.write_text("AFTER")
    attempt.record_write(path, tmp_path)
    real_copy, real_replace = shutil.copy2, __import__("os").replace

    def interrupted_copy(src, dst, *args, **kwargs):
        Path(dst).write_text("BEF")  # died mid-copy
        raise OSError(28, "No space left on device")

    def failed_replace(src, dst):
        raise OSError(5, "Input/output error")

    if failure == "copy":
        monkeypatch.setattr("prep.services.pipeline.rebuild_attempt.shutil.copy2", interrupted_copy)
    else:
        monkeypatch.setattr("prep.services.pipeline.rebuild_attempt.os.replace", failed_replace)

    first = attempt.restore(tmp_path)

    assert first["complete"] is False
    assert first["restore_failures"] == ["trace_epistemic.jsonl"]
    assert path.read_text() == "AFTER"
    assert not [p.name for p in tmp_path.iterdir() if ".rollback-" in p.name], (
        "the temporary copy was left behind"
    )

    monkeypatch.setattr("prep.services.pipeline.rebuild_attempt.shutil.copy2", real_copy)
    monkeypatch.setattr("prep.services.pipeline.rebuild_attempt.os.replace", real_replace)
    retry = attempt.restore(tmp_path)

    assert retry["complete"] is True, retry
    assert path.read_text() == "BEFORE" * 100


def test_a_failed_deletion_is_reported_not_raised(tmp_path: Path, monkeypatch):
    attempt = _attempt_with_checkpoint(tmp_path, "undeletable")
    path = tmp_path / "trace_modules.jsonl"
    attempt.record(path, tmp_path)
    path.write_text("attempt")
    attempt.record_write(path, tmp_path)
    monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(
        PermissionError(13, "Permission denied")))

    result = attempt.restore(tmp_path)

    assert result["complete"] is False
    assert result["restore_failures"] == ["trace_modules.jsonl"]
    assert path.read_text() == "attempt"


def test_a_confirmation_whose_copy_fails_keeps_the_attempt_for_a_retry(
    attempt_pipeline, monkeypatch,
):
    """Through the route: the failed copy is an incomplete 409 with its
    report, the manifest and barrier stay, and the retry completes."""
    import shutil

    from fastapi.testclient import TestClient

    from prep.server import app
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="all")
    attempt = pipeline._rebuild_attempts[pid]
    pipeline._wipe_stage_files_for_rebuild(pid, "catalogue", attempt=attempt)
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    attempt.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    attempt.save(idx_dir)
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)
    real_copy = shutil.copy2
    monkeypatch.setattr(
        "prep.services.pipeline.rebuild_attempt.shutil.copy2",
        lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device")),
    )
    client = TestClient(app)
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ):
        first = client.post(
            f"/projects/{pid}/pipeline/rebuild/stop", json={"confirm_attempt_id": attempt.attempt_id},
        )
        assert first.status_code == 409, first.json()
        assert first.json()["error"]["code"] == "REBUILD_ROLLBACK_INCOMPLETE"
        assert first.json()["error"]["details"]["rollback"]["restore_failures"] == [
            "trace_augmented.jsonl",
        ]
        assert read_reset_barrier(pid) is not None
        assert RebuildAttempt.load(idx_dir).attempt_id == attempt.attempt_id

        monkeypatch.setattr("prep.services.pipeline.rebuild_attempt.shutil.copy2", real_copy)
        second = client.post(
            f"/projects/{pid}/pipeline/rebuild/stop", json={"confirm_attempt_id": attempt.attempt_id},
        )
    assert second.status_code == 200, second.json()
    assert (idx_dir / "trace_augmented.jsonl").read_text() == "before"


def test_an_unexpected_os_error_in_confirmation_is_a_typed_error(attempt_pipeline, monkeypatch):
    from fastapi.testclient import TestClient

    from prep.server import app

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"

    def broken_confirm(project_id, attempt_id):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(pipeline, "confirm_rebuild_rollback", broken_confirm)
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ):
        response = TestClient(app).post(
            f"/projects/{pid}/pipeline/rebuild/stop", json={"confirm_attempt_id": "a" * 32},
        )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "REBUILD_ROLLBACK_IO_ERROR"


# ── Round 2: checkpoint identity and drift ────────────────────────────────


@pytest.mark.parametrize("checkpoint_id", [
    "../outside", "pre_rebuild_test", "pre_rebuild_" + "A" * 32, "_golden", "run-0123",
])
def test_a_loaded_manifest_with_a_foreign_checkpoint_id_restores_nothing(
    tmp_path: Path, checkpoint_id,
):
    """Review round 2, finding 7: load() accepted any checkpoint_id, so an
    edited manifest could point restore at another checkpoint (or outside
    the index). Only the form create() writes is trusted; anything else is
    missing evidence and nothing is read from it."""
    import json

    idx = tmp_path / "index"
    idx.mkdir()
    attempt = RebuildAttempt.create("all")
    path = idx / "trace_epistemic.jsonl"
    path.write_text("before")
    for source in (idx / ".checkpoints" / checkpoint_id, idx / attempt.checkpoint_path):
        source.mkdir(parents=True, exist_ok=True)
        (source / "trace_epistemic.jsonl").write_text("FOREIGN")
    attempt.record(path, idx)
    path.write_text("attempt")
    attempt.record_write(path, idx)
    attempt.save(idx)
    manifest = json.loads((idx / "rebuild_attempt.json").read_text())
    manifest["checkpoint_id"] = checkpoint_id
    for entry in manifest["files"].values():
        entry["checkpoint"] = f".checkpoints/{checkpoint_id}/trace_epistemic.jsonl"
    (idx / "rebuild_attempt.json").write_text(json.dumps(manifest))

    loaded = RebuildAttempt.load(idx)
    preview = loaded.preview(idx)
    result = loaded.restore(idx)

    assert preview["missing_checkpoint"] is True
    assert result["restored"] == [] and result["complete"] is False
    assert result["missing_evidence"] == ["trace_epistemic.jsonl"]
    assert path.read_text() == "attempt"


def test_a_loaded_manifest_with_the_created_checkpoint_id_is_trusted(tmp_path: Path):
    attempt = RebuildAttempt.create("all")
    checkpoint = tmp_path / attempt.checkpoint_path
    checkpoint.mkdir(parents=True)
    path = tmp_path / "trace_epistemic.jsonl"
    path.write_text("before")
    (checkpoint / "trace_epistemic.jsonl").write_text("before")
    attempt.record(path, tmp_path)
    path.write_text("attempt")
    attempt.record_write(path, tmp_path)
    attempt.save(tmp_path)

    result = RebuildAttempt.load(tmp_path).restore(tmp_path)

    assert result["complete"] is True and path.read_text() == "before"


def test_drift_between_the_checkpoint_and_the_first_record_is_a_conflict(tmp_path: Path):
    """Review round 2, finding 9: the file changed after the checkpoint and
    before the attempt first recorded it, and the attempt then wrote it.
    Which bytes predate the attempt is ambiguous, so restore preserves the
    file and reports a conflict rather than overwriting it with the
    checkpoint."""
    attempt = _attempt_with_checkpoint(tmp_path, "drift-then-write")
    path = tmp_path / "trace_epistemic.jsonl"
    (tmp_path / attempt.checkpoint_path / "trace_epistemic.jsonl").write_text("before")
    path.write_text("changed after the checkpoint")
    attempt.record(path, tmp_path)
    path.write_text("attempt")
    attempt.record_write(path, tmp_path)

    preview = attempt.preview(tmp_path)
    result = attempt.restore(tmp_path)

    assert preview["conflicts"] == ["trace_epistemic.jsonl"]
    assert result["preserved_conflicts"] == ["trace_epistemic.jsonl"]
    assert path.read_text() == "attempt"


# ── Round 2: stores cleared without a snapshot ────────────────────────────


def _cleared_store_attempt(pipeline, idx_dir: Path, concepts: int = 40, antibodies: int = 12):
    """A Rebuild All whose setup cleared concept and antibody rows. Uses the
    fixture's store mocks (never monkeypatch over a fixture's patch)."""
    from prep.services.antibody_store import antibody_store
    from prep.services.concept_store import concept_store
    from prep.services.pipeline.recovery import write_reset_barrier

    concept_store.clear_project.return_value = concepts
    antibody_store.clear_project.return_value = antibodies
    assert write_reset_barrier("attempt-project", "rebuild", "all")
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    return pipeline._rebuild_attempts["attempt-project"]


def test_rollback_never_restores_a_manifest_over_rows_it_cleared(attempt_pipeline, monkeypatch):
    """Review round 2, finding 2 (the reviewer's probe): the rebuild's setup
    cleared the concept and antibody rows, then finalize's dispatch wiped
    their manifests. Rollback restored the manifests from the checkpoint,
    claiming 40 concepts over an empty store. Those manifests stay absent,
    so the stages re-run, and the result names them in rerun_stages."""
    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "concepts_manifest.json").write_text('{"stage": "concepts", "count": 40}')
    (idx_dir / "antibodies_manifest.json").write_text('{"stage": "antibodies", "count": 12}')
    attempt = _cleared_store_attempt(pipeline, idx_dir)
    pipeline._wipe_stage_files_for_rebuild(pid, "concepts", attempt=attempt)
    pipeline._wipe_stage_files_for_rebuild(pid, "antibodies", attempt=attempt)
    assert not (idx_dir / "concepts_manifest.json").exists()
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)

    preview = pipeline.rebuild_rollback_preview(pid)
    result = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert not (idx_dir / "concepts_manifest.json").exists()
    assert not (idx_dir / "antibodies_manifest.json").exists()
    assert preview["rerun_stages"] == result["rerun_stages"] == ["antibodies", "concepts"]
    assert result["complete"] is False
    assert result["preserved_conflicts"] == [] and result["restore_failures"] == []
    assert len(result["missing_evidence"]) == 2


def test_a_cleared_stores_untouched_manifest_is_removed_so_the_stage_reruns(
    attempt_pipeline, monkeypatch,
):
    """The rebuild failed before finalize ran: the concepts manifest is the
    pre-attempt one, untouched, and still describes 40 rows the setup
    deleted. Rollback removes it (it matches the checkpoint copy), never
    marks the stage restored, and reports it to re-run."""
    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "concepts_manifest.json").write_text('{"stage": "concepts", "count": 40}')
    attempt = _cleared_store_attempt(pipeline, idx_dir, antibodies=0)
    restored_stages = []
    monkeypatch.setattr(
        pipeline, "record_stage_restored",
        lambda project_id, stage: restored_stages.append(stage.value),
    )
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)

    result = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert not (idx_dir / "concepts_manifest.json").exists()
    assert result["rerun_stages"] == ["concepts"]
    assert "concepts_manifest.json" not in result["restored"]
    assert "concepts" not in restored_stages


def test_a_foreign_manifest_of_a_cleared_store_is_a_conflict(attempt_pipeline, monkeypatch):
    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "concepts_manifest.json").write_text('{"stage": "concepts", "count": 40}')
    attempt = _cleared_store_attempt(pipeline, idx_dir, antibodies=0)
    (idx_dir / "concepts_manifest.json").write_text('{"written": "by someone else"}')
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)

    result = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert (idx_dir / "concepts_manifest.json").read_text() == '{"written": "by someone else"}'
    assert result["preserved_conflicts"] == ["concepts_manifest.json"]


# ── Round 2: the attempt's own writes outside stage completion ────────────


def _partial_writer(idx: Path, stage_value: str, files: list[str], started: threading.Event):
    """Stub workers: ``stage_value``'s worker checkpoints partial output (as
    the LLM stages do after each tier or batch), runs until cancelled,
    flushes again on the way out and stops; the others return at once."""
    import time as _time

    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value != stage_value:
                return {"ok": True}
            for filename in files:
                (idx / filename).write_text(f"PARTIAL-{filename}")
            started.set()
            token = slot.cancel_token
            deadline = _time.monotonic() + 10
            while not token.is_cancelled and _time.monotonic() < deadline:
                _time.sleep(0.02)
            for filename in files:
                (idx / filename).write_text(f"FLUSHED-{filename}")
            token.raise_if_cancelled()
            return {"ok": True}
        return worker
    return worker_factory


@pytest.mark.parametrize(("group", "stage", "files"), [
    ("fast_sync", "catalogue", ["trace_augmented.jsonl"]),
    ("deep_enrichment", "enrichment", ["trace_epistemic.jsonl"]),
    ("deep_enrichment", "group_reasoning", ["trace_group_reasoning.jsonl"]),
    ("deep_enrichment", "clustering", ["trace_modules.jsonl", "trace_cluster_swarm_synthesis.json"]),
    ("deep_enrichment", "deepening", ["trace_epistemic.jsonl"]),
])
def test_stop_during_an_llm_stage_restores_its_partial_writes(
    live_pipeline, monkeypatch, group, stage, files,
):
    """Review round 2, finding 1(b) and decision D3 (the reviewer's probe,
    for every LLM stage). The running stage checkpoints partial output and
    flushes it again when cancelled; neither is a stage completion, so the
    attempt had no record of those bytes and they were a permanent
    conflict. Confirmation now records, after the drain and under the
    fence, the tracked files of every stage the attempt dispatched but did
    not complete. On a project without concepts the rollback completes."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    for filename in files:
        (idx / filename).write_text(f"BEFORE-{filename}")
    p1._no_post_deep_side_work(po, monkeypatch)
    p1._no_post_completion_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    started = threading.Event()
    p1._use_workers(monkeypatch, _partial_writer(idx, stage, files, started))
    start = po.run_fast_sync if group == "fast_sync" else po.run_deep_enrichment
    assert start(pid, force_from_start=True)
    assert started.wait(timeout=10)
    attempt = po._rebuild_attempts[pid]
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True, result
    for filename in files:
        assert (idx / filename).read_text() == f"BEFORE-{filename}"
    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx) is None


def test_a_failed_stages_partial_write_is_restored_after_a_restart(live_pipeline, monkeypatch):
    """The in-flight stage is persisted with the attempt: a stage that wrote
    partial output and failed, then a daemon restart, still has its writes
    recorded at confirmation."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_epistemic.jsonl").write_text("BEFORE-EPISTEMIC")
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")

    def factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value == p1.DEEP[0]:
                (idx / "trace_epistemic.jsonl").write_text("PARTIAL-TIER-1")
                raise RuntimeError("enrichment failed after its first tier")
            return {"ok": True}
        return worker

    p1._use_workers(monkeypatch, factory)
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert _settle(po, pid, "deep_enrichment")["phase"] == "failed"
    attempt = po._rebuild_attempts[pid]
    _real_restart(po, project, monkeypatch, detected={
        p1.FAST[0]: len(p1.FAST), p1.DEEP[0]: 0, p1.FINALIZE[0]: 0,
    })
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True, result
    assert (idx / "trace_epistemic.jsonl").read_text() == "BEFORE-EPISTEMIC"


def test_a_manifest_the_write_guard_reconciled_is_restored(live_pipeline, monkeypatch):
    """The write guard rolls a rejected stage back after its completion was
    recorded: it restores the data and removes (or rewrites) the manifest
    the stage just wrote. That change was a permanent conflict. The stage's
    files are recorded again once the guard has acted."""
    from prep.services.pipeline.orchestrator import _WriteGuardBlocked
    from prep.services.pipeline.recovery import reconcile_stage_manifest_after_rollback

    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_group_reasoning.jsonl").write_text("BEFORE-GR")
    (idx / "group_reasoning_manifest.json").write_text("BEFORE-GR-MANIFEST")
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    p1._use_workers(monkeypatch, _writing_workers(idx, {
        p1.DEEP[1]: {"trace_group_reasoning.jsonl": "SHRUNK"},
    }, fail="none"))

    def guard(run, stage, pfl):
        if stage.value == p1.DEEP[1]:
            reconcile_stage_manifest_after_rollback(idx, stage.value)
            raise _WriteGuardBlocked("group_reasoning output shrank by 90%")

    monkeypatch.setattr(po, "_write_guard_check", guard)
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert _settle(po, pid, "deep_enrichment")["phase"] == "failed"
    assert not (idx / "group_reasoning_manifest.json").exists()
    attempt = po._rebuild_attempts[pid]
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True, result
    assert (idx / "group_reasoning_manifest.json").read_text() == "BEFORE-GR-MANIFEST"
    assert (idx / "trace_group_reasoning.jsonl").read_text() == "BEFORE-GR"


def test_the_rules_stages_atlas_signal_is_never_a_conflict(live_pipeline, monkeypatch):
    """The reviewer's signal probe: the rules worker writes
    atlas_updated.signal, which the atlas stage's wipe map tracks, so the
    rollback reported it as a permanent conflict. The signal is a change
    notification (the MCP server reloads on a newer mtime), not data:
    restoring an older one would hide the restored atlas. It is untracked,
    and a rollback that restores atlas or rules files writes a fresh one."""
    import time as _time

    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "atlas_updated.signal").write_text("111.0")
    (idx / "atlas.json").write_text("BEFORE-ATLAS")
    p1._no_post_completion_side_work(po, monkeypatch)
    monkeypatch.setattr(po, "_generate_preliminary_atlas_and_rules", lambda pid_: None)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    def factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value == "atlas":
                (idx / "atlas.json").write_text("NEW-ATLAS")
            if stage.value == "rules":
                (idx / "atlas_updated.signal").write_text(str(_time.time()))
            if stage.value == "concepts":
                raise RuntimeError("concepts failed")
            return {"ok": True}
        return worker

    p1._use_workers(monkeypatch, factory)
    assert write_reset_barrier(pid, "rebuild", "all")
    assert po.start_pipeline(pid, force_from_start=True).started
    _settle(po, pid, "finalize", timeout=20)
    attempt = po._rebuild_attempts[pid]
    before_confirm = _time.time()

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True, result
    assert "atlas_updated.signal" not in result["preserved_conflicts"]
    assert "atlas_updated.signal" not in attempt.files
    assert (idx / "atlas.json").read_text() == "BEFORE-ATLAS"
    assert float((idx / "atlas_updated.signal").read_text()) >= before_confirm


# ── Round 2: a left-over attempt ──────────────────────────────────────────


def _ok_workers():
    def factory(project_id, stage):
        return lambda slot, progress_cb: {"ok": True}
    return factory


@pytest.mark.parametrize("plain_stop_first", [False, True])
def test_reset_barrier_clears_after_a_left_over_attempt(
    live_pipeline, monkeypatch, plain_stop_first,
):
    """Review round 2, finding 4 (the reviewer's probe): a failed rebuild
    leaves its attempt. The user resets enrichment (after a plain Stop or
    not) and runs Deep normally. The enrichment_reset barrier did not clear
    at deep_enrichment's boundary: any attempt held in memory, or any
    manifest on disk, made _complete_rebuild_scope refuse a plain run."""
    from prep.services.pipeline.recovery import clear_reset_barrier

    po, project, j = live_pipeline
    pid = project.id
    idx = Path(project.path) / ".sourceprep"
    _failed_deep_rebuild(po, project, monkeypatch)
    if plain_stop_first:
        po.cancel_live_runs(pid)
        assert clear_reset_barrier(pid)
    po.clear_project(pid)
    (idx / "rebuild_attempt.json").unlink(missing_ok=True)
    assert write_reset_barrier(pid, "enrichment_reset", "enrichment")
    p1._use_workers(monkeypatch, _ok_workers())
    monkeypatch.setattr(po, "run_finalize", lambda *a, **k: False)
    monkeypatch.setattr(po, "_detect_resume_point", lambda *a, **k: 0)

    assert po.run_deep_enrichment(pid)
    p1._wait_completed(po, pid, "deep_enrichment")

    assert read_reset_barrier(pid) is None, "enrichment_reset barrier left up after its boundary"


def test_a_left_over_manifest_does_not_block_an_unrelated_barrier(live_pipeline, monkeypatch):
    """The same with the attempt's manifest still on disk and no reset to
    retire it: the unrelated barrier still clears at its boundary."""
    po, project, j = live_pipeline
    pid = project.id
    _failed_deep_rebuild(po, project, monkeypatch)
    po._runs.clear()
    assert write_reset_barrier(pid, "enrichment_reset", "enrichment")
    p1._use_workers(monkeypatch, _ok_workers())
    monkeypatch.setattr(po, "run_finalize", lambda *a, **k: False)
    monkeypatch.setattr(po, "_detect_resume_point", lambda *a, **k: 0)

    assert po.run_deep_enrichment(pid)
    p1._wait_completed(po, pid, "deep_enrichment")

    assert read_reset_barrier(pid) is None


def test_a_plain_run_completing_a_rebuilds_scope_clears_it_and_retires_the_attempt(
    attempt_pipeline,
):
    """A Rebuild All whose continuation went on as a plain run (a hold
    throttled its chain) still finishes its scope: the barrier clears at
    the boundary as it did before DEC-8, and the attempt, whose rollback no
    longer describes the regenerated index, is retired."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    assert write_reset_barrier(pid, "rebuild", "sync")
    pipeline._wipe_rebuild_caches(pid, scope="fast_sync")
    run = PipelineGroupStateMachine(project_id=pid, group="fast_sync", stages=["catalogue"])
    pipeline._runs[(pid, "fast_sync")] = run
    # Admitted under the failed rebuild's barrier and attempt, as
    # registration records it.
    run.scope_owner = pipeline._scope_owner_now(pid)

    assert pipeline._complete_rebuild_scope(run) is True

    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx_dir) is None
    assert pid not in pipeline._rebuild_attempts


def test_a_reset_retires_the_projects_rebuild_attempt(live_pipeline, monkeypatch):
    po, project, j = live_pipeline
    pid = project.id
    _failed_deep_rebuild(po, project, monkeypatch)

    po.clear_project(pid)

    assert pid not in po._rebuild_attempts
    assert RebuildAttempt.load(Path(project.path) / ".sourceprep") is None


@pytest.mark.parametrize("route", ["delete-barrier", "plain-stop"])
def test_an_explicit_barrier_clear_retires_the_attempt(attempt_pipeline, monkeypatch, route):
    from fastapi.testclient import TestClient

    from prep.server import app
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="all")
    client = TestClient(app)
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ), patch("prep.services.embedder_factory.close_shared_embedders", return_value=0):
        if route == "delete-barrier":
            response = client.delete(f"/projects/{pid}/pipeline/reset-barrier")
        else:
            response = client.post(f"/projects/{pid}/pipeline/rebuild/stop")

    assert response.status_code == 200, response.json()
    assert read_reset_barrier(pid) is None
    assert pid not in pipeline._rebuild_attempts
    assert RebuildAttempt.load(idx_dir) is None


def test_a_refused_forced_start_retires_the_attempt_its_setup_created(
    attempt_pipeline, monkeypatch,
):
    from fastapi.testclient import TestClient

    from prep.server import app
    from prep.services.pipeline.recovery import read_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    monkeypatch.setattr(pipeline, "_start_group", lambda *a, **k: False)
    created = []
    real_wipe = pipeline._wipe_rebuild_caches

    def wipe(project_id, *args, **kwargs):
        real_wipe(project_id, *args, **kwargs)
        created.append(RebuildAttempt.load(idx_dir))

    monkeypatch.setattr(pipeline, "_wipe_rebuild_caches", wipe)
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ):
        TestClient(app).post(f"/projects/{pid}/pipeline/fast", json={"force_from_start": True})

    assert len(created) == 1 and created[0] is not None, "the forced setup never ran"
    assert read_reset_barrier(pid) is None
    assert pid not in pipeline._rebuild_attempts
    assert RebuildAttempt.load(idx_dir) is None


def test_startup_retires_a_manifest_no_rebuild_barrier_stands_for(live_pipeline, monkeypatch):
    """A manifest outliving its rebuild barrier (cleared by an older daemon,
    or a reset) is retired at startup, not reloaded."""
    from prep.services.pipeline.recovery import clear_reset_barrier

    po, project, j = live_pipeline
    pid = project.id
    _failed_deep_rebuild(po, project, monkeypatch)
    assert clear_reset_barrier(pid)

    _real_restart(po, project, monkeypatch, detected={
        p1.FAST[0]: len(p1.FAST), p1.DEEP[0]: 2, p1.FINALIZE[0]: 0,
    })

    assert pid not in po._rebuild_attempts
    assert RebuildAttempt.load(Path(project.path) / ".sourceprep") is None
    assert po._runs[(pid, "deep_enrichment")].rebuild_attempt_id is None


# ── Round 2, decision D1: keep the current data ───────────────────────────


def _route(pipeline):
    """The rebuild/stop route against ``pipeline``, without the app's
    lifespan (its shutdown would close a test's journal)."""
    from fastapi.testclient import TestClient

    from prep.server import app

    return TestClient(app)


def test_rollback_on_a_project_with_concepts_then_keep_current_data_finishes(
    attempt_pipeline, monkeypatch,
):
    """Acceptance: with concept rows cleared, confirmation restores every
    file, answers incomplete with rerun_stages, and keeps the barrier.
    Keeping the current data then clears the barrier, retires the attempt,
    restores nothing more, and leaves the cleared stores' manifests absent
    so those stages re-run."""
    from prep.services.pipeline.recovery import read_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    (idx_dir / "concepts_manifest.json").write_text('{"count": 40}')
    attempt = _cleared_store_attempt(pipeline, idx_dir, antibodies=0)
    pipeline._wipe_stage_files_for_rebuild(pid, "catalogue", attempt=attempt)
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    attempt.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    attempt.save(idx_dir)
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)
    client = _route(pipeline)
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ), patch("prep.services.embedder_factory.close_shared_embedders", return_value=0):
        restore = client.post(
            f"/projects/{pid}/pipeline/rebuild/stop", json={"confirm_attempt_id": attempt.attempt_id},
        )
        assert restore.status_code == 409
        report = restore.json()["error"]["details"]["rollback"]
        assert report["preserved_conflicts"] == [] and report["restore_failures"] == []
        assert report["rerun_stages"] == ["concepts"]
        assert (idx_dir / "trace_augmented.jsonl").read_text() == "before"
        assert not (idx_dir / "concepts_manifest.json").exists()
        assert read_reset_barrier(pid) is not None

        keep = client.post(
            f"/projects/{pid}/pipeline/rebuild/stop", json={"discard_attempt_id": attempt.attempt_id},
        )

    assert keep.status_code == 200, keep.json()
    data = keep.json()["data"]
    assert data["discarded"] is True and data["rerun_stages"] == ["concepts"]
    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx_dir) is None and pid not in pipeline._rebuild_attempts
    assert (idx_dir / "trace_augmented.jsonl").read_text() == "before"
    assert not (idx_dir / "concepts_manifest.json").exists()


def test_keep_current_data_stops_an_active_rebuild_without_restoring(live_pipeline, monkeypatch):
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_modules.jsonl").write_text("BEFORE-MODULES")
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    started = threading.Event()
    p1._use_workers(monkeypatch, p1._blocks_until_cancelled(started, only=p1.DEEP[2]))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert started.wait(timeout=5)
    run = po._runs[(pid, "deep_enrichment")]
    attempt = po._rebuild_attempts[pid]
    slot = po._orchestrator.status(pid, BuildType.CLUSTER)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    result = po.discard_rebuild_attempt(pid, attempt.attempt_id)

    assert result["discarded"] is True and result["barrier_cleared"] is True
    assert slot.cancel_token.is_cancelled and not slot.thread.is_alive()
    assert run.state.value == "cancelled"
    assert not (idx / "trace_modules.jsonl").exists(), "keeping current data restored a file"
    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx) is None
    assert pid not in po._force_from_start_runs
    assert po._start_blocker(pid) is None


def test_keep_current_data_refuses_a_stale_attempt_and_leaves_other_runs(
    live_pipeline, monkeypatch,
):
    po, project, j = live_pipeline
    pid = project.id
    attempt, _row = _failed_deep_rebuild(po, project, monkeypatch)
    with pytest.raises(ValueError, match="no longer current"):
        po.discard_rebuild_attempt(pid, "0" * 32)
    started, release = threading.Event(), threading.Event()

    def unrelated(slot, progress_cb):
        started.set()
        release.wait(timeout=10)
        return {"ok": True}

    assert po._orchestrator.start(pid, BuildType.ARCHEOLOGY, unrelated)
    assert started.wait(timeout=5)
    slot = po._orchestrator.status(pid, BuildType.ARCHEOLOGY)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    try:
        result = po.discard_rebuild_attempt(pid, attempt.attempt_id)
        assert result["discarded"] is True
        assert slot.thread.is_alive() and not slot.cancel_token.is_cancelled
    finally:
        release.set()
        slot.thread.join(timeout=5)
    assert read_reset_barrier(pid) is None


def test_a_manifest_that_cannot_be_retired_after_a_restore_says_files_were_restored(
    attempt_pipeline, monkeypatch,
):
    """Review round 2, finding 8: once the files are restored and the
    barrier cleared, failing to retire the manifest was answered 409
    REBUILD_ROLLBACK_REFUSED, as if nothing had happened. It is its own
    outcome, with the rollback report."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="all")
    attempt = pipeline._rebuild_attempts[pid]
    pipeline._wipe_stage_files_for_rebuild(pid, "catalogue", attempt=attempt)
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    attempt.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    attempt.save(idx_dir)
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)
    monkeypatch.setattr(pipeline, "_finish_rebuild_attempt", lambda *a, **k: False)
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ):
        response = _route(pipeline).post(
            f"/projects/{pid}/pipeline/rebuild/stop", json={"confirm_attempt_id": attempt.attempt_id},
        )

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "REBUILD_ATTEMPT_NOT_RETIRED"
    assert error["details"]["rollback"]["complete"] is True
    assert "trace_augmented.jsonl" in error["details"]["rollback"]["restored"]
    assert (idx_dir / "trace_augmented.jsonl").read_text() == "before"
    assert read_reset_barrier(pid) is None


def test_a_completion_racing_its_runs_retirement_still_closes_its_journal_row(
    live_pipeline, monkeypatch,
):
    """Review round 2, finding 6: an attempt's run reached COMPLETED, and
    before its completion handler ran, _drop_terminal_attempt_runs (another
    group's cancel, or a confirmation) retired it. The handler then skipped
    everything: the journal row stayed 'running' with its heartbeat on, for
    a restart to call it crashed and hydrate it. The run's own bookkeeping
    (heartbeat and journal row) is closed; nothing project- or group-wide
    runs for it (no barrier, chain, golden checkpoint or metadata)."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    attempt = RebuildAttempt.create("all")
    attempt.save(idx)
    po._rebuild_attempts[pid] = attempt
    assert write_reset_barrier(pid, "rebuild", "all")
    run = PipelineGroupStateMachine(
        project_id=pid, group="deep_enrichment", stages=p1.DEEP,
        rebuild_attempt_id=attempt.attempt_id,
    )
    run.transition(Event.START)
    run.transition(Event.ALL_STAGES_DONE)
    run.journal_run_id = j.start_run(pid, "deep_enrichment", p1.DEEP)
    stopped = []
    monkeypatch.setattr(po, "_stop_heartbeat_timer", lambda r: stopped.append(r))
    monkeypatch.setattr(
        po, "_continue_pipeline", lambda *a, **k: pytest.fail("a retired run chained"),
    )
    monkeypatch.setattr(
        po, "_journal_run_completed", lambda r: pytest.fail("golden/prune ran for a retired run"),
    )
    monkeypatch.setattr(
        po, "_finalize_run_metadata", lambda *a, **k: pytest.fail("group metadata finalized"),
    )
    assert (pid, "deep_enrichment") not in po._runs  # retired before its handler

    po._finish_completed_run(run)

    assert j.get_run(run.journal_run_id).status == "completed"
    assert stopped == [run]
    assert read_reset_barrier(pid) is not None
    assert RebuildAttempt.load(idx).attempt_id == attempt.attempt_id


# ── Round 3 ───────────────────────────────────────────────────────────────


def test_preview_survives_a_dispatch_recording_files_meanwhile(tmp_path: Path, monkeypatch):
    """Review round 3, minor (a): preview iterated the in-memory attempt
    while a dispatch's record_stage_outputs added files to it, which raised
    "dictionary changed size during iteration" (a 500 mid-rebuild). The
    plan works on a snapshot taken under the attempt's own lock, which
    every mutation also takes."""
    from prep.services.pipeline import rebuild_attempt as module

    attempt = _attempt_with_checkpoint(tmp_path, "concurrent")
    for name in ("trace_epistemic.jsonl", "trace_modules.jsonl"):
        (tmp_path / name).write_text("before")
        (tmp_path / attempt.checkpoint_path / name).write_text("before")
        attempt.record(tmp_path / name, tmp_path)
    real_digest = module.digest
    added = []

    def digest_while_a_dispatch_records(path):
        if not added:
            # Same thread (the lock is reentrant): proves the snapshot.
            attempt.record(tmp_path / "trace_group_reasoning.jsonl", tmp_path)
            added.append(True)
        return real_digest(path)

    monkeypatch.setattr(module, "digest", digest_while_a_dispatch_records)

    preview = attempt.preview(tmp_path)

    assert preview["conflicts"] == [] and added == [True]
    assert "trace_group_reasoning.jsonl" in attempt.files

    blocked = threading.Event()
    with attempt._lock:
        worker = threading.Thread(
            target=lambda: (attempt.record(tmp_path / "trace_modules_manifest.json", tmp_path),
                            blocked.set()),
        )
        worker.start()
        assert not blocked.wait(timeout=0.2), "a mutation did not wait for the attempt's lock"
    worker.join(timeout=2)
    assert blocked.is_set()


# ── Round 3, finding 1: only the attempt's own worker, until it exits ─────


def _stage_workers(fn):
    def factory(project_id, stage):
        return lambda slot, progress_cb: fn(stage.value, slot)
    return factory


def _failed_catalogue_rebuild_then_a_plain_run(po, project, monkeypatch, plain_writes):
    """A Rebuild All fails in catalogue (its wipe removed catalogue's
    output). Then the watcher's plain incremental fast_sync rebuilds
    catalogue, writing ``plain_writes``. Returns the attempt."""
    from prep.services.pipeline.orchestrator import PipelineStart

    pid = project.id
    idx = Path(project.path) / ".sourceprep"
    p1._no_post_completion_side_work(po, monkeypatch)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    assert write_reset_barrier(pid, "rebuild", "all")

    def failing(stage, slot):
        if stage == "catalogue":
            raise RuntimeError("catalogue failed")
        return {"ok": True}

    p1._use_workers(monkeypatch, _stage_workers(failing))
    assert po.run_fast_sync(pid, force_from_start=True)
    assert _settle(po, pid, "fast_sync")["phase"] == "failed"
    attempt = po._rebuild_attempts[pid]
    assert attempt.stage_progress["catalogue"] == "stopped", "the failed worker's exit froze it"

    def plain(stage, slot):
        if stage == "catalogue":
            for filename, text in plain_writes.items():
                (idx / filename).write_text(text)
        return {"ok": True}

    p1._use_workers(monkeypatch, _stage_workers(plain))
    monkeypatch.setattr(po, "_continue_pipeline", lambda *a, **k: PipelineStart("up_to_date", None))
    monkeypatch.setattr(po, "_detect_resume_point", lambda *a, **k: 2)
    assert po.run_fast_sync(pid)
    assert po._runs[(pid, "fast_sync")].rebuild_attempt_id is None
    p1._wait_completed(po, pid, "fast_sync")
    assert RebuildAttempt.load(idx).attempt_id == attempt.attempt_id
    return attempt


def test_a_plain_runs_rewrite_after_the_failed_stage_is_preserved(live_pipeline, monkeypatch):
    """Review round 3, finding 1 (CRITICAL; the reviewer's n1 probe): a
    stage stayed "dispatched" after its worker failed, so a confirmation
    recorded a later plain run's catalogue output as the attempt's write,
    overwrote it and answered complete. The failed worker's exit froze the
    stage; the plain run's bytes are foreign: preserved and reported, as
    the preview said."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_augmented.jsonl").write_text("BEFORE-AUG")
    attempt = _failed_catalogue_rebuild_then_a_plain_run(
        po, project, monkeypatch, {"trace_augmented.jsonl": "WATCHER-RUN-AUG"},
    )

    preview = po.rebuild_rollback_preview(pid)
    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert (idx / "trace_augmented.jsonl").read_text() == "WATCHER-RUN-AUG"
    assert "trace_augmented.jsonl" in result["preserved_conflicts"]
    assert result["complete"] is False and result["barrier_cleared"] is False
    assert preview["conflicts"] == result["preserved_conflicts"]
    assert preview["in_flight"] == []


def test_a_file_another_run_created_after_the_failure_is_not_deleted(live_pipeline, monkeypatch):
    """The reviewer's n1b probe: a file that did not exist before the
    attempt, created by the later plain run, was deleted as the attempt's."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    attempt = _failed_catalogue_rebuild_then_a_plain_run(
        po, project, monkeypatch, {"trace_augmented.jsonl": "WATCHER-CREATED"},
    )

    preview = po.rebuild_rollback_preview(pid)
    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert (idx / "trace_augmented.jsonl").read_text() == "WATCHER-CREATED"
    assert "trace_augmented.jsonl" in result["preserved_conflicts"]
    assert preview["conflicts"] == result["preserved_conflicts"]


def test_an_active_stop_previews_the_running_stage_as_in_flight(live_pipeline, monkeypatch):
    """Preview of an active Stop listed the running stage's partial files
    as preserved conflicts, and the confirmation then restored them. They
    are reported as in_flight (restored once the running stage stops), and
    the confirmation does exactly that."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_epistemic.jsonl").write_text("BEFORE-EPISTEMIC")
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    started = threading.Event()
    p1._use_workers(monkeypatch, _partial_writer(idx, "enrichment", ["trace_epistemic.jsonl"], started))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert started.wait(timeout=5)
    attempt = po._rebuild_attempts[pid]
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    preview = po.rebuild_rollback_preview(pid)
    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert "trace_epistemic.jsonl" in preview["in_flight"]
    assert "trace_epistemic.jsonl" not in preview["to_restore"]
    # Round 4, item 4: what preview counts is exactly what is restored.
    assert sorted(preview["to_restore"] + preview["in_flight"]) == sorted(result["restored"])
    assert preview["conflicts"] == [] == result["preserved_conflicts"]
    assert "trace_epistemic.jsonl" in result["restored"]
    assert result["complete"] is True
    assert (idx / "trace_epistemic.jsonl").read_text() == "BEFORE-EPISTEMIC"


def test_a_late_flush_after_another_run_is_admitted_is_not_the_attempts(
    live_pipeline, monkeypatch,
):
    """A cancelled attempt worker can outlive its run. Once a run outside
    the attempt has been admitted, nothing written afterwards is the
    attempt's: the admission froze the stage, so the late flush is a
    preserved conflict, not a restored attempt write."""
    from prep.services.pipeline.orchestrator import PipelineStart

    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_epistemic.jsonl").write_text("BEFORE-EPISTEMIC")
    p1._no_post_deep_side_work(po, monkeypatch)
    p1._no_post_completion_side_work(po, monkeypatch)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    assert write_reset_barrier(pid, "rebuild", "all")
    started, cancelled, release = threading.Event(), threading.Event(), threading.Event()

    def worker_fn(stage, slot):
        if stage != "enrichment":
            return {"ok": True}
        (idx / "trace_epistemic.jsonl").write_text("PARTIAL")
        started.set()
        deadline = time.monotonic() + 10
        while not slot.cancel_token.is_cancelled and time.monotonic() < deadline:
            time.sleep(0.02)
        cancelled.set()
        release.wait(timeout=10)
        (idx / "trace_epistemic.jsonl").write_text("LATE-FLUSH")
        slot.cancel_token.raise_if_cancelled()
        return {"ok": True}

    p1._use_workers(monkeypatch, _stage_workers(worker_fn))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert started.wait(timeout=5)
    attempt = po._rebuild_attempts[pid]
    slot = po._orchestrator.status(pid, BuildType.EPISTEMIC)
    assert po._cancel_group(pid, "deep_enrichment", revert=False)
    assert cancelled.wait(timeout=5)
    # A plain run is admitted while the cancelled worker is still draining.
    monkeypatch.setattr(po, "_continue_pipeline", lambda *a, **k: PipelineStart("up_to_date", None))
    monkeypatch.setattr(po, "_detect_resume_point", lambda *a, **k: 4)
    assert po.run_fast_sync(pid)
    assert attempt.stage_progress["enrichment"] == "stopped"
    release.set()
    slot.thread.join(timeout=5)
    p1._wait_completed(po, pid, "fast_sync")

    preview = po.rebuild_rollback_preview(pid)
    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert (idx / "trace_epistemic.jsonl").read_text() == "LATE-FLUSH"
    assert "trace_epistemic.jsonl" in result["preserved_conflicts"]
    assert preview["conflicts"] == result["preserved_conflicts"]


@pytest.mark.parametrize("scenario", [
    "clean", "foreign-bytes", "cleared-store", "drift", "missing-snapshot", "deleted-by-another",
])
def test_preview_plans_exactly_what_confirmation_does(attempt_pipeline, monkeypatch, scenario):
    """Review round 3: a file the user is told will be preserved is never
    overwritten by the confirmation that follows. With no worker running,
    preview and confirmation compute one plan: the same conflicts, missing
    evidence and stages to re-run, and preview's in_flight is empty."""
    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_augmented.jsonl").write_text("before")
    (idx_dir / "trace_epistemic.jsonl").write_text("before-epistemic")
    if scenario == "cleared-store":
        (idx_dir / "concepts_manifest.json").write_text('{"count": 40}')
        attempt = _cleared_store_attempt(pipeline, idx_dir, antibodies=0)
    else:
        assert write_reset_barrier(pid, "rebuild", "all")
        pipeline._wipe_rebuild_caches(pid, scope="all")
        attempt = pipeline._rebuild_attempts[pid]
    if scenario == "drift":
        (idx_dir / "trace_epistemic.jsonl").write_text("changed before the record")
    if scenario == "missing-snapshot":
        (idx_dir / attempt.checkpoint_path / "trace_epistemic.jsonl").unlink()
    pipeline._wipe_stage_files_for_rebuild(pid, "catalogue", attempt=attempt)
    attempt.record_stage_outputs(idx_dir, "enrichment")
    (idx_dir / "trace_augmented.jsonl").write_text("after")
    attempt.record_write(idx_dir / "trace_augmented.jsonl", idx_dir)
    (idx_dir / "trace_epistemic.jsonl").write_text("attempt-epistemic")
    attempt.record_write(idx_dir / "trace_epistemic.jsonl", idx_dir)
    if scenario == "foreign-bytes":
        (idx_dir / "trace_epistemic.jsonl").write_text("another actor")
    if scenario == "deleted-by-another":
        (idx_dir / "trace_epistemic.jsonl").unlink()
    attempt.save(idx_dir)
    monkeypatch.setattr(pipeline, "_emit_pipeline_status", lambda project_id: None)

    preview = pipeline.rebuild_rollback_preview(pid)
    result = pipeline.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert preview["in_flight"] == []
    assert preview["to_restore"] == sorted(result["restored"])
    assert preview["conflicts"] == result["preserved_conflicts"]
    assert preview["missing_evidence"] == result["missing_evidence"]
    assert preview["rerun_stages"] == result["rerun_stages"]
    expected_conflict = scenario in {"foreign-bytes", "drift", "deleted-by-another"}
    assert ("trace_epistemic.jsonl" in result["preserved_conflicts"]) is expected_conflict
    assert result["complete"] is (scenario == "clean")


# ── Round 3, finding 3: the attempt's own post-flight writes ──────────────


def test_the_attempts_own_inferred_edge_prune_is_an_attempt_write(live_pipeline, monkeypatch):
    """The reviewer's n2 probe: after structural, the rebuild's own
    _prune_stale_derivative_files rewrites trace_inferred_edges.jsonl
    before inferred_edges first records it. Round 2's drift rule then
    called the attempt's own write a conflict on every confirmation. The
    post-flight writers inside an attempt-owned run record before and
    after themselves."""
    import json

    po, project, j = live_pipeline
    pid = project.id
    idx = Path(project.path) / ".sourceprep"
    idx.mkdir(parents=True, exist_ok=True)
    (idx / "trace_nodes.jsonl").write_text(json.dumps({"id": "file:a.py", "file_path": "a.py"}) + "\n")
    edges = (
        json.dumps({"source": "file:a.py", "target": "file:a.py"}) + "\n"
        + json.dumps({"source": "file:a.py", "target": "file:deleted.py"}) + "\n"
    )
    (idx / "trace_inferred_edges.jsonl").write_text(edges)
    p1._no_post_completion_side_work(po, monkeypatch)
    monkeypatch.setattr(po, "_generate_preliminary_atlas_and_rules", lambda pid_: None)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    assert write_reset_barrier(pid, "rebuild", "all")

    def run(stage, slot):
        if stage == "inferred_edges":
            (idx / "trace_inferred_edges.jsonl").write_text("NEW-EDGES\n")
        if stage == "validation":
            raise RuntimeError("validation failed")
        return {"ok": True}

    p1._use_workers(monkeypatch, _stage_workers(run))
    assert po.run_fast_sync(pid, force_from_start=True)
    assert _settle(po, pid, "fast_sync")["phase"] == "failed"
    attempt = po._rebuild_attempts[pid]

    preview = po.rebuild_rollback_preview(pid)
    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True, result
    assert preview["conflicts"] == []
    assert (idx / "trace_inferred_edges.jsonl").read_text() == edges


def test_the_attempts_preliminary_atlas_is_an_attempt_write(live_pipeline, monkeypatch):
    """The preliminary atlas after structural rewrites atlas.json and
    atlas_prev.json (the generator stamps generated_at) before the atlas
    stage first records them: always drift without an LLM atlas."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    (idx / "atlas.json").write_text("BEFORE-ATLAS")
    (idx / "atlas_prev.json").write_text("BEFORE-ATLAS-PREV")
    p1._no_post_completion_side_work(po, monkeypatch)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)

    def preliminary(project_id):
        (idx / "atlas_prev.json").write_text((idx / "atlas.json").read_text())
        (idx / "atlas.json").write_text(f"PRELIMINARY {time.time()}")

    monkeypatch.setattr(po, "_generate_preliminary_atlas_and_rules", preliminary)

    def run(stage, slot):
        if stage == "atlas":
            (idx / "atlas.json").write_text("NEW-ATLAS")
        if stage == "concepts":
            raise RuntimeError("concepts failed")
        return {"ok": True}

    p1._use_workers(monkeypatch, _stage_workers(run))
    assert write_reset_barrier(pid, "rebuild", "all")
    assert po.start_pipeline(pid, force_from_start=True).started
    _settle(po, pid, "finalize", timeout=20)
    attempt = po._rebuild_attempts[pid]

    result = po.confirm_rebuild_rollback(pid, attempt.attempt_id)

    assert result["complete"] is True, result
    assert (idx / "atlas.json").read_text() == "BEFORE-ATLAS"
    assert (idx / "atlas_prev.json").read_text() == "BEFORE-ATLAS-PREV"


# ── Round 3, finding 2: an unowned completion and a newer attempt ─────────


def _completed_plain_run(pipeline, pid: str, group: str = "finalize"):
    run = PipelineGroupStateMachine(project_id=pid, group=group, stages=["atlas"])
    run.transition(Event.START)
    run.transition(Event.ALL_STAGES_DONE)
    pipeline._runs[(pid, group)] = run
    return run


@pytest.mark.parametrize("admitted", ["registered-before", "unknown-owner"])
def test_an_unowned_completion_never_retires_a_newer_attempt(attempt_pipeline, admitted):
    """Review round 3, finding 2 (the reviewer's n3 probe): a plain finalize
    run reached COMPLETED; while its handler worked, a new Rebuild All (B)
    was admitted. Its scope step then cleared B's barrier and retired B.
    A run of no attempt clears only the barrier, and retires only the
    attempt, that stood when it was admitted."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    plain = _completed_plain_run(pipeline, pid)
    if admitted == "registered-before":
        plain.scope_owner = pipeline._scope_owner_now(pid)
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="fast_sync")
    b = pipeline._rebuild_attempts[pid]

    assert pipeline._complete_rebuild_scope(plain) is False

    assert RebuildAttempt.load(idx_dir).attempt_id == b.attempt_id
    assert pipeline._rebuild_attempts[pid] is b
    assert read_reset_barrier(pid) is not None


def test_an_unowned_completion_spares_a_barrier_written_after_its_admission(attempt_pipeline):
    """B's route has written its barrier but its setup has not created the
    attempt yet: the barrier is newer than the run's admission."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    plain = _completed_plain_run(pipeline, pid)
    plain.scope_owner = pipeline._scope_owner_now(pid)
    assert write_reset_barrier(pid, "rebuild", "all")

    assert pipeline._complete_rebuild_scope(plain) is False
    assert read_reset_barrier(pid) is not None


def test_an_unowned_completion_still_finishes_the_scope_it_ran_under(attempt_pipeline):
    """The round-2 behaviour stays for the barrier and attempt the run was
    admitted under: a failed rebuild's scope finished by a plain run clears
    and retires that attempt, by its id."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="fast_sync")
    a = pipeline._rebuild_attempts[pid]
    plain = _completed_plain_run(pipeline, pid)
    plain.scope_owner = pipeline._scope_owner_now(pid)
    assert plain.scope_owner[1] == a.attempt_id

    assert pipeline._complete_rebuild_scope(plain) is True
    assert read_reset_barrier(pid) is None
    assert RebuildAttempt.load(idx_dir) is None and pid not in pipeline._rebuild_attempts


# ── Round 3, finding 4: resets during a rollback ──────────────────────────


@pytest.fixture
def reset_client(tmp_path: Path, monkeypatch):
    """A real registry with one embedded project, as the scoped-reset tests
    build it; the module globals are monkeypatched so nothing leaks."""
    from fastapi.testclient import TestClient

    import prep.server as server
    import prep.services.project_helpers as ph
    from prep.core.project_registry import ProjectRegistry, project_index_dir
    from prep.server import app
    from prep.services.project_helpers import require_project

    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    monkeypatch.setattr(server, "_registry", reg)
    monkeypatch.setattr(ph, "_registry", reg)
    client = TestClient(app)
    repo = tmp_path / "repo"
    repo.mkdir()
    res = client.post("/projects", json={"path": str(repo), "name": "t", "mode": "embedded"})
    assert res.status_code == 200
    pid = str(res.json()["data"]["project"]["id"])
    idx = Path(project_index_dir(require_project(pid)))
    idx.mkdir(parents=True, exist_ok=True)
    return client, pid, idx


@pytest.mark.parametrize(("method", "path"), [
    ("delete", "/projects/{pid}/enrichment/full-reset"),
    ("delete", "/projects/{pid}/finalize/full-reset"),
    # atlas, group-reasoning and deep-enrichment destroy pass a file_list
    # _scoped_full_reset does not take: a pre-existing TypeError before any
    # write. Once fixed they get the check inside _scoped_full_reset.
    ("delete", "/projects/{pid}/index/destroy?force=true"),
    ("post", "/projects/{pid}/pipeline/force-reset"),
])
def test_a_reset_during_a_rollback_is_refused_before_it_writes(reset_client, method, path):
    """Review round 3, finding 4: a reset admitted during the restore wiped
    the index and .checkpoints and retired the attempt under it. Every reset
    route refuses with the typed 409 before any write."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    client, pid, idx = reset_client
    for name in ("trace_nodes.jsonl", "trace_epistemic.jsonl", "atlas.json", "concepts_manifest.json"):
        (idx / name).write_text("kept")
    assert write_reset_barrier(pid, "rebuild", "all")
    before = read_reset_barrier(pid)
    pipeline_orchestrator._rollback_fences.add(pid)
    try:
        response = getattr(client, method)(path.format(pid=pid))
    finally:
        pipeline_orchestrator._rollback_fences.discard(pid)

    assert response.status_code == 409, response.json()
    assert response.json()["error"]["code"] == "REBUILD_ROLLBACK_IN_PROGRESS"
    assert read_reset_barrier(pid)["written_at"] == before["written_at"]
    for name in ("trace_nodes.jsonl", "trace_epistemic.jsonl", "atlas.json", "concepts_manifest.json"):
        assert (idx / name).read_text() == "kept"


def test_clear_project_waits_for_a_rollback_and_refuses_if_it_outlasts_the_wait(
    attempt_pipeline,
):
    from prep.services.pipeline.orchestrator import RebuildRollbackInProgress

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    pipeline._rollback_fences.add(pid)
    try:
        with pytest.raises(RebuildRollbackInProgress):
            pipeline.clear_project(pid, fence_wait=0.1)
    finally:
        pipeline._rollback_fences.discard(pid)

    pipeline._rollback_fences.add(pid)
    released = threading.Timer(0.3, lambda: pipeline._rollback_fences.discard(pid))
    released.start()
    started = time.monotonic()
    pipeline.clear_project(pid, fence_wait=5)
    assert 0.2 < time.monotonic() - started < 5
    released.join()


# ── Round 3, minor (c), (d), (e) ──────────────────────────────────────────


def test_keep_current_data_refuses_while_a_cancelled_worker_still_runs(
    live_pipeline, monkeypatch,
):
    """Minor (c): discard went on past its 30-second drain and cleared the
    barrier and the fence while a cancelled worker could still be writing.
    Like a confirmation it now refuses, keeping the attempt and barrier,
    and succeeds once the worker has stopped."""
    po, project, j = live_pipeline
    pid = project.id
    idx = _seed_index(project)
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    started, release = threading.Event(), threading.Event()

    def stubborn(stage, slot):
        if stage == "enrichment":
            started.set()
            release.wait(timeout=10)
        return {"ok": True}

    p1._use_workers(monkeypatch, _stage_workers(stubborn))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert started.wait(timeout=5)
    attempt = po._rebuild_attempts[pid]
    slot = po._orchestrator.status(pid, BuildType.EPISTEMIC)
    monkeypatch.setattr(po, "_rollback_drain_timeout", 0.2)
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    try:
        with pytest.raises(RuntimeError, match="still running"):
            po.discard_rebuild_attempt(pid, attempt.attempt_id)
        assert slot.thread.is_alive()
        assert read_reset_barrier(pid) is not None
        assert RebuildAttempt.load(idx).attempt_id == attempt.attempt_id
        assert not po.rollback_in_progress(pid)
    finally:
        release.set()
        slot.thread.join(timeout=5)

    assert po.discard_rebuild_attempt(pid, attempt.attempt_id)["discarded"] is True
    assert read_reset_barrier(pid) is None


def test_keep_current_data_answers_stale_when_a_newer_attempt_replaced_it(
    attempt_pipeline, monkeypatch,
):
    """Minor (d): a newer attempt replacing the manifest during a discard
    was answered 500 "the attempt was kept". It is a stale attempt: 409
    REBUILD_ROLLBACK_REFUSED, the newer attempt and its barrier untouched."""
    from prep.services.pipeline.recovery import read_reset_barrier, write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="all")
    old = pipeline._rebuild_attempts[pid]
    newer = RebuildAttempt.create("all")
    real_all_slots = pipeline._orchestrator.all_slots

    def all_slots_then_replace(project_id=None):
        # An admission that slipped past the fence, during the drain.
        newer.save(idx_dir)
        with pipeline._lock:
            pipeline._rebuild_attempts[pid] = newer
        return real_all_slots(project_id)

    monkeypatch.setattr(pipeline._orchestrator, "all_slots", all_slots_then_replace)
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", pipeline), patch(
        "prep.services.project_helpers.require_project_writable",
    ):
        response = _route(pipeline).post(
            f"/projects/{pid}/pipeline/rebuild/stop", json={"discard_attempt_id": old.attempt_id},
        )

    assert response.status_code == 409, response.json()
    assert response.json()["error"]["code"] == "REBUILD_ROLLBACK_REFUSED"
    assert RebuildAttempt.load(idx_dir).attempt_id == newer.attempt_id
    assert read_reset_barrier(pid) is not None


def test_a_forced_setup_rechecks_the_fence_where_it_installs_the_attempt(attempt_pipeline):
    """Minor (e): a forced start passed the fence check, then a confirmation
    took the fence before the setup's wipe. The setup re-checks it in the
    lock hold that installs the attempt and stops before anything
    destructive: no new attempt, checkpoint or store clear."""
    from prep.services.antibody_store import antibody_store
    from prep.services.concept_store import concept_store

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_nodes.jsonl").write_text("nodes")
    pipeline._rollback_fences.add(pid)
    concept_store.clear_project.reset_mock()
    antibody_store.clear_project.reset_mock()
    try:
        assert pipeline._wipe_rebuild_caches(pid, scope="fast_sync") is False
    finally:
        pipeline._rollback_fences.discard(pid)

    assert pid not in pipeline._rebuild_attempts
    assert RebuildAttempt.load(idx_dir) is None
    assert not list((idx_dir / ".checkpoints").glob("pre_rebuild_*")) if (
        idx_dir / ".checkpoints").exists() else True
    concept_store.clear_project.assert_not_called()
    antibody_store.clear_project.assert_not_called()
    assert pipeline._wipe_rebuild_caches(pid, scope="fast_sync") is True


@pytest.mark.parametrize("operation", ["confirm", "discard"])
def test_the_rollback_fence_is_released_when_its_operation_raises(
    attempt_pipeline, monkeypatch, operation,
):
    """The reviewer's n4 probe: an unexpected error inside a confirmation
    (or a discard) must not leave the project fenced, refusing every start."""
    from prep.services.pipeline.recovery import write_reset_barrier

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    assert write_reset_barrier(pid, "rebuild", "all")
    pipeline._wipe_rebuild_caches(pid, scope="fast_sync")
    attempt = pipeline._rebuild_attempts[pid]
    if operation == "confirm":
        monkeypatch.setattr(
            RebuildAttempt, "restore", lambda self, root: (_ for _ in ()).throw(KeyError("boom")),
        )
        call = pipeline.confirm_rebuild_rollback
    else:
        monkeypatch.setattr(
            pipeline, "_clear_attempt_barrier", lambda *a: (_ for _ in ()).throw(KeyError("boom")),
        )
        call = pipeline.discard_rebuild_attempt

    with pytest.raises(KeyError):
        call(pid, attempt.attempt_id)

    assert not pipeline.rollback_in_progress(pid)
    assert pipeline._start_blocker(pid) is None


# ── Round 4, item 2: no orchestrator call waits on the attempt's I/O ──────


def test_status_does_not_wait_while_an_outside_run_is_admitted(live_pipeline, monkeypatch):
    """Review round 4, item 2 (the reviewer's probe): _start_group froze
    the attempt's stages under self._lock, taking the attempt's lock, which
    a worker's exit held across hashing. Every self._lock user, status()
    included, then waited for that hashing. The freeze now runs after the
    registering hold, still before the new run dispatches."""
    po, project, j = live_pipeline
    pid = project.id
    _seed_index(project)
    p1._no_post_completion_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")

    def failing(stage, slot):
        if stage == "catalogue":
            raise RuntimeError("catalogue failed")
        return {"ok": True}

    p1._use_workers(monkeypatch, _stage_workers(failing))
    assert po.run_fast_sync(pid, force_from_start=True)
    assert _settle(po, pid, "fast_sync")["phase"] == "failed"
    attempt = po._rebuild_attempts[pid]
    gate = threading.Event()
    p1._use_workers(monkeypatch, _stage_workers(lambda stage, slot: (gate.wait(5), {"ok": True})[1]))
    monkeypatch.setattr(po, "_detect_resume_point", lambda *a, **k: 2)
    holding = threading.Event()

    def hold_attempt_lock():
        with attempt._lock:
            holding.set()
            time.sleep(1.5)

    holder = threading.Thread(target=hold_attempt_lock)
    holder.start()
    assert holding.wait(2)
    starter = threading.Thread(target=lambda: po.run_fast_sync(pid))
    starter.start()
    time.sleep(0.3)
    try:
        started = time.monotonic()
        po.status(pid)
        assert time.monotonic() - started < 0.5, "status() waited behind the attempt's lock"
    finally:
        gate.set()
        holder.join()
        starter.join(5)


def test_a_workers_exit_hashes_without_holding_the_attempts_lock(tmp_path: Path, monkeypatch):
    from prep.services.pipeline import rebuild_attempt as module

    attempt = _attempt_with_checkpoint(tmp_path, "exit-hash")
    path = tmp_path / "trace_epistemic.jsonl"
    path.write_text("before")
    (tmp_path / attempt.checkpoint_path / "trace_epistemic.jsonl").write_text("before")
    attempt.record_stage_outputs(tmp_path, "enrichment")
    path.write_text("partial")
    hashing, real_digest = threading.Event(), module.digest

    def slow_digest(target):
        hashing.set()
        time.sleep(0.5)
        return real_digest(target)

    monkeypatch.setattr(module, "digest", slow_digest)
    exit_thread = threading.Thread(
        target=lambda: attempt.record_stage_exit(tmp_path, "enrichment", {"trace_epistemic.jsonl"}),
    )
    exit_thread.start()
    assert hashing.wait(2)
    acquired = attempt._lock.acquire(timeout=0.1)
    if acquired:
        attempt._lock.release()
    exit_thread.join(5)

    assert acquired, "the attempt's lock was held across hashing"
    assert attempt.stage_progress["enrichment"] == "stopped"
    assert attempt.files["trace_epistemic.jsonl"]["last_write_sha256"] == real_digest(path)


def test_a_freeze_during_the_exit_hashing_wins(tmp_path: Path, monkeypatch):
    """The exit commits only if the stage is still "dispatched" after its
    unlocked hashing: an outside run admitted meanwhile froze it first."""
    from prep.services.pipeline import rebuild_attempt as module

    attempt = _attempt_with_checkpoint(tmp_path, "exit-race")
    path = tmp_path / "trace_epistemic.jsonl"
    path.write_text("before")
    (tmp_path / attempt.checkpoint_path / "trace_epistemic.jsonl").write_text("before")
    attempt.record_stage_outputs(tmp_path, "enrichment")
    path.write_text("partial")
    real_digest = module.digest

    def digest_then_freeze(target):
        attempt.stop_dispatched_stages()
        return real_digest(target)

    monkeypatch.setattr(module, "digest", digest_then_freeze)

    assert attempt.record_stage_exit(tmp_path, "enrichment", {"trace_epistemic.jsonl"}) is False
    assert attempt.files["trace_epistemic.jsonl"].get("last_write_sha256") is None


def test_an_earlier_manifest_snapshot_never_overwrites_a_later_one(tmp_path: Path):
    attempt = RebuildAttempt.create("all")
    attempt.save(tmp_path)
    attempt.mark_store_cleared("concepts", "concepts: later")
    # A later snapshot has already been written by another thread.
    attempt._written_seq = attempt._save_seq + 5
    attempt.save(tmp_path)
    assert RebuildAttempt.load(tmp_path).rerun_stages == []
    attempt._written_seq = 0
    attempt.save(tmp_path)
    assert RebuildAttempt.load(tmp_path).rerun_stages == ["concepts"]
    assert not list(tmp_path.glob("rebuild_attempt.json.*.tmp"))


# ── Round 4, item 1: a restart mid-stage ──────────────────────────────────


def _crash_during_enrichment(po, project, monkeypatch):
    """A forced deep rebuild whose enrichment worker has checkpointed
    partial output when the daemon dies: its exit is never recorded, and
    what it wrote last is on disk. Returns the attempt id and index."""
    pid = project.id
    idx = _seed_index(project)
    (idx / "trace_epistemic.jsonl").write_text("BEFORE-EPISTEMIC")
    p1._no_post_deep_side_work(po, monkeypatch)
    assert write_reset_barrier(pid, "rebuild", "all")
    started = threading.Event()
    p1._use_workers(monkeypatch, _partial_writer(idx, "enrichment", ["trace_epistemic.jsonl"], started))
    assert po.run_deep_enrichment(pid, force_from_start=True)
    assert started.wait(timeout=5)
    attempt_id = po._rebuild_attempts[pid].attempt_id
    # The process dies here: nothing the old daemon does afterwards counts.
    real_exit = po._record_attempt_stage_exit
    monkeypatch.setattr(po, "_record_attempt_stage_exit", lambda *a, **k: None)
    for slot in po._orchestrator.all_slots(pid):
        if slot.thread is not None and slot.thread.is_alive():
            slot.cancel_token.cancel()
            slot.thread.join(timeout=5)
    (idx / "trace_epistemic.jsonl").write_text("PARTIAL-AT-CRASH")
    monkeypatch.setattr(po, "_record_attempt_stage_exit", real_exit)
    assert RebuildAttempt.load(idx).stage_progress["enrichment"] == "dispatched"
    # Partial deep state on disk: the deep group hydrates PAUSED.
    _real_restart(po, project, monkeypatch, detected={
        p1.FAST[0]: len(p1.FAST), p1.DEEP[0]: 1, p1.FINALIZE[0]: 0,
    })
    monkeypatch.setattr(po, "_emit_pipeline_status", lambda project_id: None)
    return attempt_id, idx


def test_a_restart_mid_stage_records_the_dead_workers_output(live_pipeline, monkeypatch):
    """Review round 4, item 1 (the reviewer's probe; DEC-8's invariant 8:
    the same behaviour after a restart). The worker's exit is recorded only
    in a live daemon, so after a crash the stage stayed "dispatched" with
    its partial output unrecorded: a permanent conflict. Startup records
    and freezes it before anything can start: the dead worker was the last
    in-daemon writer of those files."""
    po, project, j = live_pipeline
    pid = project.id
    attempt_id, idx = _crash_during_enrichment(po, project, monkeypatch)

    assert RebuildAttempt.load(idx).stage_progress["enrichment"] == "stopped"
    preview = po.rebuild_rollback_preview(pid)
    result = po.confirm_rebuild_rollback(pid, attempt_id)

    assert preview["conflicts"] == [] == result["preserved_conflicts"]
    assert result["complete"] is True, result
    assert (idx / "trace_epistemic.jsonl").read_text() == "BEFORE-EPISTEMIC"


def test_a_write_by_another_run_after_the_restart_stays_a_conflict(live_pipeline, monkeypatch):
    from prep.services.pipeline.orchestrator import PipelineStart

    po, project, j = live_pipeline
    pid = project.id
    attempt_id, idx = _crash_during_enrichment(po, project, monkeypatch)
    # The user cancels the hydrated run and runs Deep Enrichment plainly.
    assert po._cancel_group(pid, "deep_enrichment", revert=False)

    def plain(stage, slot):
        if stage == "enrichment":
            (idx / "trace_epistemic.jsonl").write_text("PLAIN-RUN")
        return {"ok": True}

    p1._use_workers(monkeypatch, _stage_workers(plain))
    monkeypatch.setattr(po, "_continue_pipeline", lambda *a, **k: PipelineStart("up_to_date", None))
    monkeypatch.setattr(po, "_detect_resume_point", lambda *a, **k: 0)
    assert po.run_deep_enrichment(pid)
    assert po._runs[(pid, "deep_enrichment")].rebuild_attempt_id is None
    p1._wait_completed(po, pid, "deep_enrichment")

    preview = po.rebuild_rollback_preview(pid)
    result = po.confirm_rebuild_rollback(pid, attempt_id)

    assert (idx / "trace_epistemic.jsonl").read_text() == "PLAIN-RUN"
    assert "trace_epistemic.jsonl" in result["preserved_conflicts"]
    assert preview["conflicts"] == result["preserved_conflicts"]


def test_resume_then_stop_after_a_restart_still_completes(live_pipeline, monkeypatch):
    """The reviewer's workaround probe: resuming the hydrated run re-runs
    the interrupted stage (dispatched again), and stopping it restores."""
    po, project, j = live_pipeline
    pid = project.id
    attempt_id, idx = _crash_during_enrichment(po, project, monkeypatch)
    run = po._runs[(pid, "deep_enrichment")]
    assert run.rebuild_attempt_id == attempt_id
    run.current_stage_index = 0  # resume at the interrupted stage, as the probe does
    started = threading.Event()
    p1._use_workers(monkeypatch, _partial_writer(idx, "enrichment", ["trace_epistemic.jsonl"], started))
    assert po.resume_paused(pid, "deep_enrichment")
    assert started.wait(timeout=5)

    result = po.confirm_rebuild_rollback(pid, attempt_id)

    assert result["complete"] is True, result
    assert (idx / "trace_epistemic.jsonl").read_text() == "BEFORE-EPISTEMIC"


@pytest.mark.parametrize("manifest", ["untrusted-checkpoint", "corrupt"])
def test_the_startup_freeze_leaves_an_untrusted_manifest_alone(
    attempt_pipeline, monkeypatch, manifest,
):
    import json

    from prep.services.project_helpers import require_project

    pipeline, idx_dir = attempt_pipeline
    project = require_project("attempt-project")
    monkeypatch.setattr(
        "prep.services.project_helpers.get_registry",
        lambda: SimpleNamespace(list_projects=lambda: [project]),
    )
    attempt = RebuildAttempt.create("all")
    (idx_dir / "trace_epistemic.jsonl").write_text("partial")
    attempt.record_stage_outputs(idx_dir, "enrichment")
    data = json.loads((idx_dir / "rebuild_attempt.json").read_text())
    if manifest == "corrupt":
        (idx_dir / "rebuild_attempt.json").write_text("{not json")
    else:
        data["checkpoint_id"] = "_golden"
        (idx_dir / "rebuild_attempt.json").write_text(json.dumps(data))
    before = (idx_dir / "rebuild_attempt.json").read_text()

    pipeline._freeze_interrupted_attempt_stages()

    assert (idx_dir / "rebuild_attempt.json").read_text() == before


# ── Round 4, item 3: a fenced forced start leaves no barrier ──────────────


@pytest.mark.parametrize("starter", ["fast_sync", "deep_enrichment"])
@pytest.mark.parametrize("fence_taken", ["before-the-write", "after-the-write"])
def test_a_forced_start_refused_by_the_fence_leaves_no_barrier(
    attempt_pipeline, monkeypatch, starter, fence_taken,
):
    """Review round 4, item 3: a forced start that passed its fence checks
    while a confirmation had cleared the barrier but still held the fence
    wrote a new barrier, then its setup refused on the fence: a barrier
    with no attempt. The starter re-checks the fence before writing, and
    removes the barrier it wrote if the setup then refuses."""
    from prep.services.pipeline import recovery

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    (idx_dir / "trace_nodes.jsonl").write_text("nodes")
    # The earlier checks passed before the confirmation took the fence.
    monkeypatch.setattr(pipeline, "_rollback_refuses_start", lambda *a: False)
    monkeypatch.setattr(pipeline, "_rebuild_refused", lambda *a: False)
    monkeypatch.setattr(pipeline, "_locality_gate_blocks", lambda *a: False)
    real_write = recovery.write_reset_barrier
    if fence_taken == "before-the-write":
        pipeline._rollback_fences.add(pid)
    else:
        def write_then_fence(*args, **kwargs):
            written = real_write(*args, **kwargs)
            pipeline._rollback_fences.add(pid)
            return written

        monkeypatch.setattr(recovery, "write_reset_barrier", write_then_fence)
    start = pipeline.run_fast_sync if starter == "fast_sync" else pipeline.run_deep_enrichment
    try:
        assert start(pid, force_from_start=True) is False
    finally:
        pipeline._rollback_fences.discard(pid)

    assert recovery.read_reset_barrier(pid) is None, "an orphan barrier was left"
    assert pid not in pipeline._rebuild_attempts
    assert RebuildAttempt.load(idx_dir) is None


def test_a_refused_forced_start_leaves_a_barrier_it_did_not_write(attempt_pipeline, monkeypatch):
    """Only the barrier this start wrote is removed: one already up (the
    attempt's own, still owned by its rollback) stays."""
    from prep.services.pipeline import recovery

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    assert recovery.write_reset_barrier(pid, "rebuild", "all")
    before = recovery.read_reset_barrier(pid)
    monkeypatch.setattr(pipeline, "_rollback_refuses_start", lambda *a: False)
    monkeypatch.setattr(pipeline, "_rebuild_refused", lambda *a: False)
    pipeline._rollback_fences.add(pid)
    try:
        assert pipeline.run_fast_sync(pid, force_from_start=True) is False
    finally:
        pipeline._rollback_fences.discard(pid)

    assert recovery.read_reset_barrier(pid)["written_at"] == before["written_at"]
