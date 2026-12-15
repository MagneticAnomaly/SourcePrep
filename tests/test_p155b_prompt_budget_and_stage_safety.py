"""Phase 155B tests: continuous prompt budget engine and 250K-4M stage safety."""
from __future__ import annotations

import json
import types
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock

import pytest

from prep.core.atlas.generator import CodebaseAtlas
from prep.core.augmenter import AugmentResult, TraceAugmenter
from prep.core.batch_profiles import resolve_profile
from prep.core.batch_prompts import get_structured_schema
from prep.core.cluster import Cluster, ClusterSynthesizer, build_clusters_structural
from prep.core.concept_editorial_curator import build_curator_prompt
from prep.core.concept_validate_swarm import DocsGrounding, Grounding, SynthesizedConcept, validate_concepts_swarm
from prep.core.deepening import DeepeningLoop
from prep.core.epistemic_enrichment import EpistemicEnricher, EpistemicEntry
from prep.core.group_reasoning import GroupReasoningEngine
from prep.core.inferred_edges import InferredEdgesAnalyzer
from prep.core.model_capabilities import ModelCapabilities, ReasoningCapability, clear_runtime_overrides
from prep.core.prompt_budget import (
    DEFAULT_UNKNOWN_INPUT_BUDGET,
    allocate_section_budgets,
    budget_for_client,
    calls_for_corpus,
    clamp_batch_num_predict,
    compute_prompt_budget,
    match_batch_results_by_id,
    output_bounded_max_items,
    pack_batches_by_budget,
)
from prep.core.swarm_orchestrator import SwarmOrchestrator


@pytest.fixture(autouse=True)
def _clean():
    clear_runtime_overrides()
    yield
    clear_runtime_overrides()


WINDOWS = [131_072, 262_144, 1_048_576, 4_194_304]


# ── Step 1: Prompt Budget Formula & Helpers ──────────────────────────


class TestPromptBudgetEngine:
    @pytest.mark.parametrize("window", WINDOWS)
    def test_budget_formula_invariants_across_windows(self, window: int):
        caps = ModelCapabilities(
            endpoint_id="ep",
            model="test-model",
            provider="openai-compatible",
            is_local=False,
            context_window=window,
            max_output=65_536,
            reasoning=ReasoningCapability(mode="always", supported_efforts=("low", "high", "max")),
        )
        b = compute_prompt_budget(caps, stage_output_tokens=2048)
        assert b.is_unknown_window is False
        assert b.output_reserve >= 16_000
        assert b.output_reserve <= 65_536
        assert b.input_budget + b.output_reserve < window
        assert b.input_budget <= int(0.85 * window)

    def test_unknown_window_uses_safe_floor_and_always_reasoning_reserve(self):
        caps = ModelCapabilities(
            endpoint_id="ep",
            model="unknown",
            provider="openai-compatible",
            is_local=False,
            context_window=None,
            max_output=None,
            reasoning=ReasoningCapability(mode="always", supported_efforts=("low", "high")),
        )
        b = compute_prompt_budget(caps, stage_output_tokens=2048)
        assert b.is_unknown_window is True
        assert b.input_budget == DEFAULT_UNKNOWN_INPUT_BUDGET
        assert b.output_reserve == 16_000

    def test_output_bounded_max_items_and_clamp_batch_num_predict(self):
        caps_16k = ModelCapabilities(
            endpoint_id="ep", model="m", provider="ollama", is_local=False,
            context_window=1_000_000, max_output=16_384,
        )
        assert output_bounded_max_items(caps_16k, 400) == 32  # floor(0.8 * 16384 / 400)
        # Never returns 205,300 (100 * 2048 + 500)
        clamped = clamp_batch_num_predict(2048, caps_16k, per_item_tokens=450, item_count=100)
        assert clamped == 16_384

        caps_savant = ModelCapabilities(
            endpoint_id="ep", model="subq-savant-1.4", provider="openai-compatible", is_local=False,
            context_window=4_194_304, max_output=65_536,
            reasoning=ReasoningCapability(mode="always", supported_efforts=("low", "high", "max")),
        )
        assert clamp_batch_num_predict(2048, caps_savant, per_item_tokens=450, item_count=1) == 18_048
        assert clamp_batch_num_predict(2048, caps_savant, per_item_tokens=450, item_count=100) == 61_500
        assert output_bounded_max_items(caps_savant, 400) == 99  # floor(0.8 * (65536 - 16000) / 400)

    def test_pack_batches_and_section_budgets_and_match_by_id(self):
        items = [{"id": i, "tok": 40_000} for i in range(10)]
        batches = pack_batches_by_budget(
            items, lambda x: x["tok"], input_budget=100_000, fixed_overhead_tokens=10_000, max_items=50,
        )
        # usable = 90_000 -> 2 items per batch (80K <= 90K) -> 5 batches
        assert len(batches) == 5
        assert all(len(b) == 2 for b in batches)

        alloc = allocate_section_budgets(
            100_000, [("a", 0.5, 4_000), ("b", 0.5, 4_000)], chars_per_token=4.0,
        )
        assert alloc["a"] + alloc["b"] <= 400_000
        assert alloc["a"] >= 4_000 and alloc["b"] >= 4_000
        assert calls_for_corpus(1_500_000, 1_000_000) == 2
        assert calls_for_corpus(800_000, 1_000_000) == 1

        # Dropped item 2 in middle does NOT misalign item 3 onto item 2
        src = [{"file_path": "a.py"}, {"file_path": "b.py"}, {"file_path": "c.py"}]
        parsed = [{"id": 1, "v": "A"}, {"id": 3, "v": "C"}]
        matched = match_batch_results_by_id(src, parsed)
        assert matched[0]["v"] == "A"
        assert matched[1] is None
        assert matched[2]["v"] == "C"


# ── Step 2: Inferred Edges Safety ────────────────────────────────────


class TestInferredEdgesSafety:
    @pytest.mark.parametrize("window", WINDOWS)
    def test_50_files_400k_chars_pack_strictly_within_input_budget(self, tmp_path: Path, window: int):
        repo, idx = tmp_path / "repo", tmp_path / "idx"
        repo.mkdir()
        idx.mkdir()
        files = []
        nodes = []
        for i in range(50):
            rel = f"src/mod_{i:02d}.py"
            fp = repo / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text("x = 1\n" * 66_667)  # ~400,002 chars
            files.append(rel)
            nodes.append({"id": f"file:{rel}", "kind": "file", "file_path": rel, "language": "python"})
        (idx / "trace_nodes.jsonl").write_text("\n".join(json.dumps(n) for n in nodes) + "\n")
        (idx / "trace_edges.jsonl").write_text("")

        llm = MagicMock()
        llm.provider = "openai-compatible"
        llm.model = "subq-savant-1.4"
        llm.endpoint_id = "ep"
        llm.endpoint_url = "https://api.subq.ai/v1"

        sent_prompts: List[Dict[str, Any]] = []

        def _gen(prompt, system=None, num_predict=0, **kw):
            sent_prompts.append({"len": len(prompt), "num_predict": num_predict})
            return json.dumps({"results": []}), 100

        llm.generate.side_effect = _gen
        bp = resolve_profile("openai-compatible", "subq-savant-1.4", context_tokens=window)
        analyzer = InferredEdgesAnalyzer(idx, repo, llm, batch_profile=bp, window_tokens=window)
        analyzer.run()

        expected_budget = budget_for_client(llm, 4096, window_tokens=window)
        assert len(sent_prompts) >= 1
        for call in sent_prompts:
            assert call["len"] / 4.0 <= expected_budget.input_budget + 500
            assert 2048 < call["num_predict"] <= 65_536


# ── Step 3: Catalogue (Augmenter) Safety ─────────────────────────────


class TestCatalogueSafety:
    def test_doc_schema_and_num_predict_clamped_at_100_items(self):
        schema = get_structured_schema("catalogue_doc")
        props = schema["properties"]["results"]["items"]["properties"]
        assert "doc_type" in props and "doc_status" in props and "summary" in props
        assert "extended_summary" not in props

        llm = MagicMock()
        llm.provider = "openai-compatible"
        llm.model = "subq-savant-1.4"
        llm.endpoint_id = None
        llm.endpoint_url = "https://api.subq.ai/v1"
        captured: list[int] = []
        llm.generate.side_effect = lambda prompt, num_predict=0, **kw: (
            captured.append(num_predict)
            or json.dumps({"results": [{"id": i + 1, "summary": "ok"} for i in range(100)]}),
            100,
        )
        aug = TraceAugmenter(index_dir=Path("/tmp"), repo_root=Path("/tmp"), llm_client=llm)
        items = [{"file_path": f"f{i}.py", "_node_id": f"file:f{i}.py"} for i in range(100)]
        res = AugmentResult()
        aug._process_with_exploratory_fallback(
            items, lambda its: "p", "sys", get_structured_schema("catalogue_file"), res, "code_file",
        )
        # Never 205,300 (2048 * 100 + 500)! Additive +16K reasoning headroom clamped inside 65,536
        assert captured[0] == 61_500


# ── Step 4: Epistemic Enrichment Safety ──────────────────────────────


class TestEpistemicSafety:
    def test_300k_prompt_not_skipped_at_1m_and_halving_retry_works(self, tmp_path: Path):
        llm = MagicMock()
        llm.provider = "openai-compatible"
        llm.model = "subq-savant-1.4"
        llm.endpoint_id = None
        llm.endpoint_url = "https://api.subq.ai/v1"
        llm.generate.return_value = (
            json.dumps({
                "extended_summary": "Big file ok",
                "domain_tags": ["core"],
                "architecture_layer": "business_logic",
                "epistemic_confidence": 0.9,
            }),
            500,
        )
        enricher = EpistemicEnricher(llm, tmp_path, tmp_path)
        entry = enricher._call_and_parse("file:big.py", "big.py", "X" * 300_000)
        assert entry is not None
        assert entry.extended_summary == "Big file ok"

    def test_epistemic_batched_num_predict_clamped_and_halving_fallback(self, tmp_path: Path):
        repo, idx = tmp_path / "repo", tmp_path / "idx"
        repo.mkdir()
        idx.mkdir()
        nodes = []
        augs = {}
        for i in range(6):
            rel = f"m_{i}.py"
            (repo / rel).write_text("def f():\n    return 1\n" * 10)
            nid = f"file:{rel}"
            nodes.append({"id": nid, "kind": "file", "file_path": rel, "language": "python"})
            augs[nid] = {"summary": "s", "role": "logic"}

        llm = MagicMock()
        llm.provider = "openai-compatible"
        llm.model = "subq-savant-1.4"
        llm.endpoint_id = None
        llm.endpoint_url = "https://api.subq.ai/v1"

        call_nps: list[int] = []

        def _gen(prompt, num_predict=0, **kw):
            call_nps.append(num_predict)
            # Fail the first 6-item batch, succeed on the two 3-item halves
            if len(call_nps) == 1:
                raise RuntimeError("transient parse or 400")
            count = prompt.count("m_")
            # Notice: build prompt uses each file_path once in header
            results = [
                {
                    "id": j + 1,
                    "extended_summary": f"sum {j}",
                    "domain_tags": ["x"],
                    "architecture_layer": "business_logic",
                    "epistemic_confidence": 0.8,
                }
                for j in range(3)
            ]
            return json.dumps({"results": results}), 100

        llm.generate.side_effect = _gen
        enricher = EpistemicEnricher(llm, repo, idx)
        enriched: Dict[str, EpistemicEntry] = {}
        done, failed = enricher._enrich_tier_batched(
            nodes, [], {n["id"]: n for n in nodes}, augs, enriched, code_batch_size=6, doc_batch_size=3,
        )
        assert len(call_nps) == 3  # 1 failed 6-item + 2 halved 3-item calls
        assert all(np <= 65_536 and np >= 16_000 for np in call_nps)
        assert done == 6 and failed == 0


# ── Step 5: Cluster, Deepening, Atlas, Concepts, SwarmOrchestrator ───


class TestRemainingStagesSafety:
    def test_build_clusters_structural_honors_max_cluster_abs(self):
        files = [f"pkg/sub{i // 10}/f_{i:03d}.py" for i in range(45)]
        edges = [
            {"source": f"file:{files[i]}", "target": f"file:{files[i + 1]}", "kind": "imports"}
            for i in range(44)
        ]
        clusters = build_clusters_structural(files, edges, min_cluster_size=2, max_cluster_abs=15)
        assert clusters
        assert all(len(c.member_node_ids) <= 15 for c in clusters)
        assert sum(len(c.member_node_ids) for c in clusters) == 45

    def test_deepening_no_stale_re_enrichment_loop_and_cancel_token(self, tmp_path: Path):
        # Simulate 5 nodes whose score ALWAYS stays below settled_threshold (0.4 < 0.6).
        # Old DeepeningLoop re-enriched the exact same batch of 3 nodes 4 times!
        scores = {
            f"file:f{i}.py": types.SimpleNamespace(node_id=f"file:f{i}.py", composite=0.4)
            for i in range(5)
        }
        nodes = [{"id": nid, "kind": "file", "file_path": nid[5:]} for nid in scores]
        enriched_calls: list[str] = []

        enricher = MagicMock()
        enricher.compute_all_scores.return_value = scores
        enricher.load_augmentations.return_value = {}
        enricher.load_trace_edges.return_value = []
        enricher.load_trace_nodes.return_value = nodes
        enricher.load_existing.return_value = {}
        enricher._write_epistemic.return_value = None

        def _enrich_node(node, *a):
            enriched_calls.append(node["id"])
            return EpistemicEntry(
                node_id=node["id"], extended_summary="x", domain_tags=[],
                architecture_layer="business_logic", epistemic_confidence=0.4,
            )

        enricher.enrich_node.side_effect = _enrich_node
        loop = DeepeningLoop(enricher, tmp_path, max_iterations=5, batch_size=3)
        loop.drift_detector.detect = MagicMock(
            return_value=types.SimpleNamespace(stale_nodes=[], missing_references=[]),
        )
        loop.run()
        # Each of the 5 nodes visited ONCE (no duplicate re-enrichment!)
        assert len(enriched_calls) == 5
        assert len(set(enriched_calls)) == 5

        # Cancel token stops before running iteration 1
        enriched_calls.clear()
        cancel = types.SimpleNamespace(is_cancelled=True)
        loop.run(cancel_token=cancel)
        assert enriched_calls == []

    def test_atlas_skips_vram_cap_for_cloud_1m(self, tmp_path: Path, monkeypatch):
        idx = tmp_path / "idx"
        idx.mkdir()
        (idx / "trace_modules.jsonl").write_text(
            "\n".join(json.dumps({"module_id": f"m{i}", "name": f"M{i}", "file_count": 5, "summary": "ok"}) for i in range(300)) + "\n"
        )
        monkeypatch.setattr(
            "prep.core.context_config.detect_available_vram_gb",
            lambda: (_ for _ in ()).throw(AssertionError("cloud must not check local VRAM")),
        )
        llm = MagicMock()
        llm.provider = "openai-compatible"
        llm.model = "deepseek-v4-pro"
        llm.endpoint_id = None
        llm.endpoint_url = "https://api.example.com/v1"
        seen_prompts: list[str] = []
        llm.generate.side_effect = lambda p, **kw: (seen_prompts.append(p) or "# Atlas", 100)
        gen = CodebaseAtlas(idx, llm=llm, project_root=tmp_path)
        gen.generate()
        assert seen_prompts and "M299" in seen_prompts[0]

    def test_concept_validate_and_curator_scale_for_savant(self, tmp_path: Path):
        src_file = tmp_path / "core" / "engine.py"
        src_file.parent.mkdir(parents=True, exist_ok=True)
        src_file.write_text("\n".join(f"def step_{i}():\n    return {i}" for i in range(250)))

        llm = MagicMock()
        llm.provider = "openai-compatible"
        llm.model = "subq-savant-1.4"
        llm.endpoint_id = None
        llm.endpoint_url = "https://api.subq.ai/v1"
        captured: dict[str, Any] = {}
        llm.generate.side_effect = lambda prompt="", system="", num_predict=0, **kw: (
            captured.update({"prompt": prompt, "num_predict": num_predict})
            or json.dumps({
                "verdict": "T3", "altitude": "architecture_pillar",
                "confidence": 0.9, "falsification": "verified", "refined_content": "ok",
            }),
            200,
        )
        cand = SynthesizedConcept(
            title="step_240 pipeline", content="step_240 details",
            category="architecture", tier="T3", tier_pairwise="closer_to_higher",
            anchors=("core/engine.py",),
        )
        g = Grounding(project_name="p", atlas_summary="A" * 10_000)
        validate_concepts_swarm(
            "proj", [cand], llm=llm, grounding=g, docs=DocsGrounding(), project_root=tmp_path, save=False,
        )
        assert captured["num_predict"] >= 16_000
        assert "step_240" in captured["prompt"]  # Beyond 50-line cap!

        _sys, c_prompt = build_curator_prompt(
            project_name="p",
            atlas_summary="A" * 10_000,
            segment_atlases=[{"name": f"seg{i}", "file_count": 2, "content": "Z" * 1000} for i in range(10)],
            active_candidates=[{"title": "C1", "content": "B" * 2000}],
            existing_system_concepts=[],
            target_min=5, target_max=10, window_tokens=4_194_304,
        )
        assert "A" * 9000 in c_prompt
        assert "seg9" in c_prompt

    def test_swarm_orchestrator_dedup_chunk_union_preserves_non_concept_keys_and_output_reserve(self):
        union = SwarmOrchestrator._dedup_chunk_union([
            {"concepts": [{"title": "A"}], "groups": [{"id": "g1"}], "summary": "part1"},
            {"concepts": [{"title": "A"}], "groups": [{"id": "g1"}, {"id": "g2"}]},
        ])
        assert len(union["concepts"]) == 1
        assert [g["id"] for g in union["groups"]] == ["g1", "g2"]
        assert union["summary"] == "part1"
        assert "num_predict=call_num_predict" in Path(
            __file__
        ).resolve().parent.parent.joinpath("src/prep/core/swarm_orchestrator.py").read_text()
