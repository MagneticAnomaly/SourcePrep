# Phase 148 — Global LLM Pause, Serve/Build Controls & Resource Toggles

**Status:** Open (Research Phase)

> **Rebase required before external review (2026-10-06 — Phase 145 roadmap, milestone M4).** Three things in `PROPOSAL_global-orchestrator-state-machine.md` no longer match the code:
> 1. **§3 Serve/Build split and Phase B are already delivered**, in a different shape, by the auto-run single-authority work (`docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md`): Serve over MCP is exposure only, `auto_rebuild.enabled` owns automation, only archived projects block pipelines, and there is no Free tier.
> 2. **`pause_all()` cannot pause QUEUED runs** — there is no `(QUEUED, PAUSE)` transition — so PAUSED_ALL as defined ("all S1 PAUSED or terminal") is unreachable while any run is queued.
> 3. **A `HoldPausedError` that escapes a worker hard-fails the run** (no conversion at the build boundary). Any hold-based drain needs the boundary fix (roadmap M3c) first.
>
> Evidence: `docs/Phase145_Pipeline-UI-Reliability/EVIDENCE_2026-10-06_code-reverification.md` E12, E19, E20. Sequencing and ownership: `docs/Phase145_Pipeline-UI-Reliability/ROADMAP_state-ownership_2026-10-06.md` §2 and §4 M4. The README's "Next Steps" item 3 ("S0 should compose with T1") now means: add S0's rows to the ownership table in `REFERENCE_canonical-pipeline-behavior.md` §4.
**Goal:** Design a mechanism to universally pause all LLM calls while keeping the daemon and MCP session alive. Additionally, design the serve/build split and resource-type toggles that feed into the Phase 150 dashboard redesign.

## The Problem
Currently, users can toggle individual repositories on or off. However, this action shuts down the active MCP for that repository entirely and stops the pipeline.

There is a critical missing feature: the ability to keep the active session (and MCP) alive, but globally pause all new pipeline runs or LLM invocations.

**Use Case Example:**
If a user exhausts their cloud LLM limits (e.g., Ollama cloud node), the SourcePrep app continues to attempt LLM calls, resulting in repeated failures and error logs. The user needs a clean "pause" button that halts all LLM activity globally, preventing further errors, but keeps the daemon and MCP up so they can continue working with read-only tools and existing structural context.

**Expanded scope (2026-09-07):**
Beyond the global LLM pause, the user needs:
1. **Global on/off buttons per resource type** — LLM, Embedding, and Rust stages can be independently toggled. When LLM credits run out, Rust + Embedding stages can still run.
2. **Serve vs Build split** — Per-project and global control to "serve only" (MCP serves existing index, no building) vs "serve + build" (normal operation). This replaces the single `active` toggle with two orthogonal axes.
3. **Per-project serve and build toggles** — Each project gets independent Serve ON/OFF and Build ON/OFF controls, not a single active/inactive switch.
4. **Global serve-only mode** — A system-wide "pause all building" that keeps the daemon alive for MCP queries. This is the S0 PAUSED_ALL state.

## Architectural Considerations
Implementing a global LLM pause is conceptually simple ("stop making network requests to LLMs"), but architecturally complex due to the existing state machine:
1. **Existing Pause Semantics:** There is existing pause functionality in the pipeline that is already problematic (as documented in Phase 145 pipeline UI reliability issues).
2. **State Machine Drift:** The state machine orchestrating pipeline runs and the UI rendering state often drift (e.g., failed finalize steps leaving barriers stuck). A hard global pause might leave in-flight jobs in a zombie state or fail to cleanly resume when unpaused.
3. **Queue vs Execution:** We must decide whether a "paused" state prevents jobs from entering the queue, or allows them to queue but halts execution at the scheduler level.
4. **Daemon Lifecycle:** The daemon must continue serving MCP requests for read-only lookups (`prep`, `prep_search`, etc.) while blocking mutation/enrichment requests that rely on LLM compute.
5. **Resource-Type Separation:** The 15 pipeline stages map to 3 resource types (Rust: 4 stages, Embedding: 2 stages, LLM: 9 stages). A global LLM pause should not block Rust or Embedding stages.
6. **Serve/Build Orthogonality:** The current single `config.active` flag conflates "serve this project's index to MCP" with "build/rebuild this project's index." These should be independent.

## Research Documents

### 1. Global Orchestration & State Machine (S0)

**File:** [`RESEARCH_global-orchestration-and-state-machine.md`](RESEARCH_global-orchestration-and-state-machine.md)

The initial investigation into global state machines, cross-project orchestration, and LLM availability. Surveys 12 tools (Ray, Prefect, Dagster, Airflow, Argo, Tekton, Temporal, Celery, RQ, vLLM, Ollama, LM Studio).

**Key findings:**
1. **No app-level state machine exists.** The `PipelineOrchestrator` is a dict of per-group state machines + ad-hoc bookkeeping. Cross-project coordination is implicit (iterate the dict) or delegated to the scheduler (resource allocation). This is a primary source of the UI misalignment and cross-project awkwardness in Phase 145.
2. **No tool in the surveyed set has a true "global state machine."** The universal pattern is: a thin admission controller + per-execution state machines. SourcePrep's solution should follow this pattern.
3. **The swarm manager is the closest existing analog.** Its drain timeout, capacity broadcast, and hold primitives are exactly what a global pause needs. But the goal is to simplify — S0 should be a separate, thin state machine that *uses* the scheduler's primitives, not extend the scheduler's complexity.
4. **Proposed direction: a Global Orchestrator State Machine (S0)** with 5 states (NORMAL, PAUSING_ALL, PAUSED_ALL, DEGRADED, EMERGENCY) that sits above the existing per-group state machines (S1). S0 is an admission controller + mode tracker, not a replacement for S1.

### 2. Serve vs Build & Resource Toggles

**File:** [`RESEARCH_serve-vs-build-and-resource-toggles.md`](RESEARCH_serve-vs-build-and-resource-toggles.md)

Investigation into the serve/build split, per-project controls, global resource toggles, and UI/UX design seeds for Phase 150 integration. Surveys 20+ tools (Sourcegraph, Algolia, Meilisearch, Elasticsearch, Cursor, Windsurf, Copilot, Vite, Webpack, esbuild, Docker, Kubernetes, Postgres, JetBrains, VS Code, Grafana, Datadog).

**Key findings:**
1. **The single `config.active` toggle should become two orthogonal axes:** Serve (ON/OFF) and Build (ON/OFF). This enables "serve only" (index frozen, MCP serves, no building) and "build only" (background reindexing, not served to MCP).
2. **The 15 stages map to 3 resource types** (Rust: 4, Embedding: 2, LLM: 9). Global resource toggles allow pausing LLM stages while Rust + Embedding continue — meaningful progress even with no LLM access.
3. **Every tool surveyed separates indexing from serving.** Sourcegraph uses separate binaries; Algolia uses separate processes; Meilisearch uses atomic index swap; Vite uses separate commands. SourcePrep already separates these architecturally (pipeline vs MCP) but doesn't expose it in the UI.
4. **Degraded-by-default is the universal pattern.** All tools serve stale data while building rather than blocking. SourcePrep already does this implicitly — the proposed serve-only mode makes it explicit.
5. **Explicit pause/resume is common in IDEs and build tools** (Webpack `suspend()/resume()`, JetBrains Processes dialog, VS Code C/C++ `pauseParsing`). SourcePrep should follow this pattern, not the search-engine atomic-swap pattern.
6. **UI blue-sky seeds:** global control bar, per-project serve/build pills, resource toggle panel, cost dashboard, freshness envelope indicator, per-project LLM budget.

### Proposal status (2026-11-17)

[`PROPOSAL_global-orchestrator-state-machine-v2.md`](PROPOSAL_global-orchestrator-state-machine-v2.md) supersedes v1. Its independent scrutiny, [`SCRUTINY_v2_global-orchestrator-state-machine.md`](SCRUTINY_v2_global-orchestrator-state-machine.md), found 3 critical defects and 7 product questions (roadmap DEC-9). The questions were decided on 2026-12-01 (the table at the end of the scrutiny doc). The next step is a v3 written against current `main`.

### 3. Research Questions

**File:** [`RESEARCH_QUESTIONS.md`](RESEARCH_QUESTIONS.md)

Original 4 questions answered with code citations. 10 new open questions (Q5-Q18) for the next researcher covering S0 placement, persistence, crash recovery, LLM probe strategy, serve/build interaction with Free tier, and Phase 150 Compact view integration.

## Next Steps for Future AI Agent
1. Read both research documents above — they are the starting point.
2. Read Phase 145's `REFERENCE_canonical-pipeline-behavior.md` for the state-store inventory and ownership rule. S0 must fit into this framework.
3. Read Phase 145's `PROPOSAL_state-machine-re-centering-v1.md` to understand the existing re-centering effort. S0 should compose with T1, not compete.
4. Read Phase 91's `01_Resource_Allocation_Design.md` for the scheduler's tier system. S0's PAUSING_ALL is conceptually a global exclusive window.
5. Read Phase 150's `R3_FINDINGS_task-model.md` and `R6_FINDINGS_sidebar-queue.md` — the serve/build split and global control bar directly feed the dashboard redesign.
6. Trace the two-project scenario (start A at stage 6, start B) through the code to understand the cross-project interaction that S0 must handle.
7. Author `PROPOSAL_global-orchestrator-state-machine.md` with exact states, transitions, integration points, persistence, UI design, LLM availability probe, serve/build flags, resource toggles, TDD steps, and risk register.
8. Scrutinize the proposal before execution — Phase 145 showed that proposals in this codebase need scrutiny.
