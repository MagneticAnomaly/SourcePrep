"""Regression tests for the Concepts grounding, validation, retrieval, and antibody overhaul."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from prep.core.antibody_derivation import derive_antibodies_for_project, suggest_antibody
from prep.core.concept_generate_dedup import dedupe_swarm_outputs
from prep.core.concept_synthesizer import (
    Grounding,
    SynthesizedConcept,
    extract_meaningful_code_slice,
    order_code_anchors_first,
)
from prep.core.concept_validate_swarm import validate_concepts_swarm
from prep.core.docs_grounding import DocsGrounding, discover_planning_docs
from prep.services.concept_store import ConceptStore


@pytest.fixture
def store(tmp_path: Path) -> ConceptStore:
    s = ConceptStore()
    s.init(tmp_path / "test_overhaul.db")
    yield s
    s.close()


def test_order_code_anchors_first_places_source_ahead_of_markdown():
    raw = [
        'docs/Phase139/PLAN.md: "quote"',
        "src/prep/services/embedder_factory.py#L42",
        "README.md",
        "src/prep/core/embedder.py",
    ]
    ordered = order_code_anchors_first(raw)
    assert ordered == (
        "src/prep/services/embedder_factory.py",
        "src/prep/core/embedder.py",
        "docs/Phase139/PLAN.md",
        "README.md",
    )


def test_extract_meaningful_code_slice_skips_import_flood_and_finds_focus_terms(tmp_path: Path):
    swift_file = tmp_path / "BrightnessController.swift"
    imports = "\n".join(f"import Module{i}" for i in range(25))
    body = (
        "\n/// Per-display runtime capability probing.\n"
        "class BrightnessController {\n"
        "    private func loadDisplayServices() {\n"
        '        guard let handle = dlopen("/System/Library/PrivateFrameworks/DisplayServices", RTLD_NOW) else { return }\n'
        '        let ptr = dlsym(handle, "DisplayServicesGetBrightness")\n'
        "    }\n"
        "}\n"
    )
    swift_file.write_text(imports + body, encoding="utf-8")

    sliced = extract_meaningful_code_slice(
        swift_file, max_lines=20, focus_terms=["dlopen", "DisplayServices"],
    )
    assert "class BrightnessController" in sliced
    assert "dlopen" in sliced
    assert "Module20" not in sliced


def test_validate_swarm_injects_source_excerpts_and_deterministic_verification(tmp_path: Path):
    (tmp_path / "Sources").mkdir()
    (tmp_path / "Sources" / "PowerMateManager.swift").write_text(
        "/// Transports should NOT perform gesture detection — just report raw hardware state.\n"
        "protocol PowerMateTransport: AnyObject {\n"
        "    func start()\n"
        "}\n"
        "class PowerMateManager {\n"
        "    var doubleTapInterval: Double = 0.3\n"
        "    var longPressThreshold: Double = 0.5\n"
        "}\n",
        encoding="utf-8",
    )
    (tmp_path / "Sources" / "PowerMateBLETransport.swift").write_text(
        "class PowerMateBLETransport: PowerMateTransport {\n"
        "    func start() {}\n"
        "}\n",
        encoding="utf-8",
    )

    cand = SynthesizedConcept(
        title="Gesture detection is isolated in PowerMateManager away from transports",
        content="Transports emit raw events while PowerMateManager owns doubleTapInterval and longPressThreshold timers.",
        category="architecture",
        tier="T2",
        tier_pairwise="closer_to_higher",
        anchors=("Sources/PowerMateManager.swift", "Sources/PowerMateBLETransport.swift"),
        falsification="PowerMateTransport implementations never manage doubleTapInterval or longPressThreshold timers.",
    )

    captured_prompts: list[str] = []

    def _gen(prompt: str, system: str, **_):
        captured_prompts.append(prompt)
        return (
            json.dumps({
                "counter_evidence": "PowerMateBLETransport.swift checked for timers",
                "falsification": "Gesture timers live exclusively in PowerMateManager.",
                "rationale": "Protocol docstring and implementation confirm separation.",
                "verdict": "T3",
            }),
            100,
        )

    llm = MagicMock()
    llm.generate = _gen

    saved_dicts: list[dict] = []
    with patch("prep.services.concept_store.concept_store") as mock_cs:
        mock_cs.list_concepts.return_value = []
        mock_cs.save_many.side_effect = lambda _pid, d: (saved_dicts.extend(d), (len(d), 0))[1]
        report = validate_concepts_swarm(
            "pmr",
            candidates=[cand],
            llm=llm,
            grounding=Grounding(project_name="PowerMateReborn"),
            docs=DocsGrounding(version=1, generated_at=0, docs=[]),
            idx_dir=tmp_path,
            project_root=tmp_path,
            replace_existing=True,
        )

    assert report.activated == 1
    assert len(captured_prompts) == 1
    prompt_txt = captured_prompts[0]
    assert "DETERMINISTIC SOURCE VERIFICATION" in prompt_txt
    assert "GROUNDING — RELATED SOURCE CODE" in prompt_txt
    assert "Transports should NOT perform gesture detection" in prompt_txt
    assert saved_dicts[0]["status"] == "active"
    assert saved_dicts[0]["confidence"] == pytest.approx(0.92)
    mock_cs.clear_generated.assert_called_once_with("pmr", kind="concept")


def test_dedupe_collapses_cross_category_paraphrase_sharing_one_anchor():
    a = SynthesizedConcept(
        title="One InferenceSession per process — embedder must be a singleton to prevent CoreML memory explosion",
        content="Constructing fresh NativeEmbedder instances creates duplicate CoreML arenas and multi-GB memory growth.",
        category="constraint",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("docs/Phase139/IMPLEMENTATION_PLAN.md", "src/prep/services/embedder_factory.py"),
    )
    b = SynthesizedConcept(
        title="Embedder instances are process-wide singletons keyed by provider and model to prevent CoreML memory duplication",
        content="Fresh NativeEmbedder instances each hold an InferenceSession and CoreML arena causing memory accumulation.",
        category="technical",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("docs/Phase139/IMPLEMENTATION_PLAN.md", "src/prep/core/embedder.py"),
    )
    deduped = dedupe_swarm_outputs([a, b])
    assert len(deduped) == 1
    assert "src/prep/services/embedder_factory.py" in deduped[0].anchors
    assert "src/prep/core/embedder.py" in deduped[0].anchors


def test_search_strips_stopwords_and_matches_plurals_tags_and_anchors(store: ConceptStore):
    store.save(
        "p1",
        title="Embedder instances are process-wide singletons",
        content="Prevents CoreML arena duplication across pipeline stages.",
        category="constraint",
        status="active",
        kind="concept",
        anchors=["src/prep/services/embedder_factory.py"],
    )
    store.save(
        "p1",
        title="Offline Ed25519-signed license keys preserve offline capability",
        content="Signature verification runs locally and avoids online checks.",
        category="tradeoff",
        status="active",
        kind="concept",
        anchors=["src/prep/core/licensing.py"],
    )
    store.save(
        "p1",
        title="Gesture detection is isolated from hardware transport layers",
        content="USB and BLE adapters emit raw rotation and button state only.",
        category="architecture",
        status="active",
        kind="concept",
        anchors=["Sources/PowerMateManager.swift", "Sources/PowerMateBLETransport.swift"],
    )
    store.save(
        "p1",
        title="Cloud LLM concurrency ceiling lock",
        content="AIMD discovers parallel request ceiling and locks for 24h.",
        category="constraint",
        status="active",
        kind="concept",
        tags=["concurrency", "reset", "aimd"],
    )

    # Stopwords like 'and', 'does', 'how', 'work' must not drag in Ed25519 licensing
    res1 = store.search("p1", "how does embedder memory and singleton creation work")
    titles1 = [c.title for c in res1]
    assert "Embedder instances are process-wide singletons" in titles1
    assert "Offline Ed25519-signed license keys preserve offline capability" not in titles1

    # Plural 'transports' and 'gestures' match singular 'transport' / 'gesture'
    res2 = store.search("p1", "why do transports not detect button gestures")
    assert any("Gesture detection" in c.title for c in res2)

    # Tag 'reset' matches 'Cloud LLM concurrency ceiling lock'
    res3 = store.search("p1", "concurrency reset")
    assert any("concurrency ceiling lock" in c.title for c in res3)


def test_antibody_derivation_prefers_code_anchors_over_markdown_first_anchor():
    concept = {
        "id": "c-139",
        "title": "Embedder singleton guard",
        "content": "All embedders must be created via embedder_factory.",
        "assertion": "grep -rn 'NativeEmbedder()' src/prep/ — if found, refuted.",
        "category": "constraint",
        "status": "active",
        "kind": "concept",
        "anchors": [
            "docs/Phase139/IMPLEMENTATION_PLAN.md",
            "src/prep/services/embedder_factory.py",
            "src/prep/core/embedder.py",
        ],
    }
    single = suggest_antibody(concept)
    assert single is not None
    assert single.trigger.target == "src/prep/services/embedder_factory.py"
    assert "grep -rn" not in single.response.message

    all_abs = derive_antibodies_for_project([concept])
    targets = [ab.trigger.target for ab in all_abs]
    assert targets == [
        "src/prep/services/embedder_factory.py",
        "src/prep/core/embedder.py",
    ]


def test_docs_grounding_excludes_archive_and_downweights_signing_boilerplate(tmp_path: Path):
    (tmp_path / "sites" / "archive" / "web-v2").mkdir(parents=True)
    (tmp_path / "sites" / "archive" / "web-v2" / "ARCHITECTURE.md").write_text("# Old archive")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "SPARKLE_SETUP.md").write_text("# Sparkle keys setup")
    (tmp_path / "ARCHITECTURE.md").write_text("# Live Architecture\n\nCore transport boundary.")

    docs = discover_planning_docs(tmp_path, top_n=10)
    by_path = {d.path: d.score for d in docs}
    assert "sites/archive/web-v2/ARCHITECTURE.md" not in by_path
    assert by_path["ARCHITECTURE.md"] > by_path.get("scripts/SPARKLE_SETUP.md", 0.0)
    assert by_path.get("scripts/SPARKLE_SETUP.md", 0.0) < 0.5


def test_dedupe_caps_multiple_single_file_concepts_on_same_file():
    c1 = SynthesizedConcept(
        title="Menu bar icons are drawn programmatically",
        content="Uses CoreGraphics template images.",
        category="constraint",
        tier="T3",
        tier_pairwise="closer_to_higher",
        anchors=("Sources/MenuBarIcon.swift",),
    )
    c2 = SynthesizedConcept(
        title="Menu bar icons scale 24x24 SVG space to 18x18 points",
        content="Multiplies points by 18/24.",
        category="technical",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("Sources/MenuBarIcon.swift",),
    )
    c3 = SynthesizedConcept(
        title="Menu bar icon variants encode device state as distinct geometry",
        content="Four drawing functions instead of overlays.",
        category="product",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("Sources/MenuBarIcon.swift",),
    )
    out = dedupe_swarm_outputs([c1, c2, c3])
    assert len(out) == 1
    assert out[0].tier == "T3"


def test_validate_archives_release_ceremony_boilerplate(tmp_path: Path):
    cand = SynthesizedConcept(
        title="EdDSA private keys are kept out of version control via appcast template",
        content="SPARKLE_SETUP.md instructs storing private keys in Keychain.",
        category="security",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("scripts/SPARKLE_SETUP.md", "scripts/appcast-template.xml"),
    )
    llm = MagicMock()
    llm.generate = MagicMock(
        return_value=(
            json.dumps({
                "counter_evidence": "none",
                "falsification": "no keys in repo",
                "rationale": "doc says so",
                "verdict": "T2",
            }),
            50,
        )
    )
    saved: list[dict] = []
    with patch("prep.services.concept_store.concept_store") as mock_cs:
        mock_cs.save_many.side_effect = lambda _pid, d: (saved.extend(d), (len(d), 0))[1]
        report = validate_concepts_swarm(
            "pmr",
            candidates=[cand],
            llm=llm,
            grounding=Grounding(project_name="PowerMateReborn"),
            docs=DocsGrounding(version=1, generated_at=0, docs=[]),
            idx_dir=tmp_path,
        )
    assert report.archived == 1
    assert saved[0]["status"] == "archived"


def test_automated_update_does_not_freeze_row_as_user_edited(tmp_path: Path):
    store = ConceptStore()
    store.init(tmp_path / "concepts.db")
    cid = store.save(
        "proj",
        title="Provisional candidate",
        content="Initial claim",
        category="technical",
        status="triage_pending",
        confidence=0.30,
        kind="concept",
    )
    store.update(cid, status="archived", mark_user_edited=False)
    got = store.get(cid)
    assert got is not None
    assert got.status == "archived"
    assert got.user_edited is False
    # Subsequent clear_generated must cleanly wipe automated Pass-4 rows
    removed = store.clear_generated("proj", kind="concept")
    assert removed == 1
    assert store.get(cid) is None


def test_dedupe_preserves_structural_category_from_merged_sibling():
    c_domain = SynthesizedConcept(
        title="Signal handlers restore display gamma before exit because gamma table manipulation persists",
        content="Restores gamma before process termination in SIGINT and SIGTERM handlers.",
        category="domain",
        tier="T2",
        tier_pairwise="closer_to_higher",
        anchors=("Sources/main.swift", "Sources/AppDelegate.swift"),
    )
    c_constraint = SynthesizedConcept(
        title="Signal handlers must restore display gamma before exit",
        content="Restores gamma before process termination in SIGINT and SIGTERM handlers.",
        category="constraint",
        tier="T2",
        tier_pairwise="closer_to_higher",
        anchors=("Sources/main.swift", "Sources/AppDelegate.swift"),
    )
    out = dedupe_swarm_outputs([c_domain, c_constraint])
    assert len(out) == 1
    assert out[0].category == "constraint"


def test_suggest_antibody_covers_t3_verified_invariants_and_security():
    t3_tech = {
        "id": "c-sig",
        "title": "Signal handlers use dispatch sources instead of direct Swift cleanup",
        "content": "Blocks SIGINT/SIGTERM via pthread_sigmask before NSApplication.",
        "assertion": "installSignalHandlers() blocks SIGINT/SIGTERM via pthread_sigmask and dispatches cleanup on main.",
        "category": "technical",
        "status": "active",
        "confidence": 0.92,
        "anchors": ["Sources/main.swift"],
        "kind": "concept",
    }
    ab = suggest_antibody(t3_tech)
    assert ab is not None
    assert ab.status == "active"
    assert ab.trigger.target == "Sources/main.swift"

    sec = {
        "id": "c-sec",
        "title": "Plugin sandbox drops network capability before script eval",
        "content": "SandboxRunner drops outbound network access.",
        "assertion": "SandboxRunner calls dropNetworkCapabilities() before evalScript().",
        "category": "security",
        "status": "active",
        "confidence": 0.65,
        "anchors": ["src/sandbox.py"],
        "kind": "concept",
    }
    ab_sec = suggest_antibody(sec)
    assert ab_sec is not None
    assert ab_sec.status == "active"


def test_large_repo_subsystem_bucketing_and_archive_filtering():
    from prep.core.concept_synthesizer import (
        _code_subsystem_bucket,
        is_archived_or_fixture_anchor,
    )
    assert _code_subsystem_bucket("src/prep/core/atlas.py") == "src/prep/core"
    assert _code_subsystem_bucket("src/prep/services/pipeline/scheduler.py") == "src/prep/services/pipeline"
    assert _code_subsystem_bucket("halbert_core/halbert_core/persona/guest.py") == "halbert_core/halbert_core/persona"
    assert _code_subsystem_bucket("packages/ui/src/App.tsx") == "packages/ui"
    assert is_archived_or_fixture_anchor("sites/archive/web-v2/src/HalbertMark.jsx") is True
    assert is_archived_or_fixture_anchor("web/feature-reference-old/index.ts") is True
    assert is_archived_or_fixture_anchor("tests/eval/real_repos/bat-rust/src/main.rs") is True
    assert is_archived_or_fixture_anchor("halbert_core/halbert_core/persona/guest.py") is False


def test_clear_generated_preserves_system_provenance_and_search_ignores_meta_only_hits(tmp_path: Path):
    store = ConceptStore()
    store.init(tmp_path / "concepts.db")
    sys_id = store.save(
        "sp",
        title="Cloud LLM concurrency ceiling lock",
        content="Runtime AIMD probe locks ceiling for 24h.",
        category="constraint",
        status="active",
        confidence=1.0,
        kind="concept",
        provenance="system",
    )
    gen_id = store.save(
        "sp",
        title="Landlock sandbox is isolated as a separate crate",
        content="The decision matters because sandboxing is a security boundary without wading through core.",
        category="security",
        status="active",
        confidence=0.65,
        kind="concept",
    )
    # Generic rubric words ("decisions", "across", "without", "independent", "evaluated")
    # must NOT match Landlock sandbox when domain nouns ("permission", "axes", "short", "circuiting") miss.
    hits = store.search(
        "sp",
        "why are permission decisions evaluated across five independent axes without short-circuiting",
    )
    assert all(h.id != gen_id for h in hits)

    removed = store.clear_generated("sp", kind="concept")
    assert removed == 1
    assert store.get(sys_id) is not None
    assert store.get(gen_id) is None


def test_validate_downgrades_positive_claim_when_falsification_asserts_absence(tmp_path: Path):
    cand = SynthesizedConcept(
        title="Tool allowlists are enforced at the runner level",
        content="Subagent runner intercepts tool calls against an allowlist.",
        category="security",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("src/agents/runner.py",),
    )
    llm = MagicMock()
    llm.generate = MagicMock(
        return_value=(
            json.dumps({
                "counter_evidence": "src/agents/runner.py",
                "falsification": "runner.py contains no READ_ONLY_TOOLS allowlist constant and no tool-call interception.",
                "rationale": "Doc states allowlist, code lacks it.",
                "verdict": "T2",
            }),
            60,
        )
    )
    saved: list[dict] = []
    with patch("prep.services.concept_store.concept_store") as mock_cs:
        mock_cs.save_many.side_effect = lambda _pid, d: (saved.extend(d), (len(d), 0))[1]
        report = validate_concepts_swarm(
            "hal",
            candidates=[cand],
            llm=llm,
            grounding=Grounding(project_name="Halbert"),
            docs=DocsGrounding(version=1, generated_at=0, docs=[]),
            idx_dir=tmp_path,
        )
    assert report.triaged == 1
    assert saved[0]["status"] == "triage_pending"


def test_antibodies_skip_doc_only_concepts_and_validate_catches_phase_meta_and_bypass_refutations(tmp_path: Path):
    doc_only_concept = {
        "id": "c-doc",
        "title": "AIMD concurrency ceilings are persisted",
        "content": "Persists discovered ceilings across restarts.",
        "assertion": "PipelineScheduler reads ConcurrencyStore on startup.",
        "category": "architecture",
        "status": "active",
        "confidence": 0.65,
        "anchors": ["docs/Phase82_CloudPipelineConcurrency/01_Latency_Aware_Discovery.md"],
        "kind": "concept",
    }
    assert suggest_antibody(doc_only_concept) is None
    assert derive_antibodies_for_project([doc_only_concept]) == []

    c_phase_meta = SynthesizedConcept(
        title="Phase 145 evidence corpus enforces document-don't-fix-yet discipline",
        content="Evidence corpus phase keeps findings separate from fixes.",
        category="process",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("docs/Phase145_Pipeline-UI-Reliability/README.md",),
    )
    c_sec_md = SynthesizedConcept(
        title="Private disclosure channel routes vulnerabilities to security@sourceprep.io",
        content="Prohibits public GitHub issues for vulnerabilities.",
        category="security",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("public/sourceprep-mcp/SECURITY.md",),
    )
    c_bypass = SynthesizedConcept(
        title="Scope mutations funnel through a debounced orchestrator",
        content="Scope orchestrator is the single mutation funnel.",
        category="technical",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("src/prep/services/scope_orchestrator.py", "src/prep/api/routers/scopes.py"),
    )
    c_without_any = SynthesizedConcept(
        title="Tiered vendor-sniffer classification defers destructive exclusion",
        content="Three-tier classification gives users visibility.",
        category="product",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("src/prep/core/vendor_sniffer/scanner.py",),
    )

    # The swarm calls the model from a thread pool, so the calls do not arrive
    # in candidate order. Each answer is keyed by the concept its prompt is
    # about; handing them out in call order gave a concept another one's answer
    # whenever the threads interleaved.
    answers = {
        c_phase_meta.title: (json.dumps({"counter_evidence": "none", "falsification": "prose only", "rationale": "doc", "verdict": "T2"}), 40),
        c_sec_md.title: (json.dumps({"counter_evidence": "none", "falsification": "SECURITY.md says so", "rationale": "doc", "verdict": "T2"}), 40),
        c_bypass.title: (json.dumps({
            "counter_evidence": "scopes.py",
            "falsification": "scope_orchestrator.py contains no named-scope mutation entry points; scopes.py router calls scope_store mutation methods directly without invoking scope_orchestrator.",
            "rationale": "bypassed",
            "verdict": "T2",
        }), 50),
        c_without_any.title: (json.dumps({
            "counter_evidence": "scanner.py",
            "falsification": "scanner.py's scan_for_vendor_dirs returns VendorScanResult without any three-tier classification field or propose-tier deferral mechanism.",
            "rationale": "missing field",
            "verdict": "T2",
        }), 50),
    }

    def _answer_for_prompt(**kwargs):
        prompt = kwargs["prompt"]
        matches = [answer for title, answer in answers.items() if f"title: {title}\n" in prompt]
        assert len(matches) == 1, f"prompt names {len(matches)} of the candidates: {prompt[:200]}"
        return matches[0]

    llm = MagicMock()
    llm.generate = MagicMock(side_effect=_answer_for_prompt)
    saved: list[dict] = []
    with patch("prep.services.concept_store.concept_store") as mock_cs:
        mock_cs.save_many.side_effect = lambda _pid, d: (saved.extend(d), (len(d), 0))[1]
        report = validate_concepts_swarm(
            "sp",
            candidates=[c_phase_meta, c_sec_md, c_bypass, c_without_any],
            llm=llm,
            grounding=Grounding(project_name="SourcePrep"),
            docs=DocsGrounding(version=1, generated_at=0, docs=[]),
            idx_dir=tmp_path,
        )
    assert report.archived == 2
    assert report.triaged == 2
    by_title = {s["title"]: s["status"] for s in saved}
    assert by_title[c_phase_meta.title] == "archived"
    assert by_title[c_sec_md.title] == "archived"
    assert by_title[c_bypass.title] == "triage_pending"
    assert by_title[c_without_any.title] == "triage_pending"


def test_compute_file_centrality_extracts_sym_and_file_edges_and_skips_tests(tmp_path: Path):
    from prep.core.concept_synthesizer import compute_file_centrality

    idx_dir = tmp_path / ".sourceprep"
    idx_dir.mkdir()
    edges = [
        # contains should be ignored
        {"kind": "contains", "source": "file:src/pkg/core/hub.py", "target": "sec:hub@src/pkg/core/hub.py:1"},
        # cross-subsystem imports/calls to hub.py
        {"kind": "imports", "source": "file:src/pkg/api/routes.py", "target": "file:src/pkg/core/hub.py"},
        {"kind": "calls", "source": "sym:run@src/pkg/mcp/server.py:10", "target": "sym:helper@src/pkg/core/hub.py:4"},
        # test-only caller should NOT inflate leaf_tested_only.py
        {"kind": "imports", "source": "file:tests/test_leaf.py", "target": "file:src/pkg/leaf_tested.py"},
        # doc edge should be ignored
        {"kind": "links_to", "source": "file:docs/ARCHITECTURE.md", "target": "file:src/pkg/core/hub.py"},
    ]
    (idx_dir / "trace_edges.jsonl").write_text("\n".join(json.dumps(e) for e in edges) + "\n")

    cmap = compute_file_centrality(idx_dir)
    assert cmap["src/pkg/core/hub.py"].in_degree == 2
    assert cmap["src/pkg/core/hub.py"].importing_subsystems == 2
    assert not cmap["src/pkg/core/hub.py"].is_isolated_leaf
    assert cmap["src/pkg/leaf_tested.py"].in_degree == 0
    assert cmap["src/pkg/leaf_tested.py"].is_isolated_leaf


def test_validate_parses_altitude_and_archives_leaf_detail(tmp_path: Path):
    from prep.core.concept_validate_prompt import parse_verdict_response

    v_core = parse_verdict_response(json.dumps({
        "counter_evidence": "none",
        "falsification": "StageRegistry splits sync and async groups.",
        "altitude": "core_pillar",
        "rationale": "spine",
        "verdict": "T3",
    }))
    assert v_core is not None and v_core.altitude == "core_pillar"

    v_default = parse_verdict_response(json.dumps({
        "counter_evidence": "none",
        "falsification": "Store uses single writer.",
        "rationale": "ok",
        "verdict": "T2",
    }))
    assert v_default is not None and v_default.altitude == "subsystem_rule"

    c_leaf = SynthesizedConcept(
        title="Each web app owns its 404 page",
        content="Four not-found.tsx files exist.",
        category="product",
        tier="T2",
        tier_pairwise="closer_to_lower",
        anchors=("websites/apps/docs/src/app/not-found.tsx",),
    )
    llm = MagicMock()
    llm.generate = MagicMock(return_value=(
        json.dumps({
            "counter_evidence": "none",
            "falsification": "Each app defines not-found.tsx.",
            "altitude": "leaf_detail",
            "rationale": "True in code but UI leaf trivia.",
            "verdict": "T2",
        }),
        45,
    ))
    saved: list[dict] = []
    with patch("prep.services.concept_store.concept_store") as mock_cs:
        mock_cs.save_many.side_effect = lambda _pid, d: (saved.extend(d), (len(d), 0))[1]
        report = validate_concepts_swarm(
            "sp",
            candidates=[c_leaf],
            llm=llm,
            grounding=Grounding(project_name="Demo"),
            docs=DocsGrounding(version=1, generated_at=0, docs=[]),
            idx_dir=tmp_path,
        )
    assert report.archived == 1
    assert report.activated == 0
    assert saved[0]["status"] == "archived"


def test_editorial_curator_merges_scrubs_jargon_and_falls_back(tmp_path: Path):
    from prep.core.concept_editorial_curator import curate_validated_concepts

    validated = [
        {
            "title": "Provider header parsing isolates rate limits",
            "content": "OpenAI and Anthropic discovery adapters parse headers into SaturationHint.",
            "category": "architecture",
            "status": "active",
            "confidence": 0.65,
            "anchors": ["src/discovery/openai.py", "src/discovery/anthropic.py"],
            "kind": "concept",
            "assertion": "DiscoveryAdapter subclasses parse provider headers separately.",
            "altitude": "subsystem_rule",
        },
        {
            "title": "No-op adapter keeps Phase A soft cap intact",
            "content": "Fallback keeps soft cap bounds.",
            "category": "constraint",
            "status": "active",
            "confidence": 0.92,
            "anchors": ["src/discovery/noop.py", "src/scheduler.py"],
            "kind": "concept",
            "assertion": "NoopDiscoveryAdapter returns empty hint preserving max_concurrent.",
            "altitude": "subsystem_rule",
        },
        {
            "title": "Isolated toggle page",
            "content": "Shows debug toggle.",
            "category": "product",
            "status": "active",
            "confidence": 0.65,
            "anchors": ["src/ui/DevToggle.tsx"],
            "kind": "concept",
            "assertion": "DevToggle renders only in dev.",
            "altitude": "subsystem_rule",
        },
    ]

    llm = MagicMock()
    llm.generate = MagicMock(return_value=(
        json.dumps({
            "curated": [
                {
                    "source_ids": [0, 1],
                    "title": "Phase 145 Adaptive concurrency isolates provider headers and bounded fallbacks",
                    "category": "architecture",
                    "assertion": "PipelineScheduler consumes normalized SaturationHint records from adapters.",
                    "content": "Adaptive concurrency decouples provider header parsing from scheduling decisions and retains bounded fallbacks when rate-limit headers are absent.",
                }
            ],
            "dropped_leaf_ids": [2],
        }),
        90,
    ))
    saved_batches: list[list[dict]] = []
    with patch("prep.services.concept_store.concept_store") as mock_cs, \
         patch("prep.services.pipeline.holds.hold_paused_for_llm", return_value=False):
        mock_cs.list_concepts.return_value = []
        mock_cs.save_many.side_effect = lambda _pid, d: (saved_batches.append(list(d)), (len(d), 0))[1]
        rep = curate_validated_concepts(
            "sp", validated, llm=llm, grounding=Grounding(project_name="Demo"), idx_dir=tmp_path,
        )
    assert rep.fallback_used is False
    assert rep.curated_active == 1
    assert rep.merged_count == 1
    assert rep.dropped_leaf == 1
    curated_active = [d for d in saved_batches[0] if d["status"] == "active"]
    assert len(curated_active) == 1
    assert not curated_active[0]["title"].startswith("Phase 145")
    assert curated_active[0]["confidence"] == 0.92
    assert set(curated_active[0]["anchors"]) == {
        "src/discovery/openai.py",
        "src/discovery/anthropic.py",
        "src/discovery/noop.py",
        "src/scheduler.py",
    }

    # Malformed output fails open cleanly to Validate's uncurated list
    llm.generate = MagicMock(return_value=("not valid json", 10))
    saved_batches.clear()
    with patch("prep.services.concept_store.concept_store") as mock_cs, \
         patch("prep.services.pipeline.holds.hold_paused_for_llm", return_value=False):
        mock_cs.list_concepts.return_value = []
        mock_cs.save_many.side_effect = lambda _pid, d: (saved_batches.append(list(d)), (len(d), 0))[1]
        rep_fb = curate_validated_concepts(
            "sp", validated, llm=llm, grounding=Grounding(project_name="Demo"), idx_dir=tmp_path,
        )
    assert rep_fb.fallback_used is True
    assert rep_fb.curated_active == 3
    assert len([d for d in saved_batches[0] if d["status"] == "active"]) == 3





