"""Phase 155C tests: shared primitives, capability-driven swarm, cache-first prompts & source grounding."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest


# ── Shared Source Bundle & Archeology Re-Exports ───────────────────────────────


def test_source_bundle_budget_sorted_deterministic_and_reexports(tmp_path: Path):
    from prep.core.archeology import bundle as arch_bundle
    from prep.core import source_bundle as sb

    (tmp_path / "b.py").write_text("def beta():\n    return 2\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("def alpha():\n    return 1\n", encoding="utf-8")
    (tmp_path / "big.py").write_text("x = 1\n" * 500, encoding="utf-8")

    # Different priority orders choosing same subset produce identical sorted output.
    txt1, inc1 = sb.build_budgeted_source_bundle(
        tmp_path, ["b.py", "a.py", "big.py"], max_total_chars=300,
    )
    txt2, inc2 = sb.build_budgeted_source_bundle(
        tmp_path, ["a.py", "b.py", "big.py"], max_total_chars=300,
    )
    assert inc1 == ["a.py", "b.py"]
    assert inc2 == ["a.py", "b.py"]
    assert txt1 == txt2
    assert len(txt1) <= 300
    assert "    1| def alpha():" in txt1

    # Archeology bundle re-exports shared functions seamlessly.
    assert arch_bundle.member_paths is sb.member_paths
    assert arch_bundle.read_files is sb.read_files
    assert arch_bundle.input_hash is sb.input_hash
    assert arch_bundle.boundary_surface is sb.boundary_surface


# ── JSONL Checkpoint ───────────────────────────────────────────────────────────


def test_jsonl_checkpoint_last_line_wins_and_skips_corrupt(tmp_path: Path):
    from prep.core.jsonl_checkpoint import JsonlCheckpoint

    ckpt_path = tmp_path / "nested" / "ckpt.jsonl"
    cp = JsonlCheckpoint(ckpt_path, key_field="cluster_id")
    cp.append("c1", {"val": 1}, input_hash="h1", state="complete")
    with open(ckpt_path, "a", encoding="utf-8") as fh:
        fh.write("{corrupt-json\n\n")
    cp.append("c1", {"val": 2}, input_hash="h2", state="complete")

    loaded = cp.load()
    assert loaded["c1"]["val"] == 2
    assert cp.is_fresh(loaded, "c1", "h2") is True
    assert cp.is_fresh(loaded, "c1", "h1") is False
    assert cp.is_fresh(loaded, "missing", "h2") is False


# ── PrefixCacheGate & call_llm_with_cache ──────────────────────────────────────


def test_prefix_gate_streaming_first_chunk_releases_follower_before_leader_ends():
    from prep.core.prefix_gate import PrefixCacheGate, call_llm_with_cache

    gate = PrefixCacheGate(enabled=True, warm_timeout_s=5.0)
    leader_allow_finish = threading.Event()
    follower_ran_while_leader_still_active = threading.Event()
    leader_in_flight = threading.Event()
    call_order: list[str] = []

    class _StreamingStubLLM:
        def generate(self, prompt="", system="", prompt_cache_key=None, on_first_chunk=None, **kw):
            if "leader" in prompt:
                leader_in_flight.set()
                if on_first_chunk is not None:
                    on_first_chunk()
                # Wait until follower finishes before returning!
                assert leader_allow_finish.wait(timeout=3.0)
                call_order.append(f"leader:{prompt_cache_key}")
                return "leader-ok", 10
            call_order.append(f"follower:{prompt_cache_key}")
            if leader_in_flight.is_set():
                follower_ran_while_leader_still_active.set()
            leader_allow_finish.set()
            return "follower-ok", 10

    llm = _StreamingStubLLM()
    key = "prep:test:proj:abc"

    def _run_worker(tag: str) -> str:
        is_leader = gate.claim_leader()
        if not is_leader:
            gate.wait_for_warm()
        try:
            res, _ = call_llm_with_cache(
                llm,
                prompt=tag,
                prompt_cache_key=key,
                on_first_chunk=gate.mark_warm if is_leader else None,
            )
            return res
        finally:
            if is_leader:
                gate.mark_warm()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_leader = pool.submit(_run_worker, "leader-task")
        assert leader_in_flight.wait(timeout=2.0)
        f_follower = pool.submit(_run_worker, "follower-task")
        assert f_follower.result(timeout=3.0) == "follower-ok"
        assert f_leader.result(timeout=3.0) == "leader-ok"

    assert follower_ran_while_leader_still_active.is_set()
    assert call_order[0] == f"follower:{key}"
    assert call_order[1] == f"leader:{key}"


def test_prefix_gate_leader_error_releases_waiter_and_stub_without_kwargs():
    from prep.core.prefix_gate import PrefixCacheGate, call_llm_with_cache

    gate = PrefixCacheGate(enabled=True, warm_timeout_s=5.0)
    released = threading.Event()

    class _StrictSignatureStub:
        def generate(self, prompt: str):  # no **kwargs, no prompt_cache_key/on_first_chunk
            raise RuntimeError("boom")

    stub = _StrictSignatureStub()
    is_leader = gate.claim_leader()
    assert is_leader is True

    def _follower():
        assert gate.wait_for_warm() is True
        released.set()

    t = threading.Thread(target=_follower)
    t.start()
    try:
        with pytest.raises(RuntimeError, match="boom"):
            call_llm_with_cache(
                stub, "hello", prompt_cache_key="k", on_first_chunk=gate.mark_warm,
            )
    finally:
        if is_leader:
            gate.mark_warm()
    t.join(timeout=2.0)
    assert released.is_set()


# ── Capability-Driven Swarm Eligibility ────────────────────────────────────────


def test_swarm_registry_capability_driven_and_subq():
    from prep.core.swarm_registry import SwarmTier, get_swarm_tier, is_frontier

    assert get_swarm_tier("openai-compatible", "subq-savant-1.4") == SwarmTier.BOTH
    assert is_frontier("openai-compatible", "subq-savant-1.4") is True
    assert get_swarm_tier("openai-compatible", "subq-snap-1.3") == SwarmTier.UNSUITABLE
    assert get_swarm_tier("google", "gemini-2.5-pro") == SwarmTier.COORDINATOR
    assert is_frontier("google", "gemini-2.5-pro") is True

    # Unknown cloud model with >=128K window in model_context_cache becomes BOTH automatically.
    fake_cfg = {
        "llm_config": {
            "model_context_cache": {"custom-vendor-256k": 262_144, "custom-vendor-2m": 2_000_000},
        },
    }
    with patch("prep.core.model_capabilities._load_ui_config_safe", return_value=fake_cfg):
        assert get_swarm_tier("openai-compatible", "custom-vendor-256k", endpoint_url="https://api.vendor.ai/v1") == SwarmTier.BOTH
        assert is_frontier("openai-compatible", "custom-vendor-256k", endpoint_url="https://api.vendor.ai/v1") is False
        assert is_frontier("openai-compatible", "custom-vendor-2m", endpoint_url="https://api.vendor.ai/v1") is True

    # Local Ollama / LM Studio remain unsuitable even with large names.
    assert get_swarm_tier("ollama", "llama3.3:70b") == SwarmTier.UNSUITABLE
    assert get_swarm_tier("ollama", "qwen3:32b") == SwarmTier.UNSUITABLE
    assert get_swarm_tier("lm-studio", "kimi-k2.5") == SwarmTier.UNSUITABLE


# ── Stage 13: Cache-First Concept Generate Prompts & Graph Edge Verification ───


def test_concept_generate_cache_first_shared_prefix_across_scopes():
    from prep.core.concept_generate_grounding import build_worker_scopes
    from prep.core.concept_generate_prompt import (
        build_generate_shared_prefix,
        build_worker_payload,
        build_worker_prompt,
    )
    from prep.core.concept_synthesizer import Grounding, SYNTH_SYSTEM_PROMPT
    from prep.core.docs_grounding import DiscoveredDoc, DocsGrounding

    grounding = Grounding(
        project_name="ScaleProj",
        atlas_summary="Root Atlas Overview.",
        segment_atlases=[{"name": f"seg{i}", "file_count": 10, "content": "C" * 5000} for i in range(12)],
        top_hub_files=[{"path": f"src/h{i}.py", "importing_subsystems": 4, "in_degree": 20 - i, "out_degree": 3} for i in range(30)],
        module_summaries=[{"name": f"mod{i}", "files": [f"f{i}.py"], "summary": "S"} for i in range(60)],
        rationale_clusters=[
            {"title": "Security guard", "category": "security", "anchors": ["src/h0.py"], "content": "Because X"},
            {"title": "Brand rule", "category": "brand", "anchors": ["src/h1.py"], "content": "Because Y"},
            {"title": "Arch flow", "category": "architecture", "anchors": ["src/h2.py"], "content": "Because Z"},
        ],
        source_slices={f"src/h{i}.py": "def fn(): pass\n" * 200 for i in range(40)},
    )
    docs = DocsGrounding(
        version=1, generated_at=0,
        docs=[DiscoveredDoc("ARCH.md", 0.9, ("convention",), 5, 1000, "Excerpt", ("H1",))],
        total_candidates_considered=1, selected_count=1,
    )

    scopes = build_worker_scopes(3)
    prefixes = []
    prompts_by_scope = {}
    for s in scopes:
        payload = build_worker_payload(s, grounding=grounding, docs=docs)
        shared = build_generate_shared_prefix(payload, window_tokens=1_048_576)
        prefixes.append(shared)
        sys_p, usr_p = build_worker_prompt(payload, window_tokens=1_048_576)
        prompts_by_scope[s.label] = (sys_p, usr_p, shared)

    # All 3 scopes share identical prefix at byte 0 of both system & user prompts!
    assert len(set(prefixes)) == 1
    assert "CODE MODULES & ARCHITECTURE (60 of 60" in prefixes[0]
    for label, (sys_p, usr_p, shared) in prompts_by_scope.items():
        assert sys_p.startswith(SYNTH_SYSTEM_PROMPT)
        assert usr_p.startswith(shared)
        assert f"YOUR DIMENSION: {label}" in usr_p[len(shared):]


def test_validate_swarm_reflexion_edge_verification(tmp_path: Path):
    from prep.core.concept_synthesizer import SynthesizedConcept
    from prep.core.concept_validate_swarm import _verify_candidate_graph_edges
    from prep.core.archeology.reflexion_verifier import index_edges

    edges = [
        {"source": "file:src/a.py", "target": "file:src/b.py", "kind": "imports"},
        {"source": "sym:f@src/a.py:10", "target": "sym:g@src/b.py:20", "kind": "calls"},
    ]
    parser_idx = index_edges(edges, inferred=False)
    inferred_idx = index_edges(edges, inferred=True)

    cand = SynthesizedConcept(
        title="A calls B", content="...", category="architecture",
        tier="T3", tier_pairwise="closer_to_higher",
        anchors=("src/a.py", "src/b.py"),
    )
    summary = _verify_candidate_graph_edges(cand, parser_idx, inferred_idx)
    assert "verified parser edges between anchors:" in summary
    assert "src/a.py -> src/b.py" in summary


def test_concept_seeder_clean_formatting_and_1m_packed_collapse(tmp_path: Path):
    from types import SimpleNamespace
    from prep.core.concept_seeder import _format_module_context_for_prompt, seed_concepts_swarm
    from prep.services.pipeline.scheduler import pipeline_scheduler

    formatted = _format_module_context_for_prompt(
        {"name": "Auth", "summary": "Auth logic", "relevant_docs": [{"path": "d.md", "excerpt": "X" * 500}]},
        max_chars=120,
    )
    assert formatted.endswith("...")
    assert not formatted.lstrip().startswith("{")

    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    mods_file = idx_dir / "trace_modules.jsonl"
    mods_file.write_text(
        "\n".join(json.dumps({"module_id": f"m{i}", "name": f"Mod{i}", "member_files": [f"f{i}.py"], "summary": "S"}) for i in range(8)) + "\n",
        encoding="utf-8",
    )

    calls = []

    class _Fake4MLLM:
        provider = "openai-compatible"
        model = "subq-savant-1.4"
        endpoint_id = None
        endpoint_url = "https://api.subq.ai/v1"

        def generate(self, prompt="", **kw):
            calls.append(kw.get("prompt_cache_key"))
            return json.dumps({
                "concepts": [{"title": "Claim X because Y", "content": "Because.", "category": "architecture", "anchors": ["f0.py"]}],
                "questions": [],
            }), 500

    fake_proj = SimpleNamespace(name="P", path=str(tmp_path))
    with (
        patch("prep.services.project_helpers.require_project", return_value=fake_proj),
        patch("prep.core.project_registry.project_index_dir", return_value=idx_dir),
        patch("prep.core.concept_seeder._get_seeder_llm", return_value=_Fake4MLLM()),
        patch("prep.services.pipeline.scheduler.is_swarm_active_for_stage", return_value=True),
        patch.object(pipeline_scheduler, "full_budget_for_swarm", return_value=5),
        patch("prep.services.concept_store.concept_store.save_many", return_value=(1, 0)),
    ):
        res = seed_concepts_swarm("p1")

    assert res["status"] == "success"
    assert res["batches_executed"] == 1
    assert len(calls) == 1
    assert calls[0] and calls[0].startswith("prep:concept_seed_batched:p1:")


# ── Stage 14: Audit Deterministic Inventory + Shared Prefix + Source Grounding ─


def test_audit_inventory_deterministic_and_shared_cached_prefix(tmp_path: Path):
    from prep.core.audit.models import AuditContext, AuditResult, Finding
    from prep.core.audit.prompts import AUDIT_SHARED_SYSTEM
    from prep.core.audit.synthesizer import AuditSynthesizer

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "hub.py").write_text("def core_fn():\n    return 42\n", encoding="utf-8")

    file_nodes = {
        f"file:src/f{i}.py": {"kind": "file", "file_path": f"src/f{i}.py", "line_count": 20 + i}
        for i in range(120)
    }
    file_nodes["file:src/hub.py"] = {"kind": "file", "file_path": "src/hub.py", "line_count": 100}
    ctx = AuditContext(
        nodes=file_nodes,
        edges=[{"source": f"file:src/f{i}.py", "target": "file:src/hub.py", "kind": "imports"} for i in range(5)],
        modules=[{"name": "core", "member_files": ["src/hub.py"], "summary": "Core module"}],
        project_root=tmp_path,
        index_dir=tmp_path,
    )
    res = AuditResult(
        findings=[Finding(analyzer="tech_debt", severity="critical", category="quality", title="Fix hub", description="Desc", file_paths=["src/hub.py"])],
        errors=[], duration_ms=1.0,
    )

    recorded_calls = []

    class _Fake1MLLM:
        provider = "openai-compatible"
        model = "subq-savant-1.4"
        endpoint_id = None
        endpoint_url = "https://api.subq.ai/v1"

        def generate(self, prompt="", system="", prompt_cache_key=None, **kw):
            recorded_calls.append({"prompt": prompt, "system": system, "cache_key": prompt_cache_key})
            return "## Report\nContent referencing src/hub.py", 100

    synth = AuditSynthesizer(_Fake1MLLM(), project_name="AuditProj")
    docs = synth.synthesize_all(res, ctx, concurrency=4)
    doc_map = {d.name: d for d in docs}

    # Inventory generated deterministically across ALL 121 files with ZERO LLM call!
    assert "COMPONENT_INVENTORY" in doc_map
    assert "`src/hub.py`" in doc_map["COMPONENT_INVENTORY"].content
    assert "`src/f119.py`" in doc_map["COMPONENT_INVENTORY"].content
    assert len(recorded_calls) == 4

    # All 4 LLM reports share identical system, cache key, and source-grounded prefix!
    assert len({c["system"] for c in recorded_calls}) == 1
    assert recorded_calls[0]["system"] == AUDIT_SHARED_SYSTEM
    assert len({c["cache_key"] for c in recorded_calls}) == 1
    prefixes = [c["prompt"].split("\n\nREPORT TASK:")[0] for c in recorded_calls]
    assert len(set(prefixes)) == 1
    assert "=== src/hub.py" in prefixes[0]


# ── Stage 8/11, Goalposts, Stages, & Locality ──────────────────────────────────


def test_atlas_constant_system_cluster_cache_layout_goalposts_and_stages(tmp_path: Path):
    from prep.core.atlas.prompts import SEGMENT_ATLAS_SYSTEM
    from prep.core.atlas.generator import CodebaseAtlas
    from prep.core.cluster import MODULE_SYNTHESIS_PROMPT
    from prep.core.goalposts_planner import GoalpostsPlanner
    from prep.core.model_locality import CloudModelBlockedError, arm_client_locality_gate
    from prep.services.pipeline.stages import STAGE_INPUT_FILES, StageId

    # 1. SEGMENT_ATLAS_SYSTEM is constant even when formatted with varying target_chars.
    assert SEGMENT_ATLAS_SYSTEM.format(target_chars=1000, max_chars=1300) == SEGMENT_ATLAS_SYSTEM.format(target_chars=5000, max_chars=6500)

    # 2. MODULE_SYNTHESIS_PROMPT puts static rules before dynamic cluster placeholders.
    assert MODULE_SYNTHESIS_PROMPT.index("NAMING RULES") < MODULE_SYNTHESIS_PROMPT.index("{cluster_name}")

    # 3. INFERRED_EDGES input dependencies fixed (no trace_augmented.jsonl).
    assert "trace_augmented.jsonl" not in STAGE_INPUT_FILES[StageId.INFERRED_EDGES]
    assert "trace_nodes.jsonl" in STAGE_INPUT_FILES[StageId.INFERRED_EDGES]

    # 4. Atlas 1M source grounding helper includes hub source files.
    (tmp_path / "hub.py").write_text("def anchor():\n    return 1\n", encoding="utf-8")

    class _FakeLLM:
        provider = "openai-compatible"
        model = "subq-savant-1.4"
        endpoint_id = None
        endpoint_url = "https://api.subq.ai/v1"

    atlas = CodebaseAtlas(tmp_path, llm=_FakeLLM(), project_root=tmp_path)
    from prep.core.prompt_budget import budget_for_client
    src_blk = atlas._format_hub_source_grounding(["hub.py"], budget=budget_for_client(_FakeLLM(), 8192))
    assert "=== hub.py" in src_blk

    # 5. Goalposts scales atlas beyond 6K at 1M and forwards endpoint context.
    idx = tmp_path / "idx_gp"
    idx.mkdir()
    (idx / "atlas.json").write_text(json.dumps({"content": "ATLAS_BODY_" + ("A" * 12_000)}), encoding="utf-8")
    seen_gp = {}

    class _GpLLM(_FakeLLM):
        def generate(self, prompt="", **kw):
            seen_gp["prompt"] = prompt
            return json.dumps({"_reasoning": "r", "proposals": [], "questions": []}), 50

    planner = GoalpostsPlanner(idx, _GpLLM())
    planner.generate(product_intent="intent")
    assert len(seen_gp["prompt"]) > 12_000

    # 6. arm_client_locality_gate refuses cloud clients on require_local_models repos.
    cfg_dir = tmp_path / ".sourceprep"
    cfg_dir.mkdir()
    (cfg_dir / "team_config.json").write_text(json.dumps({"admin_policy": {"model": {"require_local_models": True}}}), encoding="utf-8")
    with pytest.raises(CloudModelBlockedError):
        arm_client_locality_gate(_FakeLLM(), tmp_path, context="audit")


# ── Reviewer Fixup Regression Tests ───────────────────────────────────────────


def test_review_fixes_system_cache_invariance_telemetry_lifo_cancel_narrative_and_chunk(tmp_path: Path):
    from prep.core.augmenter import AugmentResult, TraceAugmenter
    from prep.core.batch_profiles import PROFILE_LARGE
    from prep.core.concept_generate_grounding import build_worker_scopes
    from prep.core.concept_generate_prompt import build_worker_payload, build_worker_prompt
    from prep.core.concept_seeder import seed_concepts
    from prep.core.concept_synthesizer import Grounding
    from prep.core.docs_grounding import DocsGrounding
    from prep.core.llm_client import LLMClient
    from prep.services.cancellation import PipelineCancelledError
    from prep.services.token_telemetry import get_active_telemetry_context, set_telemetry_context

    # 1. include_scope_in_system=False makes system prompt byte-identical across workers.
    g = Grounding(project_name="CacheProj", atlas_summary="Atlas")
    d = DocsGrounding(version=1, generated_at=0, docs=[], total_candidates_considered=0, selected_count=0)
    sys_prompts = {
        build_worker_prompt(build_worker_payload(s, grounding=g, docs=d), include_scope_in_system=False)[0]
        for s in build_worker_scopes(3)
    }
    assert len(sys_prompts) == 1

    # 2. Cross-thread non-LIFO set_telemetry_context leaves thread B's _fallback_ctx intact when A exits first.
    a_entered = threading.Event()
    b_entered = threading.Event()
    a_exited = threading.Event()
    allow_b_exit = threading.Event()

    def _thread_a():
        with set_telemetry_context("projA", "taskA"):
            a_entered.set()
            assert b_entered.wait(timeout=2.0)
        a_exited.set()

    def _thread_b():
        assert a_entered.wait(timeout=2.0)
        with set_telemetry_context("projB", "taskB"):
            b_entered.set()
            assert allow_b_exit.wait(timeout=2.0)

    ta = threading.Thread(target=_thread_a)
    tb = threading.Thread(target=_thread_b)
    ta.start()
    tb.start()
    assert a_exited.wait(timeout=2.0)
    ta.join(timeout=2.0)
    active = get_active_telemetry_context()
    assert active == {"project_id": "projB", "task_id": "taskB"}
    allow_b_exit.set()
    tb.join(timeout=2.0)
    assert get_active_telemetry_context() is None

    # 3. seed_concepts re-raises PipelineCancelledError instead of falling back sequentially.
    with (
        patch("prep.core.concept_seeder.seed_concepts_swarm", side_effect=PipelineCancelledError("cancelled")),
        patch("prep.core.concept_seeder._seed_concepts_sequential") as seq_mock,
    ):
        with pytest.raises(PipelineCancelledError):
            seed_concepts("p1", prefer_swarm=True)
        seq_mock.assert_not_called()

    # 4. Narrative multi-item batch processes all parsed entries without overwriting last item.
    idx_aug = tmp_path / "aug_idx"
    idx_aug.mkdir()
    doc_a = tmp_path / "a.md"
    doc_b = tmp_path / "b.md"
    doc_a.write_text("# Doc A\nAlpha content\n", encoding="utf-8")
    doc_b.write_text("# Doc B\nBeta content\n", encoding="utf-8")

    class _NarrLLM:
        provider = "openai-compatible"
        model = "subq-savant-1.4"
        endpoint_id = None
        endpoint_url = "https://api.subq.ai/v1"

        def generate(self, *a, **kw):
            return json.dumps([
                {"id": 1, "summary": "Summary A", "doc_type": "guide", "doc_status": "active", "confidence": 0.9},
                {"id": 2, "summary": "Summary B", "doc_type": "reference", "doc_status": "active", "confidence": 0.9},
            ]), 100

    aug = TraceAugmenter(index_dir=idx_aug, repo_root=str(tmp_path), llm_client=_NarrLLM(), batch_profile=PROFILE_LARGE)
    node_a = {"id": "file:a.md", "kind": "file", "file_path": "a.md", "language": "markdown", "file_size": 30}
    node_b = {"id": "file:b.md", "kind": "file", "file_path": "b.md", "language": "markdown", "file_size": 30}
    nodes_by_id = {"file:a.md": node_a, "file:b.md": node_b}
    augmented_out = {}
    res = AugmentResult()
    done = aug._augment_files_batched(
        [node_a, node_b], [], nodes_by_id, augmented_out, res, done=0, total_work=2,
    )
    assert done == 2
    assert res.augmented == 2
    assert res.synthetic == 0
    assert augmented_out["file:b.md"].summary == "Summary B"

    # 5. LLMClient.generate guarantees on_first_chunk fires for non-OpenAI provider (e.g., anthropic).
    fired = []
    client = LLMClient(endpoint_url="https://api.anthropic.com", model="claude-sonnet-4-6", provider="anthropic", api_key="k")
    with patch.object(client, "_generate_internal", return_value=("ok", 5)):
        client.generate("hi", on_first_chunk=lambda: fired.append(True))
    assert fired == [True]
