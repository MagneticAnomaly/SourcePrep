# Task Breakdown: Reverse Engineering Pipeline

**Date:** 2026-09-08
**Source Plan:** `.handoff/PLAN-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md`
**Purpose:** Discrete task list with model tier and effort level assignments for Paperclip task creation.

## Tier / Effort Legend

**Model tiers** (capability / cost, high to low):
- `fable` — most capable; architecturally novel work, deep cross-system reasoning, high blast radius
- `opus` — high capability; complex but well-defined multi-file integration
- `sonnet` — mid capability; straightforward implementation with clear specs

**Effort levels** (reasoning depth, high to low):
- `ultracode` — maximum reasoning; novel algorithms, many integration points, high risk of subtle breakage
- `max` — very high reasoning; complex multi-file integration with cross-cutting concerns
- `xhigh` — high reasoning; complex implementation, well-specified
- `high` — above average; standard complex work
- `med` — medium; straightforward implementation

---

## Sprint 1: Pipeline Profile & Structural Louvain (Days 1-4)

### T1.1 — `pipeline_mode` config key + `reverse_engineer` profile

**Tier:** fable | **Effort:** max

Add `pipeline_mode: "production" | "reverse_engineer"` to project config. Add `"reverse_engineer"` to `PIPELINE_PROFILES` in `pipeline_profiles.py`. Layer-3 default profile override: when mode is `reverse_engineer`, unscoped files get the archeology matrix instead of `code`. Matrix disables `deepening`, `antibodies`, `audit`, `rules`; keeps `inferred_edges` ON (B5 reversal). `auto_rebuild: false` guard in `crud.py:104` (force `enabled: false` regardless of tier) and `watch.py` (watcher refuses to schedule). Use `pipeline_mode` everywhere, never overload existing `mode` key (B7).

**Files:** `src/prep/core/pipeline_profiles.py`, `api/routers/projects/crud.py`, `api/routers/projects/watch.py`, `services/scope_orchestrator.py`
**Addenda:** A4, B5, B6, B7
**Tests:** `tests/test_pipeline_profiles.py` (layer-3 default override), `tests/test_disabled_stages.py` (gated stages + inferred_edges on)
**Blockers:** None — foundational, unblocks T1.2, T2.2

---

### T1.2 — Register `frontier_archeology` slot (4 touch points)

**Tier:** opus | **Effort:** xhigh

Register the `frontier_archeology` slot across four touch points: (1) `SLOT_MAP` in `server.py:494` — add `"frontier_archeology": "frontier_archeology_model"`, (2) `_SIDEBAR_SLOTS` in `llm.py:922` — add for connectivity check + LLM Assignments sidebar, (3) `llm_config["frontier_archeology_model"]` config key, (4) `TASK_TO_SLOT` at `server.py:625` — add `"archeology.subsystem": "frontier_archeology"` and `"archeology.protocol": "frontier_archeology"`. Must resolve in both `structured` and `mapped` assignment modes (C1). Pre-flight modal handles `None` client as "blocked by policy" (D1).

**Files:** `src/prep/server.py`, `src/prep/api/routers/llm.py`
**Addenda:** B2, C1, D1, E2
**Tests:** adapter-models test, agent-permissions test
**Blockers:** T1.1 (profile must exist first)

---

### T1.3 — Structural clustering as unit of work

**Tier:** sonnet | **Effort:** high

Wire `build_clusters_structural()` (`cluster.py:865`) as the canonical clustering entry point. Cluster identity is `Cluster.cluster_id` (`cluster.py:178`) everywhere — blueprint jsonl keys, checkpoint keys, status payload, panel. Pass `resolution` from modal (default 0.8); raise `max_cluster_abs` only when assigned window permits. Clusters are the unit for: cost estimate, resume checkpoint, status payload, blueprint jsonl keys.

**Files:** `src/prep/core/cluster.py`, `src/prep/core/archeology/` (new)
**Addenda:** A5, C5, D5, E3
**Tests:** cluster unit tests
**Blockers:** T1.1

---

## Sprint 2: Macro-Archeology Workers & Prompts (Days 5-9)

### T2.1 — Archeology prompts via augmenter

**Tier:** opus | **Effort:** max

Create `src/prep/core/archeology/prompts.py` with RepoProbe 3-layer and ProtocolGPT 5-tuple templates. Register through the existing augmenter mechanism (not a parallel loader) so profile and prompt stay in one place. Extend the existing `MODULE_SYNTHESIS_SYSTEM` / `MODULE_SYNTHESIS_PROMPT` JSON contract (`cluster.py:188`) with sibling keys: `state_machine` (list of 5-tuples), `protocols` (list of envelopes), `workarounds` (list of `{where, what, why, evidence}`), `claims` (per-item verdict inputs). Existing keys (`name`, `summary`, `component_status`, `data_flow`, `dependencies`, `tech_debt_summary`) keep their meaning so `trace_modules.jsonl` consumers are unaffected. Existing parsing, linting (`lint_module_summary`), and name-dedup (`_deduplicate_module_names`) apply unchanged.

**Files:** `src/prep/core/archeology/prompts.py` (new), `src/prep/core/cluster.py`, `src/prep/services/augmenter.py`
**Addenda:** A11, E4, F2
**Tests:** `tests/test_augmenter_profiles.py` (extend with archeology profile)
**Blockers:** T1.1

---

### T2.2 — Subsystem worker (core archeology engine)

**Tier:** fable | **Effort:** ultracode

Create `src/prep/core/archeology/subsystem_worker.py`. Two-pass execution protecting against completion token limits; split clusters whose prompt exceeds the assigned endpoint's context window. Per-cluster prompt size estimation using chars-per-token heuristic from `context_config.py:221` `compute_num_ctx()` pattern (no tokenizer dependency exists). Context window resolution order: listed-model metadata `context_window`/`context_length` → window stored on endpoint record → modal asks once and stores it → refuse run while unknown. Hard token ceiling check before every request; stop run when exceeded. Append each result to `trace_subsystem_blueprints.jsonl` as soon as it returns (keyed by cluster id + input hash) for crash/cancel resume. Cancel check between requests.

**Files:** `src/prep/core/archeology/subsystem_worker.py` (new), `src/prep/core/context_config.py`
**Addenda:** A6, A7, D2, D3, D4, E1, F1
**Tests:** subsystem worker unit tests (token ceiling, cluster splitting, resume checkpoint)
**Blockers:** T1.1, T1.2, T1.3, T2.1

---

### T2.3 — Protocol worker (cross-boundary dataflow synthesis)

**Tier:** opus | **Effort:** xhigh

Create `src/prep/core/archeology/protocol_worker.py` for cross-subsystem boundary synthesis: wire protocols, RPC messages, serialization schemas, event cascades. Same token ceiling, cancel, and resume semantics as the subsystem worker. Output to `trace_protocols.jsonl` keyed by cluster id.

**Files:** `src/prep/core/archeology/protocol_worker.py` (new)
**Addenda:** A6, D2
**Tests:** protocol worker unit tests
**Blockers:** T2.2 (shares infrastructure)

---

## Sprint 3: Murphy Reflexion Engine & MCP Upgrades (Days 10-13)

### T3.1 — Reflexion verifier (hallucination guard)

**Tier:** fable | **Effort:** ultracode

Create `src/prep/core/archeology/reflexion_verifier.py`. Reconcile synthesized subsystem edges against physical AST call graph (`trace_edges.jsonl`) and inferred edges (`trace_inferred_edges.jsonl`). Three-level verdict per claim: `verified` (matches a parser edge in `trace_edges.jsonl`), `plausible` (matches only an inferred edge in `trace_inferred_edges.jsonl`), `absent` (matches neither). Edge kinds available for matching: `calls`, `imports`, `implements`, `configures`, `references`, `inherits`. Emit `reflexion_audit.json` with Convergences, Divergences (hidden coupling), Absences (hallucinations). Every state transition and protocol tuple in both jsonl files gets `verified: true | false | "absent"`. Unverified claims must never read as fact to a downstream agent.

**Files:** `src/prep/core/archeology/reflexion_verifier.py` (new), `src/prep/core/index.py`
**Addenda:** A8, B5
**Tests:** `tests/test_reflexion_verifier.py` — all three verdicts against fixture edge files
**Blockers:** T2.2, T2.3

---

### T3.2 — Atlas / Master Blueprint + archeology manifest

**Tier:** opus | **Effort:** max

Update `src/prep/core/atlas/` to generate the Master Reverse-Engineered Blueprint (Global Topology, State Lifecycles, Subsystem Dependency Matrix). Write `trace_archeology_manifest.json` in the same shape as existing provenance manifests: provider, model_name, endpoint_id, started/finished, input hashes per cluster, token totals, consent record (A10). Add `"archeology": None` to `_STAGE_TO_REBUILD_SCOPE` (per-stage recover, like finalize stages). Header badge and provenance chip derive from the manifest — UI holds no separate "frozen" state.

**Files:** `src/prep/core/atlas/`, `src/prep/services/pipeline_provenance.py`
**Addenda:** B4
**Tests:** provenance test beside `tests/test_phase145_provenance_preserves_hash_algo.py`
**Blockers:** T3.1

---

### T3.3 — MCP multi-tier LOD + retrieval source

**Tier:** opus | **Effort:** max

Update `src/prep/mcp_tools.py` with multi-tier LOD. `prep()` budget: 12,000 chars (not 8,000 — use the tool default). Register `/prep-archeology` prompt in `_PROMPTS` in `mcp/server.py` (beside `prep-onboard` handler). Add loader for `trace_subsystem_blueprints.jsonl` and `trace_protocols.jsonl` keyed by `cluster_id` (same style as `core/index.py:1948` module loader). Attach transitions, protocols, and rationales to hits in the MCP layer (after retrieval, not inside `search()` — no source plug-in point exists). `prep_search(intent="trace"|"rationale")` carries the three-level verdict on each result. `prep_concepts()` pre-populated with categories: `invariant`, `protocol`, `architecture`, `workaround`.

**Files:** `src/prep/mcp_tools.py`, `src/prep/mcp/server.py`, `src/prep/core/index.py`, `src/prep/core/intent.py`
**Addenda:** A9, B8, E5, F3
**Tests:** MCP tool tests, search retrieval tests
**Blockers:** T3.1, T3.2

---

### T3.4 — Keep set + reset scope protection

**Tier:** sonnet | **Effort:** high

Add `ARCHEOLOGY_OUTPUTS: OutputSpec` with the three data files (`trace_subsystem_blueprints.jsonl`, `trace_protocols.jsonl`, `reflexion_audit.json`) plus `trace_archeology_manifest.json`. Union it in `build_keep_set()` (`stages.py:432`) for every scope so enrichment/finalize resets never wipe archeology outputs. Only the explicit "discard archeology snapshot" action removes them. Mode-aware branch in `build_keep_set()` adds the three archeology output files so manual rebuild does not delete them.

**Files:** `src/prep/services/pipeline/stages.py`
**Addenda:** A3, B3
**Tests:** extend `tests/test_reset_barrier_finalize_scope.py` and `tests/test_scoped_full_reset.py` — both reset scopes leave the four archeology files in place
**Blockers:** T3.2

---

## Sprint 4: Dashboard UI & Visualizations (Days 14-18)

### T4.1 — ArcheologyPreflightModal

**Tier:** opus | **Effort:** max

Implement `ArcheologyPreflightModal.tsx` in `@prep/ui`. No hardcoded vendor model names or dollar figures (BLOCKING — A1). Read endpoint through the resolution chain (`stage → STAGE_MODEL_SLOT → llm_config → endpoint_id → provider`), display the endpoint's display name, and compute estimate only when the provider record carries a price table. Live token/cost estimators using chars-per-token heuristic (labelled as estimate). Per-cluster fit check against context window — show largest single prompt and the sum. Handle `None` client as "blocked by policy" with clear messaging (not a disabled button). Feature gate: read `feature_gate.py`, show upgrade path when gated (B9 — tier is a product decision, left open). Safeguards checklist: Murphy Reflexion toggle, freeze index on completion.

**Files:** `packages/ui/src/components/archeology/ArcheologyPreflightModal.tsx` (new)
**Addenda:** A1 (BLOCKING), A7, B9, D1, D3, D4, E1, F1
**Tests:** component tests, feature gate test
**Blockers:** T1.2 (slot must be registered), T1.3 (clusters for estimation)

---

### T4.2 — 3-Wave Pipeline View

**Tier:** opus | **Effort:** max

Adapt `GraphEnrichmentPipeline.tsx` to render the 3 Archeology Waves when project is in `reverse_engineer` mode. Add `archeology?: ArcheologyStatus` prop with per-cluster entries (cluster id, state, tokens in/out, transitions found) and the reflexion convergence figure. Populated from a dedicated status endpoint — never folded into an existing prop (shared props leaked progress between rows historically). Wave 1: Structural Decomposition (instant <2s progress bar for AST Extraction, Call Graph Building, Louvain). Wave 2: Card Grid (one card per subsystem: name, hub file count, live status badge with spinner, model badge, live token ticker, extracted metrics). Wave 3: Reflexion & Blueprint (convergence %, divergences count, absences count, Master Blueprint generation).

**Files:** `src/prep/dashboard/.../GraphEnrichmentPipeline.tsx`, `packages/ui/src/types.ts`
**Addenda:** C2, D6
**Tests:** component tests, status endpoint test
**Blockers:** T4.1, T5.6 (status endpoint)

---

### T4.3 — SubsystemBlueprintsPanel

**Tier:** fable | **Effort:** ultracode

Implement `SubsystemBlueprintsPanel.tsx` in `PANEL_REGISTRY` (id: `'subsystem-blueprints'`, category: `'context'` — NOT a new category, BLOCKING A2). Use the existing `@xyflow/react` 12 + `elkjs` diagram stack (NOT Mermaid — B1). Add `StateNode` and `TransitionEdge` components on that stack. 5-tuple drawer reuses `DiagramSidebar`. Four interactive tabs: (1) State Machines — interactive graph with states and transition edges, click edge opens side-drawer with full 5-tuple (trigger, guard, action, source anchor), (2) Wire Protocols & Dataflows — ingress/egress packet envelopes, RPC serialization layouts, event queues, (3) Murphy Reflexion Matrix — cross-module dependency matrix with green/orange/red cells (verified/divergence/absence), (4) "Why This Hack Exists" Explorer — searchable card list of workaround rationales with source anchors.

**Files:** `packages/ui/src/components/archeology/SubsystemBlueprintsPanel.tsx` (new), `packages/ui/src/types/layout.ts`, `packages/ui/src/components/architecture/` (extend)
**Addenda:** A2 (BLOCKING), B1
**Tests:** component tests, panel registry test
**Blockers:** T3.1 (reflexion data), T3.3 (MCP retrieval)

---

### T4.4 — Header Freeze Badge & Snapshot Controls

**Tier:** sonnet | **Effort:** high

Add status badge next to Project Picker: `Archeology Snapshot: Complete (Frozen)`. Badge state derives from `trace_archeology_manifest.json` presence (B4), not a separate UI flag. Staleness detection: compare file hashes against manifest — show "stale, built from an earlier tree" when any file hash has changed (C3). Quick-action popover: View Subsystem Blueprints, Copy MCP Agent Prompt Snippet, Re-Run Archeology Snapshot (launches pre-flight modal). No watcher, no automatic re-run.

**Files:** `src/prep/dashboard/.../Header.tsx` (or equivalent)
**Addenda:** B4, C3
**Tests:** component tests, staleness detection test
**Blockers:** T3.2 (manifest), T4.1 (pre-flight modal for re-run)

---

## Sprint 5: Dogfooding, Tests & Real-World Evaluation (Days 19-22)

### T5.1 — Cancel endpoint

**Tier:** sonnet | **Effort:** med

Add `cancel_archeology(project_id)` with the same contract as `cancel_fast_sync`, `cancel_deep_enrichment`, `cancel_finalize` (`orchestrator.py:1586/1651/1655`). Expose on the pipeline router beside the others. Checked by workers between requests (A6, D2).

**Files:** `src/prep/services/pipeline/orchestrator.py`, `src/prep/api/routers/pipeline.py`
**Addenda:** A6, D2
**Tests:** cancel endpoint test
**Blockers:** T2.2 (workers must exist)

---

### T5.2 — Status endpoint

**Tier:** sonnet | **Effort:** high

Add `archeology` block to `pipeline_status()` (`api/routers/pipeline.py:433`) following the same file-derived pattern (count `trace_subsystem_blueprints.jsonl`, read per-cluster state, manifest presence, staleness from C3). No in-memory-only state that a restart would lose. Cluster count and per-cluster state from the blueprint jsonl.

**Files:** `src/prep/api/routers/pipeline.py`
**Addenda:** C2, C3, D6
**Tests:** status endpoint test
**Blockers:** T2.2, T3.2

---

### T5.3 — Provenance & consent for decompiled inputs

**Tier:** opus | **Effort:** xhigh

Authorization step records an explicit acknowledgement and input provenance (path, hash, declared origin) into the snapshot manifest. Reuse the licence-gate pattern from the Halbert corpus work rather than inventing a new one. The pre-flight modal's "Authorize and Launch" button triggers this recording.

**Files:** `src/prep/core/archeology/` (new consent module), `src/prep/api/routers/` (authorization endpoint)
**Addenda:** A10
**Tests:** consent recording test, provenance manifest test
**Blockers:** T3.2 (manifest shape), T4.1 (pre-flight modal)

---

### T5.4 — Comprehensive test suite

**Tier:** opus | **Effort:** xhigh

Extend the existing test suites with archeology-specific cases: (1) Keep set: `tests/test_reset_barrier_finalize_scope.py` and `tests/test_scoped_full_reset.py` — both reset scopes leave the four archeology files in place. (2) Provenance: case beside `tests/test_phase145_provenance_preserves_hash_algo.py` for `compute_stage_provenance(project_id, "archeology")`. (3) Disabled stages: case in `tests/test_disabled_stages.py` that `pipeline_mode=reverse_engineer` gates `deepening`, `antibodies`, `audit`, `rules` and leaves `inferred_edges` on. (4) Profile resolution: `tests/test_pipeline_profiles.py` gains the layer-3 default-profile override. (5) Verifier: `tests/test_reflexion_verifier.py` covers all three verdicts against fixture edge files.

**Files:** `tests/test_reset_barrier_finalize_scope.py`, `tests/test_scoped_full_reset.py`, `tests/test_phase145_provenance_preserves_hash_algo.py`, `tests/test_disabled_stages.py`, `tests/test_pipeline_profiles.py`, `tests/test_reflexion_verifier.py` (new)
**Addenda:** C4
**Tests:** self
**Blockers:** T1.1, T3.1, T3.2, T3.4

---

### T5.5 — Benchmark against real repo fixtures

**Tier:** fable | **Effort:** max

Benchmark against real repo fixtures: `PowerMateReborn` (C++/Obj-C), `ripgrep-rust`, `alamofire-swift`. Measure Reflexion convergence rate (verified vs plausible vs absent). Measure agent task-solving speed with the reverse-engineered MCP surface vs baseline. Document findings and any false-positive divergences or absences from dynamic-dispatch code (Objective-C message sends, C++ virtual calls, function pointers).

**Files:** `tests/fixtures/` (benchmark repos), benchmark scripts
**Addenda:** none (evaluation)
**Tests:** benchmark results documented
**Blockers:** T3.1, T3.3, T4.3 (full pipeline + UI must work)

---

## Dependency Graph

```
T1.1 (pipeline_mode + profile) ──────────────────────────────────────┐
  ├── T1.2 (frontier_archeology slot) ──────────────────────┐       │
  ├── T1.3 (structural clustering unit) ───────────┐        │       │
  │                                                │        │       │
  ├── T2.1 (archeology prompts via augmenter) ─────┤        │       │
  │                                                │        │       │
  ├── T2.2 (subsystem worker) ◄── T1.1,T1.2,T1.3,T2.1       │       │
  │     │                                        │        │       │
  │     ├── T2.3 (protocol worker) ◄── T2.2      │        │       │
  │     │                                        │        │       │
  │     ├── T3.1 (reflexion verifier) ◄── T2.2,T2.3       │       │
  │     │     │                                  │        │       │
  │     │     ├── T3.2 (atlas + manifest) ◄── T3.1        │       │
  │     │     │     ├── T3.3 (MCP LOD) ◄── T3.1,T3.2       │       │
  │     │     │     ├── T3.4 (keep set) ◄── T3.2           │       │
  │     │     │     ├── T4.4 (freeze badge) ◄── T3.2,T4.1  │       │
  │     │     │     └── T5.2 (status endpoint) ◄── T2.2,T3.2       │
  │     │     │                                              │       │
  │     │     ├── T4.1 (preflight modal) ◄── T1.2,T1.3      │       │
  │     │     │     ├── T4.2 (3-wave view) ◄── T4.1,T5.2     │       │
  │     │     │     └── T5.3 (consent) ◄── T3.2,T4.1         │       │
  │     │     │                                              │       │
  │     │     ├── T4.3 (blueprints panel) ◄── T3.1,T3.3     │       │
  │     │     │                                              │       │
  │     │     ├── T5.1 (cancel endpoint) ◄── T2.2            │       │
  │     │     ├── T5.4 (test suite) ◄── T1.1,T3.1,T3.2,T3.4  │       │
  │     │     └── T5.5 (benchmarks) ◄── T3.1,T3.3,T4.3       │       │
  │     │                                                    │       │
  └──────────────────────────────────────────────────────────┘       │
```

## Parallelization Opportunities

**Wave A (Sprint 1, parallel after T1.1):**
- T1.2 (slot registration) || T1.3 (clustering wiring) || T2.1 (prompts via augmenter)

**Wave B (Sprint 2, after Wave A):**
- T2.2 (subsystem worker) — sequential, largest single task

**Wave C (Sprint 3, parallel after T2.2):**
- T2.3 (protocol worker) || T5.1 (cancel endpoint)
- Then T3.1 (reflexion verifier) after T2.3

**Wave D (Sprint 3-4, parallel after T3.1):**
- T3.2 (atlas + manifest) || T3.4 (keep set)
- T4.1 (preflight modal) — can start after T1.2 + T1.3

**Wave E (Sprint 4, parallel after Wave D):**
- T3.3 (MCP LOD) || T4.2 (3-wave view) || T4.4 (freeze badge) || T5.2 (status endpoint) || T5.3 (consent)

**Wave F (Sprint 4, after T3.1 + T3.3):**
- T4.3 (blueprints panel) — most complex UI, needs reflexion + MCP data

**Wave G (Sprint 5, after all):**
- T5.4 (test suite) || T5.5 (benchmarks)

## Summary Table

| Task | Sprint | Tier | Effort | Complexity Driver |
|------|--------|------|--------|-------------------|
| T1.1 pipeline_mode + profile | 1 | fable | max | Foundational, many integration points, cross-cutting |
| T1.2 frontier_archeology slot | 1 | opus | xhigh | 4 touch points, both assignment modes |
| T1.3 structural clustering unit | 1 | sonnet | high | Well-defined, existing function |
| T2.1 archeology prompts via augmenter | 2 | opus | max | Extend existing contract, augmenter integration |
| T2.2 subsystem worker | 2 | fable | ultracode | Core engine, token management, splitting, resume |
| T2.3 protocol worker | 2 | opus | xhigh | Cross-boundary synthesis, shares infra with T2.2 |
| T3.1 reflexion verifier | 3 | fable | ultracode | Novel algorithm, 3-level verdict, hallucination guard |
| T3.2 atlas + manifest | 3 | opus | max | Blueprint generation, provenance shape, manifest |
| T3.3 MCP multi-tier LOD | 3 | opus | max | MCP layer, retrieval source, 3-level verdict surfacing |
| T3.4 keep set + reset scope | 3 | sonnet | high | Well-defined, test-focused |
| T4.1 preflight modal | 4 | opus | max | Many data integration points, no vendor names, feature gate |
| T4.2 3-wave pipeline view | 4 | opus | max | Real-time status, card grid, 3 waves |
| T4.3 blueprints panel | 4 | fable | ultracode | Most complex UI, 4 tabs, diagram stack, reflexion matrix |
| T4.4 freeze badge | 4 | sonnet | high | Manifest-derived, staleness detection |
| T5.1 cancel endpoint | 5 | sonnet | med | Follows existing pattern |
| T5.2 status endpoint | 5 | sonnet | high | File-derived pattern, staleness |
| T5.3 consent + provenance | 5 | opus | xhigh | Licence-gate pattern, legal sensitivity |
| T5.4 test suite | 5 | opus | xhigh | 5 test files, 3 verdicts, all reset scopes |
| T5.5 benchmarks | 5 | fable | max | Full pipeline evaluation, 3 repos, metrics |

## Notes

- **fable + ultracode** (3 tasks): T2.2, T3.1, T4.3 — the three hardest tasks. Each involves novel algorithms or complex interactive UI with no existing template to follow. These should be assigned to the most capable agent and given maximum reasoning budget.
- **fable + max** (3 tasks): T1.1, T5.5 — foundational architecture and full-pipeline evaluation.
- **opus + max** (4 tasks): T2.1, T3.2, T3.3, T4.1, T4.2 — complex multi-file integration with clear specs but many touch points.
- **opus + xhigh** (3 tasks): T1.2, T2.3, T5.3, T5.4 — well-specified complex work.
- **sonnet + high/med** (4 tasks): T1.3, T3.4, T4.4, T5.1, T5.2 — straightforward implementation following existing patterns.
