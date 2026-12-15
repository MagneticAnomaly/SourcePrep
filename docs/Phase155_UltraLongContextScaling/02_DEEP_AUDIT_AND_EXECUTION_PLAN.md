# Phase 155 (Page 2): Deep 15-Stage Audit & 250K–4M Execution Plan

Date: 2026-12-15
Status: Approved execution plan for Leg 1 → Phase 155A → 155B → 155C → 155D.
Continues: [`01_SUBQ_AND_CONTEXT_SCALING_HANDOFF.md`](01_SUBQ_AND_CONTEXT_SCALING_HANDOFF.md) (Revision 2).

---

## 1. Executive Summary & Core Conclusions

### Are we optimized for 1M context models today?
No. The regular 15-stage pipeline is not safe at 250K, and it uses **0.04%–4.5%** of 1M and 4M windows across almost every LLM stage:
- `group_reasoning` sends ~1.7K tokens per group (15-file BFS slices, 200-char summaries, 20 edges).
- `goalposts` sends ~3K tokens (`atlas[:6000]`, `tech_debt[:3000]`, `product_intent[:1000]`).
- `concept_validate` sends ~6–8K tokens (5 files × 50 lines / 2,000 chars, `num_predict=1500`).
- `concept_generate` caps at ~45K tokens (`module_summaries[:40]`, 32 source slices × 1,500 chars) and invalidates prefix caching at line 2.
- `batch_profiles.py` plateaus permanently at `>=200_000` (`PROFILE_LARGE`) while conflating input context with output token limits.
- `context_config.py` clamps `num_ctx` to `262,144` for unlisted models and applies **local machine VRAM heuristics** to remote cloud models (`compute_optimal_settings`).
- Multiple stages actively **break at 250K+** (`catalogue` and `enrichment` pass unclamped `num_predict = 2048 * batch_size + 500` up to `205,300` causing HTTP 400; `inferred_edges` multiplies a 60%-of-window per-file budget across 50 files = **30× context overflow**; `SwarmOrchestrator` omits `num_predict` so Coordinator & Synthesis default to `2,048` output tokens).

### Can the regular 15-stage pipeline become natively powerful at 1M & 4M without waiting on Archeology?
Yes. Archeology (`src/prep/core/archeology/`) already implements whole-subsystem source bundling (`bundle.py`), deterministic token estimation and fit checking (`estimator.py`), deterministic edge-graph claim verification (`reflexion_verifier.py`), and wire-level locality arming (`build.py`). Promoting those primitives into shared `src/prep/core/` utilities transforms the regular 15-stage pipeline from lossy summary-of-summary passes into **source-grounded** subsystem (1M) and whole-codebase (4M) passes—while Archeology stays strictly the opt-in exhaustive reverse-engineering workflow (explicit consent, formal state machines, wire protocols, red-team, L0–L3 dossiers, and hard run token ceilings).

---

## 2. Verified Subquadratic (`subq.ai`) API & Rate-Limit Specification

Resolves Revision 2 §§2 and 10 against official `subq.ai` documentation:

| Model ID | Alias | Context Window | Pricing (per 1M tokens) | Org Rate Limits (All Enforced Simultaneously) | Endpoint |
|---|---|---|---|---|---|
| `subq-savant-1.4` | `subq-savant-latest` | 4,194,304 (shared input + output) | \$0.10 in / \$0.01 cached / \$0.50 out (reasoning billed as output) | 250 RPM, 5.5M total TPM, **5M input TPM**, 500K output TPM, 10 concurrent requests, **5M concurrent input tokens** | `/v1/chat/completions` (and `/v1/responses`) |
| `subq-snap-1.3` | `subq-snap-latest` | 393,216 (384K) | \$0.04 in / \$0.00 out | 1,200 RPM, 6M TPM, 100 concurrent, 6M concurrent input | `/v1/systemone` only (non-chat) |

Operational constraints for SourcePrep:
1. **Six simultaneous limits, including 5M concurrent input tokens:** On Savant, every incoming request is checked against RPM, Total TPM, Input TPM, Output TPM, Concurrent Requests (10), **and Concurrent Input Tokens (5,000,000, estimated on arrival and reconciled on completion)**. A scheduler that gates only on request count (both `main` and Phase 153 `feat/p153-frontier-byok`) blasts 10M–20M concurrent input tokens into the 5M ceiling when large-prompt stages follow small-prompt stages.
2. **No `Retry-After` or `x-ratelimit-*` headers on 429:** Per-minute buckets reset at minute boundaries; failed 429 requests (`rate_limit_error`, code `rate_limit_exceeded` or `model_rejected_request`) cost \$0.00 and include no retry headers. Client-side exponential backoff with jitter and endpoint-wide pacing are mandatory.
3. **`reasoning_effort` values:** Chat Completions accepts top-level `reasoning_effort` with **only** `"low"`, `"high"` (default), or `"max"`. Passing `"none"` returns `HTTP 400 unsupported_value`, and `"medium"` is not supported. Omitting `reasoning_effort` runs fast/mechanical stages at `"high"` (5× output cost at \$0.50/M + higher latency).
4. **Prompt caching via Chat Completions + `prompt_cache_key`:** `/v1/chat/completions` supports `prompt_cache_key` (body) and `x-session-id` (header), reporting cache hits via `usage.prompt_tokens_details.cached_tokens`. (Docs warn `/v1/responses` can report `0` for `cached_tokens`, so Chat Completions is the right transport.)
5. **`max_tokens` (not `max_completion_tokens`):** Caps reasoning + completion combined. SubQ recommends omitting `max_tokens` or setting `>= 16,000` on Savant; context overflow returns `400 context_length_exceeded`.
6. **Streaming (`stream: true`, `stream_options: {"include_usage": true}`):** Required for 45s+ TTFT at 4M (inter-chunk read timeout instead of monolithic 600s socket read), early leader-warm cache release, and live `OutputMonitor` / abort checks.
7. **Non-chat model filtering:** `proxy_models` (`src/prep/api/routers/llm.py:1308-1334`) must filter or tag `subq-snap-*` as non-chat so it cannot be assigned to chat/completion slots.

---

## 3. Complete 15-Stage & Infrastructure Audit

Authoritative stage list from `src/prep/services/pipeline/stages.py:13-78,130-182,266-288`, `orchestrator.py:303,1320,1562,1619`, `workers/__init__.py:460-497`, and `server.py:711-739`:

| # | Group | `StageId` | LLM? | `task_id` (Slot → Fallback) | Current Caps & Failure Modes at 250K / 1M / 4M |
|---|---|---|---|---|---|
| 1 | `fast_sync` | `structural` | No | — (Rust) | `max_file_bytes=500K`, `max_files=50K`, `max_nodes=100K`, `max_edges=500K` (`trace/builder.py:83-89`) |
| 2 | `fast_sync` | `inferred_edges` | Yes | `"inferred_edges"` (`code` → `small`) | **30× batch overflow** (`batch_size=50` × per-file `0.6*window`, `inferred_edges.py:324-343`); batched `num_predict=2048` truncates JSON (`:348-358`); `MAX_KNOWN_FILES=100` alphabetical (`:203,308`); `existing[:20]` (`:334`); positional zip (`:400`); 120s slot timeout (`server.py:642`) |
| 3 | `fast_sync` | `catalogue` | Yes | `"catalogue"` (`small`) | **HTTP 400** from `num_predict = 2048*100+500 = 205,300` (`augmenter.py:430`); `doc_schema` uses `epistemic_doc` instead of catalogue fields (`:1720`); 20×1000-line doc batch overflows 250K (`:1866-1905`); code sees 30+20 lines (`:608-630`), symbols `1200c` batched (`:1441`), narrative `batch=1` + `2000c` (`:2104-2143`, `batch_prompts.py:244`) |
| 4 | `fast_sync` | `validation` | No | — (Rust) | Pass-through stub |
| 5 | `fast_sync` | `knowledge` | No | — (Embed) | `PREP_EMBED_MAX_BATCH_TOKENS` token packing |
| 6 | `deep_enrichment` | `enrichment` | Yes | `"enrichment"` (`large` → `small`) | **HTTP 400** from `num_predict=102,900` (`epistemic_enrichment.py:939,1117`) with **zero fallback retry** (crashes worker); 15×3000-line doc batch overflows 250K (`:1075-1103`); code `max_lines=150` (`:472`); `max_neighbors=8` unordered set (`:433-453`); single-prompt hard skip at `200K` chars (`:761-768`); positional zip (`:1030,1148`) |
| 7 | `deep_enrichment` | `group_reasoning` | Yes | `"group_reasoning"` (`large` → `small`) | Zero raw source; `max_group_size=15` BFS chop (`group_reasoning.py:224`); `summary[:200]` (`:426`), `internal[:20]` (`:447`); `SYNTHESIS_ENTRIES_MAX_CHARS=120K` (`:137`); swarm coordinator/synth capped at `num_predict=2048` (`swarm_orchestrator.py:423`) |
| 8 | `deep_enrichment` | `clustering` | Yes | `"clustering"` (`large` → `small`) | Zero raw source; `MAX_CLUSTER_ABS=50` (`cluster.py:345`); `max_files=30` alphabetical (`:1209`); `external[:15]` (`:1262`); batched `num_predict=4096` for 30 clusters (`:1870`); `max_chars=2000` (`:1309`); suffix-first rules break caching (`:204-261`) |
| 9 | `deep_enrichment` | `deepening` | Yes | `"deepening"` (`large` → `small`) | Never batched; **stale-queue bug** re-enriches same 20 nodes 3× then exits `no_change` (`deepening.py:421-467`); `10×20=200` cap (`:376-377`); ignores `trace_modules.jsonl`, `group_reasoning`, and prior Pass-2 entry; no `cancel_token` (`:394`); dict race (`:550,581`) |
| 10 | `deep_enrichment` | `deep_knowledge` | No | — (Embed) | Embeds deepened entries |
| 11 | `finalize` | `atlas` | Yes | `"atlas"` (`large` → `small`) | Zero source; `compute_module_cap` drops modules >50–150 by **local VRAM** (`context_config.py:240-267`, `generator.py:393`); `MAX_SEGMENTS=15` (`routing.py:52`); `file_paths[:50]` (`generator.py:862`); root runs *before* segments without module summaries (`:409,679`); `{target_chars}` inside system prompt busts caching (`prompts.py:134`) |
| 12 | `finalize` | `rules` | No | — (Rust) | Deterministic (`rules_generator.py`) |
| 13 | `finalize` | `concepts` | Yes | `"concepts"` (`large` → `small`) | Pass 1 (`concept_seeder.py`): 700+ tiny calls, `full_context[:3500]` slices JSON mid-object (`:923`), non-swarm skips T4 docs (`:296`), swarm synth inherits `2048` output cap (`swarm_orchestrator.py:423`); Pass 2 (`concept_generate_prompt.py`): 0% cache hit (scope at line 2 of sys & user `:121,162`), `module_summaries[:40]` (`:221`), `32×1500c` slices (`:292,299`), workers double-load grounding (`workers/__init__.py:1827-1833`); Pass 3 (`concept_validate_swarm.py`): 5×50-line slices (`:430-435`), `num_predict=1500` starves always-reasoning models (`:581`); Pass 3.5 (`concept_editorial_curator.py`): `atlas[:6000]`, `segments[:6]×600c`, `content[:700]` (`:120-146`) |
| 14 | `finalize` | `audit` | Yes | `"audit"` (`large` → `small`) | Zero source; `max_items=5..20`, `atlas[:2000]`, `INVENTORY` `max_files=100` (`synthesizer.py:251-592`), `max_chars=15K` (`llm_client.py:134`); 5 different system prompts + bottom-placed `modules_formatted` = **0% cache reuse** across 5 parallel reports (`audit/prompts.py:9-158`) |
| 15 | `finalize` | `antibodies` | No | — (Rust) | Deterministic (`antibody_derivation.py`) |

*(Note: `STAGE_INPUT_FILES[INFERRED_EDGES]` at `stages.py:87` erroneously declares `trace_augmented.jsonl` even though Stage 2 runs before Stage 3; `orchestrator.py:2,362-364` docstring is stale; `headless_runner.py:373-385` runs an old 11-stage order missing Stages 12–15 and supports no `openai-compatible` URLs; `search_intent` has zero LLM call sites and runs regex in `core/intent.py`.)*

### Cross-Cutting Infrastructure Bugs to Fix in Phase 155A/B
1. **Transport (`llm_client.py`):**
   - `openai`/`openai-compatible` drops `num_predict` completely (`:1050-1054`), omits `{"type": "json_object"}` when `json_mode=True` and `response_schema=None` (`:1056`), omits `reasoning_effort`, `prompt_cache_key`, `finish_reason`, `cached_tokens`, `reasoning_tokens`, and streaming.
   - `is_available()` (`:1441-1446`) sends `/v1/v1/models` when `endpoint_url` already ends in `/v1`.
   - `_generate_claude_cli` (`:1510`) truncates the **input prompt** to `max_chars` (intended as an output guard).
   - `SwarmOrchestrator._dedup_chunk_union` (`swarm_orchestrator.py:1014-1049`) only preserves `concepts` and `questions`, silently dropping all synthesis keys for `group_reasoning`/`clustering`/`atlas` when `>200` workers trigger chunked synthesis.
2. **Capabilities & Config (`context_config.py`, `batch_profiles.py`, `routers/llm.py`, `useLLMConfig.ts`, `llmConfigHelpers.ts`):**
   - `stripModeFields` (`packages/ui/src/components/llm/llmConfigHelpers.ts:19-30`) strips `model_context_cache` from auto-save change detection so discovered windows are **never persisted** to `PUT /global/config` unless another field is edited.
   - `useLLMConfig.ts:195-221` discards `cloud_model_details` on `handleFetchCloudModels` and auto-fetches on mount before config hydration.
   - `routers/llm.py:1296-1335` discards `max_output_tokens`, `pricing`, `supported_parameters`, `rate_limits` from `/models`, breaks Anthropic (`/models` with `Bearer` and no `/v1`), skips Azure in `proxy_models`, and caps `proxy_test_model` at `max_tokens: 5` (`:1759` — fails or returns empty on reasoning models like Savant).
   - `batch_profiles.py:276` misclassifies local Ollama models `>200K` (e.g., 262K Qwen3.5) as `CLOUD_SMALL`; `_MODEL_REGISTRY` omits `"google"` and `swarm_models.json` omits `"google"` for `gemini-pro`.
   - `server.py:641-642` gives `frontier_archeology*` a `120s` timeout in structured mode (contradicting `_LONG_TIMEOUT_TASKS` 600s at `:735-739`).
   - `routers/archeology.py:101-108` checks numeric `context_window` when `routers/llm.py` writes `"context_window": "128k"` string and stores the int under `"context_tokens"`.
   - `cluster.py:build_clusters_structural` (`:865-1033`) accepts `max_cluster_abs` from Archeology and ignores it.
3. **Telemetry & Cost (`token_telemetry.py`, `audit_log.py`, `cost_estimation.py`, `budget_enforcement.py`):**
   - `token_usage` lacks `cached_tokens`, `reasoning_tokens`, `endpoint_id`, `cost_usd`; global `_fallback_ctx` (`:29,112-122`) races across concurrent projects; Archeology never binds telemetry context.
   - `audit_log.record_token_usage()` (`audit_log.py:302-326`) has **zero callers**, so `cost_estimation` and `budget_enforcement` always compute `0` tokens and `\$0.00`.

---

## 4. Native 250K → 1M → 4M Scaling Architecture for the Regular Pipeline

### 4.1 Core Principles
1. **One capability record `resolve_caps(endpoint_id, model)`:** Resolves `context_window`, `effective_context`, `max_output`, `is_local`, `reasoning` (`none | optional | always` + supported levels), `structured_output`, `price_{in,cached_in,out}` (with optional tiered pricing), and rate limits (`rpm`, `input_tpm`, `output_tpm`, `concurrent_requests`, `concurrent_input_tokens`) in strict order: model override → endpoint override → provider HTTP 400 limit → `/models` or `/api/show` listing → bundled catalog snapshot → `unknown` (never default `262,144`).
2. **One continuous budget formula `prompt_budget(caps, stage_output_tokens)`:**
   ```python
   window = caps.effective_context or caps.context_window
   output_reserve = max(stage_output_tokens, 16_000 if caps.reasoning == "always" else 0, int(0.05 * window))
   if caps.max_output is not None:
       output_reserve = min(caps.max_output, output_reserve)
   input_budget = min(int(0.85 * window), window - output_reserve - 13_000)
   ```
   Batched stages bound item counts separately by **both** packed input tokens (`<= input_budget`) **and** output tokens (`max_items = floor(0.8 * max_output / est_output_per_item)`). Unknown windows run safely at today's floor literals and prompt the user once in the dashboard.
3. **Two-dimensional scheduler gate + input-TPM pacer (`scheduler.py`):**
   - Extend `ComputeSlot` + `acquire_request(..., estimated_input_tokens=...)` to enforce `in_flight_requests < dynamic_capacity` **and** `in_flight_input_tokens + est <= max_concurrent_input_tokens` (when known/learned), plus a 60s sliding-window input-TPM pacer reconciled post-call from real `usage.prompt_tokens`.
4. **Cache-first prompt architecture + streaming leader-warm (`prefix_gate.py`):**
   - Multi-call stages place **100% identical system instructions + shared corpus bundle first**, and the per-worker question/scope/report instruction **last**.
   - Call #1 warms the prefix cache and releases workers 2..N on its **first streamed chunk** (when prefill completes and KV cache is live), passing `prompt_cache_key` / `x-session-id` (OpenAI-compat) or `cache_control: {"type": "ephemeral"}` (Anthropic).

### 4.2 Stage-by-Stage Capability Scaling (250K → 1M → 4M)

| Stage | 250K Native | 1M Native | 4M Native |
|---|---|---|---|
| **2. `inferred_edges`** | Token-packed batches bounded by input & output; priority targets beyond 100 | Shared cached prefix with full repo file + route + symbol + event catalog | Paired cross-boundary batches (callers + route handlers + event buses together) |
| **3. `catalogue`** | Full file source (drop 30+20 clip) & full symbols; joint file+symbol batching; fix doc schema & narrative `batch=1` | Cached repo tree prefix for grounded `related_files` | Package-grouped batches over cached repo tree (bounded by `max_output`) |
| **6. `enrichment`** | Full code files (drop 150-line cap & 200K skip) + all directional neighbors + Pass-1 symbol summaries + git churn | Co-enrich cohesive dependency clusters (package + 1-hop interfaces + docs) | Co-enrich whole subsystems with globally consistent `domain_tags` & `tech_debt` |
| **7. `group_reasoning`** | Larger real groups + full edges + full summaries (no 120K synth cap) | Actual source + boundary signatures (`source_bundle.py`) for real subsystems; single-call synth | Whole-repo source + full edge graph in 1 cached prefix → hidden DB/state/config coupling |
| **8. `clustering`** | Output-scaled batching; centrality-ranked members; prefix-first rules | 1–2 call global semantic decomposition & naming (replaces brittle tag splits) | Source-grounded module boundaries & verified behavioral contracts |
| **9. `deepening`** | Fix stale-20 loop & `cancel_token`; reflective Pass-3 with Pass-2 entry + Stage 7/8 context | Whole-module reconciliation (entire low-confidence module + neighbors + docs) | Cross-module contradiction & drift reconciliation over cached repo context |
| **11. `atlas`** | Remove local-VRAM cap for cloud; single-call Root + all Segments (~6.5K out) | Single-call Atlas grounded in top hub/entry-point source + configs + READMEs | Whole-repo source-grounded Atlas verifying runtime wiring & doc-vs-code drift |
| **13. `concepts`** | Full anchor files in Validate + output reserve; fix double grounding load & non-swarm T4 | Shared cached grounding prefix (all modules + full Atlas + hub bundles) + `prefix_gate` + `reflexion_verifier` | Pass 1 collapses 700+ calls → 1–4 subsystem/repo calls; Pass 2/3/3.5 share 1 cached repo prefix |
| **14. `audit`** | Deterministic `COMPONENT_INVENTORY.md`; 1 shared prefix + 5 specialist suffixes | Shared prefix adds all Tier-1 findings + source of top 30–80 hotspot/hub/security files | Whole-codebase semantic audit (security, concurrency, drift, contracts) over 1 cached repo bundle |
| **On-demand (`goalposts` / `custodian`)** | Full Atlas + modules + concepts + task files in `goalposts` & `execute_node` | Single-call Custodian verifying all 50 dead-code candidates against repo imports/configs | Autonomous whole-repo opportunity discovery (N+1s, duplicated rules, dead flags) |

### 4.3 Archeology Reuse Matrix

- **Promote to shared `src/prep/core/`:**
  1. `source_bundle.py` (from `archeology/bundle.py` + `prompts.py:source_bundle,edge_summary`) — full files + line numbers + signature-only `boundary_surface`.
  2. `prompt_budget.py` (evolving `archeology/estimator.py`) — `tokens_for_chars`, per-model `chars_per_token_from_run` calibration, fit check, dual input/output packing.
  3. Content-addressed JSONL checkpointing (`input_hash` + `subsystem_worker.py` pattern) for Seeder, Validate, Enrichment, Clustering.
  4. `reflexion_verifier.py` edge-graph verification inside `concept_validate_swarm.py`.
  5. `cluster.py:build_clusters_structural` with working `max_cluster_abs` + token-budget bin-packing for pre-enrichment subsystem partitioning.
  6. `_arm_locality_gate` (`archeology/build.py:138-161`) across `WorkerFactory`.
- **Keep exclusively in Archeology:** Explicit `ConsentRecord`, hard user-authorized `token_ceiling`, `ClusterDossier` reverse-engineering schema (state machines, wire protocols, workarounds, red-team unknowns), exhaustive `reflexion_audit.json`, reset-proof `ARCHEOLOGY_OUTPUTS` lifecycle, and L0–L3 `archeology_lod.py`.

---

## 5. Phased Execution Roadmap

1. **Leg 1 (Immediate prerequisite):** Author this Page 2 doc on `main`; complete Phase 153 Repair Round 2 (Blockers 1–4 + Minors 5–13) in `.claude/worktrees/p153-frontier-byok`; pass independent review; rebase onto `main`; verify full backend + UI + dashboard; fast-forward `main`; rebuild `src/prep/dashboard`.
2. **Phase 155A — Capabilities, SubQ Transport, 2D Scheduler & Telemetry (+ Benchmark Run 1):**
   - `resolve_caps`, `routers/llm.py` rich extraction + Anthropic/Azure/`subq-snap` fixes, `llmConfigHelpers.ts` persistence fix, `server.py` 600s timeout fix.
   - Streaming OpenAI-compat transport, `reasoning_effort` clamping (`low`/`high`/`max`), `finish_reason`, `prompt_cache_key`, HTTP 400 fallback, `cached_tokens` & `reasoning_tokens` telemetry + `audit_log` cost wiring.
   - 2D `scheduler.py` gate (`in_flight_input_tokens` + 60s input-TPM pacer).
3. **Phase 155B — Prompt Budget Engine & 250K–4M Stage Safety:**
   - `prompt_budget.py`, output-bounded batch packing, elimination of 200K plateau / 262K clamp / cloud VRAM throttle, fixes for all stage crashes (`augmenter`, `enrichment`, `inferred_edges`, `cluster`, `deepening`, `SwarmOrchestrator`, `concept_validate`). Property tests at 131K, 256K, 1M, 4M.
4. **Phase 155C — Source-Grounded Regular Pipeline & Shared-Prefix Caching (+ Benchmark Run 2):**
   - Promote `source_bundle.py`, JSONL checkpointing, `reflexion_verifier`, `prefix_gate.py`.
   - Flip multi-worker prompts to cache-first layout and enable 1M/4M source-grounded stages across the regular pipeline.
5. **Phase 155D — Model Roles Consolidation & Archeology Alignment:**
   - Unified `default` + optional `fast`/`code`/`deep` (window-checked `fallbacks[]`) + `frontier` config migration; wire Archeology onto shared `resolve_caps`, `prompt_budget`, and `source_bundle`.
