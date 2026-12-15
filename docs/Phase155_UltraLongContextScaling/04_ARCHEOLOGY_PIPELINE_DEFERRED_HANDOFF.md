# Phase 155 (Page 4): Deep Codebase Archeology — Deferred Remediation Handoff

Date: 2026-12-15
Status: **DEFERRED — Reference Only During Main Pipeline Remediation (`03_`)**
Baseline Audited (`main`): `65ec9fd78`
Related: [`02_DEEP_AUDIT_AND_EXECUTION_PLAN.md`](02_DEEP_AUDIT_AND_EXECUTION_PLAN.md), [`03_MAIN_PIPELINE_AND_SUBQ_REMEDIATION_HANDOFF.md`](03_MAIN_PIPELINE_AND_SUBQ_REMEDIATION_HANDOFF.md)

---

## 1. Status & Scope Boundary

Deep Codebase Archeology (`src/prep/core/archeology/`) is SourcePrep's **opt-in exhaustive reverse-engineering workflow** producing L0–L3 subsystem dossiers (formal state machines, wire protocols, failure scenarios, adversarial red-team questions, and deterministic Reflexion edge verification) under an explicit user-authorized token ceiling. It is **intentionally separate** from the regular 15-stage pipeline tracked in `03_MAIN_PIPELINE_AND_SUBQ_REMEDIATION_HANDOFF.md`.

Work on Archeology itself is **deferred** until the Regular Pipeline + SubQ 4M remediation (`03_`) lands and is verified. However, because Archeology shares several core primitives with the regular pipeline, Main Pipeline edits MUST preserve every contract in §2 below.

---

## 2. Shared Primitives Watchlist (CRITICAL — Preserve During `03_` Work)

While implementing Waves 1–3 of `03_MAIN_PIPELINE_AND_SUBQ_REMEDIATION_HANDOFF.md`, check this table before altering any listed module:

| Shared Module | Symbols Used by Archeology | Required Invariant / Contract |
|---|---|---|
| `src/prep/core/source_bundle.py` | `build_source_bundle(...)`, `BundleResult` | Keep existing parameter defaults and return fields (`text`, `included`, `skipped`, `tokens`, `chars`) intact (`archeology/bundle.py` wraps this directly). |
| `src/prep/core/prompt_budget.py` | `compute_prompt_budget`, `budget_for_client`, `PromptBudget` | Preserve `PromptBudget` attributes and additive-only optional params; never break explicit `budget` overrides passed by callers. |
| `src/prep/core/prefix_gate.py` | `PrefixCacheGate`, `wait_or_become_leader`, `abort_check` | Preserve `PrefixCacheGate(...)` signature and semantics; if adding new options, keep defaults non-breaking. |
| `src/prep/core/jsonl_checkpoint.py` | `append_jsonl_record`, `load_jsonl_checkpoint` | Preserve atomic append / resume record format. |
| `src/prep/core/model_capabilities.py` | `resolve_caps`, `ModelCapabilities`, `ReasoningSpec`, `RateLimitSpec` | Preserve field names (`context_window`, `max_output`, `is_chat_model`, `reasoning`, `rate_limits`) and `resolve_caps(...)` keyword compatibility. |
| `src/prep/core/llm_client.py` | `LLMClient`, `LLMRequestAborted`, `call_llm_with_cache`, `last_response_meta` | Preserve `last_response_meta` population (usage, `cached_tokens`, `reasoning_tokens`, `cost_usd`) and `abort_check` interruption behavior. |
| `src/prep/core/model_locality.py` | `arm_client_locality_gate`, `LocalModelViolationError` | Keep `arm_client_locality_gate(client, repo_root, context=...)` signature and fail-closed local-only behavior intact (`archeology/build.py:138`). |
| `src/prep/services/pipeline/scheduler.py` | `pipeline_scheduler`, `acquire_request`, `release_request`, `configure_node_token_limits` | Any new kwargs on `release_request` (e.g. `refund_tpm=False`) or `configure_node_token_limits` (e.g. `overwrite=False`) MUST default safely so existing callers require zero changes. |
| `src/prep/services/build_orchestrator.py` | `BuildType.ARCHEOLOGY`, `BuildPhase`, `build_orchestrator` (`start`, `cancel`, `all_slots`, `clear_project`) | Regular pipeline wipes/rebuilds MUST pass `build_types=STAGE_BUILD_TYPES` to `clear_project(project_id, *, build_types=None)` so `BuildType.ARCHEOLOGY` slots are never orphaned mid-run or wiped on non-archeology rebuilds! Default `build_types=None` keeps full-project deletion intact. |
| `src/prep/services/config_manager.py` & `routers/system.py` | `llm_config.saved_endpoints`, `frontier_archeology_model`, `model_overrides`, `model_context_cache` | Preserving server-owned endpoint metadata on `PUT /global/config` MUST preserve `frontier_archeology_model` and per-model overrides cleanly. |
| `src/prep/services/pipeline_group_state.py` | `PipelineGroupStateMachine`, `PIPELINE_GROUP_ORDER` | Do NOT add `"archeology"` to `PIPELINE_GROUP_ORDER` until Phase A1 is explicitly executed (and even then, keep regular `fast_sync`/`deep_enrichment`/`finalize` ordering isolated from opt-in Archeology). |
| `src/prep/server.py` | `_get_llm_client_for_slot("frontier_archeology")` / slot resolution | Do NOT remove or rename the `frontier_archeology` slot resolution or break `BuildType.ARCHEOLOGY` startup hooks. |

---

## 3. Deferred Archeology Remediation Plan (Phases A1–A5)

Every finding below was verified directly in the codebase during the Phase 155D adversarial audit.

### Phase A1 — State Machine Unification, Mutex, Cancellation, Crash Recovery & Canonical Status [P0]
**Root Defects Found:**
- **No `PipelineGroupStateMachine` ownership & no mutual exclusion:** Archeology runs solely via a detached `BuildOrchestrator` thread (`BuildType.ARCHEOLOGY`) outside `PipelineOrchestrator` and `PipelineGroupStateMachine`. Nothing stops Archeology and the Regular Pipeline from running concurrently on the same `project_id`, corrupting shared stores/indexes or racing on model slots.
- **Unreachable Cancel UI & Non-Blocking `cancel()` (`build_orchestrator.py:299-326`, `routers/pipeline.py:1640-1695`, `SubsystemBlueprintsPanel`):**
  - `BuildOrchestrator.cancel()` flips `slot.phase = BuildPhase.FAILED` *immediately* before the worker thread actually exits (no `CANCELLING` phase), risking overlapping restarts while the old thread is still writing `archeology_blueprints.jsonl` / LLM requests.
  - `routers/pipeline.py` status shape + `SubsystemBlueprintsPanel` + `stageResolver.ts` shadow/hide live Archeology run state during Wave 2/SSE/queue transitions, leaving the UI Cancel button unreachable and showing premature Wave 2 completion or partial snapshots before `manifest["finished"]` is set.
- **Missing Crash Recovery & Clean Shutdown (`server.py:177`):** Server shutdown/restart leaves half-written Archeology manifests/JSONL runs with no crash-recovery transition (`failed` / `paused` reconciliation) or clean cancellation hook.
- **Run-state A1 leak / status fragmentation:** Multiple ad-hoc status projections disagree instead of using one canonical status builder.

**Target Remediation (Phase A1):**
1. Register a dedicated `"archeology"` `PipelineGroupStateMachine` group **excluded from `PIPELINE_GROUP_ORDER`** (opt-in only, never auto-triggered by regular pipeline runs).
2. Enforce a **bidirectional run mutex** between Regular Pipeline (`fast_sync` / `deep_enrichment` / `finalize`) and Archeology in `PipelineOrchestrator` so only one can hold active compute on a `project_id` at a time.
3. Introduce a cooperative **`CANCELLING` phase** (or active-thread join/flag) in `BuildOrchestrator.cancel()` / Archeology runner so the slot stays non-re-entrant until the worker thread actually finishes flushing & exits; bind `abort_check` into Archeology's LLM wrapper (`archeology/build.py:89-103`) on `cancel_token`.
4. Add clean shutdown cancellation in `server.py` lifespan shutdown and startup crash recovery reconciling unfinished `archeology_manifest.json` runs on boot.
5. Implement a **single canonical `build_archeology_status()`** merging `BuildSlot` live phase/error, `manifest["clusters"]`, `archeology_blueprints.jsonl`, and `archeology_protocols.jsonl`; update `stageResolver.ts` + `SubsystemBlueprintsPanel` so active/cancelling/partial/stale states render accurately and Cancel is always reachable while active.

### Phase A2 — LLM Reliability, Parser, Token/Cost Accounting & Window Resolution [P0/P1]
**Root Defects Found:**
- **Brittle Parser & Fatal Cluster Failures (`archeology/models.py`, `archeology/subsystem_worker.py`, `archeology/build.py`):**
  - Archeology uses custom regex JSON extraction instead of the shared resilient `_parse_json_response()` + defensive field normalization (`models._build()`), causing valid frontier responses to fail parsing.
  - One failed cluster aborts the entire Archeology build instead of isolating per-cluster errors cleanly; `redteam_questions` lacks error isolation, misses dedicated `REDTEAM_SYSTEM` cache-friendly structure, and does not share prefix cache keys.
- **Synthetic Token/Cost Accounting (`archeology/build.py`):**
  - Token ceiling / cost tracking relies on character estimates instead of reading `client.last_response_meta` (`prompt_tokens`, `completion_tokens`, `cached_tokens`, `reasoning_tokens`, `cost_usd`) into `budget.record_usage()` / `audit_log`.
- **Disconnected Window & Ceiling Resolution (`ArcheologyPreflightModal.tsx`, `archeology/estimator.py`):**
  - `_window_tokens` ignores `resolve_caps(...)` and `model_overrides`, `_store_window` ignores overrides, and `suggestedCeiling` miscomputes recommended token ceilings (`ArcheologyPreflightModal.tsx:59, 165, 321`).

**Target Remediation (Phase A2):**
1. Switch Archeology JSON parsing to shared `_parse_json_response()` with defensive normalization in `models._build()`.
2. Wrap per-cluster and `redteam_questions` generation in structured per-item try/except handlers recording partial cluster errors without discarding completed clusters; share static `REDTEAM_SYSTEM` + subsystem bundle prefixes for KV caching.
3. Feed real `last_response_meta` (`prompt_tokens`, `completion_tokens`, `cached_tokens`, `reasoning_tokens`, `cost_usd`) into Archeology's run budget & audit telemetry after each call.
4. Delegate `_window_tokens` and `_store_window` through `resolve_caps(...)` + `model_overrides` and fix `suggestedCeiling` formula in `ArcheologyPreflightModal.tsx`.

### Phase A3 — 4M SubQ Scaling & Clustering [P1]
**Root Defects Found (`archeology/clustering.py`, `archeology/build.py`, `ArcheologyPreflightModal.tsx:246`):**
- Clustering pulls `docs/` markdown files into structural subsystem clusters by default, diluting source bundles with prose.
- `max_cluster_abs` and `SubsystemWorker` concurrency remain tuned for small windows rather than packing cohesive subsystems into 1M/4M Savant requests and executing independent clusters in parallel under `pipeline_scheduler`'s 2D token gate.
- `ArcheologyPreflightModal.tsx:246` displays `"Lower the resolution to merge subsystems..."` backwards relative to what the resolution slider/parameter actually does (verify parameter direction before wording fix).

**Target Remediation (Phase A3):**
1. Exclude `docs/` by default in Archeology clustering (optionally referencing docs via metadata rather than bundling full markdown prose into code clusters).
2. Scale `max_cluster_abs` with resolved `window_tokens` (e.g., larger cohesive subsystems at 1M–4M without exceeding output token bounds) and parallelize `SubsystemWorker` passes under the 2D `pipeline_scheduler` token gate.
3. Correct the resolution hint direction in `ArcheologyPreflightModal.tsx:246`.

### Phase A4 — Reflexion Verifier Accuracy [P1]
**Root Defects Found (`archeology/reflexion_verifier.py`, `archeology/coordinator.py`):**
- Identifier normalization misses `file:` / `sym:` / `sec:` prefixes, causing valid file/symbol citations to be flagged as false-`absent`.
- Cross-file `calls` claims fail verification because the verifier doesn't reconcile against `imports` and `trace_lsp_edges.jsonl`.
- Bidirectional `PROTOCOL` edges and `"external"` boundary endpoints are mishandled instead of being classified cleanly (e.g. `"external"` → `UNCHECKED` instead of false-`absent`).
- Missing post-Pass-3 refresh pass when Coordinator synthesis reconciles/adds claims; Coordinator `glossary`, `unknowns`, and `adjudications[].reason` are dropped rather than persisted cleanly.

**Target Remediation (Phase A4):**
1. Normalize `file:` / `sym:` / `sec:` prefixes consistently across verifier and claim citation checks (including `archeology_lod.py:_cites`!).
2. Verify cross-file `calls` against parsed `imports` and `trace_lsp_edges.jsonl`.
3. Support bidirectional `PROTOCOL` checks and mark `"external"` endpoints as `UNCHECKED`.
4. Run a deterministic post-Pass-3 Reflexion refresh and persist Coordinator `glossary`, `unknowns`, and `adjudications[].reason` into the snapshot/dossiers.

### Phase A5 — End-to-End Value Delivery (MCP & Dashboard UI) [P0/P1]
**Root Defects Found (`src/prep/mcp/server.py:4801-4824`, `src/prep/mcp/archeology_lod.py:176-224`, `SubsystemBlueprintsPanel`):**
- **Dead MCP `attach_to_hits` wiring (`server.py:4801-4824`, `archeology_lod.py:172-224`):** Verify exact search result dict keys (`results` vs `chunks`/`sources`) and `file:` prefix normalization in `_cites(claim, path)` — in practice `attach_to_hits` attaches zero claims on live TRACE/RATIONALE search results!
- **No dedicated `prep_archeology` MCP tool:** Agents can only receive a tiny 3,000-char L0 snippet inside `prep()` and have no direct MCP tool to inspect L1/L2/L3 dossiers, protocols, or Reflexion verdicts on demand.
- **Hidden paid dossier fields in UI (`SubsystemBlueprintsPanel`):** Users authorize paid frontier runs, yet rich extracted artifacts (`executive`, `narrative`, `invariants`, `scenarios`, `contradictions`, `unknowns`, `message_schema`, `divergent_edges`) are missing or omitted in `SubsystemBlueprintsPanel`.

**Target Remediation (Phase A5):**
1. Fix `server.py:4801-4824` hit extraction + `archeology_lod.py:_hit_path`/`_cites` normalization so verified Archeology claims actually attach to MCP search responses.
2. Add a dedicated `prep_archeology` MCP tool supporting L0/L1/L2/L3 drilldown by cluster ID, protocol filter, or search topic.
3. Render `executive`, `narrative`, `invariants`, `scenarios`, `contradictions`, `unknowns`, `message_schema`, and `divergent_edges` cleanly in `SubsystemBlueprintsPanel`.

---

## 4. Deferred Verification Plan (When Archeology Work Resumes)

1. State machine & concurrency tests: mutual exclusion vs. regular pipeline, `CANCELLING` wait until thread exit, Pause/Cancel propagation during simulated 4M calls, crash recovery on corrupt/incomplete manifests.
2. Parser, accounting & Reflexion tests: `last_response_meta` cost accumulation, `_parse_json_response()` malformed recovery, `file:`/`sym:`/`sec:` normalization, `trace_lsp_edges.jsonl` cross-file verification, `"external"` → `UNCHECKED`.
3. MCP & UI tests: `attach_to_hits` end-to-end against real `index.search()` return shape, `prep_archeology` L0–L3 tool responses, and `SubsystemBlueprintsPanel` Vitest rendering tests for all dossier fields.
