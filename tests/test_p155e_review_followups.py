"""Phase 155E Post-Review Follow-Up Tests (05_REVIEW_OF_03_HANDOFF_2026-12-15 R3–R8)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def isolated_client(tmp_path: Path):
    import prep.server as server
    import prep.services.project_helpers as ph
    from prep.core.project_registry import ProjectRegistry, project_index_dir
    from prep.server import app

    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    server._project_trace_indexes.clear()
    client = TestClient(app)

    repo = tmp_path / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "app.py").write_text("def hello():\n    return 1\n", encoding="utf-8")
    res = client.post("/projects", json={"path": str(repo), "name": "followup", "mode": "embedded"})
    assert res.status_code == 200
    pid = str(res.json()["data"]["project"]["id"])
    proj = ph.require_project(pid)
    idx_dir = Path(project_index_dir(proj))
    idx_dir.mkdir(parents=True, exist_ok=True)
    return client, pid, repo, idx_dir


# ── R3: Destroy routes pre-flight & rollback fence ──────────────────────


@pytest.mark.parametrize(
    "endpoint,clear_antibodies_expected",
    [
        ("/projects/{pid}/atlas/destroy", False),
        ("/projects/{pid}/group-reasoning/destroy", False),
        ("/projects/{pid}/deep-enrichment/destroy", True),
    ],
)
def test_destroy_routes_preflight_blocks_before_barrier_or_antibody_wipe(
    isolated_client, monkeypatch, endpoint, clear_antibodies_expected,
):
    import prep.server as server
    from prep.services.antibody_store import antibody_store
    from prep.services.pipeline.recovery import _RESET_BARRIER_FILENAME
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    client, pid, _repo, idx_dir = isolated_client
    barrier_file = idx_dir / _RESET_BARRIER_FILENAME
    (idx_dir / "atlas.json").write_text("{}", encoding="utf-8")
    (idx_dir / "trace_group_reasoning.jsonl").write_text("{}\n", encoding="utf-8")
    (idx_dir / "trace_epistemic.jsonl").write_text("{}\n", encoding="utf-8")
    (idx_dir / "trace_nodes.jsonl").write_text('{"id":"n1"}\n', encoding="utf-8")

    clear_calls: list[str] = []
    monkeypatch.setattr(antibody_store, "clear_project", lambda p: clear_calls.append(p) or 1)

    # 1) Live pipeline run -> 409 PIPELINE_RUNNING, no barrier, no antibody wipe
    monkeypatch.setattr(server, "_is_project_trace_building", lambda _pid: True)
    r_run = client.delete(endpoint.format(pid=pid))
    assert r_run.status_code == 409
    assert r_run.json()["error"]["code"] == "PIPELINE_RUNNING"
    assert not barrier_file.exists()
    assert clear_calls == []

    # 2) Rollback fence held -> 409 REBUILD_ROLLBACK_IN_PROGRESS, no barrier, no antibody wipe
    monkeypatch.setattr(server, "_is_project_trace_building", lambda _pid: False)
    monkeypatch.setattr(pipeline_orchestrator, "rollback_in_progress", lambda _pid: True)
    r_rb = client.delete(endpoint.format(pid=pid))
    assert r_rb.status_code == 409
    assert r_rb.json()["error"]["code"] == "REBUILD_ROLLBACK_IN_PROGRESS"
    assert not barrier_file.exists()
    assert clear_calls == []

    # 3) Idle -> 200, writes barrier, clears antibodies only when expected, leaves trace_nodes intact
    monkeypatch.setattr(pipeline_orchestrator, "rollback_in_progress", lambda _pid: False)
    r_ok = client.delete(endpoint.format(pid=pid))
    assert r_ok.status_code == 200
    assert barrier_file.exists()
    assert (idx_dir / "trace_nodes.jsonl").exists()
    if clear_antibodies_expected:
        assert clear_calls == [pid]
    else:
        assert clear_calls == []


# ── R4: Budget start gate surfaces reason as 403 BUDGET_EXCEEDED ─────────


def test_budget_start_gate_returns_403_with_reason_across_pipeline_routes(isolated_client, monkeypatch):
    from prep.core.budget_enforcement import BudgetStatus
    from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    client, pid, _repo, _idx_dir = isolated_client
    reason_msg = "Monthly cost cap $100 exceeded"

    monkeypatch.setattr(
        "prep.core.budget_enforcement.check_budget",
        lambda **_kw: BudgetStatus(allowed=False, reason=reason_msg),
    )
    monkeypatch.setattr(pipeline_orchestrator, "_locality_gate_blocks", lambda _pid, _g: False)

    # /pipeline/all skips past up-to-date fast_sync onto deep_enrichment -> budget gate refuses
    monkeypatch.setattr(pipeline_orchestrator, "run_fast_sync", lambda _pid, force_from_start=False: False)
    r_all = client.post(f"/projects/{pid}/pipeline/all")
    assert r_all.status_code == 403
    assert r_all.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert reason_msg in r_all.json()["error"]["message"]

    r_deep = client.post(f"/projects/{pid}/pipeline/deep")
    assert r_deep.status_code == 403
    assert r_deep.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert reason_msg in r_deep.json()["error"]["message"]

    r_fin = client.post(f"/projects/{pid}/pipeline/finalize")
    assert r_fin.status_code == 403
    assert r_fin.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert reason_msg in r_fin.json()["error"]["message"]

    r_solo = client.post(f"/projects/{pid}/pipeline/stages/atlas/run")
    assert r_solo.status_code == 403
    assert r_solo.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert reason_msg in r_solo.json()["error"]["message"]

    # /pipeline/resume with a paused finalize group
    with pipeline_orchestrator._lock:
        sm = PipelineGroupStateMachine(pid, "finalize", ["atlas", "rules", "concepts", "audit", "antibodies"])
        sm.transition(Event.START)
        sm.transition(Event.PAUSE)
        sm.transition(Event.STAGE_FLUSHED)
        pipeline_orchestrator._runs[(pid, "finalize")] = sm
    try:
        r_res = client.post(f"/projects/{pid}/pipeline/resume", json={"group": "finalize"})
        assert r_res.status_code == 403
        assert r_res.json()["error"]["code"] == "BUDGET_EXCEEDED"
        assert reason_msg in r_res.json()["error"]["message"]
    finally:
        with pipeline_orchestrator._lock:
            pipeline_orchestrator._runs.pop((pid, "finalize"), None)


# ── R6 & R7 & 2.6 #3: Per-model 2D token isolation, 429-only refund, mixed cost ──


def test_scheduler_per_model_2d_buckets_isolate_concurrent_models(monkeypatch):
    from prep.services.pipeline.scheduler import PipelineScheduler

    endpoints = [
        {"id": "subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "cloud_concurrency": 0},
    ]
    monkeypatch.setattr(
        "prep.services.settings_store.settings.get",
        lambda key, default=None: {"saved_endpoints": endpoints} if key == "llm_config" else default,
    )
    sched = PipelineScheduler()
    clock = {"now": 5000.0}
    sched._now = lambda: clock["now"]  # type: ignore[method-assign]
    sched.sync_endpoint_concurrency()

    # Configure Savant with 5M/5M and unannotated-model with None/None on same node
    sched.configure_node_token_limits(
        "cloud:subq",
        max_concurrent_input_tokens=5_000_000,
        input_tpm_limit=5_000_000,
        model="subq-savant-1.4",
        overwrite=True,
    )
    sched.configure_node_token_limits(
        "cloud:subq",
        max_concurrent_input_tokens=None,
        input_tpm_limit=None,
        model="unannotated-model",
        overwrite=True,
    )

    # Savant takes 3M; unannotated-model running concurrently does NOT wipe or pollute Savant's limits
    t_sav1 = sched.acquire_request("cloud:subq", timeout=0.1, estimated_input_tokens=3_000_000, model="subq-savant-1.4")
    t_unann = sched.acquire_request("cloud:subq", timeout=0.1, estimated_input_tokens=4_000_000, model="unannotated-model")
    assert t_sav1 is not None and t_unann is not None

    # Second 3M Savant request must block (3M + 3M > 5M), while unannotated-model's 4M proceeds freely
    assert sched.acquire_request("cloud:subq", timeout=0.05, estimated_input_tokens=3_000_000, model="subq-savant-1.4") is None
    st = sched.status()["nodes"]["cloud:subq"]
    assert st["in_flight_input_tokens"] == 3_000_000
    assert st["max_concurrent_input_tokens"] == 5_000_000
    assert st["input_tpm_limit"] == 5_000_000

    sched.release_request(t_sav1)
    sched.release_request(t_unann)


def test_llm_client_refunds_tpm_only_on_429_not_5xx(monkeypatch):
    from prep.core.llm_client import LLMClient
    from prep.services.pipeline.scheduler import pipeline_scheduler

    refund_calls: list[bool] = []
    monkeypatch.setattr(pipeline_scheduler, "release_request", lambda _tok, refund_tpm=False: refund_calls.append(bool(refund_tpm)))

    class FakeResp:
        def __init__(self, status_code: int):
            self.status_code = status_code
            self.headers = {}
            self.text = ""

        def close(self):
            pass

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

    client = LLMClient("https://api.subq.ai/v1", "subq-savant-1.4", provider="openai-compatible", endpoint_id="ep-subq")
    monkeypatch.setattr(client, "_acquire_gate_token", lambda *a, **kw: ("cloud:ep-subq", 99))
    monkeypatch.setattr("prep.core.cloud_retry.CloudRetryPolicy.sleep", lambda self, _d, abort=None: True)

    client._thread_local.gate_lease = SimpleNamespace(
        node_id="cloud:ep-subq", token=("cloud:ep-subq", 1), strict=True, estimated_input_tokens=1000, model="subq-savant-1.4",
    )
    seq_429 = iter([FakeResp(429), FakeResp(200)])
    client._cloud_request_with_retries(lambda: next(seq_429))
    assert refund_calls[-1] is True

    refund_calls.clear()
    client._thread_local.gate_lease = SimpleNamespace(
        node_id="cloud:ep-subq", token=("cloud:ep-subq", 2), strict=True, estimated_input_tokens=1000, model="subq-savant-1.4",
    )
    seq_503 = iter([FakeResp(503), FakeResp(200)])
    client._cloud_request_with_retries(lambda: next(seq_503))
    assert refund_calls[-1] is False


def test_mixed_exact_and_unpriced_audit_rows_do_not_drop_unpriced_cost(tmp_path):
    from prep.core.audit_log import AuditLog
    from prep.core.cost_estimation import estimate_usage_cost

    log = AuditLog()
    log.init(tmp_path / "audit.db")
    log.record(
        "llm_api_call",
        "priced row",
        project_id="p1",
        model="gpt-4.1",
        provider="openai",
        tokens=10_000,
        cost_usd=0.05,
    )
    log.record(
        "llm_api_call",
        "legacy unpriced row",
        project_id="p1",
        model="gpt-4.1",
        provider="openai",
        tokens=1_000_000,
    )
    usage = log.get_token_usage(project_id="p1")
    assert usage["unpriced_tokens_by_model"]["gpt-4.1"] == 1_000_000
    est = estimate_usage_cost(usage)
    # Exact $0.05 + heuristic cost on 1M unpriced gpt-4.1 tokens ($3.20 at 80/20 of $2/$8)
    assert est["by_model"]["gpt-4.1"] > 0.05
    assert est["total_estimated_cost_usd"] == pytest.approx(0.05 + 3.20, abs=0.01)



# ── Step 4: Wave 3 Second-Review Bug & 32K Invariance Tests ─────────────


def test_build_orchestrator_translates_abort_via_cancel_token():
    import threading
    from prep.core.llm_client import LLMRequestAborted
    from prep.services.build_orchestrator import BuildOrchestrator, BuildPhase, BuildSlot, BuildType

    bo = BuildOrchestrator()
    slot = BuildSlot(project_id="p-bo", build_type=BuildType.AUGMENT, phase=BuildPhase.RUNNING)
    slot.thread = threading.current_thread()
    slot.cancel_token.pause()
    bo._slots[("p-bo", BuildType.AUGMENT)] = slot

    def _abort_worker(_slot, _cb):
        raise LLMRequestAborted("paused in gate")

    bo._run_worker(slot, _abort_worker)
    assert slot.phase == BuildPhase.FAILED
    assert slot.error == "Paused by user"


def test_augmenter_concurrent_pools_propagate_abort_and_flush(tmp_path, monkeypatch):
    from prep.core.augmenter import TraceAugmenter
    from prep.core.llm_client import LLMRequestAborted
    from prep.services.cancellation import CancellationToken, PipelinePausedError
    import json

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("def foo():\n    return 1\n", encoding="utf-8")
    (repo / "b.py").write_text("def bar():\n    return 2\n", encoding="utf-8")
    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    with (idx_dir / "trace_nodes.jsonl").open("w", encoding="utf-8") as f:
        for name in ("a.py", "b.py"):
            f.write(json.dumps({
                "id": f"file:{name}",
                "kind": "file",
                "name": name,
                "file_path": name,
                "line_start": 1,
                "line_end": 2,
                "signature": "",
                "language": "python",
            }) + "\n")

    mock_llm = MagicMock()
    mock_llm.model = "qwen3:32b"
    mock_llm.provider = "ollama"
    mock_llm.endpoint_id = "local"
    mock_llm.endpoint_url = "http://localhost:11434"
    mock_llm.generate.return_value = ('{"ok":true}', 5)

    aug = TraceAugmenter(index_dir=idx_dir, repo_root=repo, llm_client=mock_llm, project_id="p-aug")
    token = CancellationToken()

    monkeypatch.setattr("prep.core.augmenter._get_llm_concurrency", lambda _k: 2)
    calls = 0

    def _fail_second(_node, _edges, _nodes_by_id):
        nonlocal calls
        calls += 1
        if calls == 1:
            token.pause()
            raise LLMRequestAborted("user paused")
        return None

    monkeypatch.setattr(aug, "augment_file", _fail_second)
    with pytest.raises(PipelinePausedError):
        aug.run(cancel_token=token)
    assert (idx_dir / "trace_augmented.jsonl").exists()


def test_inferred_edges_batched_flushes_on_abort(tmp_path, monkeypatch):
    from prep.core.inferred_edges import InferredEdgesAnalyzer
    from prep.core.llm_client import LLMRequestAborted
    from prep.services.cancellation import CancellationToken, PipelinePausedError
    import json

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("import b\ndef f(): return 1\n", encoding="utf-8")
    (repo / "b.py").write_text("def g(): return 2\n", encoding="utf-8")
    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    with (idx_dir / "trace_nodes.jsonl").open("w", encoding="utf-8") as f:
        for name in ("a.py", "b.py"):
            f.write(json.dumps({
                "id": f"file:{name}", "kind": "file", "name": name, "file_path": name,
                "language": "python", "line_start": 1, "line_end": 2,
            }) + "\n")

    mock_llm = MagicMock()
    mock_llm.model = "subq-savant-1.4"
    mock_llm.provider = "openai-compatible"
    mock_llm.endpoint_id = "subq"
    mock_llm.endpoint_url = "https://api.subq.ai/v1"

    from prep.core.batch_profiles import PROFILE_STANDARD
    analyzer = InferredEdgesAnalyzer(
        index_dir=idx_dir, repo_root=repo, llm_client=mock_llm,
        batch_profile=PROFILE_STANDARD,
    )
    token = CancellationToken()
    monkeypatch.setattr("prep.core.batch_profiles.get_batch_concurrency", lambda *_a, **_kw: 1)
    monkeypatch.setattr(
        "prep.core.prompt_budget.pack_batches_by_budget",
        lambda items, *a, **kw: [[items[0]], [items[1]]] if len(items) >= 2 else [items],
    )
    gen_calls = 0

    def _fake_generate(*_a, **_kw):
        nonlocal gen_calls
        gen_calls += 1
        if gen_calls == 1:
            return (
                json.dumps({
                    "results": [{
                        "id": 1,
                        "file": "a.py",
                        "edges": [{
                            "target_file": "b.py",
                            "kind": "imports",
                            "evidence": "import b",
                            "confidence": 0.9,
                        }],
                    }]
                }),
                20,
            )
        token.pause()
        raise LLMRequestAborted("abort")

    mock_llm.generate.side_effect = _fake_generate
    with pytest.raises(PipelinePausedError):
        analyzer.run(cancel_token=token)
    edges_file = idx_dir / "trace_inferred_edges.jsonl"
    assert edges_file.exists()
    assert "b.py" in edges_file.read_text(encoding="utf-8")


def test_sequential_epistemic_cluster_group_reasoning_and_swarm_abort_translation(tmp_path, monkeypatch):
    from prep.core.cluster import Cluster, ClusterSynthesizer
    from prep.core.epistemic_enrichment import EpistemicEnricher
    from prep.core.group_reasoning import GroupReasoningEngine
    from prep.core.llm_client import LLMRequestAborted
    from prep.core.swarm_orchestrator import SwarmOrchestrator
    from prep.services.cancellation import CancellationToken, PipelinePausedError
    import json

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("def foo(): return 1\n", encoding="utf-8")
    (repo / "b.py").write_text("def bar(): return 2\n", encoding="utf-8")
    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    (idx_dir / "trace_nodes.jsonl").write_text(
        json.dumps({"id": "file:a.py", "kind": "file", "name": "a.py", "file_path": "a.py"}) + "\n"
        + json.dumps({"id": "file:b.py", "kind": "file", "name": "b.py", "file_path": "b.py"}) + "\n",
        encoding="utf-8",
    )
    (idx_dir / "trace_augmented.jsonl").write_text(
        json.dumps({
            "node_id": "file:a.py", "summary": "foo", "role": "logic",
            "confidence": 0.9, "augmented_at": "2026-01-01T00:00:00Z", "model": "qwen3:32b",
        }) + "\n",
        encoding="utf-8",
    )

    mock_llm = MagicMock()
    mock_llm.model = "qwen3:32b"
    mock_llm.provider = "ollama"
    mock_llm.endpoint_id = "local"
    mock_llm.endpoint_url = "http://localhost:11434"
    mock_llm.generate.side_effect = LLMRequestAborted("paused")
    monkeypatch.setattr("prep.core.epistemic_enrichment._get_llm_concurrency", lambda _k: 1)
    monkeypatch.setattr("prep.core.cluster._get_llm_concurrency", lambda _k: 1)
    monkeypatch.setattr("prep.core.augmenter._get_llm_concurrency", lambda _k: 1)

    # Epistemic sequential path translates LLMRequestAborted -> PipelinePausedError
    ep_token = CancellationToken()
    ep = EpistemicEnricher(llm=mock_llm, repo_root=repo, index_dir=idx_dir, project_id="p-ep")

    def _ep_abort(*_a, **_kw):
        ep_token.pause()
        raise LLMRequestAborted("paused")

    monkeypatch.setattr(ep, "enrich_node", _ep_abort)
    with pytest.raises(PipelinePausedError):
        ep.run(cancel_token=ep_token)

    # Cluster sequential path translates LLMRequestAborted -> PipelinePausedError
    cs_token = CancellationToken()
    cs = ClusterSynthesizer(llm=mock_llm, index_dir=idx_dir, repo_root=repo, project_id="p-cs")
    monkeypatch.setattr(cs, "load_epistemic", lambda: {"file:a.py": MagicMock()})
    monkeypatch.setattr(
        "prep.core.cluster.build_clusters",
        lambda *_a, **_kw: [Cluster(cluster_id="cluster:c1", primary_tag="core", member_node_ids=["file:a.py"])],
    )

    def _cs_abort(*_a, **_kw):
        cs_token.pause()
        raise LLMRequestAborted("paused")

    monkeypatch.setattr(cs, "synthesize_cluster", _cs_abort)
    with pytest.raises(PipelinePausedError):
        cs.run(cancel_token=cs_token)

    # GroupReasoning sequential path translates LLMRequestAborted -> PipelinePausedError
    gr_token = CancellationToken()
    gr = GroupReasoningEngine(llm=mock_llm, index_dir=idx_dir, repo_root=repo, project_id="p-gr")
    monkeypatch.setattr(gr, "load_epistemic", lambda: {"file:a.py": MagicMock(), "file:b.py": MagicMock()})
    monkeypatch.setattr("prep.core.group_reasoning.build_dependency_groups", lambda *_a, **_kw: [["file:a.py", "file:b.py"]])

    def _gr_abort(*_a, **_kw):
        gr_token.pause()
        raise LLMRequestAborted("paused")

    monkeypatch.setattr(gr, "analyze_group", _gr_abort)
    with pytest.raises(PipelinePausedError):
        gr.run(cancel_token=gr_token)

    # SwarmOrchestrator.execute translates LLMRequestAborted -> PipelinePausedError via cancel_token
    from prep.core.swarm_orchestrator import CoordinatorPlan, WorkItem
    sw_token = CancellationToken()
    orch = SwarmOrchestrator(coordinator_llm=mock_llm, worker_llm=mock_llm, concurrency=1, project_id="p-sw")
    monkeypatch.setattr(orch, "_coordinate", lambda *_a, **_kw: (CoordinatorPlan(assignments=[]), 0))

    def _fan_abort(*_a, **_kw):
        sw_token.pause()
        raise LLMRequestAborted("paused")

    with patch.object(orch, "_fan_out", side_effect=_fan_abort):
        with pytest.raises(PipelinePausedError):
            orch.execute(
                items=[WorkItem(id="a.py", summary="foo", full_context="bar")],
                coordinator_prompt="plan",
                worker_fn=lambda _it, _asgn: None,
                synthesis_prompt="synth",
                enable_event_log=False,
                cancel_token=sw_token,
            )


def test_wave3_second_review_32k_invariance_and_typing_fixes(tmp_path, monkeypatch):
    import typing
    from prep.api.routers.agents import _get_llm_fn
    from prep.agents.custodian.engine import CustodianEngine
    from prep.core.batch_prompts import build_batched_narrative_prompt
    from prep.core.concept_generate_dedup import load_or_build_docs_grounding
    from prep.core.concept_synthesizer import Grounding, synthesize_concepts
    from prep.core.docs_grounding import DiscoveredDoc, DocsGrounding, write_docs_grounding

    # 1) Optional imported & default 2000-char narrative clamp restored
    hints = typing.get_type_hints(build_batched_narrative_prompt)
    assert "max_head_chars" in hints
    out = build_batched_narrative_prompt([{"file_path": "README.md", "head": "A" * 3500}])
    assert "A" * 2000 in out
    assert "A" * 2001 not in out

    # 2) docs_grounding cache trimmed down when switching from 1M to 32K
    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    big_docs = [
        DiscoveredDoc(
            path=f"docs/doc_{i}.md",
            score=1.0,
            signals=("convention",),
            in_link_count=1,
            size_bytes=12_000,
            excerpt="X" * 12_000,
            headings=("H1",),
        )
        for i in range(60)
    ]
    write_docs_grounding(
        DocsGrounding(
            version=1,
            generated_at=100.0,
            docs=big_docs,
            total_candidates_considered=60,
            selected_count=60,
            top_n=120,
            excerpt_chars=12_000,
        ),
        idx_dir,
    )
    trimmed = load_or_build_docs_grounding("p1", idx_dir=idx_dir, project_root=tmp_path, window_tokens=32_768)
    assert trimmed.top_n == 30
    assert trimmed.excerpt_chars == 3_000
    assert len(trimmed.docs) == 30
    assert len(trimmed.docs[0].excerpt) == 3_000

    # 3) synthesize_concepts(llm=None) resolves client BEFORE load_grounding
    mock_1m = MagicMock()
    mock_1m.model = "subq-savant-1.4"
    mock_1m.provider = "openai-compatible"
    mock_1m.endpoint_id = "subq"
    mock_1m.endpoint_url = "https://api.subq.ai/v1"
    mock_1m.generate.return_value = ("[]", 5)
    seen_windows: list[int | None] = []
    monkeypatch.setattr(
        "prep.services.pipeline.workers.WorkerFactory._get_llm_client_for_task",
        staticmethod(lambda _task, **_kw: mock_1m),
    )

    def _fake_load_grounding(_pid, **_kw):
        seen_windows.append(_kw.get("window_tokens"))
        return Grounding(project_name="test")

    monkeypatch.setattr("prep.core.concept_synthesizer.load_grounding", _fake_load_grounding)
    synthesize_concepts("p1", llm=None, idx_dir=idx_dir, project_root=tmp_path)
    assert seen_windows and (seen_windows[0] or 0) >= 1_000_000

    # 4) Custodian 32K keeps import_list=[] and max_lines=200; closure llm_fn with _llm_client scales up
    repo = tmp_path / "repo_cust"
    repo.mkdir()
    target_py = repo / "mod.py"
    target_py.write_text(
        "import os\nimport sys\n" + "\n".join(f"x_{i} = {i}" for i in range(400)),
        encoding="utf-8",
    )
    core = SimpleNamespace(
        project_id="p-cust",
        _data=SimpleNamespace(_index_dir=idx_dir, _project_root=repo),
        llm=None,
        collab=None,
    )
    engine = CustodianEngine(core=core)
    cand = SimpleNamespace(file_path="mod.py", finding_id="f1", dependent_count=0)

    captured_prompts: list[str] = []

    def _llm_32k(prompt, system=None, **kw):
        captured_prompts.append(prompt)
        return ('{"classification": "NEEDS_REVIEW", "reason": "ok"}', 5)

    client_32k = MagicMock()
    client_32k.model = "qwen3:32b"
    client_32k.provider = "ollama"
    client_32k.endpoint_id = "local"
    client_32k.endpoint_url = "http://localhost:11434"
    _llm_32k._llm_client = client_32k  # type: ignore[attr-defined]
    engine.verify_candidate(cand, _llm_32k)
    assert "This file imports: (none)" in captured_prompts[-1]
    assert "first 200 lines" in captured_prompts[-1]

    # Route closure attaches _llm_client attribute for Savant
    client_4m = MagicMock()
    client_4m.model = "subq-savant-1.4"
    client_4m.provider = "openai-compatible"
    client_4m.endpoint_id = "subq"
    client_4m.endpoint_url = "https://api.subq.ai/v1"
    client_4m.generate.return_value = ('{"classification": "NEEDS_REVIEW", "reason": "ok"}', 5)
    monkeypatch.setattr(
        "prep.server._get_llm_client_for_task",
        lambda _task: client_4m,
    )
    route_llm_fn = _get_llm_fn("p-cust")
    assert getattr(route_llm_fn, "_llm_client", None) is client_4m

    def _wrapped_4m(prompt, system=None, **kw):
        captured_prompts.append(prompt)
        return route_llm_fn(prompt, system=system, **kw)

    _wrapped_4m._llm_client = route_llm_fn._llm_client  # type: ignore[attr-defined]
    engine.verify_candidate(cand, _wrapped_4m)
    assert "os" in captured_prompts[-1]
    assert "first 2000 lines" in captured_prompts[-1]
