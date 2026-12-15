"""Phase 155E Wave 1 tests: State machine safety, universal abort/locality binding,
and Pause/Cancel/Hold propagation across main pipeline stages."""

from __future__ import annotations

import inspect
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from prep.core.llm_client import LLMRequestAborted
from prep.services.cancellation import (
    CancellationToken,
    PipelineCancelledError,
    PipelinePausedError,
)
from prep.services.pipeline.holds import HoldPausedError


class _DummyToken:
    def __init__(self, *, cancelled: bool = False, paused: bool = False):
        self._cancelled = cancelled
        self._paused = paused
        self.is_cancelled = cancelled or paused

    def raise_if_cancelled(self) -> None:
        if self._paused:
            raise PipelinePausedError("paused")
        if self._cancelled:
            raise PipelineCancelledError("cancelled")


def test_deepening_raises_pause_and_cancel_instead_of_completing(tmp_path):
    from prep.core.deepening import DeepeningLoop

    enricher = MagicMock()
    loop = DeepeningLoop(enricher=enricher, index_dir=tmp_path, max_iterations=2)

    paused = _DummyToken(paused=True)
    with pytest.raises(PipelinePausedError):
        loop.run(cancel_token=paused)

    cancelled = _DummyToken(cancelled=True)
    with pytest.raises(PipelineCancelledError):
        loop.run(cancel_token=cancelled)


def test_deepening_concurrent_batch_propagates_pause_from_worker(tmp_path, monkeypatch):
    import prep.core.deepening as deepening_mod
    from prep.core.deepening import DeepeningLoop, DriftReport

    monkeypatch.setattr(deepening_mod, "_get_llm_concurrency", lambda _slot: 4)
    enricher = MagicMock()
    enricher.compute_all_scores.return_value = {
        "n1": SimpleNamespace(node_id="n1", file_path="a.py", symbol_count=1, composite=0.1),
    }
    enricher.load_augmentations.return_value = {}
    enricher.load_trace_edges.return_value = []
    enricher.load_trace_nodes.return_value = [{"id": "n1", "file_path": "a.py", "kind": "file"}]
    enricher.load_existing.return_value = {}
    enricher.enrich_node.side_effect = PipelinePausedError("mid-batch pause")

    drift = MagicMock()
    drift.detect.return_value = DriftReport(
        stale_nodes=["n1"], decayed_nodes=[], missing_references=[],
    )

    loop = DeepeningLoop(
        enricher=enricher, index_dir=tmp_path, max_iterations=1,
    )
    loop.drift_detector = drift
    with pytest.raises(PipelinePausedError):
        loop.run(cancel_token=_DummyToken(paused=False, cancelled=False))


def test_concept_seeder_propagates_pause_and_abort_without_fallback(monkeypatch):
    import prep.core.concept_seeder as seeder_mod

    monkeypatch.setattr(
        seeder_mod,
        "seed_concepts_swarm",
        MagicMock(side_effect=PipelinePausedError("swarm paused")),
    )
    seq_spy = MagicMock()
    monkeypatch.setattr(seeder_mod, "_seed_concepts_sequential", seq_spy)

    with pytest.raises(PipelinePausedError):
        seeder_mod.seed_concepts("proj-1", prefer_swarm=True)
    seq_spy.assert_not_called()

    monkeypatch.setattr(
        seeder_mod,
        "seed_concepts_swarm",
        MagicMock(side_effect=LLMRequestAborted("aborted")),
    )
    with pytest.raises(LLMRequestAborted):
        seeder_mod.seed_concepts("proj-1", prefer_swarm=True)
    seq_spy.assert_not_called()


def test_concept_seeder_uses_supplied_armed_llm(monkeypatch):
    import prep.core.concept_seeder as seeder_mod

    supplied_llm = MagicMock()
    get_llm_spy = MagicMock()
    monkeypatch.setattr(seeder_mod, "_get_seeder_llm", get_llm_spy)
    monkeypatch.setattr(seeder_mod, "is_swarm_active_for_stage", None, raising=False)

    # _seed_concepts_sequential exits early via _seed_concepts_single_call when <2 modules;
    # intercept _load_modules_for_swarm and _seed_concepts_single_call to verify `llm` propagates.
    monkeypatch.setattr(
        "prep.core.project_registry.project_index_dir",
        lambda _proj: Path("/tmp"),
    )
    monkeypatch.setattr(
        "prep.services.project_helpers.require_project",
        lambda pid: SimpleNamespace(id=pid, name="p", path="/tmp"),
    )
    monkeypatch.setattr(seeder_mod, "_load_modules_for_swarm", lambda _idx: [])
    single_spy = MagicMock(return_value={"status": "success", "concepts_created": 0, "questions_created": 0})
    monkeypatch.setattr(seeder_mod, "_seed_concepts_single_call", single_spy)

    seeder_mod.seed_concepts("proj-1", prefer_swarm=False, llm=supplied_llm)
    get_llm_spy.assert_not_called()
    assert single_spy.call_args.kwargs["llm"] is supplied_llm


def test_worker_factory_arms_abort_and_locality_when_slot_passed(tmp_path, monkeypatch):
    from prep.services.pipeline.workers import WorkerFactory

    dummy_client = SimpleNamespace(
        provider="openai-compatible",
        model="subq-savant-1.4",
        endpoint_url="https://api.subq.ai/v1",
        endpoint_id="ep-subq",
        is_available=lambda: True,
    )
    monkeypatch.setattr("prep.server._get_llm_client_for_task", lambda _task: dummy_client)
    monkeypatch.setattr(
        "prep.core.model_locality.arm_client_locality_gate",
        MagicMock(),
    )
    slot = SimpleNamespace(cancel_token=CancellationToken())
    client = WorkerFactory._get_llm_client_for_task(
        "inferred_edges",
        project_root=tmp_path,
        slot=slot,
        project_id="proj-x",
    )
    assert callable(getattr(client, "abort_check", None))
    assert client.abort_check() is False
    slot.cancel_token.pause()
    assert client.abort_check() is True


def test_audit_synthesizer_preserves_run_generator_5_arg_signature_and_propagates_pause():
    from prep.core.audit.models import AuditResult
    from prep.core.audit.runner import AuditContext
    from prep.core.audit.synthesizer import AuditSynthesizer

    sig = inspect.signature(AuditSynthesizer._run_generator)
    positional = [
        p.name
        for p in sig.parameters.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    # self + 5 args expected by test_audit_synthesizer_parallel.py monkeypatch
    assert positional == ["self", "name", "title", "gen_fn", "result", "ctx"]

    synth = AuditSynthesizer(llm_client=None, project_name="p", project_id="p1")
    with pytest.raises(PipelinePausedError):
        synth.synthesize_all(
            AuditResult(),
            AuditContext(),
            concurrency=1,
            cancel_token=_DummyToken(paused=True),
        )


def test_build_orchestrator_clear_project_scoped_preserves_archeology():
    from prep.services.build_orchestrator import (
        BuildOrchestrator,
        BuildPhase,
        BuildSlot,
        BuildType,
        STAGE_BUILD_TYPES,
    )

    orch = BuildOrchestrator()
    orch._slots[("p1", BuildType.TRACE)] = BuildSlot(
        project_id="p1", build_type=BuildType.TRACE, phase=BuildPhase.COMPLETED,
    )
    orch._slots[("p1", BuildType.ARCHEOLOGY)] = BuildSlot(
        project_id="p1", build_type=BuildType.ARCHEOLOGY, phase=BuildPhase.RUNNING,
    )

    orch.clear_project("p1", build_types=STAGE_BUILD_TYPES)
    assert ("p1", BuildType.TRACE) not in orch._slots
    assert ("p1", BuildType.ARCHEOLOGY) in orch._slots

    # Unscoped clear_project preserves existing full-wipe contract
    orch.clear_project("p1")
    assert ("p1", BuildType.ARCHEOLOGY) not in orch._slots


def test_pipeline_checkpoint_stage_outputs_maps_inferred_edges_and_validation():
    from prep.services.pipeline_checkpoint import STAGE_OUTPUTS

    assert STAGE_OUTPUTS["inferred_edges"] == [
        "trace_inferred_edges.jsonl",
        "trace_inferred_manifest.json",
    ]
    assert STAGE_OUTPUTS["validation"] == []


def test_orchestrator_run_finalize_forwards_rebuild_flag(tmp_path):
    from prep.services.pipeline.orchestrator import PipelineOrchestrator

    po = PipelineOrchestrator.__new__(PipelineOrchestrator)
    po._lock = __import__("threading").RLock()
    po._runs = {}
    po._orchestrator = MagicMock()
    po._check_project_active = MagicMock(return_value=True)
    po._rollback_refuses_start = MagicMock(return_value=False)
    po._locality_gate_blocks = MagicMock(return_value=False)
    po._selfheal_group = MagicMock()
    po._detect_resume_point = MagicMock(return_value=0)
    po._finalize_has_incremental_work = MagicMock(return_value=False)
    po._start_group = MagicMock(return_value=True)

    ok = po.run_finalize("p1", force_from_start=True)
    assert ok is True
    assert po._start_group.call_args.kwargs["rebuild"] is True
