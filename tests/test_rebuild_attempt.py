"""Attempt-scoped rollback: preserve unrelated and externally changed work."""
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline.rebuild_attempt import RebuildAttempt
from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine
from prep.services.pipeline_orchestrator import PipelineOrchestrator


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
    attempt = RebuildAttempt("attempt-4", "all", "pre_rebuild_test")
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
    pipeline._wipe_stage_files_for_rebuild("attempt-project", "catalogue")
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
    pipeline._wipe_stage_files_for_rebuild("attempt-project", "catalogue")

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
        with patch("prep.services.pipeline.orchestrator.time.monotonic", side_effect=[0, 0, 31, 31]):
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
    pipeline._wipe_stage_files_for_rebuild("attempt-project", "catalogue")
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


def test_created_file_without_recorded_write_is_preserved(tmp_path: Path):
    attempt = RebuildAttempt("unrecorded-create", "all", "pre_rebuild_missing")
    attempt.record(tmp_path / "external.jsonl", tmp_path)
    (tmp_path / "external.jsonl").write_text("external")

    preview = attempt.preview(tmp_path)
    result = attempt.restore(tmp_path)

    assert preview["conflicts"] == ["external.jsonl"]
    assert result["preserved_conflicts"] == ["external.jsonl"]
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
    pipeline, idx_dir = attempt_pipeline
    pipeline._wipe_rebuild_caches("attempt-project", scope="all")
    attempt = pipeline._rebuild_attempts["attempt-project"]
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


def test_cancel_cleanup_preserves_other_attempt_terminal_history(
    attempt_pipeline, monkeypatch,
):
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
    pipeline._runs[(pid, "fast_sync")] = cancelled
    pipeline._runs[(pid, "deep_enrichment")] = unrelated
    retired = []
    monkeypatch.setattr(
        pipeline, "_retire_dropped_run",
        lambda project_id, group, run: retired.append((group, run)),
    )

    assert pipeline._cancel_group(pid, "fast_sync", revert=False)

    assert (pid, "fast_sync") not in pipeline._runs
    assert pipeline._runs[(pid, "deep_enrichment")] is unrelated
    assert [(group, run) for group, run in retired] == [("fast_sync", cancelled)]


def test_hydration_restores_only_persisted_run_ownership(
    attempt_pipeline, monkeypatch,
):
    from prep.services.pipeline.recovery import RecoveryManager
    from prep.services.pipeline.stages import DEEP_ENRICHMENT_STAGES

    pipeline, idx_dir = attempt_pipeline
    pid = "attempt-project"
    attempt = RebuildAttempt.create("all")
    attempt.bind_run("deep_enrichment", "paused-run-id")
    attempt.save(idx_dir)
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
