# Phase 155 (Page 3): Main 15-Stage Pipeline & SubQ 4M Remediation Handoff

Date: 2026-12-15
Status: Complete on `main` — Post-Review Follow-Ups `R1`–`R9` ([`05_REVIEW_OF_03_HANDOFF_2026-12-15.md`](05_REVIEW_OF_03_HANDOFF_2026-12-15.md)) & Independent Wave 3 Second Review Resolved — Ready for Fresh-Session Live Benchmark Runs
Baseline Commit (`main`): `65ec9fd78`
Working Branch: `feat/p155e-main-pipeline-remediation` (initial branch `9e7355f55` fast-forward merged after in-session review `93399f3b`; external review `05_REVIEW_OF_03_HANDOFF_2026-12-15.md` and `R1`–`R9` follow-ups resolved on `main` in `af9dfdde2`, `833f34697`, `129292a83`, and this docs commit)
Continues: [`01_SUBQ_AND_CONTEXT_SCALING_HANDOFF.md`](01_SUBQ_AND_CONTEXT_SCALING_HANDOFF.md), [`02_DEEP_AUDIT_AND_EXECUTION_PLAN.md`](02_DEEP_AUDIT_AND_EXECUTION_PLAN.md)
Companion (Deferred): [`04_ARCHEOLOGY_PIPELINE_DEFERRED_HANDOFF.md`](04_ARCHEOLOGY_PIPELINE_DEFERRED_HANDOFF.md)

---

## 1. Purpose & Architectural Boundary (Regular Pipeline vs. Archeology)

This document tracks the end-to-end remediation of SourcePrep's **regular 15-stage pipeline** and **ultra-long-context model tooling** (250K, 1M, and 4M context windows — with particular focus on Subquadratic `subq-savant-1.4`).

### Why We Still Have Two Pipelines
An adversarial question raised before this remediation was whether the Regular 15-Stage Pipeline and Deep Codebase Archeology (`src/prep/core/archeology/`) should be merged. They serve intentionally different purposes and remain separate:

1. **Regular 15-Stage Pipeline (Primary Focus Here):**
   - Daily structural + semantic knowledge engine powering SourcePrep search, knowledge graph, module clustering, architecture atlas, deepening, concept seeding/generation/dedup/validation, static+LLM audit, antibodies, and Goalposts.
   - Dynamically adapts across model context windows (`32K` local Ollama → `250K` → `1M` → `4M` Savant) using shared capability resolution (`model_capabilities.py`), token budgeting (`prompt_budget.py`), shared-prefix gating (`prefix_gate.py`), and source bundling (`source_bundle.py`).
2. **Deep Codebase Archeology (`src/prep/core/archeology/`, Deferred to [`04_ARCHEOLOGY_PIPELINE_DEFERRED_HANDOFF.md`](04_ARCHEOLOGY_PIPELINE_DEFERRED_HANDOFF.md)):**
   - Opt-in, user-consented exhaustive reverse-engineering pass producing L0–L3 subsystem dossiers (formal state machines, wire protocols, failure scenarios, adversarial red-team questions, and Reflexion edge verification) under an explicit token ceiling.
   - Deferred during this workstream, EXCEPT that all edits in Waves 1–3 preserve the contracts in Handoff 04's **Shared Primitives Watchlist** and isolate regular pipeline rebuilds (`STAGE_BUILD_TYPES`) from Archeology slots.

### What Adversarial Review Uncovered on `main` (`65ec9fd78`)
Even after Phases 155A–155C landed on `main`, an adversarial trace across every layer revealed three classes of blocking defects preventing 1M/4M models (especially SubQ `subq-savant-1.4`) from running safely and delivering full-context output quality:
1. **Wave 1 — State Machine & Lifecycle Safety:** Regressions where Pause/Cancel/Hold silently returned `completed` in Stage 9 (`deepening.py`) and Stage 13 (`concept_seeder.py`), missing `_bind_pipeline_abort` / locality arming on 8 of 9 LLM stages, swallowed aborts in Stages 2/6/7/11/14, missing `rebuild=force_from_start` in `run_finalize`, stale `pipeline_checkpoint.py` mappings, unscoped `clear_project`, and broken dev destroy routes.
2. **Wave 2 — SubQ Transport, 2D Scheduler, Auto-Save Persistence, Cost & UI:** Non-additive `always`-reasoning `max_tokens` reserve (`prompt_budget.py`), 429/5xx retry double-charging against Savant's 5M/60s input TPM limit (`scheduler.py` / `llm_client.py`), stale model limit caching, reasoning 5x cost leaks (`audit/synthesizer.py`, `_create_client_from_block`, `headless_runner.py`, `agents.py`), `PUT /global/config` wiping server-populated `models` / `model_overrides` / `context_window` / `blocked`, broken `audit_log.get_token_usage()` / `estimate_usage_cost()` / `budget_enforcement.py`, and missing SubQ / 2D gate / cache-cost telemetry in UI.
3. **Wave 3 — Real 1M/4M Utilization Across Stages:** Swarm bypasses & local-VRAM clamping in Stage 8 (`cluster.py`) and Stage 11 (`atlas/generator.py`), unreachable 8K `PrefixCacheGate` threshold & 300s timeout cap on Atlas, two-sided truncation guillotines in Stage 13 (`concept_validate_prompt.py` `[:2000]`/`[:1000]`, unscaled `load_grounding`, unkeyed `docs_grounding` freshness, `[:200]` rationale chop), missing `batch_profile` & shrunk `_enrich_code` in Stage 9 (`deepening.py`), missing `repo_root` / source bundles / prefix caching / redundant batch clamps across Stages 2, 3, 6, 7, 14, and static caps in `GoalpostsPlanner`, `Custodian`, `HeadlessRunner`, and `SwarmOrchestrator`.

---

## 2. Live Progress Tracker

| ID | Workstream / Defect | Severity | Primary Files | Status | Commit |
|---|---|---|---|---|---|
| **D0** | Write `03_` & `04_` handoff docs | Docs | `docs/Phase155_UltraLongContextScaling/03_*.md`, `04_*.md` | `[x]` | `8c53513cc` |
| **W1.1** | Stage 9 `deepening.py` Pause/Cancel regression (`raise_if_cancelled` + concurrent path) | P0 | `src/prep/core/deepening.py` | `[x]` | `d50fdeecc` |
| **W1.2** | Stage 13 `concept_seeder.py` Pause/Abort swallowing & pass armed `llm_client` | P0 | `src/prep/core/concept_seeder.py`, `workers/__init__.py` | `[x]` | `d50fdeecc` |
| **W1.3** | Universal `_bind_pipeline_abort` & `arm_client_locality_gate` across all 9 LLM workers + `_audit_worker` / `audit/synthesizer.py` cancel/pause | P1 | `src/prep/services/pipeline/workers/__init__.py`, `src/prep/core/audit/synthesizer.py` | `[x]` | `d50fdeecc` |
| **W1.4** | Pause/Cancel/Hold propagation in Stages 2, 6, 7, 11 | P1 | `inferred_edges.py`, `epistemic_enrichment.py`, `group_reasoning.py`, `atlas/generator.py` | `[x]` | `d50fdeecc` |
| **W1.5** | `run_finalize` `rebuild=force_from_start`, `pipeline_checkpoint.py`, scoped `clear_project(..., build_types=STAGE_BUILD_TYPES)`, dev destroy routes | P1 | `orchestrator.py`, `pipeline_checkpoint.py`, `build_orchestrator.py`, `trace_routes/enrichment.py` | `[x]` | `d50fdeecc` |
| **W1.6** | Wave 1 tests (`test_p155e_wave1_state_machine_safety.py`), `F2_SITES` re-anchor & verification | Test | `tests/test_p155e_wave1_*.py`, `tests/test_llm_direct_sites_hold_guarded.py` | `[x]` | `d50fdeecc` |
| **W2.1** | Additive `always`-reasoning reserve in `clamp_batch_num_predict` & subtraction in `output_bounded_max_items` | P0 | `src/prep/core/prompt_budget.py` | `[x]` | `5bc456c57` |
| **W2.2** | 2D scheduler `refund_tpm=True` on 429/5xx retries, `overwrite=True` limit updates, `concurrent_requests` hint, multi-400 strip loop, stream `response.close()`, small-prompt ratio guard, `endpoint_probe.py`, `concurrency_limits.json` | P0/P1 | `scheduler.py`, `llm_client.py`, `endpoint_probe.py`, `concurrency_limits.json` | `[x]` | `5bc456c57` |
| **W2.3** | Reasoning 5x cost leaks (`audit/synthesizer.py` `think=False`, `_create_client_from_block`, `headless_runner.py`, `agents.py`, `augmenter.py`, `TASK_TO_SLOT["agent"]`) | P1 | `audit/synthesizer.py`, `server.py`, `headless_runner.py`, `agents.py`, `augmenter.py` | `[x]` | `5bc456c57` |
| **W2.4** | Protect `saved_endpoints` server-owned metadata across `PUT /global/config` auto-save + return `model_details` on `proxy/test` | P0 | `routers/system.py`, `routers/llm.py`, `useLLMConfig.ts`, `types.ts` | `[x]` | `5bc456c57` |
| **W2.5** | Exact SQL `audit_log.get_token_usage()`, exact cost in `estimate_usage_cost()`, `budget_enforcement.py` key/org/pre-flight wiring, `pipeline_budget.record_usage()` | P0/P1 | `audit_log.py`, `cost_estimation.py`, `budget_enforcement.py`, `llm_client.py`, `orchestrator.py` | `[x]` | `5bc456c57` |
| **W2.6** | UI telemetry & concurrency visibility: remote `openai-compatible` in `CapacityHealth`, 2D token gate in `ConcurrencyHealth`, `cached_tokens`/`reasoning_tokens`/`cost_usd` UI types & Safeguards scope | P1 | `CapacityHealth.tsx`, `ConcurrencyHealth.tsx`, `LLMStatusWidget.tsx`, `Safeguards.tsx`, `client.ts` | `[x]` | `5bc456c57` |
| **W2.7** | Wave 2 tests (`test_p155e_wave2_subq_scheduler_cost.py` + UI Vitest + builds) & verification | Test | `tests/test_p155e_wave2_*.py`, `packages/ui` | `[x]` | `5bc456c57` |
| **W3.1** | Stage 8 (`cluster.py`) & Stage 11 (`atlas/generator.py`) swarm bypass, local VRAM clamp, hub source bundle in root+prefix (`>8K` gate), remove 300s timeout downgrade | P0 | `cluster.py`, `atlas/generator.py`, `workers/__init__.py` | `[x]` | `21fac38d`, `75c932f8` |
| **W3.2** | Stage 13 (`concept_*`) remove `[:2000]`/`[:1000]`/`[:200]` guillotines, scale `load_grounding(window_tokens=...)`, manifest-key `docs_grounding`, wire Validate cache prefix, source-ground `concept_seeder` | P0 | `concept_validate_prompt.py`, `concept_validate_swarm.py`, `concept_synthesizer.py`, `concept_generate_prompt.py`, `docs_grounding.py`, `concept_generate_dedup.py`, `concept_seeder.py` | `[x]` | `21fac38d`, `75c932f8` |
| **W3.3** | Stage 9 (`deepening.py`) `batch_profile` wiring + window-scaled `_enrich_code` with neighbor/caller context | P0 | `workers/__init__.py`, `headless_runner.py`, `epistemic_enrichment.py` | `[x]` | `21fac38d`, `75c932f8` |
| **W3.4** | Stages 2, 3, 6, 7, 14 prefix caching (`prompt_cache_key` + `PrefixCacheGate`), remove redundant caps, Stage 7 `repo_root` source bundle + JSON synthesis, strict JSON schemas | P1 | `inferred_edges.py`, `batch_prompts.py`, `augmenter.py`, `epistemic_enrichment.py`, `group_reasoning.py`, `audit/synthesizer.py`, `workers/__init__.py` | `[x]` | `21fac38d`, `75c932f8` |
| **W3.5** | `GoalpostsPlanner`, `Custodian`, `HeadlessRunner`, `SwarmOrchestrator` window scaling + endpoint forwarding (`endpoint_id`/`endpoint_url`) | P1 | `goalposts_planner.py`, `goalposts.py`, `roadmap.py`, `custodian/*`, `headless_runner.py`, `swarm_orchestrator.py` | `[x]` | `21fac38d`, `75c932f8` |
| **W3.6** | Wave 3 tests (`test_p155e_wave3_ultra_context_utilization.py`), `F2_SITES` re-anchor & verification | Test | `tests/test_p155e_wave3_*.py`, `tests/test_llm_direct_sites_hold_guarded.py` | `[x]` | `21fac38d`, `75c932f8`, `0361c726` |
| **V1** | Full backend pytest, UI Vitest, `@prep/ui` & dashboard builds, independent `research` review, clean `--ff-only` merge to `main` | Verify | All touched files | `[x]` | `75c932f8`, `0361c726` |
| **R1** | Baseline (`65ec9fd78`) vs. post-review tip (`129292a83`) full-suite failure diff + root cause for `test_generate_on_auto_is_throttled_by_the_gate_and_grows_it` | Verify | Full backend test suite | `[x]` | `129292a83` |
| **R2** | Confirm 25 isolated pre-existing failures (`65ec9fd78` vs. `9e7355f55`) and correct `9e7355f55` full-run failure count from 38 to 39 | Docs | `docs/Phase155_UltraLongContextScaling/03_*.md` | `[x]` | (docs) |
| **R3** | Keep `_selective_reset_with_barrier` separate from `_scoped_full_reset`; run rollback-fence & live-pipeline pre-flight before barrier/antibody writes + 409 route tests | P1 | `src/prep/api/routers/trace_routes/enrichment.py`, `tests/test_p155e_review_followups.py` | `[x]` | `af9dfdde2` |
| **R4** | Return `403 BUDGET_EXCEEDED` with reason from `_budget_blocks_start` across group-start paths + update `REFERENCE_canonical-pipeline-behavior.md` changelog & contract | P1 | `orchestrator.py`, `routers/pipeline.py`, `REFERENCE_canonical-pipeline-behavior.md`, `tests/test_p155e_review_followups.py` | `[x]` | `af9dfdde2` |
| **R5** | Replace `model_concurrent_limit` hard cap with one-time `seed_adaptive_initial_limit()` discovery seed on fresh Auto adaptive slots; set `subquadratic` `"tiers": []` | P1 | `scheduler.py`, `llm_client.py`, `concurrency_limits.json`, `tests/test_p155e_wave2_*.py`, `tests/test_p155e_review_followups.py` | `[x]` | `af9dfdde2` |
| **R6** | Add per-model `_ModelTokenBucket` isolation on `ComputeSlot` so concurrent models on one endpoint do not overwrite limits + two-model concurrent test; keep `model` kwarg scoped to strict adaptive gate | P1 | `scheduler.py`, `llm_client.py`, `tests/test_p155e_review_followups.py` | `[x]` | `af9dfdde2`, `129292a83` |
| **R7** | Refund TPM on HTTP `429` only (`refund_tpm=(response.status_code == 429)`), not `5xx` | P2 | `src/prep/core/llm_client.py`, `tests/test_p155e_review_followups.py` | `[x]` | `af9dfdde2` |
| **R8** | Independent Wave 3 + UI second review (`f94289ed`) confirming 32K prompt invariance & fixing Stage abort/flush, cache-trim, `max_source_chars`/`max_doc_chars`, Custodian & `CapacityHealth.tsx` gaps (plus 2.6 #2/#3/#5) | P1 | `build_orchestrator.py`, `augmenter.py`, `inferred_edges.py`, `epistemic_enrichment.py`, `group_reasoning.py`, `cluster.py`, `atlas/generator.py`, `swarm_orchestrator.py`, `deepening.py`, `batch_prompts.py`, `concept_*`, `custodian/engine.py`, `routers/agents.py`, `audit_log.py`, `cost_estimation.py`, `CapacityHealth.tsx` | `[x]` | `af9dfdde2`, `833f34697` |
| **R9** | Apply `05_REVIEW_OF_03_HANDOFF_2026-12-15.md` §3 corrections, fix duplicate `§5` heading, and record final `129292a83` vs. `65ec9fd78` verification results | Docs | `docs/Phase155_UltraLongContextScaling/03_*.md` | `[x]` | (docs) |

---

## 3. Technical Design Details (Waves 1–3)

### Wave 1 — State Machine & Lifecycle Safety
- **`deepening.py` (W1.1):** At `424-426`, `504-505`, and inside the concurrent `ThreadPoolExecutor` / `as_completed` paths (`534-627`), `cancel_token.is_cancelled` previously broke out of the loop so `DeepeningLoop.run()` returned cleanly and marked `deepening` as `completed` on Pause/Cancel. Every iteration boundary must call `cancel_token.raise_if_cancelled()`, and `except Exception` blocks must explicitly re-raise `(HoldPausedError, PipelinePausedError, PipelineCancelledError, LLMRequestAborted)`.
- **`concept_seeder.py` (W1.2):** `seed_concepts` only caught and re-raised `(HoldPausedError, PipelineCancelledError)`, letting `PipelinePausedError` fall back into `_seed_concepts_sequential`. `_seed_concepts_sequential` and `_seed_concepts_window_packed` swallowed pause/abort exceptions in future collection. Additionally `_concepts_worker` armed `llm_client` but never passed it into `seed_concepts()`. Passing `llm=llm_client` and re-raising all four control-flow/abort exceptions fixes Pause/Cancel/Abort and prevents unbound fallback clients.
- **`workers/__init__.py` (W1.3):** Previously `_bind_pipeline_abort(llm_client, slot, project_id)` ran only in `_concepts_worker`, and `project_root` was missing on Stages 2, 3, 6, and 9. Moving `_bind_pipeline_abort` into `_get_llm_client_for_task` / `_get_llm_client` whenever `slot` & `project_id` are passed guarantees abort propagation across `LLMClient` streaming, retry backoff, 2D token gate waits, and `PrefixCacheGate.wait_or_become_leader`. `_audit_worker` also passes `cancel_token` and stops swallowing `PipelinePausedError`/`PipelineCancelledError`/`LLMRequestAborted`.
- **`orchestrator.py` / `routers/pipeline.py` / `pipeline_checkpoint.py` / `build_orchestrator.py` / `trace_routes/enrichment.py` / `REFERENCE_canonical-pipeline-behavior.md` (W1.5, R3, R4):**
  - `run_finalize(..., force_from_start=True)` passes `rebuild=force_from_start` to `_start_group`.
  - `pipeline_checkpoint.py` adds `"inferred_edges"` and fixes `"validation"` output paths.
  - `build_orchestrator.clear_project(project_id, *, build_types=None)` allows regular pipeline resets to clear only `STAGE_BUILD_TYPES` without wiping `BuildType.ARCHEOLOGY`. `STAGE_BUILD_TYPES` intentionally excludes both `BuildType.ARCHEOLOGY` and `BuildType.INDEX` (`BuildType.INDEX` is used solely by `scope_orchestrator.py` for independent CodeIndex RAG builds).
  - **Dev destroy routes (R3):** `DELETE /projects/{id}/deep-enrichment/destroy`, `atlas/destroy`, and `group-reasoning/destroy` intentionally keep `_selective_reset_with_barrier` separate from `_scoped_full_reset` so each route performs a surgical stage-file wipe (preserving concepts and unrelated pipeline artifacts rather than triggering a full group wipe). `af9dfdde2` moved `_require_project`, `_raise_if_rollback_in_progress`, `_is_project_trace_building`, and live stage-thread checks BEFORE `write_reset_barrier` and `antibody_store.clear_project`, so a `409` or `404` leaves no stale reset barrier or wiped antibodies.
  - **Budget start gate & pipeline contract (R4):** `PipelineStart` carries `code: str = ""`, `consume_gate_refusal_detail()` exposes refusal codes + messages, and `_budget_blocks_start` records `"BUDGET_EXCEEDED"` across `run_deep_enrichment`, `run_finalize`, `resume_paused`, `_continue_pipeline`, and `_start_group`, causing `routers/pipeline.py` (`_raise_for_unstarted` / `_raise_if_locality_blocked`) to return `403 BUDGET_EXCEEDED`. `docs/Phase145_Pipeline-UI-Reliability/REFERENCE_canonical-pipeline-behavior.md` was updated (§5.1, §5.2, §5.3 + `2026-12-15` changelog row) covering the budget start gate, Stage 9/13 and Stages 2/3/6/7/8/11/14 pause/cancel behavior, `STAGE_OUTPUTS`, `STAGE_BUILD_TYPES` scoping, and surgical destroy route pre-flight checks.

### Wave 2 — SubQ Transport, 2D Scheduler, Config Preservation, Cost & UI
- **`prompt_budget.py` (W2.1, R8):** For `caps.reasoning.mode == "always"` (e.g. `subq-savant-1.4`), reasoning tokens consume `max_tokens` before the visible JSON answer starts. Setting `max(desired, 16_000)` gave zero headroom when `desired == 16_000`. Fix: reserve `ALWAYS_REASONING_MIN_OUTPUT` additively (`min(caps.max_output, desired + ALWAYS_REASONING_MIN_OUTPUT)`) and subtract reasoning reserve in `output_bounded_max_items`. Also added path-key fallbacks (`file_path`, `file`, `path`) in `match_batch_results_by_id` to preserve batch result alignment when an LLM returns path fields under alternate keys.
- **`scheduler.py` + `llm_client.py` + `concurrency_limits.json` (W2.2, R5, R6, R7):**
  - **429-only TPM refund (R7):** On HTTP retries, `release_request(lease.token, refund_tpm=(response.status_code == 429))` removes rejected 429 attempts from `slot._input_tpm_window` without refunding `5xx` responses (since SubQ does not document `5xx` TPM exemption), avoiding both phantom TPM starvation and undercounting.
  - **Discovery seed instead of hard cap (R5, Eric's 2026-12-15 decision):** Removed `model_concurrent_limit` clamping from `ComputeSlot.dynamic_capacity`. Added one-time `seed_adaptive_initial_limit()` so fresh Auto adaptive slots start at `caps.rate_limits.concurrent_requests` (e.g. `10` for `subq-savant-1.4`) instead of `_ADAPTIVE_INITIAL_LIMIT` (`5`), never overriding user ceilings (`max_concurrent > 0`) or hydrated `ConcurrencyStore` records, and never writing `discovered_ceiling`. Updated `concurrency_limits.json` `subquadratic` to `"tiers": []` and discovery-seed wording (matching `openrouter`/`together`/etc.; `EndpointManager.tsx` & `ProviderSheet.tsx` default new SubQ endpoints to `plan_tier: "auto", cloud_concurrency: 0`). Two operational consequences:
    1. Orgs whose SubQ limit is above `10` grow unconstrained without needing `model_overrides.rate_limits`.
    2. Orgs whose SubQ limit is exactly `10` will probe once past `10` under queued demand, receive a `429`, and learn/hold the discovered ceiling below the rejection in-flight count (`scheduler.py:1724-1740`).
  - **Per-model 2D token buckets (R6):** Added `_ModelTokenBucket` isolation (`_model_buckets` keyed by model on `ComputeSlot`) so concurrent models sharing one `cloud:{endpoint_id}` slot maintain independent `max_concurrent_input_tokens` and `input_tpm_limit` / TPM windows without clobbering each other, while `status()` reports matching numerators and denominators for the active limited bucket. Kept `model` kwargs on `acquire_request` / `acquire_request_ctx` scoped strictly to the `adaptive` gate path (`129292a83`).
- **`llm_client.py` & `endpoint_probe.py` (W2.2):** Strip up to 3 rejected request parameters on HTTP 400; close retryable streaming responses via `response.close()`; ignore `<500`-char pings in `record_token_ratio`; normalize base URLs and avoid `max_tokens: 1` when probing `always`-reasoning models.
- **Cost & Config Preservation (W2.3–W2.5):**
  - Pass `think=False` in `audit/synthesizer.py` & mechanical `augmenter.py` pings; set `_model_slot` in `_create_client_from_block`, `headless_runner.py`, and `agents.py`; map `"agent": "large"` in `TASK_TO_SLOT`.
  - Protect server-owned per-endpoint metadata (`models`, `model_overrides`, `context_window`, `blocked`, `model_details`) when `PUT /global/config` auto-saves partial endpoint objects, while returning `model_details` on `/api/llm/proxy/test` and retaining them in `useLLMConfig.ts`.
  - Use SQL aggregation in `audit_log.get_token_usage()` (returning `unpriced_tokens_by_model` & `priced_count` with no `limit=10000` drop), combine exact `cost_usd` rows with heuristic estimates for unpriced NULL rows in `cost_estimation.estimate_usage_cost()`, fix `monthly_cost_limit_usd` & org scoping in `budget_enforcement.py`, and wire `pipeline_budget.budget.record_usage()` into `_record_telemetry()`.
- **UI Telemetry & Capacity Visibility (W2.6, R8):** Include remote `openai-compatible` endpoints in `CapacityHealth.tsx` while using `endpointHost`/`isLocalHost` from `providerProfile.ts` so RFC1918 LAN IPs and single-label local hosts are excluded from cloud capacity cards; display 2D token gate metrics in `ConcurrencyHealth.tsx`; add optional `cached_tokens`/`reasoning_tokens`/`cost_usd` types/rendering in `@prep/ui`; and clarify Ollama-only scope in `Safeguards.tsx`.

### Wave 3 — Real 1M/4M Utilization Across the Regular 15-Stage Pipeline
- **Stage 8 (`cluster.py`) & Stage 11 (`atlas/generator.py`) (W3.1):** Stop omitting `provider`/`endpoint_id`/`endpoint_url` in `synthesize_cluster_with_angle` (fixes local-VRAM clamping on cloud Savant); stop letting swarm paths bypass source bundles, scaled `max_files`/`max_chars`, and `PrefixCacheGate`; remove `llm_client.timeout = 300.0` downgrade in `_atlas_worker`; include a budgeted hub source bundle in Stage 11 root atlas and `shared_prefix` so `len(shared_prefix) >= 8_000` actually engages KV cache gating.
- **Stage 13 (`concept_*`) (W3.2):** Remove `[:2000]`/`[:1000]` chops in `concept_validate_prompt.py` and forward `max_source_chars=slice_chars` & `max_doc_chars=doc_chars` from `concept_validate_swarm.py` `_validate_one` → `build_validate_prompt`; add `window_tokens` scaling to `concept_synthesizer.load_grounding()` (resolving `llm=None` before `load_grounding` when `not dry_run`); lift `[:200]` rationale re-chop in `concept_generate_prompt.py`; parameterize & manifest-key `docs_grounding.py` / `concept_generate_dedup.py` by `(top_n, excerpt_chars)` and trim oversized 1M/4M cached docs down when reused on smaller models (`32K`); wire armed client + hub source grounding into `concept_seeder.py`.
- **Stage 9 (`deepening.py`) & `_enrich_code` (W3.3):** Pass `batch_profile` into `DeepeningLoop` from `_deepening_worker` and `headless_runner.py`, and scale `_enrich_code` lines/neighbors/chars by `budget_for_client` (with neighbor/caller snippets strictly gated on `not is_markdown and win >= 250_000` for 32K invariance).
- **Stages 2, 3, 6, 7, 14 & Supporting Orchestrators (W3.4–W3.5):** Static-first prefix ordering + `PrefixCacheGate` + `prompt_cache_key`, removal of redundant small batch clamps (restoring `batch_prompts.py` `Optional` import & safe default `max_head_chars=2000` while passing `None` explicitly at `augmenter.py:2340` when `win >= 250_000`), Stage 7 `repo_root` source bundling & `_parse_json_response()` synthesis (fixing `_synthesize_incremental` client/cancel plumbing & shadowed local `HoldPausedError`), Stage 14 `atlas_segments` & larger findings + `endpoint_id` forwarding, and window-aware scaling across `GoalpostsPlanner`, `Custodian` (attaching `llm_fn._llm_client` & gating `_extract_imports` on `win >= 250_000`), `HeadlessRunner`, and `SwarmOrchestrator`.
- **Pause/Cancel/Abort Flush Hardening (R8, `833f34697`):** Independent Wave 3 second review (`f94289ed`) confirmed 32K prompt-size invariance across the previously unreviewed Wave 3 & UI files and caught remaining pause/abort gaps fixed in `833f34697`: defense-in-depth `LLMRequestAborted` translation in `build_orchestrator._run_worker`; partial checkpoint flushing & `cancel_token.raise_if_cancelled()` across `augmenter.py` (preflight + concurrent Pass 1/Pass 2 + outer `run()`), `inferred_edges.py`, `epistemic_enrichment.py`, `group_reasoning.py`, `cluster.py`, `atlas/generator.py` (`cancel_token` worker-entry check + 5-tuple return annotation), `swarm_orchestrator.py`; and narrowing `deepening.py`'s sequential `except` block explicitly to control-flow/abort types.

---

## 4. Automated Verification Matrix

Run in `$WT` (or repo root after merge):
```bash
PYTHONPATH="$PWD/src:$PWD" /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest -q --tb=short -p no:cacheprovider \
  tests/test_p155a_*.py tests/test_p155b_*.py tests/test_p155c_*.py tests/test_p155e_*.py \
  tests/test_p153_hygiene.py tests/test_llm_direct_sites_hold_guarded.py \
  tests/test_concept_generate_swarm.py tests/test_audit_synthesizer_parallel.py
```
Full backend regression:
```bash
PYTHONPATH="$PWD/src:$PWD" /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest -q --tb=short -p no:cacheprovider \
  --deselect tests/test_swarm_stress.py::TestLiveCloud tests/
```
Note: `main` baseline (`65ec9fd78`) carries 38 full-run failures (`38 failed, 6775 passed, 37 skipped, 4 deselected, 3 xfailed in 713.25s`): 25 isolated unit test failures across 16 files (`test_agent_core.py`, `test_agent_prep_data.py`, `test_api_envelope.py`, `test_atomic_build.py`, `test_concept_seeder_swarm.py` [2], `test_index_recovery.py`, `test_llm_task_resolver.py` [3], `test_manifest_store.py`, `test_mcp_direct_smoke.py`, `test_phase128_phase61b_*` [3], `test_pipeline_budget.py` [2], `test_primer.py` [4], `test_recovery_manager.py`, `test_soft_hold_primitive.py`, `test_temporal_validity.py` [2]) plus 13 pre-existing full-run-only failures (`test_augmenter.py::TestNarrativeConcurrency::test_narrative_path_uses_thread_pool_when_concurrency_gt_1`, 6 in `test_mcp_server.py`, and 6 in `test_phase145_run_session.py`). Any failure outside those 38 must be fixed.

UI verification:
```bash
npm --prefix packages/ui test -- --run
npm --prefix packages/ui run build
npm --prefix src/prep/dashboard run build
```

---

## 5. Verification Results (Baseline `65ec9fd78` vs. Post-Review Tip `129292a83`)
- **Independent Diff & Wave 3 Reviews (`93399f3b`, `05_REVIEW_OF_03_HANDOFF_2026-12-15.md`, `f94289ed`):**
  - Initial diff review (`93399f3b`) audited Contracts 1–5; P0/P1 findings fixed in `75c932f8`. External review ([`05_REVIEW_OF_03_HANDOFF_2026-12-15.md`](05_REVIEW_OF_03_HANDOFF_2026-12-15.md)) at `9e7355f55` observed `6805 passed, 39 failed` (correcting the earlier `38` prediction) and opened `R1`–`R9`; second review (`f94289ed`) audited all previously unreviewed Wave 3 & UI files. All `R1`–`R9` items landed on `main` across `af9dfdde2`, `833f34697`, and `129292a83`.
- **R1 Baseline-vs-Tip Full Backend Pytest (`--deselect tests/test_swarm_stress.py::TestLiveCloud tests/`):**
  - `65ec9fd78` baseline: **`38 failed, 6775 passed, 37 skipped, 4 deselected, 3 xfailed in 713.25s`**
  - Final post-review tip (`129292a83`): **`38 failed, 6818 passed, 29 skipped, 4 deselected, 3 xfailed in 1150.36s (0:19:10)`**
  - Sorted `FAILED ` test-name diff (`65ec9fd78` vs. `129292a83`): **exact 38-vs-38 match (`EXACT MATCH (ZERO NEW FAILURES)`)** — the 25 isolated baseline failures and all 13 full-run-only failures (`test_augmenter.py` [1], `test_mcp_server.py` [6], `test_phase145_run_session.py` [6]) already fail on `65ec9fd78`.
  - **Root cause of `test_phase153_concept_capacity.py::test_generate_on_auto_is_throttled_by_the_gate_and_grows_it` (`:291`):** Pre-existing OS thread-scheduling race under full-suite CPU load where wave 2's 6 workers complete `time.sleep(0.01)` and invoke `_record_throughput` → `_adaptive_success` before request #12 runs `finally: slot.waiting_requests -= 1` after `cond.notify_all()`, advancing `current_limit` `5 → 6 → 7`. The test uses `openrouter.ai` + model `"m"` (`None` catalog limits), so Phase 155E scheduler logic is a no-op on it; it passed in both the `65ec9fd78` baseline full run and the `129292a83` final full run.
- **Targeted Backend Pytest (`tests/test_llm_client_request_gate.py`, `tests/test_concepts_overhaul.py`, `tests/test_p155[a-e]_*.py`, `tests/test_p153_hygiene.py`, `tests/test_llm_direct_sites_hold_guarded.py`, `tests/test_concept_generate_swarm.py`, `tests/test_audit_synthesizer_parallel.py`, `tests/test_scoped_full_reset.py`, `tests/test_orchestrator_locality_gate.py`, `tests/test_phase153_concept_capacity.py` at `129292a83`):** **`240 passed, 0 failed in 14.55s`**. (The 3 pre-existing `test_llm_task_resolver.py::TestStructuredMode` environment failures remain excluded from this zero-failure gate.)
- **UI Vitest & Production Builds (at `833f34697`; no UI edits in `129292a83`):** `packages/ui` Vitest `55 passed (55)` files / `781 passed (781)` tests; `npm --prefix packages/ui run build` exit `0` (445 modules); `npm --prefix src/prep/dashboard run build` exit `0` (4796 modules).

---

## 6. Fresh-Session Real-Repo Benchmark & Output-Comparison Runbook
**NEXT SESSION ONLY — DO NOT RUN HERE.**

In a fresh session on `main`, restart the `:8400` daemon and run comparative benchmarks across:
- **Baseline:** 32K–250K model (e.g. local Ollama / 250K coder)
- **1M Tier:** 1M model (e.g. `glm-5.3-flash:cloud` / `deepseek-v4-pro:cloud`)
- **4M Tier:** Subquadratic `subq-savant-1.4` (`https://api.subq.ai/v1`, auto concurrency ceiling)

### Recommended Comparison Commands
1. **Isolated Stage Quality Comparison (Small/Fast Snapshots):**
   ```bash
   python -m tests.eval.model_comparison --repo <repo> --models "<baseline_model>,<model_1m>,subq-savant-1.4" --snapshot
   ```
2. **Full Daemon E2E Pipeline Run & Post-Run Diff Analysis:**
   ```bash
   python -m tests.eval.e2e_pipeline --langs python typescript
   python -m tests.eval.e2e_pipeline --analyze results/<run_dir>
   ```
3. **Gold Query Retrieval Evaluation (After Full Pipeline):**
   ```bash
   python -m tests.eval.eval_runner --repo /path/to/repo -v
   ```
4. **Live Pipeline Telemetry & UI/State-Machine Audit:**
   ```bash
   python tools/dogfood_probe.py
   python tools/dogfood_report.py
   python tools/playwright_smoke.py
   ```

### Comparison Metrics to Capture Across Runs
- **State Machine Integrity:** Zero Stage-9/Stage-13 silent Pause/Cancel completions; Pause → Resume → Cancel transitions cleanly reflected in `GET /api/projects/{id}/pipeline/status` and UI (`playwright_smoke.py` zero desync events).
- **Output Grounding & Depth:** Concept anchor verification rate, Stage 9 deepening delta vs. Stage 6 (`extended_summary` & cross-file neighbor richness), Stage 11 Atlas cross-subsystem grounding, and Stage 7 Group Reasoning specificity.
- **SubQ 4M Efficiency & Cost:** Prompt cache hit ratio (`cached_tokens / prompt_tokens`), `reasoning_tokens / completion_tokens` split (confirm `"low"` on mechanical stages), exact `cost_usd` matching `audit_log.get_token_usage()`, peak/steady-state concurrency limit reached by the scheduler and HTTP `429` count (per `R5`), and smooth 2D concurrent input token & 60s TPM utilization under `max_concurrent_input_tokens = 5_000_000` with zero retry-TPM double-counting.
