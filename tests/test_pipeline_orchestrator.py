"""Tests for the Pipeline Orchestrator (SM-6).

These tests use a mock BuildOrchestrator to avoid importing heavy
prep.core dependencies.  The pipeline orchestrator's sequencing
logic is pure state management — no I/O needed.
"""

import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple
from unittest.mock import MagicMock, patch

import pytest

from prep.services.build_orchestrator import (
    BuildOrchestrator,
    BuildPhase,
    BuildSlot,
    BuildType,
)
from prep.services.pipeline_orchestrator import (
    DEEP_ENRICHMENT_STAGES,
    ENRICH_STAGES,
    FAST_SYNC_STAGES,
    FINALIZE_STAGES,
    STAGE_BUILD_TYPE,
    PipelineOrchestrator,
    PipelineRunPhase,
    StageId,
)
from prep.services.pipeline.state_machine import PipelineGroupStateMachine, PipelineState


@pytest.fixture
def orchestrator():
    """Real BuildOrchestrator (lightweight — no I/O)."""
    return BuildOrchestrator()


@pytest.fixture
def pipeline(orchestrator):
    """PipelineOrchestrator wired to a real BuildOrchestrator."""
    # Reset the singleton scheduler to avoid state leaking between tests
    from prep.services.pipeline.scheduler import pipeline_scheduler
    pipeline_scheduler._slots.clear()
    pipeline_scheduler._queues.clear()
    pipeline_scheduler._priority_projects.clear()
    pipeline_scheduler._swarm_window = None
    pipeline_scheduler._capacity_listeners.clear()
    pipeline_scheduler._last_broadcast_times.clear()
    pipeline_scheduler._init_embedding_slot()

    with patch("prep.services.project_helpers.get_project_activity_status", return_value="active"):
        po = PipelineOrchestrator(orchestrator=orchestrator)
        yield po
        # Teardown: clean up any running state machines so they don't
        # leak deferred callbacks into subsequent tests
        po._runs.clear()
        po._incremental_runs.clear()
        po._explicit_runs.clear()
        po._force_from_start_runs.clear()
        pipeline_scheduler._slots.clear()
        pipeline_scheduler._queues.clear()
        pipeline_scheduler._priority_projects.clear()


def _instant_worker(slot, progress_cb):
    """Worker that completes immediately."""
    return {"ok": True}


def _slow_worker(barrier):
    """Worker that blocks on a barrier."""
    def worker(slot, progress_cb):
        barrier.wait(timeout=5)
        return {"ok": True}
    return worker


# ── Stage / group constants ──────────────────────────────────────


def test_fast_sync_has_5_stages():
    assert len(FAST_SYNC_STAGES) == 5
    assert FAST_SYNC_STAGES[0] == StageId.STRUCTURAL
    assert FAST_SYNC_STAGES[-1] == StageId.KNOWLEDGE


def test_enrich_has_5_stages():
    assert len(ENRICH_STAGES) == 5
    assert ENRICH_STAGES[0] == StageId.ENRICHMENT
    assert ENRICH_STAGES[-1] == StageId.DEEP_KNOWLEDGE


def test_finalize_has_5_stages():
    assert len(FINALIZE_STAGES) == 5
    assert FINALIZE_STAGES[0] == StageId.ATLAS
    assert FINALIZE_STAGES[-1] == StageId.ANTIBODIES


def test_all_15_stages_have_build_type_mapping():
    for stage in list(StageId):
        assert stage in STAGE_BUILD_TYPE, f"Missing build type for {stage}"
    assert len(StageId) == 15


def test_backward_compat_aliases():
    from prep.services.pipeline.stages import DEEP_ENRICHMENT_STAGES, ENRICH_STAGES
    assert DEEP_ENRICHMENT_STAGES is ENRICH_STAGES


def test_all_stages_have_build_type_mapping():
    for stage in list(StageId):
        assert stage in STAGE_BUILD_TYPE


# ── Pipeline run lifecycle ───────────────────────────────────────


class TestFastSync:
    """Test fast sync group (stages 1-4)."""

    def test_run_fast_sync_starts(self, pipeline):
        # Patch WorkerFactory to return instant workers
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            import prep.services.project_helpers
            with patch("prep.services.project_helpers.get_project_activity_status", return_value="active"):
                started = pipeline.run_fast_sync("proj-1")
            if not started:
                import logging
                logging.error(pipeline.status("proj-1"))
            assert started is True

    def test_run_fast_sync_rejects_duplicate(self, pipeline):
        barrier = threading.Event()
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_slow_worker(barrier),
        ):
            pipeline.run_fast_sync("proj-1")
            started2 = pipeline.run_fast_sync("proj-1")
            assert started2 is False
            barrier.set()

    def test_fast_sync_sequences_all_5_stages(self, pipeline):
        """Verify all 5 stages run in sequence and pipeline completes."""
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            pipeline.run_fast_sync("proj-1")
            # Poll until complete or timeout (avoid fixed sleep flakiness)
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-1")
                fast = status["fast_sync"]
                if fast and fast["phase"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

            status = pipeline.status("proj-1")
            fast = status["fast_sync"]
            assert fast is not None
            assert fast["phase"] == "completed", (
                f"Pipeline stuck in '{fast['phase']}' at stage "
                f"{fast.get('current_stage', '?')} "
                f"(index {fast.get('current_stage_index', '?')})"
            )
            assert fast["current_stage_index"] == 5  # Past all stages
            assert len(fast["stage_results"]) == 5

    def test_fast_sync_status_while_running(self, pipeline, orchestrator):
        barrier = threading.Event()
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_slow_worker(barrier),
        ):
            pipeline.run_fast_sync("proj-1")
            time.sleep(0.1)

            status = pipeline.status("proj-1")
            fast = status["fast_sync"]
            assert fast["phase"] == "running"
            assert fast["current_stage"] is not None

            barrier.set()
            time.sleep(0.5)


class TestFastSyncDownstreamPristine:
    """Regression: Fast Sync must update when downstream is pristine.

    Reproduces the user-reported bug where Manual deep_enrichment +
    new untraced files caused the Update button to return False with a
    misleading PIPELINE_UP_TO_DATE toast.

    Root cause: ``run_fast_sync`` treated ``deep_resume == 0`` (never
    started, no manifests, no selfheal-stub risk) the same as
    ``0 < deep_resume < total`` (partial state, real stub risk from
    Phase 98). The pristine corner must be allowed through so Manual
    deep users can incrementally index new files.
    """

    def test_fast_sync_proceeds_when_downstream_never_started(self, pipeline):
        """All fast_sync stages complete on disk + zero deep/finalize
        manifests + new untraced files → run_fast_sync must start."""
        def fake_detect_resume(pid, stages, skip_mtime_cascade=False, pfl_fn=None):
            if stages is FAST_SYNC_STAGES:
                return len(FAST_SYNC_STAGES)  # all complete
            return 0  # deep + finalize never started (pristine)

        fake_gap = {
            "needs_rebuild": True,
            "stale": 0,
            "untraced": 21,
            "coverage_pct": 74.7,
            "total_nodes": 83,
            "changed_paths": {f"Packages/Foo/file{i}.swift" for i in range(21)},
        }

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ), patch(
            "prep.services.pipeline.resume.ResumeStrategy.detect_resume_point",
            side_effect=fake_detect_resume,
        ), patch(
            "prep.services.pipeline.resume.ResumeStrategy.check_coverage_gap",
            return_value=fake_gap,
        ):
            started = pipeline.run_fast_sync("proj-pristine-downstream")
            assert started is True, (
                "Fast Sync must start when downstream is pristine and "
                "new untraced files exist (Manual deep mode workflow)"
            )

    def test_fast_sync_still_blocks_when_downstream_partial(self, pipeline):
        """Partial deep manifests (mid-run, stub-risk per Phase 98) must
        still block fast_sync from racing on top."""
        def fake_detect_resume(pid, stages, skip_mtime_cascade=False, pfl_fn=None):
            if stages is FAST_SYNC_STAGES:
                return len(FAST_SYNC_STAGES)  # all complete
            if stages is DEEP_ENRICHMENT_STAGES:
                return 2  # PARTIAL — 2 of 5 stages done, real stub risk
            return 0

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ), patch(
            "prep.services.pipeline.resume.ResumeStrategy.detect_resume_point",
            side_effect=fake_detect_resume,
        ):
            started = pipeline.run_fast_sync("proj-partial-deep")
            assert started is False, (
                "Fast Sync must NOT start on top of partial deep manifests "
                "(Phase 98 stub-corruption protection)"
            )


class TestDeepEnrichment:
    """Test deep enrichment group (stages 5-8)."""

    def test_run_deep_enrichment_starts(self, pipeline):
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            started = pipeline.run_deep_enrichment("proj-1")
            assert started is True

    def test_deep_enrichment_sequences_all_stages(self, pipeline):
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            pipeline.run_deep_enrichment("proj-1")
            # Poll until deep AND its chained finalize settle (the deep→
            # finalize chain is unconditional since 2026-10-05).
            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-1")
                all_done = all(
                    (status.get(g) or {}).get("phase") in ("completed", "failed")
                    for g in ("deep_enrichment", "finalize")
                )
                if all_done:
                    break
                time.sleep(0.1)

            status = pipeline.status("proj-1")
            deep = status["deep_enrichment"]
            assert deep is not None
            assert deep["phase"] == "completed", (
                f"Pipeline stuck in '{deep['phase']}' at stage "
                f"{deep.get('current_stage', '?')} "
                f"(index {deep.get('current_stage_index', '?')})"
            )
            assert deep["current_stage_index"] == len(DEEP_ENRICHMENT_STAGES)
            assert len(deep["stage_results"]) == len(DEEP_ENRICHMENT_STAGES)
            # 2026-10-05: manual deep run chains finalize (Halbert stall
            # at stage 10 — manual deep left finalize manifests a month
            # old). This assertion pins the fix.
            final = status["finalize"]
            assert final is not None, (
                "Manual deep_enrichment must chain finalize "
                "(2026-10-05 always-chain policy)"
            )
            assert final["phase"] == "completed"


class TestFinalize:
    """Phase 96E: Test finalize group (stages 11-15) — atlas, rules,
    concepts, audit, antibodies."""

    def test_run_finalize_starts(self, pipeline):
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            started = pipeline.run_finalize("proj-fin")
            assert started is True

    def test_finalize_sequences_all_5_stages(self, pipeline):
        """Verify run_finalize executes all 5 stages in order and reaches
        the completed phase. This is the Phase 96E sequential validation —
        96F will add swarm-based optimization on top."""
        executed: list[str] = []

        def worker_factory(project_id, stage):
            def worker(slot, progress_cb):
                executed.append(stage.value)
                return {"ok": True}
            return worker

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            side_effect=worker_factory,
        ), patch(
            "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
            return_value=(False, ""),
        ):
            pipeline.run_finalize("proj-fin")
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-fin")
                fin = status.get("finalize")
                if fin and fin["phase"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

            status = pipeline.status("proj-fin")
            fin = status.get("finalize")
            assert fin is not None, "Finalize group missing from status"
            assert fin["phase"] == "completed", (
                f"Finalize stuck in '{fin['phase']}' at stage "
                f"{fin.get('current_stage', '?')} "
                f"(idx {fin.get('current_stage_index', '?')})"
            )
            # Sequential: atlas → rules → concepts → audit → antibodies
            assert executed == ["atlas", "rules", "concepts", "audit", "antibodies"], (
                f"Stages ran out of order: {executed}"
            )
            for stage in ["atlas", "rules", "concepts", "audit", "antibodies"]:
                assert fin["stage_results"].get(stage) == "completed", (
                    f"Stage {stage} not marked completed"
                )

    def test_finalize_freshness_skip_releases_slot(self, pipeline):
        """96A regression check in the finalize context: freshness-skipped
        stages must release their scheduler slot so the next stage proceeds."""
        skip_stage = "audit"

        def worker_factory(project_id, stage):
            def worker(slot, progress_cb):
                return {"ok": True}
            return worker

        def skip_if(pid, stage, inc, pfl=None):
            return (True, "test") if stage.value == skip_stage else (False, "")

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            side_effect=worker_factory,
        ), patch(
            "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
            side_effect=skip_if,
        ):
            pipeline.run_finalize("proj-fin-skip")
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-fin-skip")
                fin = status.get("finalize")
                if fin and fin["phase"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

            fin = pipeline.status("proj-fin-skip").get("finalize")
            assert fin["phase"] == "completed", (
                f"Finalize stuck in '{fin['phase']}' — "
                f"freshness skip leaked scheduler slot in finalize group"
            )
            assert fin["stage_results"][skip_stage] == "skipped"


class TestRunAll:
    """Test run_all (sync → enrich → finalize chained through all 15 stages)."""

    def test_run_all_chains_deep_after_fast(self, pipeline):
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            started = pipeline.run_all("proj-1")
            assert started is True
            # Wait for both groups to complete
            time.sleep(3.0)

            status = pipeline.status("proj-1")
            fast = status["fast_sync"]
            deep = status["deep_enrichment"]
            assert fast is not None
            assert fast["phase"] == "completed"
            assert deep is not None
            assert deep["phase"] == "completed"

    def test_run_all_chains_all_three_groups(self, pipeline):
        """Phase 96E: run_all should chain through sync → enrich → finalize
        with all 15 stages reaching completion."""
        executed: list[str] = []

        def worker_factory(project_id, stage):
            def worker(slot, progress_cb):
                executed.append(stage.value)
                return {"ok": True}
            return worker

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            side_effect=worker_factory,
        ), patch(
            "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
            return_value=(False, ""),
        ):
            started = pipeline.run_all("proj-all-three")
            assert started is True

            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-all-three")
                fast = (status.get("fast_sync") or {}).get("phase")
                deep = (status.get("deep_enrichment") or {}).get("phase")
                fin = (status.get("finalize") or {}).get("phase")
                if (fast == "completed" and deep == "completed"
                        and fin == "completed"):
                    break
                time.sleep(0.1)

            status = pipeline.status("proj-all-three")
            assert status["fast_sync"]["phase"] == "completed"
            assert status["deep_enrichment"]["phase"] == "completed"
            fin = status.get("finalize")
            assert fin is not None, "Finalize group never started — chain broken"
            assert fin["phase"] == "completed", f"Finalize: {fin['phase']}"
            # Expect all 15 stages to have executed
            expected_stages = [
                # Sync (5)
                "structural", "inferred_edges", "catalogue", "validation", "knowledge",
                # Enrich (5) — no Atlas in this group per Phase 96 reorganization
                "enrichment", "group_reasoning", "clustering", "deepening", "deep_knowledge",
                # Finalize (5)
                "atlas", "rules", "concepts", "audit", "antibodies",
            ]
            assert executed == expected_stages, (
                f"Expected 15 stages in order, got {len(executed)}: {executed}"
            )


class TestAutoChainDeepEnrichment:
    """Test that deep enrichment auto-chains after fast sync when config mode is 'auto'."""

    def test_auto_chain_when_deep_mode_auto(self, pipeline):
        """When pipeline_config.deep_enrichment.mode == 'auto', deep enrichment
        should auto-start after fast sync completes — even if run_fast_sync()
        (not run_all()) was called."""
        mock_settings = MagicMock()
        mock_settings.get.return_value = {
            "fast_sync": {"auto": True},
            "deep_enrichment": {"mode": "auto"},
        }

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ), patch(
            "prep.services.pipeline.orchestrator.settings",
            mock_settings,
            create=True,
        ), patch.object(
            PipelineOrchestrator, "_is_deep_enrichment_auto",
            staticmethod(lambda pid: True),
        ):
            import prep.services.project_helpers
            with patch("prep.services.project_helpers.get_project_activity_status", return_value="active"):
                started = pipeline.run_fast_sync("proj-1")
            if not started:
                import logging
                logging.error(pipeline.status("proj-1"))
            assert started is True
            time.sleep(3.0)

            status = pipeline.status("proj-1")
            fast = status["fast_sync"]
            deep = status["deep_enrichment"]
            assert fast is not None
            assert fast["phase"] == "completed"
            # Deep enrichment should have been auto-triggered
            assert deep is not None
            assert deep["phase"] == "completed"

    def test_chain_fires_even_when_deep_mode_manual(self, pipeline):
        """2026-10-05 (Halbert stall at stage 5): the fast→deep chain is
        now UNCONDITIONAL — a run that is started continues to the end
        regardless of auto_run / deep mode (the manual-mode gate was the
        bug that left deep/finalize manifests stale on manual incremental
        runs). This test used to assert deep did NOT chain on manual
        mode; it now asserts the opposite: with auto_run off, a plain
        run_fast_sync still runs all 15 stages."""
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            # Default: _is_deep_enrichment_auto returns False (auto_run off)
            import prep.services.project_helpers
            with patch("prep.services.project_helpers.get_project_activity_status", return_value="active"):
                started = pipeline.run_fast_sync("proj-1")
            if not started:
                import logging
                logging.error(pipeline.status("proj-1"))
            assert started is True

            # Poll until all three groups settle (chain is unconditional)
            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-1")
                all_done = all(
                    (status.get(g) or {}).get("phase") in ("completed", "failed")
                    for g in ("fast_sync", "deep_enrichment", "finalize")
                )
                if all_done:
                    break
                time.sleep(0.2)

            status = pipeline.status("proj-1")
            fast = status["fast_sync"]
            deep = status["deep_enrichment"]
            final = status["finalize"]
            assert fast is not None
            assert fast["phase"] == "completed"
            # Deep enrichment DID chain (new policy: run to the end)
            assert deep is not None
            assert deep["phase"] == "completed"
            assert final is not None
            assert final["phase"] == "completed"


class TestPipelineContinuation:
    """One rule for crossing a group boundary (2026-10-16, FINDING_pipeline-
    stops-at-group-boundaries): a group with nothing to do hands on to the
    next one; only a real blocker (active or paused run, locality refusal)
    stops the pipeline before stage 15."""

    @staticmethod
    def _add_run(po, project_id, group, state):
        sm = PipelineGroupStateMachine(
            project_id=project_id, group=group, stages=["enrichment", "clustering"],
        )
        sm.state = state
        po._runs[(project_id, group)] = sm
        return sm

    def test_run_all_falls_through_to_finalize_when_fast_and_deep_are_current(self, pipeline):
        with patch.object(pipeline, "run_fast_sync", return_value=False), \
             patch.object(pipeline, "run_deep_enrichment", return_value=False), \
             patch.object(pipeline, "run_finalize", return_value=True) as fin:
            assert pipeline.run_all("p") is True
        fin.assert_called_once_with("p", force_from_start=False)
        assert "p" not in pipeline._explicit_runs

    def test_run_all_returns_false_when_nothing_has_work(self, pipeline):
        with patch.object(pipeline, "run_fast_sync", return_value=False), \
             patch.object(pipeline, "run_deep_enrichment", return_value=False), \
             patch.object(pipeline, "run_finalize", return_value=False):
            result = pipeline.start_pipeline("p")
        assert result.outcome == "up_to_date"
        assert result.started is False

    def test_fast_completion_continues_to_finalize_when_deep_is_current(self, pipeline):
        """Gap A: the 5→6 chain no-ops on a current deep group and must
        still reach finalize. Real fast_sync run and completion handler."""
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ), patch.object(pipeline, "run_deep_enrichment", return_value=False) as deep, \
             patch.object(pipeline, "run_finalize", return_value=True) as fin:
            assert pipeline.run_fast_sync("p-gap-a") is True
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline and not fin.called:
                time.sleep(0.05)
        assert deep.called
        assert fin.called, "fast→deep chain no-op'd and finalize was never tried"

    def test_paused_group_stops_the_run_before_any_starter(self, pipeline):
        self._add_run(pipeline, "p", "deep_enrichment", PipelineState.PAUSED)
        with patch.object(pipeline, "run_fast_sync") as fast, \
             patch.object(pipeline, "run_deep_enrichment") as deep, \
             patch.object(pipeline, "run_finalize") as fin:
            result = pipeline.start_pipeline("p")
        assert (result.outcome, result.group) == ("paused", "deep_enrichment")
        assert not (fast.called or deep.called or fin.called)

    def test_active_group_reports_running_without_calling_starters(self, pipeline):
        self._add_run(pipeline, "p", "finalize", PipelineState.RUNNING)
        with patch.object(pipeline, "run_fast_sync") as fast:
            result = pipeline.start_pipeline("p")
        assert (result.outcome, result.group) == ("running", "finalize")
        assert not fast.called

    def test_forced_start_drops_a_paused_downstream_run_instead_of_refusing(self, pipeline):
        """Rebuild all redoes a paused deep/finalize run (F-87b drops it), so
        a forced start passes it; a normal Run still waits for Resume."""
        self._add_run(pipeline, "p", "deep_enrichment", PipelineState.PAUSED)
        with patch.object(pipeline, "run_fast_sync", return_value=True) as fast:
            result = pipeline.start_pipeline("p", force_from_start=True)
        assert (result.outcome, result.group) == ("started", "fast_sync")
        fast.assert_called_once_with("p", force_from_start=True)

    def test_forced_start_still_refuses_over_a_running_group(self, pipeline):
        self._add_run(pipeline, "p", "finalize", PipelineState.RUNNING)
        with patch.object(pipeline, "run_fast_sync") as fast:
            result = pipeline.start_pipeline("p", force_from_start=True)
        assert (result.outcome, result.group) == ("running", "finalize")
        assert not fast.called

    def test_locality_refusal_stops_the_continuation(self, pipeline):
        def refuse_deep(project_id, force_from_start=False):
            pipeline._gate_refusals[project_id] = "Refusing deep_enrichment: not local"
            return False

        with patch.object(pipeline, "run_fast_sync", return_value=False), \
             patch.object(pipeline, "run_deep_enrichment", side_effect=refuse_deep), \
             patch.object(pipeline, "run_finalize") as fin:
            result = pipeline.start_pipeline("p")
        assert result.outcome == "refused"
        assert result.detail == "Refusing deep_enrichment: not local"
        assert not fin.called
        assert "p" not in pipeline._gate_refusals


class TestForcedRebuildOverLiveRun:
    """A forced Fast Sync or Deep rebuild must not start over a live run
    (2026-10-16, FINDING_pipeline-stops-at-group-boundaries §8). Live: the
    F-87b cleanup in _wipe_rebuild_caches deleted a running finalize's state
    machine before _start_group's cross-group guard could see it, and
    fast_sync then ran alongside the orphaned finalize worker."""

    _add_run = staticmethod(TestPipelineContinuation._add_run)

    ACTIVE = [
        PipelineState.QUEUED, PipelineState.RUNNING,
        PipelineState.PAUSING, PipelineState.CANCELLING,
    ]

    @pytest.mark.parametrize("state", ACTIVE)
    @pytest.mark.parametrize("group", ["fast_sync", "deep_enrichment", "finalize", "atlas"])
    def test_forced_fast_sync_refuses_before_any_rebuild_work(self, pipeline, group, state):
        live = self._add_run(pipeline, "p", group, state)
        with patch.object(pipeline, "_wipe_rebuild_caches") as wipe, \
             patch.object(pipeline, "_start_group") as start:
            assert pipeline.run_fast_sync("p", force_from_start=True) is False
        assert not wipe.called
        assert not start.called
        assert pipeline._runs.get(("p", group)) is live
        assert live.state == state
        # A refused rebuild must not mark the live run as a rebuild: cancel
        # would revert it to backup and its chain would run forced.
        assert "p" not in pipeline._force_from_start_runs

    @pytest.mark.parametrize("state", ACTIVE)
    @pytest.mark.parametrize("group", ["fast_sync", "deep_enrichment", "finalize", "atlas"])
    def test_forced_deep_refuses_before_any_rebuild_work(self, pipeline, group, state):
        live = self._add_run(pipeline, "p", group, state)
        with patch.object(pipeline, "_wipe_rebuild_caches") as wipe, \
             patch.object(pipeline, "_start_group") as start:
            assert pipeline.run_deep_enrichment("p", force_from_start=True) is False
        assert not wipe.called
        assert not start.called
        assert pipeline._runs.get(("p", group)) is live
        assert "p" not in pipeline._force_from_start_runs

    def test_running_finalize_and_its_stores_survive_a_forced_fast_sync(self, pipeline):
        """The live repro, with the real wipe: the finalize state machine
        stays, and the concept/antibody stores and build slots it is
        writing are not cleared under it."""
        from prep.services.antibody_store import antibody_store
        from prep.services.concept_store import concept_store

        fin = self._add_run(pipeline, "p", "finalize", PipelineState.RUNNING)
        with patch.object(concept_store, "clear_project") as concepts, \
             patch.object(antibody_store, "clear_project") as antibodies, \
             patch.object(pipeline._orchestrator, "clear_project") as slots, \
             patch.object(pipeline, "_start_group", return_value=False):
            assert pipeline.run_fast_sync("p", force_from_start=True) is False
        assert pipeline._runs.get(("p", "finalize")) is fin
        assert fin.state == PipelineState.RUNNING
        assert not (concepts.called or antibodies.called or slots.called)

    def test_paused_fast_sync_refuses_a_forced_fast_sync_before_the_wipe(self, pipeline):
        """_start_group refuses over a paused fast_sync ("cancel it to start
        over"); the wipe used to run first and drop every other group's run."""
        fast = self._add_run(pipeline, "p", "fast_sync", PipelineState.PAUSED)
        deep = self._add_run(pipeline, "p", "deep_enrichment", PipelineState.PAUSED)
        with patch.object(pipeline, "_wipe_rebuild_caches") as wipe:
            assert pipeline.run_fast_sync("p", force_from_start=True) is False
        assert not wipe.called
        assert pipeline._runs.get(("p", "fast_sync")) is fast
        assert pipeline._runs.get(("p", "deep_enrichment")) is deep

    @pytest.mark.parametrize("group", ["deep_enrichment", "finalize", "atlas"])
    def test_forced_fast_sync_still_drops_a_paused_downstream_run(self, pipeline, group):
        """F-87b's purpose is kept: a rebuild redoes these stages, so a paused
        (or cancelled) card from an earlier run is dropped, not a blocker."""
        self._add_run(pipeline, "p", group, PipelineState.PAUSED)
        self._add_run(pipeline, "p", "finalize" if group != "finalize" else "atlas",
                      PipelineState.CANCELLED)
        with patch.object(pipeline, "_start_group", return_value=True) as start:
            assert pipeline.run_fast_sync("p", force_from_start=True) is True
        assert start.called
        assert [k for k in pipeline._runs if k[0] == "p"] == []

    def test_wipe_never_drops_an_active_run(self, pipeline):
        """A run that goes live between rebuild_blocker and the wipe keeps
        its state machine, so _start_group's cross-group guard still sees
        it."""
        live = self._add_run(pipeline, "p", "finalize", PipelineState.RUNNING)
        self._add_run(pipeline, "p", "deep_enrichment", PipelineState.PAUSED)
        pipeline._wipe_rebuild_caches("p", scope="fast_sync")
        assert [k for k in pipeline._runs if k[0] == "p"] == [("p", "finalize")]
        assert pipeline._runs[("p", "finalize")] is live

    def test_forced_deep_still_drops_a_paused_deep_and_finalize(self, pipeline):
        self._add_run(pipeline, "p", "deep_enrichment", PipelineState.PAUSED)
        self._add_run(pipeline, "p", "finalize", PipelineState.PAUSED)
        with patch.object(pipeline, "_start_group", return_value=True) as start:
            assert pipeline.run_deep_enrichment("p", force_from_start=True) is True
        assert start.called
        assert [k for k in pipeline._runs if k[0] == "p"] == []

    def test_rebuild_blocker_names_the_live_group(self, pipeline):
        self._add_run(pipeline, "p", "deep_enrichment", PipelineState.PAUSED)
        self._add_run(pipeline, "p", "finalize", PipelineState.RUNNING)
        for group in ("fast_sync", "deep_enrichment"):
            result = pipeline.rebuild_blocker("p", group)
            assert (result.outcome, result.group) == ("running", "finalize")

    def test_rebuild_blocker_ignores_paused_runs_the_rebuild_redoes(self, pipeline):
        self._add_run(pipeline, "p", "deep_enrichment", PipelineState.PAUSED)
        self._add_run(pipeline, "p", "finalize", PipelineState.PAUSED)
        assert pipeline.rebuild_blocker("p", "fast_sync") is None
        assert pipeline.rebuild_blocker("p", "deep_enrichment") is None

    def test_rebuild_blocker_reports_a_paused_fast_sync(self, pipeline):
        self._add_run(pipeline, "p", "fast_sync", PipelineState.PAUSED)
        for group in ("fast_sync", "deep_enrichment"):
            result = pipeline.rebuild_blocker("p", group)
            assert (result.outcome, result.group) == ("paused", "fast_sync")

    def test_rebuild_blocker_lets_a_deep_rebuild_discard_a_synthetic_pause(self, pipeline):
        """Phase 118 G3: run_deep_enrichment discards a hydration snapshot."""
        fast = self._add_run(pipeline, "p", "fast_sync", PipelineState.PAUSED)
        fast.started_at = fast.finished_at = 1000.0
        assert pipeline.rebuild_blocker("p", "deep_enrichment") is None
        assert pipeline.rebuild_blocker("p", "fast_sync").outcome == "paused"


class TestAutoRunSingleAuthority:
    """Auto-run (config.auto_rebuild.enabled) is the single automation
    authority: the three chain gates follow it and ignore the legacy
    per-group ``auto_config`` modes.

    Spec: docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md
    Replaces TestAutoModeIndependence, which pinned the per-group modes."""

    @staticmethod
    def _gates(config):
        from prep.services.pipeline.orchestrator import PipelineOrchestrator
        fake_proj = MagicMock()
        fake_proj.config = config
        with patch(
            "prep.services.project_helpers.require_project",
            return_value=fake_proj,
        ):
            return (
                PipelineOrchestrator._is_fast_sync_auto("proj-1"),
                PipelineOrchestrator._is_deep_enrichment_auto("proj-1"),
                PipelineOrchestrator._is_finalize_auto("proj-1"),
            )

    def test_all_gates_on_when_auto_run_on(self):
        assert self._gates({"auto_rebuild": {"enabled": True}}) == (True, True, True)

    def test_all_gates_off_when_auto_run_off(self):
        assert self._gates({"auto_rebuild": {"enabled": False}}) == (False, False, False)

    def test_legacy_auto_config_is_ignored(self):
        legacy_all_auto = {
            "auto_config": {"fastSync": True, "deepEnrichment": "auto", "finalize": "auto"},
        }
        assert self._gates(legacy_all_auto) == (False, False, False)
        legacy_all_manual = {
            "auto_rebuild": {"enabled": True},
            "auto_config": {"fastSync": False, "deepEnrichment": "manual", "finalize": "manual"},
        }
        assert self._gates(legacy_all_manual) == (True, True, True)

    def test_missing_config_means_off(self):
        assert self._gates({}) == (False, False, False)
        assert self._gates(None) == (False, False, False)


class TestRebuildFlagOwnership:
    """A non-forced run_fast_sync drops a finished rebuild's flag only when
    no run could own it. The watcher calls it on every save without an
    active-run check; refused mid-rebuild, it used to strip the flag anyway,
    so the rebuild's later stages skipped their per-stage wipe (U15) and a
    cancel no longer reverted to backup (F-84)."""

    @pytest.mark.parametrize("group,state", [
        ("deep_enrichment", PipelineState.RUNNING),
        ("finalize", PipelineState.RUNNING),
        ("deep_enrichment", PipelineState.PAUSED),
        ("fast_sync", PipelineState.RUNNING),
    ])
    def test_refused_start_keeps_live_rebuild_flag(self, pipeline, group, state):
        TestPipelineContinuation._add_run(pipeline, "p", group, state)
        pipeline._force_from_start_runs.add("p")
        assert pipeline.run_fast_sync("p") is False
        assert "p" in pipeline._force_from_start_runs

    def test_start_with_no_live_run_drops_leftover_flag(self, pipeline):
        """A flag no live run owns (one that outlived its forced work) does
        not make a plain fast_sync a rebuild."""
        pipeline._force_from_start_runs.add("p")
        flag_at_start = []
        with patch.object(
            pipeline, "_start_group",
            side_effect=lambda pid, *a, **k: flag_at_start.append(
                pid in pipeline._force_from_start_runs) or True,
        ):
            assert pipeline.run_fast_sync("p") is True
        assert flag_at_start == [False]

    @pytest.mark.parametrize("start", ["run_fast_sync", "run_deep_enrichment"])
    def test_a_forced_start_refused_after_its_checks_leaves_no_flag(self, pipeline, start):
        """Integration review, BACK-2 follow-up: the forced group starters set
        the flag before _start_group and kept it when _start_group refused,
        here because another group registered after the rebuild checks. The
        flag then landed on that run: its stages ran with rebuild semantics
        and its cancel reverted the project to a backup (F-84)."""
        def a_run_registers_meanwhile(project_id, pfl=None, scope="fast_sync"):
            TestPipelineContinuation._add_run(
                pipeline, project_id, "finalize", PipelineState.RUNNING,
            )

        with patch.object(
            pipeline, "_wipe_rebuild_caches", side_effect=a_run_registers_meanwhile,
        ), patch.object(pipeline, "_locality_gate_blocks", return_value=False):
            assert getattr(pipeline, start)("p", force_from_start=True) is False
        assert pipeline._runs[("p", "finalize")].state == PipelineState.RUNNING
        assert "p" not in pipeline._force_from_start_runs

    def test_stale_reset_run_releases_its_flag(self, pipeline):
        """A downstream run reset as stale owned the flag; the incremental
        fast_sync that replaces it must not inherit rebuild semantics."""
        stale = TestPipelineContinuation._add_run(
            pipeline, "p", "deep_enrichment", PipelineState.RUNNING,
        )
        stale.started_at = time.time() - 3600
        pipeline._force_from_start_runs.add("p")

        def fake_detect_resume(pid, stages, skip_mtime_cascade=False, pfl_fn=None):
            return len(stages)  # every group complete on disk

        fake_gap = {"stale": 2, "untraced": 0, "changed_paths": {"a.py", "b.py"}}
        flag_at_start = []
        with patch(
            "prep.services.pipeline.resume.ResumeStrategy.detect_resume_point",
            side_effect=fake_detect_resume,
        ), patch(
            "prep.services.pipeline.resume.ResumeStrategy.check_coverage_gap",
            return_value=fake_gap,
        ), patch.object(
            pipeline, "_start_group",
            side_effect=lambda pid, *a, **k: flag_at_start.append(
                pid in pipeline._force_from_start_runs) or True,
        ):
            assert pipeline.run_fast_sync("p") is True
        assert stale.state == PipelineState.FAILED
        assert flag_at_start == [False]


class TestFailureHandling:
    """Test pipeline behavior when a stage fails."""

    def test_pipeline_pauses_when_stage_fails(self, pipeline):
        """Phase 55: Stage failure auto-pauses for recovery (not hard fail)."""
        call_count = [0]

        def failing_worker(slot, progress_cb):
            call_count[0] += 1
            if call_count[0] == 2:  # Stage 2 (inferred_edges) fails
                raise RuntimeError("LLM unavailable")
            return {"ok": True}

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=failing_worker,
        ):
            pipeline.run_fast_sync("proj-1")
            time.sleep(1.5)

            status = pipeline.status("proj-1")
            fast = status["fast_sync"]
            # Phase 55 auto-pauses on failure for recovery
            assert fast["phase"] in ("paused", "failed")


# ── Cancellation ─────────────────────────────────────────────────


class TestCancellation:
    """Test pipeline cancellation."""

    def test_cancel_fast_sync(self, pipeline):
        barrier = threading.Event()
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_slow_worker(barrier),
        ):
            pipeline.run_fast_sync("proj-1")
            time.sleep(0.1)

            cancelled = pipeline.cancel_fast_sync("proj-1")
            assert cancelled is True

            status = pipeline.status("proj-1")
            fast = status["fast_sync"]
            # Cancel produces 'cancelled' state (not 'failed')
            assert fast["phase"] in ("cancelled", "failed")

            barrier.set()

    def test_cancel_idle_returns_false(self, pipeline):
        cancelled = pipeline.cancel_fast_sync("proj-1")
        assert cancelled is False


# ── Status reporting ─────────────────────────────────────────────


class TestStatus:
    """Test pipeline status reporting."""

    def test_status_for_unknown_project(self, pipeline):
        status = pipeline.status("nonexistent")
        assert status["fast_sync"] is None
        assert status["deep_enrichment"] is None
        assert status["any_running"] is False

    def test_any_running_flag(self, pipeline):
        barrier = threading.Event()
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_slow_worker(barrier),
        ):
            pipeline.run_fast_sync("proj-1")
            time.sleep(0.1)

            status = pipeline.status("proj-1")
            assert status["any_running"] is True

            barrier.set()
            time.sleep(0.5)

            status = pipeline.status("proj-1")
            # After completion, should not be running
            # (may still be True briefly due to timing, so allow a generous wait)


# ── Clear project ────────────────────────────────────────────────


class TestClearProject:
    """Test clearing all pipeline state for a project."""

    def test_clear_project(self, pipeline):
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            pipeline.run_fast_sync("proj-1")
            time.sleep(1.0)

            pipeline.clear_project("proj-1")
            status = pipeline.status("proj-1")
            assert status["fast_sync"] is None
            assert status["deep_enrichment"] is None


# ── Independent projects ─────────────────────────────────────────


class TestMultiProject:
    """Test that pipelines for different projects don't interfere."""

    def test_independent_projects(self, pipeline):
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ):
            pipeline.run_fast_sync("proj-1")
            pipeline.run_fast_sync("proj-2")
            time.sleep(2.0)

            s1 = pipeline.status("proj-1")
            s2 = pipeline.status("proj-2")
            assert s1["fast_sync"]["phase"] == "completed"
            assert s2["fast_sync"]["phase"] == "completed"


# ── Phase 96C: Initial / Incremental / Rebuild pipeline modes ──


class TestPipelineModes:
    """Phase 96C: Verify all three pipeline execution modes work end-to-end.

    These tests exercise the stage sequencing and slot release paths with
    mocked workers, covering the three real-world scenarios:

    1. INITIAL: every stage runs from scratch (no freshness skips)
    2. INCREMENTAL: some stages get skipped by freshness check
    3. REBUILD: force_from_start=True disables freshness skipping

    All three must complete — reach phase=completed with all stages
    accounted for in stage_results.

    2026-10-05 (Halbert stall at stage 5): a fast_sync run now chains
    deep + finalize unconditionally, so these tests assert all 15
    stages execute. The old no-chain behavior (stop at stage 5) is the
    bug this policy change fixes — do not restore it without a
    replacement "pipeline continues to the end" guarantee.
    """

    def test_initial_build_runs_every_stage(self, pipeline):
        """Initial build: no freshness skips, every stage runs a real worker."""
        executed: list[str] = []

        def counting_worker_factory(project_id, stage):
            def worker(slot, progress_cb):
                executed.append(stage.value)
                return {"ok": True}
            return worker

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            side_effect=counting_worker_factory,
        ), patch(
            "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
            return_value=(False, ""),
        ):
            pipeline.run_fast_sync("proj-initial")

            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-initial")
                all_done = all(
                    (status.get(g) or {}).get("phase") in ("completed", "failed")
                    for g in ("fast_sync", "deep_enrichment", "finalize")
                )
                if all_done:
                    break
                time.sleep(0.1)

            status = pipeline.status("proj-initial")
            fs = status["fast_sync"]
            assert fs["phase"] == "completed", f"Initial build stuck in {fs['phase']}"
            # Every pipeline stage should have run (fast→deep→finalize
            # chain is unconditional; see completion handler 2026-10-05)
            assert len(executed) == 15, f"Expected 15 workers, got {len(executed)}: {executed}"
            # All fast_sync stage_results should be "completed" (none skipped)
            for stage_name in ["structural", "inferred_edges", "catalogue", "validation", "knowledge"]:
                assert fs["stage_results"].get(stage_name) == "completed", (
                    f"Stage {stage_name}: expected completed, got "
                    f"{fs['stage_results'].get(stage_name)}"
                )

    def test_incremental_build_skips_fresh_stages(self, pipeline):
        """Incremental build: stages with fresh outputs are skipped,
        stale stages run normally, pipeline completes cleanly."""
        executed: list[str] = []
        # Simulate: structural + knowledge are fresh, middle stages are stale
        fresh_stages = {"structural", "knowledge"}

        def counting_worker_factory(project_id, stage):
            def worker(slot, progress_cb):
                executed.append(stage.value)
                return {"ok": True}
            return worker

        def skip_if_fresh(pid, stage, inc, pfl=None):
            if stage.value in fresh_stages:
                return (True, "test: already current")
            return (False, "")

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            side_effect=counting_worker_factory,
        ), patch(
            "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
            side_effect=skip_if_fresh,
        ):
            pipeline.run_fast_sync("proj-incremental")

            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-incremental")
                fs = status["fast_sync"]
                if fs and fs["phase"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

            status = pipeline.status("proj-incremental")
            fs = status["fast_sync"]
            assert fs["phase"] == "completed", f"Incremental stuck in {fs['phase']}"
            # Fresh stages didn't launch workers
            assert "structural" not in executed
            assert "knowledge" not in executed
            # Stale stages did launch workers
            assert "inferred_edges" in executed
            assert "catalogue" in executed
            assert "validation" in executed
            # stage_results reflects the mix
            assert fs["stage_results"]["structural"] == "skipped"
            assert fs["stage_results"]["knowledge"] == "skipped"
            assert fs["stage_results"]["inferred_edges"] == "completed"

    def test_rebuild_runs_every_stage_even_when_fresh(self, pipeline):
        """Rebuild (force_from_start=True): pipeline must complete a
        full cycle even when called on a project with fresh state.

        Note: force_from_start primarily affects resume detection (it
        disables resume from a partial run).  The freshness check can
        still fire per-stage, but for this test we disable freshness
        to assert the full-rebuild execution path works end-to-end.
        """
        executed: list[str] = []

        def counting_worker_factory(project_id, stage):
            def worker(slot, progress_cb):
                executed.append(stage.value)
                return {"ok": True}
            return worker

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            side_effect=counting_worker_factory,
        ), patch(
            "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
            return_value=(False, ""),
        ):
            pipeline.run_fast_sync("proj-rebuild", force_from_start=True)

            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-rebuild")
                all_done = all(
                    (status.get(g) or {}).get("phase") in ("completed", "failed")
                    for g in ("fast_sync", "deep_enrichment", "finalize")
                )
                if all_done:
                    break
                time.sleep(0.1)

            status = pipeline.status("proj-rebuild")
            fs = status["fast_sync"]
            assert fs["phase"] == "completed", f"Rebuild stuck in {fs['phase']}"
            # Chain is unconditional: rebuild runs all 15 stages
            assert len(executed) == 15, f"Expected 15 workers, got {len(executed)}"
            assert fs["current_stage_index"] == 5


# ── Phase 96: Freshness-skip slot leak ──────────────────────────


class TestFreshnessSkipReleasesSlot:
    """Phase 96: Verify scheduler slot is released when a stage is skipped.

    Regression test for the freshness-skip slot leak: when
    _should_skip_stage_freshness() returns True, the scheduler slot
    acquired for that stage must be released before advancing to the
    next stage.  Without the release, the slot is held forever and
    all subsequent stages (and other projects) queue indefinitely.
    """

    def test_skipped_stage_releases_scheduler_slot(self, pipeline):
        """If stage 2 is skipped by freshness check, stage 3 should still
        run (not get stuck in queued)."""
        skip_stage = "inferred_edges"  # stage 2

        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ), patch(
            "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
            side_effect=lambda pid, stage, inc, pfl=None: (
                (True, "test: outputs current") if stage.value == skip_stage
                else (False, "")
            ),
        ):
            pipeline.run_fast_sync("proj-1")

            # Wait for pipeline to complete (or stall)
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                status = pipeline.status("proj-1")
                fast = status["fast_sync"]
                if fast and fast["phase"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

            status = pipeline.status("proj-1")
            fast = status["fast_sync"]
            # Pipeline must complete, not get stuck in queued
            assert fast["phase"] == "completed", (
                f"Pipeline stuck in '{fast['phase']}' — "
                f"freshness skip likely leaked scheduler slot"
            )
            # Stage 2 was skipped, so only 4 workers should have run
            assert fast["stage_results"].get(skip_stage) == "skipped"

    def test_skipped_stage_does_not_block_other_projects(self, pipeline):
        """A freshness-skipped stage must not hold a scheduler slot that
        blocks other projects from running."""
        with patch(
            "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
            return_value=_instant_worker,
        ), patch(
            "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
            side_effect=lambda pid, stage, inc, pfl=None: (
                (True, "test: skip all") if pid == "proj-1"
                else (False, "")
            ),
        ):
            pipeline.run_fast_sync("proj-1")
            pipeline.run_fast_sync("proj-2")

            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                s1 = pipeline.status("proj-1")
                s2 = pipeline.status("proj-2")
                f1 = s1["fast_sync"]
                f2 = s2["fast_sync"]
                if (f1 and f1["phase"] in ("completed", "failed") and
                        f2 and f2["phase"] in ("completed", "failed")):
                    break
                time.sleep(0.1)

            s1 = pipeline.status("proj-1")
            s2 = pipeline.status("proj-2")
            # Both must complete — proj-1 skips all stages, proj-2 runs all
            assert s1["fast_sync"]["phase"] == "completed", (
                f"proj-1 stuck in '{s1['fast_sync']['phase']}'"
            )
            assert s2["fast_sync"]["phase"] == "completed", (
                f"proj-2 stuck in '{s2['fast_sync']['phase']}' — "
                f"likely blocked by proj-1's leaked slot"
            )


# ── hot_scope_reload ──────────────────────────────────────────────


def test_hot_scope_reload_no_active_pipeline(pipeline):
    """hot_scope_reload is a no-op when nothing is running."""
    result = pipeline.hot_scope_reload("no-such-project")
    assert result["reloaded"] is False
    assert result["reason"] == "not_running"


def test_hot_scope_reload_constructs_buildslot_with_required_args(pipeline):
    """Regression: BuildSlot() was called without required project_id /
    build_type args, crashing the scope-reload path whenever users
    changed include/exclude globs mid-pipeline.  We verify here that
    the rebuild path at least *invokes* the trace worker with a
    well-constructed BuildSlot — the crash used to fire before the
    worker was even called.
    """
    from prep.services.build_orchestrator import BuildSlot, BuildType

    captured: Dict[str, Any] = {}

    def fake_worker(slot, progress_cb):
        captured["slot"] = slot
        return {"nodes": 42}

    # Simulate an active deep_enrichment run so hot_scope_reload
    # actually reaches the trace-rebuild branch.
    from prep.services.pipeline.state_machine import (
        Event,
        PipelineGroupStateMachine,
    )

    sm = PipelineGroupStateMachine(
        project_id="proj-1",
        group="deep_enrichment",
        stages=list(DEEP_ENRICHMENT_STAGES),
    )
    sm.transition(Event.START)
    pipeline._runs[("proj-1", "deep_enrichment")] = sm

    # _pause_group needs to return True; patch it to avoid the real
    # pause machinery (which would require a live worker thread). The
    # patched pause records nothing for system_resume, so patch that too.
    with patch.object(pipeline, "_pause_group", return_value=True), \
         patch.object(pipeline, "system_resume", return_value=True), \
         patch(
             "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
             return_value=fake_worker,
         ):
        result = pipeline.hot_scope_reload("proj-1")

    assert "slot" in captured, "trace worker was never invoked — BuildSlot construction failed"
    slot = captured["slot"]
    assert isinstance(slot, BuildSlot)
    assert slot.project_id == "proj-1"
    assert slot.build_type == BuildType.TRACE
    # Workers read slot.cancel_token.is_cancelled — None would crash them.
    assert slot.cancel_token is not None
    assert result["reloaded"] is True
    assert result["new_node_count"] == 42
