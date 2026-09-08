# PLAN: Reverse Engineering Pipeline ("Deep Codebase Archeology")

**Date:** 2026-09-08  
**Author:** SourcePrep Engineering Team  
**Status:** Research-Integrated Architecture & Implementation Plan — **trimmed scope per Addendum G (2026-09-08, same-day revision)**
**Target Context:** the endpoint assigned to the `frontier_archeology` slot, selectable in the model picker via the new Archeology group in LLM Assignments (never vendor-named in product surfaces)  
**Location:** `.handoff/PLAN-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md`

---

## 1. Executive Summary & Academic Lineage

This implementation integrates foundational software engineering reverse-engineering principles (Chikofsky & Cross 1990, Mayrhauser & Vans 1995, Murphy et al. Reflexion Modeling) with 2025–2026 breakthroughs in AI program comprehension (**ProtocolGPT**, **ArchAgent**, **RepoProbe**, and **SK²Decompile**).

SourcePrep's **Deep Codebase Archeology** mode provides a run-once, high-capacity pipeline designed for foreign, legacy, closed-source, or decompiled codebases. It transforms raw source and structural call graphs into **verified mental models, formal state machines, wire protocols, and decompiled logic rationales**, exposed via SourcePrep's Model Context Protocol (MCP) server and surfaced in the dashboard through a dedicated 3-wave pipeline view, an Archeology task group in LLM Assignments, and the existing Concepts/Atlas panels (trimmed scope, Addendum G).

---

## 2. Research-Integrated Architectural Components

```
┌───────────────────────────────────────────────────────────────────────────────┐
│              PHASE 1: STRUCTURAL AST & GRAPH TOPOLOGY (Rust Engine)           │
│         Extracts AST symbols, call edges, imports, and hub centrality         │
└──────────────────────────────────────┬────────────────────────────────────────┘
                                       │
                                       ▼
┌───────────────────────────────────────────────────────────────────────────────┐
│         PHASE 2: STRUCTURAL LOUVAIN PARTITIONING (SK²Decompile Phase 1)       │
│        Partitions graph into cohesive modules in <200ms purely via AST        │
└──────────────────────────────────────┬────────────────────────────────────────┘
                                       │
                                       ▼
┌───────────────────────────────────────────────────────────────────────────────┐
│     PHASE 3: 1M FRONTIER MACRO-SYNTHESIS (RepoProbe 3-Layer + ProtocolGPT)    │
│  • Layer 1 (Topology): Ingress/Egress, Public API contracts                   │
│  • Layer 2 (State Machines): 5-Tuple Transition Recovery                      │
│  • Layer 3 (Archeology): Decompiled intent, "Why this hack exists"           │
└──────────────────────────────────────┬────────────────────────────────────────┘
                                       │
                                       ▼
┌───────────────────────────────────────────────────────────────────────────────┐
│         PHASE 4: MURPHY REFLEXION VERIFICATION (Hallucination Guard)          │
│   Compares Synthesized Model ◄──► Physical AST Call Graph (trace_edges)       │
│   Outputs: Convergences (Verified), Divergences (Hidden Coupling), Absences   │
└──────────────────────────────────────┬────────────────────────────────────────┘
                                       │
                                       ▼
┌───────────────────────────────────────────────────────────────────────────────┐
│                 PHASE 5: MULTI-TIER LOD EXPOSURE VIA MCP & UI                 │
│   • prep(): Executive Architecture Blueprint (<12,000 chars, addendum A9)     │
│   • prep_search(intent="trace"|"rationale"): State machines & protocols       │
│     with per-claim verified/plausible/absent verdicts (B5)                    │
│   • prep_concepts(): Invariant axioms & decompiled workarounds                │
│   • Dashboard: 3-wave pipeline view with convergence badges (Addendum G)      │
└───────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 SK²Decompile Two-Phase Separation
Borrowing from **SK²Decompile** (2025–2026), the pipeline strictly separates:
* **Structural Recovery (Phase 1 & 2):** Deterministic AST call graph extraction and Louvain community detection. This creates the topological skeleton without LLM calls.
* **Semantic Synthesis (Phase 3):** Frontier reasoning models ingest whole clusters with structural call trees to extract high-level mental models.

### 2.2 ProtocolGPT 5-Tuple State Machine Recovery
Following **ProtocolGPT** (NDSS 2025/2026), state transitions within subsystems are formally extracted as 5-tuples:
$$\text{Transition} = \langle S_{\text{from}}, \text{Trigger Event}, \text{Guard Condition}, S_{\text{to}}, \text{Side Effect / Action} \rangle$$
This enables:
1. Zero-ambiguity state transition tables in `trace_subsystem_blueprints.jsonl`.
2. State transition tables surfaced as seeded concepts and text in the pipeline view; an interactive dashboard visualizer was cut under the trimmed scope (Addendum G) and can be reintroduced later on the existing `@xyflow/react` stack (B1) if dogfooding demands it.
3. Precise, graph-traversable paths when agents query `prep_search(intent="trace")`.

### 2.3 Murphy Reflexion Model (The Verification Engine)
To prevent LLM hallucination over massive contexts, we implement the classic **Murphy, Notkin & Sullivan Reflexion Model**:
1. The 1M-context model outputs its synthesized subsystem dependency map.
2. An automated Python/Rust verifier reconciles this against the physical AST call graph (`trace_edges.jsonl`).
3. It computes three sets:
   * **Convergences:** Conceptual dependencies that match physical code call edges (verified architecture).
   * **Divergences (Hidden Coupling):** Physical call edges that exist in code but were not declared in the architectural model (leaky abstractions, hidden side-channels, circular dependencies).
   * **Absences (Hallucinations):** Conceptual dependencies claimed by the LLM that do not exist in the code graph.
4. Outputs are saved to `reflexion_audit.json` and surfaced in both the dashboard and MCP audit reports.

### 2.4 RepoProbe 3-Layer Repository Schema
Synthesized knowledge is categorized according to the **RepoProbe** academic benchmark schema:
* **Layer 1: Project Architecture & Topology:** External ingress/egress boundaries, IPC/network endpoints, subsystem roles, hub files.
* **Layer 2: Domain Ontology & State Machines:** Business entity definitions, formal state transitions, concurrency and memory ownership contracts.
* **Layer 3: Implementation Nuances & Decompiled Intent:** "Why This Hack Exists"—reconstructing the external bug, OS limitation, or performance constraint that necessitated non-obvious code.

---

## 3. Detailed Technical Pipeline Execution

Under `PIPELINE_PROFILES["reverse_engineer"]`:

| Stage | Name | Implementation & Research Integration | Output Files |
| :--- | :--- | :--- | :--- |
| **1** | `structural` | Rust parser extracts AST, nodes, calls, and in-degrees. | `trace_nodes.jsonl`, `trace_edges.jsonl` |
| **1b** | `structural_clustering` | Instantaneous Louvain community detection on AST edges (<200ms, 0 LLMs). Partitions repo into 5–15 subsystems. | `trace_structural_clusters.json` |
| **2–3** | `inferred_edges`, `catalogue` | **BYPASSED.** Heuristic pairwise edges are superseded by whole-cluster macro-synthesis. | None |
| **4** | `validation` | Validates structural graph consistency. | `validation_manifest.json` |
| **5** | `knowledge` | Fast embedding of raw code chunks for hybrid lexical/vector fallback. | `knowledge_documents.json`, `embeddings.npy` |
| **6** | `subsystem_synthesis` | **1M-Context Macro-Pass:** Ingests complete cluster source + AST. Employs **RepoProbe 3-Layer Schema** + **ProtocolGPT 5-Tuple Recovery**. Two-pass execution protects against completion token limits. | `trace_subsystem_blueprints.jsonl` |
| **7** | `cross_protocols` | Cross-subsystem boundary synthesis: Wire protocols, RPC messages, serialization schemas, and event cascades. | `trace_protocols.jsonl` |
| **8** | `reflexion_verification` | **Murphy Reflexion Engine:** Reconciles synthesized architecture against physical AST call graph. Extracts Convergences, Divergences, and Absences. | `reflexion_audit.json` |
| **9** | `deepening` | **BYPASSED.** Redundant under 1M context. | None |
| **10** | `deep_knowledge` | Embeds the synthesized Subsystem Blueprints and Protocol specs as first-class retrieval chunks. | `deep_knowledge_manifest.json` |
| **11** | `atlas` | Compiles the **Master Reverse-Engineered Blueprint** (Global Topology, State Lifecycles, Subsystem Dependency Matrix). | `atlas.json` |
| **12** | `rules` | Transformed into **"System Invariant Axioms"** (Unchecked preconditions, locking rules). | `rules_manifest.json` |
| **13** | `concepts` | Pre-populates `prep_concepts` with domain models, invariants, and "Why This Hack Exists" rationales. | `concepts_manifest.json` |
| **14** | `audit` | Repurposed to **Architectural Risk Audit** (flagging Divergences from Stage 8, unhandled error states). | `audit_manifest.json` |
| **15** | `antibodies` | **BYPASSED.** Active regression guards are dormant in RE mode. | None |

---

## 4. Prompt Engineering & Schemas

### 4.1 Subsystem Macro-Prompt Specification (`subsystem_worker.py`)

```markdown
You are a Principal Systems Reverse Engineer conducting deep architectural recovery on a subsystem.

### INPUT DATA:
- SUBSYSTEM NAME: {cluster_name}
- STRUCTURAL HUB FILES: {hub_files}
- CALL GRAPH & AST TOPOLOGY:
{ast_edges_and_symbols}
- COMPLETE SUBSYSTEM SOURCE CODE:
{complete_source_files}

### EXECUTION REQUIREMENTS:
Produce a rigorous reverse-engineering report adhering to the RepoProbe 3-layer ontology and ProtocolGPT state machine specifications.

#### 1. REPOPROBE LAYER 1: ARCHITECTURAL TOPOLOGY
- Subsystem primary responsibility and design patterns implemented.
- Public ingress entry points, egress calls, and external dependency boundaries.

#### 2. REPOPROBE LAYER 2: PROTOCOLGPT 5-TUPLE STATE TRANSITIONS
Extract all formal state transitions inside this subsystem using exact JSON tuples:
[
  {
    "from_state": "DISCONNECTED",
    "trigger_event": "CONNECT_REQUEST(endpoint)",
    "guard_condition": "endpoint != null && auth_token.is_valid()",
    "to_state": "HANDSHAKING",
    "action": "send_handshake_packet(); start_timeout_timer(5000);"
  }
]
- Include error recovery transitions, terminal states, and retry loops.
- Document implicit concurrency, locking models, and memory ownership boundaries.

#### 3. REPOPROBE LAYER 3: DECOMPILED INTENT & WORKAROUND ARCHEOLOGY
- Identify non-obvious workarounds, bitwise operations, custom allocators, or defensive fallbacks.
- Deduce the likely external limitation, OS bug, or legacy hardware/wire quirk that necessitated each workaround.
```

---

## 5. UI / UX Direction for the SourcePrep Dashboard — **trimmed scope (Addendum G)**

Under the trimmed strategy the archeology mode adds **exactly three UI surfaces** and reuses everything else. The dedicated `SubsystemBlueprintsPanel` (formerly §5.4: 4 tabs, Mermaid state diagrams, wire-protocol viewer, interactive reflexion matrix, workaround explorer) is **cut entirely** — archeology results reach the user through auto-seeded Concepts, the Atlas blueprint, and the MCP surface (§6). The header gets a plain manifest-derived badge, no popover menu.

### 5.1 Project Creation & Mode Selector ("The Fork in the Road")
In `ProjectModal` (and Project Settings $\rightarrow$ Pipeline Defaults):
When adding or selecting a project, the user is presented with two clear operating modes:

```
┌───────────────────────────────────────────────┬───────────────────────────────────────────────┐
│ 🟢 ACTIVE DEVELOPMENT (Default)               │ 🟣 DEEP ARCHEOLOGY / REVERSE ENGINEERING       │
├───────────────────────────────────────────────┼───────────────────────────────────────────────┤
│ For codebases you are actively authoring,     │ For foreign, legacy, closed, or decompiled    │
│ editing, and maintaining.                     │ codebases you need to understand.             │
│                                               │                                               │
│ • Incremental builds on file save             │ • 1-time deep comprehension pass              │
│ • Local & fast cloud models                   │ • Large-context endpoint (assigned in LLM      │
│                                               │   Assignments → ARCHAEOLOGY, §5.6)            │
│ • Automatic file watcher enabled              │ • File watcher frozen / disabled              │
│ • Tech debt opportunities & antibodies        │ • State machines & wire schemas with per-     │
│                                               │   claim verified badges (B5)                  │
└───────────────────────────────────────────────┴───────────────────────────────────────────────┘
```

### 5.2 Simplified Pre-Flight Modal (`ArcheologyPreflightModal.tsx`)
Because assigned endpoints consume real API credits, the user is never blindsided. Clicking **"Run Deep Archeology"** (in the 3-wave view, §5.3 — the single entry point for the action) launches the pre-flight modal. Estimates are per-cluster (A7), use the chars-per-token heuristic + margin labelled as an estimate (D3), and are calibrated from actual usage recorded in the manifest on any prior run.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ 🟣 Deep Codebase Archeology — Pre-Flight Inspector                                     │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. STRUCTURAL PARTITIONING (Rust AST Engine)                                           │
│    ✓ 184 source files analyzed                                                        │
│    ✓ 6 architectural subsystems identified via Louvain Graph Partitioning:             │
│      • networking_core (42 files, ~320k chars)                                         │
│      • auth_session (18 files, ~110k chars)                                            │
│      • storage_engine (35 files, ~280k chars)                                          │
│      • protocol_framing (22 files, ~190k chars)                                        │
│      • state_coordinator (31 files, ~240k chars)                                       │
│      • utility_runtime (36 files, ~180k chars)                                         │
│                                                                                        │
│ 2. ESTIMATED TOKEN USAGE (per-cluster, chars/token heuristic — see A7/D3):             │
│    sum: ~1.15M in / ~65k out · largest single prompt: ~320k chars (fits <window>)       │
│                                                                                        │
│ 3. ASSIGNED ENDPOINT (resolved from the frontier_archeology slot in LLM Assignments):  │
│    <endpoint display name>  | context: <window> | largest prompt: <n> | est: <if priced>│
│    (read-only; change it in LLM Assignments → ARCHAEOLOGY — no vendor names hardcoded; │
│     see Addenda A1/F1. Window from provider model metadata, else endpoint record,       │
│     else asked once here; the run is refused while the window is unknown)              │
│                                                                                        │
│ 4. SAFEGUARDS:                                                                         │
│    [x] Run Murphy Reflexion Model (Compare mental model vs AST call graph)             │
│    [x] Freeze index on completion (Disable auto-rebuild to prevent re-runs)            │
│    [ ] I confirm this codebase may be sent to the assigned endpoint                    │
│        (consent + input provenance recorded in the snapshot manifest — A10)            │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [Cancel]                                       [Authorize and Launch Archeology (<est>)]│
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 5.3 Adapted Pipeline View (`GraphEnrichmentPipeline.tsx`)
When a project is in `reverse_engineer` mode, the dashboard's 15-stage pipeline switches to the **Archeology 3-Wave View**:

* **Wave 1: Structural Decomposition (Rust AST)**
  * Displays an instantaneous (<2s) progress bar completing `AST Extraction`, `Call Graph Building`, and `Louvain Community Detection`.
* **Wave 2: Frontier Subsystem Archeology (Parallel Macro-Pass)**
  * Renders a responsive **Card Grid** (one card per subsystem: e.g. `networking_core`, `auth_session`):
    * Card header: Subsystem name & hub file count.
    * Live status badge: `Synthesizing...` (with spinner) or `Complete`.
    * Endpoint badge: the assigned endpoint's **display name** from the resolver (never a vendor string — A1).
    * Live token ticker: `182,400 in / 9,120 out`.
    * Extracted metrics: `14 State Transitions | 6 Domain Invariants | 3 Workarounds`.
    * A per-card **Cancel** honoured by the workers between requests (A6/D2).
* **Wave 3: Reflexion & Blueprint Synthesis**
  * Displays real-time reconciliation:
    * `Convergences: 94% (Verified Architecture)`
    * `Divergences: 3 (Hidden Coupling / Leaky Abstractions)`
    * `Absences: 0 (No Hallucinations Detected)`
  * Generates Master Architecture Blueprint.

### 5.4 Results Surface — **no new panel (Addendum G, decided 2026-09-08)**

There is no `SubsystemBlueprintsPanel`. Archeology results are read through surfaces that already exist:

* **Concepts panel** — `state_machine` transitions, `protocols`, and `workarounds` ("Why This Hack Exists" entries) are seeded into `prep_concepts` with categories `invariant`, `protocol`, `architecture`, `workaround` (§6, stage 13). Users browse and search them there.
* **Architecture panel / Atlas** — the Master Reverse-Engineered Blueprint (stage 11) is Atlas content and renders in the existing Atlas surface. No new visualization.
* **Pipeline view** — reflexion outcomes are conveyed by the Wave 3 badges (§5.3). A short divergence list (top hidden couplings, one line each) may appear under the badge; there is no interactive cross-module matrix.
* **MCP** — agents get Tier-1/Tier-2 LOD via existing tools (§6). The `/prep-archeology` interactive prompt is **deferred** out of this plan.

### 5.5 Header Badge (plain, manifest-derived)
In the dashboard header next to the Project Picker:
* Status badge: `🟣 Archeology Snapshot: Complete (Frozen)` or `⚠ Stale — built from an earlier tree` (staleness from addendum C3).
* The badge is derived entirely from `trace_archeology_manifest.json` (B4) — the UI holds no separate "frozen" state.
* No popover menu. Re-running archeology happens through the preflight modal (§5.2), which is the single entry point for the action.

### 5.6 Frontier Model in the Model Picker (LLM Assignments) — **primary model-selection surface**
The frontier model is **not** chosen inside the archeology modal. It enters through the existing model-assignment machinery:

* **`LLMAssignmentsPipeline.tsx`** gains a fourth task group, **ARCHAEOLOGY**, beside FAST / DEEP / OTHER, containing two rows:
  * `archeology.subsystem` — "Subsystem Archeology" (Worker) — high token volume
  * `archeology.protocol` — "Cross-Subsystem Protocols" (Worker) — medium token volume
  * Both registered in `PrepTaskId`, `TASK_LABELS`, `TASK_TAGS`, `TASK_CLOUD_PREF` (`packages/ui/src/types.ts`).
* Each row uses the **existing assignment block UI** (`LLMAssignmentBlockCard` → endpoint + model dropdowns from the provider model list). `ModelCard.tsx` itself needs **no changes** — a frontier endpoint is selectable the same way any cloud endpoint is, and its models populate from the provider's model metadata (`context_window` / `context_length` included; F1).
* Backend wiring (addendum B2/D1/E2): `TASK_TO_SLOT` (server.py:625) maps both task ids to `frontier_archeology`; `SLOT_MAP` (server.py:494) maps the slot to `llm_config["frontier_archeology_model"]`; `_SIDEBAR_SLOTS` (`api/routers/llm.py:922`) gains the slot so the connectivity check and sidebar show it.
* Resolution works in **both assignment modes** (C1): structured mode resolves task → slot → config; mapped mode shows the Archeology assignment rows in this panel.
* The preflight modal (§5.2) calls the **same resolver** and shows a read-only readout of whatever endpoint+model comes back, with a shortcut link to this panel when unassigned or blocked by admin policy (D1). This is what keeps vendor names out of archeology UI copy (A1).

---

## 6. MCP Surface & Level of Detail (LOD)

To prevent overflowing agent context windows while delivering deep insights:

1. **`prep()` (Tier 1 - LOD 1, <12,000 characters — addendum A9):**
   - Executive Architecture Blueprint.
   - Subsystem roles, primary ingress points, and top state lifecycles.
   - Reflexion status (e.g. "Architecture verified: 94% convergence, 3 hidden couplings detected").
2. **`prep_search(query, intent="trace" | "rationale")` (Tier 2 - LOD 2):**
   - Retrieves full 5-tuple state transitions, wire protocol schemas, and specific workaround rationales from `trace_subsystem_blueprints.jsonl`.
   - Every claim carries its three-level verdict (`verified` / `plausible` / `absent`, B5) so downstream agents never read an unverified claim as fact. Loaders are keyed by `cluster_id` and attached post-retrieval in the MCP layer — `search()` itself is untouched (E5/F3).
3. **`prep_concepts()`:**
   - Pre-populated with categories: `invariant`, `protocol`, `architecture`, and `workaround`.
4. ~~Interactive MCP Prompt `/prep-archeology` (Tier 3 - LOD 3)~~ — **deferred (Addendum G).** Tier 1/2 coverage from existing tools is sufficient for the trimmed scope; revisit only if dogfooding shows agents need the full dossier.

---

## 7. Phased Implementation Plan — **trimmed scope (Addendum G, 2026-09-08)**

Four sprints, ~11 days, replacing the original 22-day plan. Backend keeps the full pipeline; UI builds exactly three surfaces (§5). No new panel, no diagram library, no MCP prompt work.

### Sprint 1: Wiring, Guards & Frontier Model in the Model Picker (Days 1–2)
- [ ] Add project config key `pipeline_mode: "production" | "reverse_engineer"` (A4/B7); layer-3 default profile becomes `reverse_engineer` in that mode (`pipeline_profiles.py`), leaving `inferred_edges` ON and disabling `deepening`/`antibodies`/`audit`/`rules` (B5).
- [ ] Enforce `auto_rebuild: false` for the mode in `api/routers/projects/crud.py` (create/update) and `services/scope_orchestrator.py` (B6); watcher refuses to schedule.
- [ ] Add `ARCHEOLOGY_OUTPUTS` (`trace_subsystem_blueprints.jsonl`, `trace_protocols.jsonl`, `reflexion_audit.json`, `trace_archeology_manifest.json`) and union into `build_keep_set()` for every scope (B3).
- [ ] **Model picker:** register `archeology.subsystem` / `archeology.protocol` in `TASK_TO_SLOT` (server.py:625) → `frontier_archeology`; add slot to `SLOT_MAP` (server.py:494) and `_SIDEBAR_SLOTS` (`api/routers/llm.py:922`).
- [ ] **Model picker UI:** new ARCHAEOLOGY task group in `LLMAssignmentsPipeline.tsx` + `PrepTaskId`/`TASK_LABELS`/`TASK_TAGS`/`TASK_CLOUD_PREF` entries in `packages/ui/src/types.ts`. Assignment blocks use existing `LLMAssignmentBlockCard` — no `ModelCard` changes (§5.6).
- [ ] Feature-gate entry `"archeology"` in `src/prep/core/feature_gate.py` (tier = open product decision, B9).
- [ ] ✅ `archeology/clustering.py` (structural Louvain wrapper, unit of work) — **already landed** pre-sprint.
- [ ] Tests: `test_pipeline_profiles.py` (layer-3 override), `test_disabled_stages.py` (mode gating matrix, B5), reset-scope keep-set tests (C4).

### Sprint 2: Backend Pipeline — Workers, Verifier, Provenance (Days 3–6)
- [ ] `src/prep/core/archeology/prompts.py` — extend the existing `MODULE_SYNTHESIS_*` JSON contract with `state_machine`, `protocols`, `workarounds`, `claims` sibling keys (E4/F2); register through the augmenter profile mechanism (A11). No second response shape.
- [ ] `subsystem_worker.py` — per-cluster prompts sized against the assigned endpoint's window (F1); split oversized clusters, refuse the run when a single prompt cannot fit (A7); hard token ceiling checked before every request; per-cluster checkpoint append keyed by `Cluster.cluster_id` + input hash (A6/E3).
- [ ] `protocol_worker.py` — cross-subsystem wire-protocol synthesis.
- [ ] `reflexion_verifier.py` — scores every claim at three levels against `trace_edges.jsonl` (`verified`) and `trace_inferred_edges.jsonl` (`plausible`), else `absent` (B5); emits `reflexion_audit.json`.
- [ ] `trace_archeology_manifest.json` in provenance-manifest shape (provider, model display name, endpoint_id, input hashes, token totals, consent record — A10/B4); `"archeology": None` in `_STAGE_TO_REBUILD_SCOPE`.
- [ ] `cancel_archeology(project_id)` on the pipeline orchestrator, beside `cancel_fast_sync` et al. (D2); Archeology task ids resolvable in both structured and mapped assignment modes (C1).
- [ ] Tests: `test_reflexion_verifier.py` (all three verdicts vs fixture edges), provenance case beside `test_phase145_provenance_preserves_hash_algo.py` (C4).

### Sprint 3: Pipeline UI — Mode Fork, Preflight Modal, 3-Wave View (Days 7–9)
- [ ] Mode fork in ProjectModal / Project Settings (§5.1); `pipeline_mode` plumbed through `useProjectManager.ts` (B7).
- [ ] Simplified `ArcheologyPreflightModal.tsx` (§5.2): cluster list with per-cluster char/token estimates (chars-per-token heuristic + margin, D3), assigned endpoint readout from the resolver with a link to LLM Assignments (§5.6), context-window resolution order per F1/D4, consent checkbox recording provenance (A10), policy-blocked handling (D1), feature-gate upgrade path (B9).
- [ ] 3-wave view in `GraphEnrichmentPipeline.tsx` driven by a dedicated `archeology?: ArcheologyStatus` prop (C2) from a file-derived status block in `pipeline_status()` (D6); per-cluster cards with endpoint display name, token ticker, per-card cancel; Wave 3 convergence badges + top-divergence list (§5.3).
- [ ] Header badge: manifest-derived `Frozen` / `Stale — built from an earlier tree` (B4/C3/§5.5); stale offers manual re-run via the preflight modal. No popover menu.

### Sprint 4: MCP Surfacing & Dogfood (Days 10–11)
- [ ] Post-retrieval loaders for `trace_subsystem_blueprints.jsonl` / `trace_protocols.jsonl` keyed by `cluster_id` beside the `trace_modules.jsonl` mapping in `core/index.py` (E5/F3); verdict flag on each `prep_search` result; §6 Tier-1/2 LOD (12,000-char budget, A9).
- [ ] Concept seeding (stage 13) with `invariant`/`protocol`/`architecture`/`workaround` categories.
- [ ] Informal dogfood on `PowerMateReborn` (C++/Obj-C) — validates the 3-level verifier on dynamic-dispatch code (B5). No formal benchmark program; record findings as `dogfood:` observations.

**Cut from the original plan:** `SubsystemBlueprintsPanel` (4-tab panel, Mermaid, reflexion matrix) — superseded by §5.4; `/prep-archeology` MCP prompt — deferred (§6); Sprint 5 formal evaluation — replaced by informal dogfood.

---

## Review Addendum A — 2026-09-08 (code-grounded)

Verified against the CoDRAG tree on 2026-09-08. Each item names the file it was checked against.

### A1. No model names or prices in product surfaces (BLOCKING)
The pre-flight modal must not hardcode vendor model names or dollar figures. This is a standing founder directive across Halbert and SourcePrep, and the names in the draft are already stale.
- The modal reads the endpoint assigned to the new `frontier_archeology` slot through the existing chain in `src/prep/services/pipeline_orchestrator.py` (stage → `STAGE_MODEL_SLOT` → `llm_config["{slot}_model"]` → `endpoint_id` → provider). It displays the endpoint's *display name* and, only when the provider record carries a price table, a computed estimate. No literal model strings in `packages/ui`.
- The slot is assigned in the existing LLM Assignments panel (`packages/ui/src/components/llm/LLMAssignmentsPipeline.tsx`), not in the modal.
- Drop the "Target Context" model list from the header and the paper names from any UI copy.

### A2. `'architecture'` is already a panel id, and is not a category (BLOCKING)
`packages/ui/src/types/layout.ts:31` defines `PanelCategory = 'status' | 'search' | 'context' | 'config' | 'projects'`. `panelRegistry.ts:369` already registers `id: 'architecture'` (the module/dependency diagram) under `category: 'context'`.
- Register `'subsystem-blueprints'` under `category: 'context'`, as a sibling of Architecture and Concepts. Do not add a new category.

### A3. Do not extend the 15-stage `StageId` enum (DECISION)
`StageId` (`src/prep/services/pipeline/stages.py:13`) is a closed 15-stage enum mirrored in TypeScript (`packages/ui/src/types.ts` `EnrichmentStageId`, `STAGE_OUTPUT_KEY` in `GraphEnrichmentPipeline.tsx:228`, `freezeGreen.ts`, `LLMAssignmentsPipeline.tsx`, `pipelineRollup.test.ts`) and assumed by `orchestrator.py:1519` and `api/routers/pipeline.py:373`. Adding `subsystem_synthesis`, `cross_protocols`, `reflexion_verification` as stages touches at least eight files on both sides.
- Instead: implement archeology as a separate build path (an `ArcheologyBuild` alongside `scope_orchestrator.py`), triggered only by the explicit authorization endpoint. The 15-stage matrix stays untouched. The plan already replaces the stage view with the 3-wave view in this mode, so the UI never needs the new stages as `StageId`s.
- `build_keep_set()` (`stages.py:432`) gets a mode-aware branch that adds the three archeology output files so a manual rebuild does not delete them.

### A4. `pipeline_profile` is per-scope; `pipeline_mode` is per-project (DESIGN GAP)
`pipeline_profiles.py` resolves a profile *per file* through scope membership, with `_DEFAULT_PROFILE = "code"` as the layer-3 fallback for unscoped files. The draft's project-level `pipeline_mode` is a different concept and the plan never connects them.
- Add a project config key `pipeline_mode: "production" | "reverse_engineer"`. When it is `reverse_engineer`, the layer-3 default profile becomes `reverse_engineer` instead of `code`, so every unscoped file gets the archeology matrix without creating a scope. Explicit scopes still win.
- The `reverse_engineer` matrix disables `inferred_edges`, `deepening`, `antibodies`, `audit`, `rules`. `structural`, `validation`, `knowledge` are never gated (`NEVER_GATED_STAGES`) and stay on.
- `auto_rebuild` is enforced in `api/routers/projects/watch.py` (watcher) and validated in `api/routers/projects/crud.py`. The guard lives in both: the watcher refuses to schedule when mode is `reverse_engineer`, and crud rejects `auto_rebuild.enabled=true` for that mode.

### A5. Name the clustering entry point
"Stage 1b structural clusters" is `build_clusters_structural()` in `src/prep/core/cluster.py:865` (pure edge-weight Louvain, `seed=42`, no LLM tags). It is deterministic and needs no enrichment, which is what makes it usable before any frontier call. `build_clusters_leiden()` (`:636`) depends on enriched domain tags and must not be the input.

### A6. Spend controls inside the run, not only before it
- The workers check a hard token ceiling before every request and stop the run when it would be exceeded.
- Each subsystem result is appended to `trace_subsystem_blueprints.jsonl` as soon as it returns, keyed by cluster id and input hash, so a crash or cancel resumes without re-spending.
- The 3-wave view carries a cancel that the workers honour between requests.

### A7. Estimate and fit per subsystem, not per repo
The draft gives one ~1.15M input figure and also says "1M-context prompts". Compute the prompt size per cluster. Split any cluster whose prompt exceeds the assigned endpoint's context window, and refuse the run when a single prompt cannot fit. The modal shows the largest single prompt and the sum.

### A8. Every claim carries a `verified` flag
The Reflexion audit is the strongest part of the plan. Extend it so every state transition and protocol tuple in the two jsonl files gets `verified: true | false | "absent"` from the AST comparison, and `prep_search` surfaces that flag on each result. Unverified claims must never read as fact to a downstream agent.

### A9. One `prep()` budget
The MCP section says under 8,000 chars; the verification plan says 12,000; the tool default in `src/prep/mcp_tools.py:126` is 12,000. Use 12,000.

### A10. Provenance and consent for decompiled inputs
This mode ships closed-source or decompiled code to a cloud endpoint. The authorization step records an explicit acknowledgement and the input provenance (path, hash, declared origin) into the snapshot manifest. Reuse the licence-gate pattern from the Halbert corpus work rather than inventing a new one.

### A11. Prompt selection goes through the augmenter
Profile-based prompt selection already exists and is tested in `tests/test_augmenter_profiles.py`. `archeology/prompts.py` should register its prompts through that mechanism rather than a parallel loader, so profile and prompt stay in one place.

## Review Addendum B — 2026-09-08 (integration points, second pass)

### B1. Render state machines with the diagram stack that already exists (CHANGE)
Mermaid is not a dependency of `packages/ui` or the dashboard. The Architecture panel (`packages/ui/src/components/architecture/`) already renders interactive graphs with `@xyflow/react` 12 and `elkjs` layout, with custom node and edge components (`EntryPointNode`, `DependencyEdge`, `DiagramSidebar`) and a click-to-inspect sidebar.
- `SubsystemBlueprintsPanel` adds `StateNode` and `TransitionEdge` components on that stack. The 5-tuple drawer reuses `DiagramSidebar`. No new diagram library, no Mermaid string generation, and theme tokens apply automatically.

### B2. The `frontier_archeology` slot: four touch points, no stage
Slots are a closed set (`small`, `large`, `code`, `embedding`, `coordinator`). Because archeology is not a `StageId` (Addendum A3), `STAGE_MODEL_SLOT` does not apply. Register the slot at:
1. `src/prep/server.py:494` `SLOT_MAP` in `_get_llm_client_for_slot()` — add `"frontier_archeology": "frontier_archeology_model"`.
2. `src/prep/api/routers/llm.py:922` `_SIDEBAR_SLOTS` — add it so the connectivity check and the LLM Assignments sidebar show it.
3. `llm_config["frontier_archeology_model"]` — the config key the resolution chain reads.
4. `_get_llm_client_for_task(task_id)` is the preferred entry. Register archeology task ids (`archeology.subsystem`, `archeology.protocol`) in the task registry and route them to this slot, so telemetry carries `model_slot` for the in-run spend counters (A6).

### B3. Outputs survive both reset scopes
`build_keep_set()` unions `PROJECT_META_ALLOWLIST` plus the stage outputs of `_KEEP_GROUPS_BY_SCOPE[scope]` (`stages.py:426`). Add an `ARCHEOLOGY_OUTPUTS: OutputSpec` with the three data files plus `trace_archeology_manifest.json`, and union it in `build_keep_set()` for every scope. It is not part of any stage group, so it is never wiped by an enrichment or finalize reset. Only the explicit "discard archeology snapshot" action removes it.

### B4. Provenance and the "Frozen" badge come from a manifest, not a UI flag
`src/prep/services/pipeline_provenance.py` classifies a stage by reading its manifest and comparing the recorded model to the currently assigned one (`compute_stage_provenance`). Write `trace_archeology_manifest.json` in the same shape (provider, model_name, endpoint_id, started/finished, input hashes per cluster, token totals, consent record from A10). Add `"archeology": None` to `_STAGE_TO_REBUILD_SCOPE` (per-stage recover, like the finalize stages). The header badge and the provenance chip then derive from the manifest; the UI holds no separate "frozen" state.

### B5. Keep `inferred_edges` ON in the `reverse_engineer` matrix (REVERSAL)
The draft disables `inferred_edges` as a "per-file micro-stage". For decompiled and dynamic-dispatch code (Objective-C message sends, C++ virtual calls, function pointers) the parser's `calls` edges are thin, and the Reflexion verifier would report false absences against them. `inferred_edges` is the stage that recovers exactly those edges.
- Keep it enabled. The verifier scores each synthesized claim at three levels: `verified` (matches a parser edge in `trace_edges.jsonl`), `plausible` (matches only an inferred edge in `trace_inferred_edges.jsonl`), `absent` (matches neither). This replaces the two-valued flag in A8.
- Edge kinds available for matching are `calls`, `imports`, `implements`, `configures`, `references`, `inherits` (see `src/prep/core/index.py:62`).

### B6. `auto_rebuild` guard, exact placement
`api/routers/projects/crud.py:104` defaults `auto_rebuild.enabled` to `tier >= MONTHLY`. When the create or update request carries `pipeline_mode == "reverse_engineer"`, force `enabled: false` regardless of tier and reject a later update that sets it true. `ScopeOrchestrator.auto_rebuild` (`services/scope_orchestrator.py:105`) is the runtime setter; the watcher path checks the project mode before scheduling.

### B7. Do not overload `mode`
Project creation already has `req.mode` (`crud.py:119`, values such as `embedded`) meaning index location. The new key is `pipeline_mode` everywhere, including `useProjectManager.ts`, so the two never collide.

### B8. MCP: tool schemas and handlers live in different files
Tool schemas are in `src/prep/mcp_tools.py`; handlers and the prompt list are in `src/prep/mcp/server.py` (`_PROMPTS` at ~3831, `prep-onboard` handler at ~3904). The `/prep-archeology` prompt registers in `_PROMPTS` and is handled beside `prep-onboard`. The `Intent` enum already exists in `src/prep/core/intent.py` (`RATIONALE`, `TRACE`, …), so `prep_search(intent=...)` needs no new intent values, only a new retrieval source for the two jsonl files.

### B9. Feature gate entry (DECISION NEEDED)
`src/prep/core/feature_gate.py` gates features by `Tier` (`FREE`, `MONTHLY`, `PERPETUAL`, `TEAM`, `ENTERPRISE`). Archeology needs an entry (`"archeology": Tier.?`). The tier is a product decision and is left open here. The pre-flight modal should read the gate and show the upgrade path rather than a disabled button.

## Review Addendum C — 2026-09-08 (runtime wiring, third pass)

### C1. Two assignment modes, not one
`server._get_llm_client_for_task()` (`src/prep/server.py:648`) resolves task → slot → config in `structured` mode and task → assignment block → endpoint in `mapped` mode. The archeology task ids must be resolvable in both. In mapped mode the LLM Assignments UI needs an assignment row for them. The pre-flight modal calls the same resolver and shows whatever endpoint comes back, which is what keeps vendor names out of the UI (A1).

### C2. Status reaches the 3-wave view as its own payload
`GraphEnrichmentPipelineProps` (`GraphEnrichmentPipeline.tsx:49`) carries one status prop per runtime (`inferredEdges`, `deepening`, `deepKnowledge`, …) because shared props leaked progress between rows. Add `archeology?: ArcheologyStatus` with per-cluster entries (cluster id, state, tokens in/out, transitions found) and the reflexion convergence figure. It is populated from a dedicated status endpoint and never folded into an existing prop.

### C3. Staleness is detected, never auto-repaired
`trace_manifest.json` records a `content_hash` per file and `layered_index.py:296` already compares a file's hash against it. The archeology manifest (B4) stores the trace manifest hash it was built from. When any file hash has changed since the snapshot, the panel shows "stale, built from an earlier tree" and offers a manual re-run through the pre-flight modal. No watcher, no automatic re-run (A4, B6).

### C4. Tests to add, matched to the existing suites
- Keep set: extend `tests/test_reset_barrier_finalize_scope.py` and `tests/test_scoped_full_reset.py` so both reset scopes leave the four archeology files in place.
- Provenance: a case beside `tests/test_phase145_provenance_preserves_hash_algo.py` for `compute_stage_provenance(project_id, "archeology")` reading the new manifest.
- Disabled stages: a case in `tests/test_disabled_stages.py` that `pipeline_mode=reverse_engineer` gates `deepening`, `antibodies`, `audit`, `rules` and leaves `inferred_edges` on (B5).
- Profile resolution: `tests/test_pipeline_profiles.py` gains the layer-3 default-profile override (A4).
- Verifier: `tests/test_reflexion_verifier.py` covers all three verdicts (`verified`, `plausible`, `absent`) against fixture edge files.

### C5. Structural clusters are the unit of work everywhere
`build_clusters_structural()` (`cluster.py:865`) output is the unit for the cost estimate (A7), the resume checkpoint (A6), the status payload (C2), and the blueprint jsonl keys. One cluster id namespace, assigned once in Wave 1 and never renumbered.

## Review Addendum D — 2026-09-08 (policy, cancel, estimation, fourth pass)

### D1. Admin policy is enforced per task id, so the archeology tasks need a `TASK_TO_SLOT` entry
`_get_llm_client_for_task()` (`server.py:648`) runs the Enterprise admin policy check with `slot=TASK_TO_SLOT.get(task_id)` and returns `None` when the resolved model is disallowed. Add `archeology.subsystem` and `archeology.protocol` to `TASK_TO_SLOT` mapping to `frontier_archeology`. The pre-flight modal must handle a `None` client as "blocked by policy" and say so, rather than launching and failing mid-run.

### D2. Cancel follows the existing per-phase pattern
`pipeline/orchestrator.py` exposes `cancel_fast_sync`, `cancel_deep_enrichment`, `cancel_finalize` (`:1586`, `:1651`, `:1655`). The archeology build gets `cancel_archeology(project_id)` with the same contract, checked by the workers between requests (A6). It is exposed on the pipeline router beside the others.

### D3. There is no token estimator to reuse
No `estimate_tokens`, `count_tokens`, or tokenizer dependency exists under `src/prep`. `context_config.py:221` `compute_num_ctx()` sizes local model context from character counts with a safety margin. The pre-flight estimate should use the same chars-per-token heuristic and the same margin, labelled as an estimate, and the run records actual usage from the client response so the second run's estimate is calibrated from the first.

### D4. Context window comes from `compute_num_ctx` inputs, not a hardcoded 1M
`context_config.py` is the only place that reasons about context size, and it is oriented to local models (`num_ctx`, KV-cache GB at `:280`). For a remote frontier endpoint, the window must come from the endpoint record. If the endpoint record has no window, the modal asks for one once and stores it on the endpoint. The per-cluster fit check (A7) reads that value.

### D5. `build_clusters_structural` inputs and outputs, pinned
Signature: `(file_paths, edges, min_cluster_size=2, max_cluster_abs=MAX_CLUSTER_ABS, resolution=0.8) -> List[Cluster]` (`cluster.py:865`). It reads `trace_edges.jsonl` dicts (`source`, `target`, `kind`, `metadata`) and applies layer separation (`_classify_layer`). For archeology, pass `resolution` from the modal (advanced control, default 0.8) and raise `max_cluster_abs` only when the assigned window permits (A7), never unconditionally.

### D6. Status endpoint shape
`api/routers/pipeline.py:433` `pipeline_status()` assembles per-runtime blocks by reading output files (e.g. it counts `trace_inferred_edges.jsonl`). The `archeology` block follows the same file-derived pattern: cluster count and per-cluster state from the blueprint jsonl, manifest presence, and staleness (C3). No in-memory-only state that a restart would lose.

## Review Addendum E — 2026-09-08 (corrections from the fifth pass)

### E1. The context window is already queried from the provider (corrects D4)
`api/routers/llm.py:268` `_query_context_window()` asks the provider for a model's window, and the model metadata path (`:1194`–`:1294`) exposes `context_window` / `context_length` on each listed model. The per-cluster fit check (A7) reads that value through the same helper. Only when the provider returns 0 does the modal ask for a window and store it on the endpoint.

### E2. `TASK_TO_SLOT` is at `server.py:625`
Add `"archeology.subsystem": "frontier_archeology"` and `"archeology.protocol": "frontier_archeology"` beside the existing entries. Nothing else in the structured path needs to change.

### E3. Cluster identity is `Cluster.cluster_id`
`cluster.py:178` `Cluster(cluster_id, primary_tag, member_node_ids, all_tags)`, with members as `file:<path>` node ids. The blueprint jsonl, the checkpoint key, the status payload, and the panel all use `cluster_id` verbatim (C5). Never derive a second id from the name.

### E4. Extend the existing module-synthesis JSON contract
The clustering stage already carries `MODULE_SYNTHESIS_SYSTEM` / `MODULE_SYNTHESIS_PROMPT` (`cluster.py:188`) with a strict JSON-only response contract and downstream lint (`lint_module_summary`, `:286`). `archeology/prompts.py` should extend that contract with the state-machine 5-tuples, protocol envelopes, and workaround entries as additional keys, so the existing parsing, linting, and name-dedup (`_deduplicate_module_names`, `:1037`) apply unchanged. Do not invent a second response shape.

### E5. Retrieval source for the two jsonl files
`core/index.py:1948` maps search hits to modules by loading `trace_modules.jsonl`. Add the same style of loader for `trace_subsystem_blueprints.jsonl` and `trace_protocols.jsonl`, keyed by `cluster_id`, so `prep_search(intent="trace"|"rationale")` can attach transitions, protocols, and rationales to hits and carry the three-level verdict (B5) on each.

## Review Addendum F — 2026-09-08 (final corrections this session)

### F1. The provider window query only works for local Ollama (corrects E1)
`_query_context_window()` (`llm.py:268`) reads `num_ctx` from Ollama's `/api/show` and returns `None` for LM Studio and OpenAI-compatible endpoints, which is what a frontier endpoint will be. The order for the fit check (A7) is therefore: the listed-model metadata `context_window` / `context_length` when the provider's model list carries it, else a window stored on the endpoint record, else the modal asks once and stores it. The run is refused while the window is unknown.

### F2. The exact JSON keys to extend (pins E4)
The module-synthesis contract (`cluster.py:192`) returns `name`, `summary`, `component_status`, `data_flow`, `dependencies`, `tech_debt_summary`. Archeology adds sibling keys `state_machine` (list of 5-tuples), `protocols` (list of envelopes), `workarounds` (list of `{where, what, why, evidence}`), and `claims` (the per-item verdict inputs the verifier scores). Existing keys keep their meaning so `trace_modules.jsonl` consumers are unaffected.

### F3. Search API has no source plug-in point
`core/index.py:1144` `search()` takes query, `k`, thresholds, MMR lambda, and segment boosts. There is no "additional source" parameter. The archeology attachments are added after retrieval in the MCP layer (where module mapping is already done, `:1948`), not inside `search()`. This keeps the index untouched and the archeology data optional.

## Review Addendum G — 2026-09-08 (trimmed implementation strategy, owner-directed)

Owner directive this session: **no big new features; a clear pipeline, a frontier model in the model picker, and clear UI for this pipeline.** Four decisions were taken (all the recommended options) and the plan body (§5, §6, §7) has been rewritten to match:

### G1. Results UI: reuse existing surfaces, no new panel (DECIDED)
No `SubsystemBlueprintsPanel`. Archeology results surface through auto-seeded Concepts, the Atlas blueprint, the Wave-3 badges in the pipeline view, and the MCP Tier-1/2 LOD. This resolves A2 as moot (nothing is registered in `PANEL_REGISTRY`). The interactive reflexion matrix, Mermaid state diagrams, wire-protocol viewer, and workaround explorer are cut (B1's xyflow guidance is likewise moot for now).

### G2. Reflexion verifier: kept fully, UI is text + badges (DECIDED)
The backend verification engine is unchanged (three-level verdicts, B5). Its UI expression is the Wave-3 convergence badges plus a short top-divergence list — no dedicated visualization.

### G3. Frontier model enters via a new Archeology group in LLM Assignments (DECIDED)
§5.6. New `ARCHAEOLOGY` task group (two rows) in `LLMAssignmentsPipeline.tsx`; `archeology.subsystem`/`archeology.protocol` in `TASK_TO_SLOT`; `frontier_archeology` in `SLOT_MAP` and `_SIDEBAR_SLOTS`. `ModelCard` unchanged. The preflight modal is read-only about model choice and links back to the panel. This is the primary "model picker" surface.

### G4. Strategy updated in place (DECIDED)
This file remains the single source of truth; §5, §6, §7 now reflect the trimmed scope. The original 4-tab panel and Sprint 5 evaluation are preserved in git history, not carried forward.

### Sprint restructure (§7 reflects this)
| Sprint | Content | Days |
|---|---|---|
| 1 | Wiring, guards, **frontier model in the model picker** | 2 |
| 2 | Backend pipeline (workers, verifier, provenance) | 4 |
| 3 | Pipeline UI (mode fork, simplified preflight, 3-wave view) | 3 |
| 4 | MCP surfacing + informal dogfood | 2 |

~11 days total, down from 22. Deferred items: `/prep-archeology` prompt, any interactive blueprint visualization, formal benchmark program. Revisit only on dogfood evidence.

### Status
Addenda A–F are review notes against the tree as of 2026-09-08. Addendum G records the owner-approved scope trim of 2026-09-08 and supersedes the §5.4 panel, the deferred MCP prompt, and the original Sprint 4/5 where they conflict. Remaining open decision: B9 (feature-gate tier for `archeology`). All other BLOCKING/DECISION/REVERSAL items are resolved in the plan body.

## Addendum G — 2026-09-08 — How far a frontier two-tier swarm can push this, under the same structures

### G1. The two tiers are the swarm roles that already exist
`src/prep/core/swarm_registry.py` defines `SwarmTier` with `COORDINATOR`, `WORKER`, `BOTH`, `UNSUITABLE`, backed by the curated data file `src/prep/data/swarm_models.json`, and consumed by `group_reasoning.py`, `cluster.py`, `atlas/generator.py`, and `pipeline/scheduler.py`. Archeology is the swarm with frontier models in both roles and the unit of work raised from *group* to *cluster*.
- Tier 1 (the strongest model) takes the coordinator tasks: cross-cluster synthesis, protocol inference, adjudicating the verifier's absences, naming, and the final reconciliation.
- Tier 2 (the volume model) takes the worker tasks: one per-cluster dossier with the cluster's full source in context.
- Both resolve through mapped assignments (C1). Requirement: the worker tier's window is at least 1M tokens because it reads raw source. The coordinator's input is dossiers plus boundary surfaces, sized to its window. Model identity stays in `swarm_models.json` (data, never code or UI), with a `frontier` entry flag carrying role and minimum window (A1).

### G2. The leverage is cross-file reasoning in one call, not verbosity
The standard pipeline is summaries of summaries (file → module → atlas), lossy at every level because windows were small. With 1M the worker reads the entire cluster's source plus the *interface surface* of neighbouring clusters (exported signatures and types, the edges crossing the boundary) in one call. That yields things the incremental pipeline structurally cannot produce:
- Subsystem invariants: locking discipline, ownership, lifecycle ordering, error-handling conventions. These need every call site visible at once.
- End-to-end scenario walks from each entry point, as `file:line` steps.
- Contradictions: documentation versus code, comment versus behaviour, two modules with inconsistent assumptions.
- A behaviour spec per subsystem derived from its tests.
- A glossary: the names the codebase uses and what they actually mean.
- An unknowns list: the questions the source cannot answer, which is what a human reverse engineer keeps.

New outputs, all in `ARCHEOLOGY_OUTPUTS` (B3): `trace_invariants.jsonl`, `trace_scenarios.jsonl`, `trace_contradictions.jsonl`, `trace_glossary.json`, `trace_unknowns.json`.

### G3. Verbose in, layered out
The 12,000-char `prep()` budget and a search result are the ceiling of what an agent sees at once, so the model writes verbosely into a *dossier store* with four levels, and the MCP layer serves slices:
- L0 executive, fits `prep()`.
- L1 per-cluster dossier, fits one search result.
- L2 claims, each `{cluster_id, kind, statement, evidence: [file:line], verdict}`, queryable.
- L3 full narrative, on demand through the `/prep-archeology` prompt.
Unverified prose exists only at L3 and is labelled. This is the guardrail against the frontier failure mode: confident narrative with no anchor.

### G4. Feed the existing finalize stages rather than bypass them
Atlas, concepts, rules, audit, and antibodies run *after* archeology with the dossiers as input through the augmenter prompt profile (A11): concepts take invariants, glossary, and workarounds; rules take conventions; audit and antibodies take contradictions as findings. This is where "same structures" pays: the deep pass upgrades the standard outputs instead of creating a parallel product.

### G5. Three passes, one bounded loop
1. Worker, per cluster, source in context → dossier and claims.
2. Deterministic Reflexion (B5) → `verified` / `plausible` / `absent` per claim. No model.
3. Coordinator, with all L1 dossiers, boundary surfaces, and the verifier's absences → protocols, reconciliation, naming, adjudication.
4. Optional, one round only: the coordinator writes the questions the dossiers cannot answer; each routes back to a single worker call with the relevant source; spend-capped (A6). Never a second round.

### G6. Claim-level staleness turns the one-shot into a baseline
Because claims carry `file:line` evidence, a later change invalidates only the claims that cite the changed file (refines C3). The standard incremental pipeline runs afterwards as usual; the deepening stage reads its cluster's L1 dossier as context; invalidated claims are re-verified by one worker call on the affected cluster, as a manual priced action, never a watcher.

### G7. The honest ceiling under the same structures
- The unit of work is the cluster, never the repo. A five-thousand-file tree is tens of millions of tokens; the fit check (A7, F1) and a per-run cap decide what runs.
- The concurrency ceiling discovery in `batch_profiles.get_batch_concurrency` applies to frontier providers too. Rate limits bound wall-clock, not cost.
- `search()` has no source plug-in (F3), so archeology attachments happen in the MCP layer.
- Cost shape: pass 1 is roughly source tokens times one plus boundary overlap, pass 3 is the sum of dossiers, pass 4 is bounded by the cap. The draft's ~1.15M figure is a small-repo number.
- Deterministic wherever a template suffices: verifier, estimator, staleness, keep set. Model calls only where cross-file judgment is needed.

## Addendum H — 2026-09-08 — Incremental versus full builds: what the regular pipeline actually does, and where the frontier tiers belong

Verified against `src/prep/core/group_reasoning.py`, `inferred_edges.py`, `services/pipeline/changeset.py`, and `services/pipeline/scheduler.py`.

### H1. Incremental runs do NOT group only new files (the hypothesis is wrong in a good way)
`build_dependency_groups()` (`group_reasoning.py:215`) recomputes groups on every run from the *full* epistemic set and the *full* edge graph (connected components of file-level edges, greedy BFS split at `max_group_size=15`). Staleness is then decided per group: a group is stale iff any member is in the run's `Changeset.modified | deleted` (`:955`, Phase 135), and a stale group is re-analyzed with **all** of its members. Unchanged groups are reused from cache, with a Jaccard fallback for a gid that changed because a peripheral file joined (`_find_overlapping_entry`, Phase 136). So membership is the same on incremental and full builds. A new file that joins an existing group makes that group stale, and the whole group is re-read.

### H2. The three real full-versus-incremental differences
1. **Inferred edges are stale for unchanged files.** `inferred_edges` skips files the Changeset marks unchanged (Phase 135.5). Edges from an *unchanged* file *into* a new file are therefore never inferred on an incremental run; only the parser's structural edges are fresh for every file. Group attachment of new files on incremental runs rests on parser edges alone.
2. **The swarm is gated on the number of stale groups.** `use_swarm = swarm_tier.can_coordinate and swarm_enabled and len(to_analyze) >= min_groups_threshold` (`:992`–`:997`, default threshold 3), and the scheduler must grant a swarm window. A typical incremental run has one or two stale groups and falls to the single-call `analyze_group()` path: no coordinator-assigned analysis angles, and no refresh of `trace_swarm_synthesis.json` (`_write_synthesis`, `:769`). Full builds get the multi-angle pass and a fresh cross-group synthesis; incrementals usually do not. **This is the "more value on full builds" effect, and it is a threshold artifact, not a grouping artifact.**
3. **`MAX_SOURCE_CHARS = 4000` in `inferred_edges.py:157`.** Files above 4,000 characters are skipped for LLM edge inference on *every* build. In a codebase of normal-sized files this leaves most files without inferred edges regardless of build shape. The cap was sized for small local windows.

### H3. Where the frontier tiers belong
- **Incremental runs stay on the standard assignment.** The code would accept a frontier assignment unchanged (mapped mode, C1), but H2.2 means a small incremental would spend frontier money on the single-call path with less structure than a full build. Not worth it.
- **Full rebuilds get a shape choice: standard or frontier.** Implement as two named assignment presets over the existing `assignment_mode: mapped` (no new mechanism): `standard` keeps today's assignments; `frontier` assigns the five `SWARM_CAPABLE_STAGES` (`group_reasoning`, `clustering`, `atlas`, `concepts`, `audit`) to the worker and coordinator tiers (G1) and, when `pipeline_mode = reverse_engineer`, adds the archeology pass. The rebuild dialog picks the preset; the pre-flight modal (A1, A6) prices it.
- **Between full rebuilds, deep outputs are maintained by claim-level re-verification (G6)**, not by running the frontier on increments.
- Cadence for an active upstream repo: standard incremental on each pull; frontier full rebuild on a schedule or when the changeset since the last frontier build crosses a size threshold, which the run report (H4.4) can show.

### H4. Improvements to the regular pipeline that raise the value of every build (small, in order)
1. **Neighbour-aware inferred edges on incremental.** When a file is added or modified, also re-run `inferred_edges` for its 1-hop structural neighbours, so incoming inferred edges are refreshed. Bounded by degree; fixes H2.1.
2. **Make `MAX_SOURCE_CHARS` slot-aware.** Derive it from the assigned endpoint's window (E1, F1) with a safety margin instead of a constant. Under a frontier assignment this alone brings most files into edge inference. Fixes H2.3.
3. **Run the synthesis step on incremental runs.** `_write_synthesis` over `reuse ∪ new` entries is one coordinator call and is cheap relative to group analysis; run it whenever any group was re-analyzed, independent of the swarm threshold. Fixes the stale synthesis half of H2.2. Consider lowering `min_groups_threshold` to 1 when the assigned coordinator is a frontier tier, so the angle assignment also runs.
4. **Surface the run report.** The engine already logs `groups total / to analyze / reused` and the swarm decision. Show them in the pipeline UI per run so incremental coverage and the swarm-or-not path are visible without reading logs.

### H5. Notes for the example repository (`/Volumes/Thunderbolt/AI/OSS/open-claude-code`)
- Roughly 435 tracked files. Meaningful source is about 1.2 MB (`.mjs` excluding the bundle, `.ts`, `.js`), on the order of 300k tokens, so the whole non-bundle source fits one coordinator call, and clustering serves structure and cost rather than necessity.
- Exclude before any build: `archive/open_claude_code/cli.mjs` (7.6 MB bundle), `assets/*.tgz` (12 MB), `vendor/ripgrep/**` binaries, and `*.map`. The structural stage would otherwise parse the bundle into one enormous node set.
- Local checkout is at 2026-08-25. Pull first; the first frontier build should be a full build (H3), and later pulls use standard incremental runs.
