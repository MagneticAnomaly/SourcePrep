"""Phase 155E Wave 3 regression tests: ultra-long context (250K/1M/4M) utilization + 32K Ollama Rule 1."""
from __future__ import annotations

import inspect
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


class _Subq4MClient:
    provider = "openai-compatible"
    model = "subq-savant-1.4"
    endpoint_id = "ep-subq-4m"
    endpoint_url = "https://api.subq.ai/v1"
    timeout = 600.0
    calls: list[dict]

    def __init__(self, response_text: str = "{}") -> None:
        self.calls = []
        self._resp = response_text

    def generate(self, prompt: str = "", **kwargs):
        self.calls.append({"prompt": prompt, **kwargs})
        return self._resp, 100


class _Ollama32KClient:
    provider = "ollama"
    model = "qwen3:32b"
    endpoint_id = "ep-local"
    endpoint_url = "http://localhost:11434"
    timeout = 120.0

    def __init__(self, response_text: str = "{}") -> None:
        self.calls: list[dict] = []
        self._resp = response_text

    def generate(self, prompt: str = "", **kwargs):
        self.calls.append({"prompt": prompt, **kwargs})
        return self._resp, 50


def test_w3_cluster_with_angle_scales_and_preserves_32k(tmp_path: Path) -> None:
    from prep.core.cluster import Cluster, ClusterSynthesizer
    from prep.core.epistemic_score import EpistemicEntry

    member_ids: list[str] = []
    epistemic: dict[str, EpistemicEntry] = {}
    for i in range(45):
        rel = f"pkg/mod_{i:02d}.py"
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(f"def fn_{i}():\n    return {i}\n", encoding="utf-8")
        nid = f"file:{rel}"
        member_ids.append(nid)
        epistemic[nid] = EpistemicEntry(
            node_id=nid,
            extended_summary=f"Summary {i}",
            domain_tags=[],
            architecture_layer="unknown",
        )

    cluster = Cluster(cluster_id="c1", primary_tag="core", member_node_ids=member_ids, all_tags={"core"})
    resp = json.dumps({"name": "Core", "summary": "Runs core routing.", "architecture_layers": ["core"]})

    # 4M client: sees all 45 files, source bundle, shared prefix, cache key, expanded max_chars
    c4m = _Subq4MClient(resp)
    synth4m = ClusterSynthesizer(c4m, tmp_path, project_id="p1", repo_root=tmp_path)
    synth4m._active_cluster_shared_prefix = "--- WORKSPACE CLUSTERS OVERVIEW ---\n" + ("X" * 8500)
    synth4m._active_cluster_cache_key = "prep:cluster_swarm:p1:abc"
    mod4m = synth4m.synthesize_cluster_with_angle(
        cluster, epistemic, [], naming_guidance="be clear", analysis_angle="flow", naming_constraints=[],
    )
    assert mod4m is not None
    assert "pkg/mod_44.py" in c4m.calls[0]["prompt"]
    assert "Member source implementations (line-numbered):" in c4m.calls[0]["prompt"]
    assert c4m.calls[0]["prompt"].startswith("--- WORKSPACE CLUSTERS OVERVIEW ---")
    assert c4m.calls[0]["max_chars"] == 12_000
    assert c4m.calls[0].get("prompt_cache_key") == "prep:cluster_swarm:p1:abc"

    # 32K Ollama client: preserves 30-file cap and no 1M source bundle
    c32 = _Ollama32KClient(resp)
    synth32 = ClusterSynthesizer(c32, tmp_path, project_id="p1", repo_root=tmp_path)
    mod32 = synth32.synthesize_cluster_with_angle(
        cluster, epistemic, [], naming_guidance="be clear", analysis_angle="flow", naming_constraints=[],
    )
    assert mod32 is not None
    assert "pkg/mod_44.py" not in c32.calls[0]["prompt"]
    assert "Member source implementations" not in c32.calls[0]["prompt"]


def test_w3_atlas_250k_to_4m_scaling_and_32k_rule1(tmp_path: Path) -> None:
    from prep.core.atlas.generator import CodebaseAtlas
    from prep.core.atlas.models import AtlasDocument, Segment
    from prep.core.prompt_budget import budget_for_client

    (tmp_path / "app.py").write_text("def main():\n    return 'ATLAS_ANCHOR'\n", encoding="utf-8")
    segments = [
        Segment(id="seg:1", name="pkg", dir_path="pkg", file_paths=["app.py"] + [f"f_{i}.py" for i in range(60)], file_count=61, module_ids=[], domain_tags=["core"]),
        Segment(id="seg:2", name="ui", dir_path="ui", file_paths=["app.py"], file_count=1, module_ids=[], domain_tags=["ui"]),
    ]

    # 32K stays empty for source grounding & keeps legacy segment output limit
    c32 = _Ollama32KClient("# Architecture\nDetails")
    a32 = CodebaseAtlas(tmp_path, llm=c32, project_root=tmp_path, project_name="P", project_id="p1")
    assert a32._format_hub_source_grounding(["app.py"], budget=budget_for_client(c32, 8192)) == ""
    t32, _ = a32._atlas_output_limits(61, kind="segment")
    assert t32 <= 1500

    # 4M enables hub source grounding >=250K, scales limits, and passes cache context to _generate_segment_atlas_with_angle
    c4m = _Subq4MClient("# Root Architecture\n" + ("R" * 900))
    a4m = CodebaseAtlas(tmp_path, llm=c4m, project_root=tmp_path, project_name="P", project_id="p1")
    assert "ATLAS_ANCHOR" in a4m._format_hub_source_grounding(["app.py"], budget=budget_for_client(c4m, 8192))
    t4m, _ = a4m._atlas_output_limits(61, kind="segment")
    assert t4m > 1500

    root_doc = AtlasDocument(
        content="ROOT " + ("X" * 8500),
        generated_at="",
        model="subq",
        file_count=62,
        module_count=2,
        char_count=8505,
        mode="root",
    )
    sp, ckey, gate = a4m._build_segment_cache_context(segments, [("app.py", 5)], root_doc, concurrency=2)
    assert sp.startswith("--- WORKSPACE ORIENTATION")
    assert ckey and gate is not None and gate.enabled is True
    a4m._active_segment_shared_prefix = sp
    a4m._active_segment_cache_key = ckey
    a4m._active_segment_prefix_gate = None
    doc = a4m._generate_segment_atlas_with_angle(
        segments[0], [], {}, {"file_count": 62}, [("app.py", 5)], segments,
        analysis_focus="data flow", cross_segment_hints=["calls ui"],
    )
    assert doc.content
    sent = c4m.calls[0]["prompt"]
    assert sent.startswith("--- WORKSPACE ORIENTATION")
    assert "f_59.py" in sent
    assert "ATLAS_ANCHOR" in sent


def test_w3_stage13_validate_docs_synthesizer_and_seeder(tmp_path: Path) -> None:
    from prep.core.concept_generate_dedup import load_or_build_docs_grounding
    from prep.core.concept_generate_prompt import _format_rationale_row
    from prep.core.concept_seeder import _relevant_docs_for_module
    from prep.core.concept_synthesizer import SynthesizedConcept, load_grounding
    from prep.core.concept_validate_prompt import build_validate_prompt
    from prep.core.docs_grounding import build_docs_grounding, write_docs_grounding

    # 1. concept_validate_prompt no longer chops >2K source or >1K doc excerpts and puts shared_prefix first
    cand = SynthesizedConcept(
        title="T",
        category="architecture",
        content="C",
        tier="T2",
        tier_pairwise=0.5,
        anchors=["a.py"],
    )
    src_long = "S" * 4500
    doc_long = "D" * 3500
    _sys, usr = build_validate_prompt(
        candidate=cand,
        related_source_excerpts=[{"path": "a.py", "excerpt": src_long}],
        related_doc_excerpts=[{"path": "README.md", "excerpt": doc_long}],
        shared_prefix="PROJECT PREFIX BLOCK",
    )
    assert usr.startswith("PROJECT PREFIX BLOCK")
    assert src_long in usr
    assert doc_long in usr

    # 2. docs_grounding & load_or_build_docs_grounding invalidate cache when (top_n, excerpt_chars) increases
    idx_dir = tmp_path / "idx"
    repo_root = tmp_path / "repo"
    idx_dir.mkdir()
    repo_root.mkdir()
    (repo_root / "README.md").write_text(
        "# Design\n\n" + "\n\n".join(f"Paragraph {i} " + ("word " * 180) for i in range(12)),
        encoding="utf-8",
    )
    small = build_docs_grounding("p1", project_root=repo_root, idx_dir=idx_dir)
    write_docs_grounding(small, idx_dir)
    assert small.top_n == 30 and small.excerpt_chars == 3000

    reloaded_same = load_or_build_docs_grounding("p1", idx_dir=idx_dir, project_root=repo_root)
    assert len(reloaded_same.docs[0].excerpt) <= 4500

    rebuilt_1m = load_or_build_docs_grounding(
        "p1", idx_dir=idx_dir, project_root=repo_root, window_tokens=1_000_000,
    )
    assert rebuilt_1m.top_n >= 80 and rebuilt_1m.excerpt_chars >= 16_000
    assert len(rebuilt_1m.docs[0].excerpt) > len(reloaded_same.docs[0].excerpt)

    # 3. concept_synthesizer.load_grounding scales atlas_summary & module summaries with window_tokens
    (idx_dir / "atlas.json").write_text(json.dumps({"content": "A" * 50_000}), encoding="utf-8")
    g32 = load_grounding("p1", idx_dir=idx_dir, project_root=repo_root)
    g1m = load_grounding("p1", idx_dir=idx_dir, project_root=repo_root, window_tokens=1_000_000)
    assert len(g32.atlas_summary) == 12_000
    assert len(g1m.atlas_summary) == 50_000

    # 4. _format_rationale_row scales beyond 200 chars when content_max_chars raised
    row_long = _format_rationale_row({"title": "X", "category": "c", "anchors": ["a.py"], "content": "Z" * 1000}, content_max_chars=800)
    assert "Z" * 800 in row_long

    # 5. _relevant_docs_for_module scales above 500 chars at >=1M
    class _FakeLinks:
        def get_docs(self, files):
            return ["README.md"]
    # direct check of function signature supporting window_tokens
    assert "window_tokens" in inspect.signature(_relevant_docs_for_module).parameters


def test_w3_stage9_deepening_and_enrich_code(tmp_path: Path) -> None:
    from prep.core.epistemic_enrichment import EpistemicEnricher

    lines = [f"line_{i} = {i}" for i in range(400)]
    (tmp_path / "target.py").write_text("\n".join(lines), encoding="utf-8")
    (tmp_path / "neighbor.py").write_text("def helper():\n    return 'NEIGHBOR_CODE'\n", encoding="utf-8")

    # 32K Ollama: 150-line chop and no raw neighbor source bundle
    c32 = _Ollama32KClient(json.dumps({"extended_summary": "S", "epistemic_confidence": 0.9}))
    e32 = EpistemicEnricher(c32, tmp_path, tmp_path / "idx32")
    e32._enrich_code({"id": "file:target.py", "file_path": "target.py", "language": "python"}, {}, "- neighbor.py: helper")
    assert "line_149 = 149" in c32.calls[0]["prompt"]
    assert "line_250 = 250" not in c32.calls[0]["prompt"]
    assert "NEIGHBOR_CODE" not in c32.calls[0]["prompt"]

    # 4M SubQ: reads full 400 lines (<4000 limit) AND attaches neighbor source bundle
    c4m = _Subq4MClient(json.dumps({"extended_summary": "S", "epistemic_confidence": 0.9}))
    e4m = EpistemicEnricher(c4m, tmp_path, tmp_path / "idx4m")
    e4m._enrich_code(
        {"id": "file:target.py", "file_path": "target.py", "language": "python"},
        {},
        "- neighbor.py: helper",
        neighbor_paths=["neighbor.py"],
    )
    assert "line_399 = 399" in c4m.calls[0]["prompt"]
    assert "NEIGHBOR_CODE" in c4m.calls[0]["prompt"]


def test_w3_stages_2_3_6_7_14_and_w35(tmp_path: Path) -> None:
    from prep.agents.custodian.engine import CustodianEngine
    from prep.agents.shared.models import CleanupCandidate
    from prep.core.audit.models import AuditContext, AuditResult, Finding
    from prep.core.audit.synthesizer import AuditSynthesizer
    from prep.core.batch_profiles import PROFILE_COMPACT, get_batch_concurrency
    from prep.core.batch_prompts import (
        build_batched_inferred_edges_prompt,
        build_batched_narrative_prompt,
    )
    from prep.core.epistemic_score import EpistemicEntry
    from prep.core.goalposts_planner import GoalpostsPlanner
    from prep.core.group_reasoning import GroupReasoningEngine
    from prep.core.inferred_edges import InferredEdgesAnalyzer
    from prep.core.prompt_budget import budget_for_client, match_batch_results_by_id
    from prep.core.swarm_orchestrator import SwarmOrchestrator, WorkerResult
    from prep.services.cancellation import PipelinePausedError

    # Stage 2: known_files BEFORE variable len(items); narrative preserves >2000; match handles "file"<->"file_path"
    p_edges = build_batched_inferred_edges_prompt(
        [{"file_path": "a.py", "language": "python", "source_code": "x=1"}], "a.py\nb.py",
    )
    assert p_edges.index("Known files in the codebase:") < p_edges.index("For each of the following 1 source files")

    p_narr = build_batched_narrative_prompt([{"file_path": "doc.md", "head": "N" * 4000}], max_head_chars=None)
    assert "N" * 4000 in p_narr

    matched = match_batch_results_by_id(
        [{"file_path": "pkg/a.py"}],
        [{"file": "pkg/a.py", "edges": [{"target_file": "b.py"}]}],
        path_key="file",
    )
    assert matched[0] is not None and matched[0]["edges"][0]["target_file"] == "b.py"

    # Stage 2: PipelinePausedError propagates out of _call_edge_batch instead of returning None
    idx = tmp_path / "edge_idx"
    idx.mkdir()
    (tmp_path / "a.py").write_text("import os\n" + ("def fn():\n    return 1\n" * 5), encoding="utf-8")
    (idx / "trace_nodes.jsonl").write_text(
        json.dumps({"id": "file:a.py", "kind": "file", "file_path": "a.py", "language": "python"}) + "\n"
    )
    (idx / "trace_edges.jsonl").write_text("")

    class _PauseLLM(_Subq4MClient):
        def generate(self, *a, **kw):
            raise PipelinePausedError("paused")

    det = InferredEdgesAnalyzer(idx, tmp_path, _PauseLLM(), batch_profile=PROFILE_COMPACT)
    try:
        det.run()
        assert False, "Expected PipelinePausedError to propagate"
    except PipelinePausedError:
        pass

    # Stage 7: GroupReasoningEngine attaches member sources at >=1M and raises clip limit
    (tmp_path / "g.py").write_text("def grp_fn():\n    return 'GROUP_SRC'\n", encoding="utf-8")
    c_grp = _Subq4MClient(json.dumps({"pattern": "pipe", "data_flow": "D" * 1200, "architectural_insight": "I" * 1200}))
    gre = GroupReasoningEngine(c_grp, idx, project_id="p1", repo_root=tmp_path)
    entry = gre.analyze_group(
        "g1",
        ["file:g.py"],
        {"file:g.py": EpistemicEntry(node_id="file:g.py", extended_summary="G", domain_tags=[], architecture_layer="unknown")},
        [],
    )
    assert entry is not None
    assert "GROUP_SRC" in c_grp.calls[0]["prompt"]
    assert len(entry.data_flow) == 1200

    # Stage 14: AuditSynthesizer includes atlas_segments & >200-char findings at >=250K
    seg_dir = idx / "atlas_segments"
    seg_dir.mkdir()
    (seg_dir / "seg_core.json").write_text(json.dumps({"dir_path": "src/core", "content": "SEGMENT_BODY"}))
    ctx = AuditContext(
        nodes={"file:a.py": {"kind": "file", "file_path": "a.py"}},
        edges=[], modules=[], atlas={"content": "ROOT_ATLAS"}, project_root=tmp_path, index_dir=idx,
    )
    res = AuditResult(findings=[Finding(analyzer="a", severity="critical", category="quality", title="F1", description="D" * 600, file_paths=["a.py"])])
    synth = AuditSynthesizer(c_grp, project_name="P", project_id="p1")
    prefix = synth._build_shared_audit_prefix(res, ctx, None, budget_for_client(c_grp, 8192))
    assert "SEGMENT_BODY" in prefix
    assert "D" * 600 in prefix

    # W3.5 Goalposts: _load_tech_debt_summary scales past 15/150 on 4M
    audit_dir = idx / "audit"
    audit_dir.mkdir(exist_ok=True)
    findings_list = [
        {"severity": "warning", "title": f"Find {i}", "description": "W" * 300, "file_paths": ["a.py"]}
        for i in range(25)
    ]
    (audit_dir / "findings.json").write_text(json.dumps({"findings": findings_list}))
    gp = GoalpostsPlanner(idx, c_grp)
    td = gp._load_tech_debt_summary()
    assert "Find 24" in td
    assert "W" * 300 in td

    # W3.5 Custodian: scales max_lines and populates import_list
    long_py = "\n".join(["import json", "from pathlib import Path"] + [f"x_{i} = {i}" for i in range(400)])
    (tmp_path / "dead.py").write_text(long_py, encoding="utf-8")
    core_mock = SimpleNamespace(_data=SimpleNamespace(_index_dir=idx, _project_root=tmp_path), project_id="p1", llm=c_grp, collab=None)
    cust = CustodianEngine(core=core_mock)
    seen_cust = {}

    def _cust_llm(prompt, **kw):
        seen_cust["prompt"] = prompt
        return json.dumps({"classification": "NEEDS_REVIEW", "reason": "kept"}), 10

    cust.verify_candidate(CleanupCandidate(file_path="dead.py", finding_id="f1", dependent_count=0), _cust_llm)
    assert "x_399 = 399" in seen_cust["prompt"]
    assert "This file imports: json, pathlib" in seen_cust["prompt"]

    # W3.5 SwarmOrchestrator: preserves synthesis_chunk_max_workers==200 and forwards endpoint_id in get_batch_concurrency
    orch = SwarmOrchestrator(coordinator_llm=c_grp, worker_llm=c_grp, concurrency=2)
    assert orch.synthesis_chunk_max_workers == 200
    assert orch._last_synthesis_chunk_count is None
    big_workers = [
        WorkerResult(item_id=f"w{i}", success=True, raw_output="{}", parsed={"blob": "X" * 2_000_000})
        for i in range(10)
    ]
    with patch.object(orch, "_synthesize_chunked", return_value=({"ok": True}, 10, None, 100, False)) as m_chunk:
        orch._synthesize(big_workers, "{worker_outputs}")
        m_chunk.assert_called_once()
        assert len(m_chunk.call_args.kwargs.get("chunks_override", [])) > 1

    with patch("prep.services.pipeline.scheduler.pipeline_scheduler.available_batch_workers_for_provider", return_value=7) as m_abw:
        got = get_batch_concurrency("openai-compatible", model="subq-savant-1.4", endpoint_id="ep-subq-4m")
        assert got == 7
        assert m_abw.call_args.kwargs.get("endpoint_id") == "ep-subq-4m"


def test_review_fixups_pause_cancel_abort_propagation_and_rule1_caps(tmp_path: Path, monkeypatch) -> None:
    """Verify P0/P1/P2 review fixups propagate PipelinePausedError/LLMRequestAborted cleanly."""
    import pytest
    from prep.core.atlas.generator import CodebaseAtlas
    from prep.core.augmenter import TraceAugmenter
    from prep.core.batch_profiles import PROFILE_COMPACT
    from prep.core.cluster import Cluster, ClusterSynthesizer
    from prep.core.concept_synthesizer import synthesize_concepts
    from prep.core.epistemic_enrichment import EpistemicEnricher
    from prep.core.group_reasoning import GroupReasoningEngine
    from prep.core.swarm_orchestrator import SwarmOrchestrator
    from prep.services.cancellation import PipelinePausedError
    from prep.services.pipeline.scheduler import PipelineScheduler

    class _RaisePauseLLM(_Subq4MClient):
        def generate(self, *a, **kw):
            raise PipelinePausedError("user paused")

    llm_p = _RaisePauseLLM()

    # P0 #1: Atlas generate() propagates PipelinePausedError instead of structural fallback
    atlas_idx = tmp_path / "atlas_idx"
    atlas_idx.mkdir()
    (atlas_idx / "trace_nodes.jsonl").write_text(json.dumps({"id": "file:a.py", "kind": "file", "file_path": "a.py"}) + "\n")
    (atlas_idx / "trace_edges.jsonl").write_text("")
    (atlas_idx / "trace_modules.jsonl").write_text(
        json.dumps({"module_id": "m1", "name": "Core", "summary": "Runs core.", "member_files": ["a.py"]}) + "\n"
    )
    atlas = CodebaseAtlas(atlas_idx, llm=llm_p, project_root=tmp_path, project_name="P", project_id="p1")
    with pytest.raises(PipelinePausedError):
        atlas.generate()

    # P0 #2: GroupReasoningEngine analyze_group & _synthesize_incremental propagate PipelinePausedError
    gre = GroupReasoningEngine(llm_p, atlas_idx, project_id="p1", repo_root=tmp_path)
    with pytest.raises(PipelinePausedError):
        gre.analyze_group("g1", ["file:a.py"], {}, [])
    from prep.core.group_reasoning import GroupReasoningEntry
    fake_entry = GroupReasoningEntry(
        group_id="g1", member_node_ids=["file:a.py"], pattern="p", data_flow="d",
        coupling_risks=[], blast_radius=[], architectural_insight="a", confidence=0.8,
        analyzed_at="", model="m",
    )
    with pytest.raises(PipelinePausedError):
        gre._synthesize_incremental({"g1": fake_entry}, llm_p)

    # P0 #3: ClusterSynthesizer batched/concurrent/reprompt propagate PipelinePausedError
    cs = ClusterSynthesizer(llm_p, atlas_idx, project_id="p1", batch_profile=PROFILE_COMPACT, repo_root=tmp_path)
    c_obj = Cluster(cluster_id="c1", primary_tag="core", member_node_ids=["file:a.py"], all_tags={"core"})
    with pytest.raises(PipelinePausedError):
        cs.synthesize_cluster(c_obj, {}, [])

    # P1 #4: EpistemicEnricher._call_and_parse propagates PipelinePausedError (shared by Stage 6 + Stage 9)
    ee = EpistemicEnricher(llm_p, tmp_path, atlas_idx, project_id="p1")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(PipelinePausedError):
        ee._enrich_code({"id": "file:a.py", "file_path": "a.py", "language": "python"}, {}, "(none)")

    # P1 #5: synthesize_concepts single-call fallback propagates PipelinePausedError
    with pytest.raises(PipelinePausedError):
        synthesize_concepts("p1", idx_dir=atlas_idx, project_root=tmp_path, llm=llm_p)

    # P1 #6: SwarmOrchestrator._llm_call_with_timeout propagates PipelinePausedError
    orch = SwarmOrchestrator(coordinator_llm=llm_p, worker_llm=llm_p, concurrency=1, project_id="p1")
    with pytest.raises(PipelinePausedError):
        orch._llm_call_with_timeout("hi", "sys", 0.1, 10.0, "synthesis", llm=llm_p)

    # P1 #7: TraceAugmenter._llm_generate_with_retry propagates PipelinePausedError without retry sleeping
    aug = TraceAugmenter(tmp_path, atlas_idx, llm_p, project_id="p1")
    with pytest.raises(PipelinePausedError):
        aug._llm_generate_with_retry("hi", system="sys", label="a.py", max_retries=2)

    # P2 #9: Scheduler configure_node_token_limits(overwrite=True, model=...) isolates & clears per-model 2D limits on switch
    endpoints = [
        {"id": "subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "cloud_concurrency": 20},
    ]
    monkeypatch.setattr(
        "prep.services.settings_store.settings.get",
        lambda key, default=None: {"saved_endpoints": endpoints} if key == "llm_config" else default,
    )
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    sched.configure_node_token_limits(
        "cloud:subq", max_concurrent_input_tokens=5_000_000, input_tpm_limit=5_000_000, model="subq-savant-1.4", overwrite=True,
    )
    sched.configure_node_token_limits(
        "cloud:subq", max_concurrent_input_tokens=None, input_tpm_limit=None, model="subq-savant-1.4", overwrite=True,
    )
    slot = sched._slots["cloud:subq"]
    assert slot._model_buckets["subq-savant-1.4"].max_concurrent_input_tokens is None
    assert slot._model_buckets["subq-savant-1.4"].input_tpm_limit is None
