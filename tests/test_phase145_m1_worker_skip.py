"""Phase 145 v2 M1 amendment A3 — every skip is a ``"skipped"`` verdict.

Workers with nothing to do (no LLM configured, no concepts) return normally
with ``{"skipped": True, "reason": ...}``. Before: the orchestrator ignored
the flag, so live S1, the journal and ``pipeline_run_metadata.json`` all said
``"completed"`` for a stage that did no work. Freshness and config-disabled
skips already wrote ``"skipped"`` to S1, but journaled nothing, so the
journal had no verdict for them at all. After: S1, the journal and S3 say
``"skipped"`` for all three kinds of skip, and the group still completes.

Real ``BuildOrchestrator`` and real ``PipelineJournal`` on a temp DB; only
the workers and the freshness check are stubbed.
"""
from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from prep.services import pipeline_journal as pj_mod
from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline_journal import PipelineJournal
from prep.services.pipeline_metadata import load_run_metadata
from prep.services.pipeline_orchestrator import PipelineOrchestrator

FIN = ["atlas", "rules", "concepts", "audit", "antibodies"]


@pytest.fixture
def pipeline(tmp_path: Path, monkeypatch):
    from prep.services.pipeline.scheduler import pipeline_scheduler
    pipeline_scheduler._slots.clear()
    pipeline_scheduler._queues.clear()
    pipeline_scheduler._priority_projects.clear()
    pipeline_scheduler._swarm_window = None
    pipeline_scheduler._capacity_listeners.clear()
    pipeline_scheduler._last_broadcast_times.clear()
    pipeline_scheduler._init_embedding_slot()
    j = PipelineJournal()
    j.init(tmp_path / "journal.db")
    monkeypatch.setattr(pj_mod, "journal", j)
    project = SimpleNamespace(id="proj-m1-skip", path=str(tmp_path), mode="embedded", config={})
    with patch(
        "prep.services.project_helpers.get_project_activity_status", return_value="active",
    ), patch(
        "prep.services.project_helpers.require_project", return_value=project,
    ):
        po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield po, project, j, tmp_path / ".sourceprep"
        po._runs.clear()
        po._incremental_runs.clear()
        po._explicit_runs.clear()
        po._force_from_start_runs.clear()
        po._run_metadata.clear()
        pipeline_scheduler._slots.clear()
        pipeline_scheduler._queues.clear()
        pipeline_scheduler._priority_projects.clear()
    j.close()


def _workers(executed: list[str], results: dict[str, dict[str, Any]]):
    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            executed.append(stage.value)
            return results.get(stage.value, {"ok": True})
        return worker
    return worker_factory


def _no_freshness_skip(pid, stage, inc, pfl=None):
    return (False, "")


def _run_finalize(po, project, executed, results=None, freshness=_no_freshness_skip):
    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=_workers(executed, results or {}),
    ), patch(
        "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
        side_effect=freshness,
    ):
        assert po.run_finalize(project.id)
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            fin = po.status(project.id).get("finalize")
            if fin and fin["phase"] in ("completed", "failed"):
                break
            time.sleep(0.05)
        else:
            raise AssertionError(f"finalize never settled: {po.status(project.id)}")
    return fin


def _journal_entry(po, project, j):
    run_id = po._runs[(project.id, "finalize")].journal_run_id
    assert run_id
    entry = j.get_run(run_id)
    assert entry is not None
    return entry


def _s3_stage(idx_dir: Path, stage_id: str):
    meta = load_run_metadata(idx_dir)
    assert meta is not None, "pipeline_run_metadata.json was never written"
    return next(s for s in meta.stages if s.stage_id == stage_id)


def test_worker_reported_skip_is_skipped_everywhere(pipeline):
    po, project, j, idx_dir = pipeline
    executed: list[str] = []
    fin = _run_finalize(po, project, executed, {
        "concepts": {"stage": "concepts", "skipped": True, "reason": "no_llm"},
    })

    # The run still advances past the skip and completes.
    assert fin["phase"] == "completed"
    assert executed == FIN
    expected = dict.fromkeys(FIN, "completed")
    expected["concepts"] = "skipped"
    assert fin["stage_results"] == expected

    entry = _journal_entry(po, project, j)
    assert entry.status == "completed"
    assert entry.stage_results == expected

    concepts = _s3_stage(idx_dir, "concepts")
    assert concepts.status == "skipped"
    assert concepts.worker_result.get("reason") == "no_llm"
    assert _s3_stage(idx_dir, "audit").status == "completed"


def test_worker_skip_keeps_elapsed_and_result_in_run_metadata(pipeline):
    """The worker ran, so S3 keeps what a completion would record (elapsed
    time, result keys, manifest file) under the "skipped" status."""
    po, project, j, idx_dir = pipeline
    _run_finalize(po, project, [], {"atlas": {
        "stage": "atlas", "skipped": True, "chars": 42, "mode": "segmented",
        "_stage_timing": {"started_at": 1.0, "elapsed": 1.25},
    }})

    atlas = _s3_stage(idx_dir, "atlas")
    assert atlas.status == "skipped"
    assert atlas.elapsed_seconds == 1.25
    assert atlas.worker_result == {
        "stage": "atlas", "skipped": True, "chars": 42, "mode": "segmented",
        "reason": "skipped by worker",
    }
    assert atlas.manifest_file == "atlas_manifest.json"


def test_worker_skip_in_fast_sync_still_chains(pipeline):
    """A worker skip ends its stage normally, so fast_sync completes and the
    run continues into deep_enrichment (and on to finalize)."""
    po, project, j, idx_dir = pipeline
    executed: list[str] = []
    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=_workers(executed, {
            "catalogue": {"stage": "catalogue", "skipped": True, "reason": "no_llm"},
        }),
    ), patch(
        "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
        side_effect=_no_freshness_skip,
    ):
        assert po.run_fast_sync(project.id)
        # Wait for the whole chain inside the patches so no real worker runs.
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            status = po.status(project.id)
            if all(
                (status.get(g) or {}).get("phase") in ("completed", "failed")
                for g in ("fast_sync", "deep_enrichment", "finalize")
            ):
                break
            time.sleep(0.1)
        else:
            raise AssertionError(f"chain never settled: {po.status(project.id)}")

    fast = status["fast_sync"]
    assert fast["phase"] == "completed"
    assert fast["stage_results"]["catalogue"] == "skipped"
    deep = status["deep_enrichment"]
    assert deep["phase"] == "completed"
    assert executed[:10] == [
        "structural", "inferred_edges", "catalogue", "validation", "knowledge",
        "enrichment", "group_reasoning", "clustering", "deepening", "deep_knowledge",
    ]


@pytest.mark.parametrize(("result", "verdict", "reason"), [
    # atlas reports an up-to-date skip without a reason (workers/__init__.py).
    ({"stage": "atlas", "skipped": True}, "skipped", "skipped by worker"),
    # Only the bool True is a skip flag.
    ({"stage": "atlas", "skipped": "yes"}, "completed", None),
])
def test_skip_flag_must_be_true_and_reason_has_fallback(pipeline, result, verdict, reason):
    po, project, j, idx_dir = pipeline
    fin = _run_finalize(po, project, [], {"atlas": result})

    assert fin["phase"] == "completed"
    assert fin["stage_results"]["atlas"] == verdict
    assert _journal_entry(po, project, j).stage_results["atlas"] == verdict
    atlas = _s3_stage(idx_dir, "atlas")
    assert atlas.status == verdict
    if reason is not None:
        assert atlas.worker_result.get("reason") == reason


def test_freshness_skip_is_journaled_skipped(pipeline):
    po, project, j, _ = pipeline
    executed: list[str] = []

    def skip_audit(pid, stage, inc, pfl=None):
        return (True, "test-freshness") if stage.value == "audit" else (False, "")

    fin = _run_finalize(po, project, executed, freshness=skip_audit)

    assert fin["phase"] == "completed"
    assert "audit" not in executed
    assert fin["stage_results"]["audit"] == "skipped"
    assert _journal_entry(po, project, j).stage_results["audit"] == "skipped"


def test_disabled_stage_is_journaled_skipped(pipeline):
    po, project, j, _ = pipeline
    project.config = {"disabled_stages": ["rules"]}
    executed: list[str] = []
    fin = _run_finalize(po, project, executed)

    assert fin["phase"] == "completed"
    assert "rules" not in executed
    assert fin["stage_results"]["rules"] == "skipped"
    assert _journal_entry(po, project, j).stage_results["rules"] == "skipped"
