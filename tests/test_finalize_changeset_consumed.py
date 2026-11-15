"""Finalize re-runs for a changeset once, not on every Run (2026-10-17).

`_finalize_has_incremental_work` re-ran all five finalize stages whenever
the last changeset listed added or modified files, and nothing recorded
that finalize had already processed it. Once Run could reach finalize
(357f9123), every Run re-ran finalize's LLM stages for the same changes.
"""
from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline.changeset import Changeset, write_changeset
from prep.services.pipeline.orchestrator import PipelineOrchestrator


def _changeset(run_id: str, added=("a.py",)) -> Changeset:
    return Changeset(
        added=frozenset(added), modified=frozenset(), deleted=frozenset(),
        unchanged=frozenset(), run_id=run_id, base_run_id=None,
    )


@pytest.fixture
def idx(tmp_path: Path):
    project = MagicMock()
    project.path = str(tmp_path)
    with patch("prep.services.project_helpers.require_project", return_value=project), \
         patch("prep.core.project_registry.project_index_dir", return_value=tmp_path):
        yield tmp_path


def test_a_new_changeset_is_incremental_work(idx: Path) -> None:
    write_changeset(idx, _changeset("run-new"))
    assert PipelineOrchestrator._finalize_has_incremental_work("p") is True


def test_a_consumed_changeset_is_not(idx: Path) -> None:
    write_changeset(idx, _changeset("run-1"))
    PipelineOrchestrator._record_finalize_consumed_changeset("p")
    assert PipelineOrchestrator._finalize_has_incremental_work("p") is False
    # The next structural run writes a new changeset: finalize owes it a run.
    write_changeset(idx, _changeset("run-2"))
    assert PipelineOrchestrator._finalize_has_incremental_work("p") is True


def test_a_changeset_without_adds_or_modifies_is_not(idx: Path) -> None:
    write_changeset(idx, _changeset("run-3", added=()))
    assert PipelineOrchestrator._finalize_has_incremental_work("p") is False


@pytest.fixture
def pipeline():
    from prep.services.pipeline.scheduler import pipeline_scheduler
    pipeline_scheduler._slots.clear()
    pipeline_scheduler._queues.clear()
    pipeline_scheduler._priority_projects.clear()
    pipeline_scheduler._swarm_window = None
    pipeline_scheduler._init_embedding_slot()
    with patch("prep.services.project_helpers.get_project_activity_status", return_value="active"):
        po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield po
        po._runs.clear()
        pipeline_scheduler._slots.clear()
        pipeline_scheduler._queues.clear()


def _run_finalize_to_completion(po: PipelineOrchestrator, resume: int) -> None:
    from prep.services.pipeline.stages import FINALIZE_STAGES

    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        return_value=lambda slot, cb: {"ok": True},
    ), patch(
        "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
        return_value=(False, ""),
    ), patch.object(
        PipelineOrchestrator, "_record_finalize_consumed_changeset",
    ) as record:
        assert po._start_group("p", "finalize", FINALIZE_STAGES, resume_from=resume) is True
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            run = po._runs.get(("p", "finalize"))
            if run is not None and run.state.value == "completed":
                break
            time.sleep(0.05)
        po._last_record_calls = record.call_count  # type: ignore[attr-defined]


def test_a_full_finalize_run_records_the_changeset(pipeline: PipelineOrchestrator) -> None:
    _run_finalize_to_completion(pipeline, resume=0)
    assert pipeline._last_record_calls == 1  # type: ignore[attr-defined]


def test_a_resumed_finalize_run_does_not(pipeline: PipelineOrchestrator) -> None:
    """Stages before the resume point did not process this changeset."""
    _run_finalize_to_completion(pipeline, resume=2)
    assert pipeline._last_record_calls == 0  # type: ignore[attr-defined]
