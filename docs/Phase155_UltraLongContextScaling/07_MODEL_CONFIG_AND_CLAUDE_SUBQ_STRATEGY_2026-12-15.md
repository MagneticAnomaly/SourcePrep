# Model config, Claude integration and SubQ swarm balance

Date: 2026-12-15, 20:16 EST
Follows: [`06_BENCHMARK_SETUP_AND_DEFERRED_2026-12-15.md`](06_BENCHMARK_SETUP_AND_DEFERRED_2026-12-15.md)
Reviewed: [`08_RUN_CAPTURE_AND_COMPARE_2026-12-15.md`](08_RUN_CAPTURE_AND_COMPARE_2026-12-15.md) lists what in this document was checked against the code and Anthropic's API reference. The claim in section 5 that Claude runs in `coordinator_model` with no code changes does not hold, and the coordinator cost in section 3 is about ten times the measured volume.

This document records the December 2026 model research, slot-by-slot cost math for adding a direct Anthropic API key alongside Ollama Cloud and Subquadratic, Anthropic prompt caching findings from the codebase, the small-slot comparison between `glm-5.3-flash:cloud` and Claude Haiku 5.5, and the output-bound swarm analysis comparing SubQ Savant against Claude Opus on 1M to 4M codebases.

Product design note: application code in SourcePrep stays model-number agnostic (relying on provider metadata, overrides and generic capability formulas rather than version-pinned logic). Specific model IDs and prices appear here only for benchmark planning, cost math and slot selection.

## 1. Pipeline token profile and cost drivers

From the Labor Ethics baseline in [`06_BENCHMARK_SETUP_AND_DEFERRED_2026-12-15.md`](06_BENCHMARK_SETUP_AND_DEFERRED_2026-12-15.md) (about 0.8M tokens of tracked text):

| Slot | Stages covered | Baseline input tokens | Baseline output tokens | Input:output ratio |
| :--- | :--- | ---: | ---: | ---: |
| `small` | `catalogue` (`search_intent`, `augmentation`) | 864,666 | 20,347 | ~42:1 |
| `code` | `inferred_edges` | 84,008 | 2,512 | ~33:1 |
| `large` + `coordinator` | `enrichment`, `group_reasoning`, `clustering`, `deepening`, `concepts`, `audit`, `atlas` | 8,225,813 | 157,959 | ~52:1 |

Inside the `large` total, `clustering` accounts for 3.6M input tokens, `audit` for 2.3M, `concepts` for 1.0M and `enrichment` for 893K.

Because the pipeline runs at roughly 50:1 input to output, bulk-slot spend is controlled almost entirely by input price, cache-read discount and context window size. Output price becomes material mainly when an always-on reasoning model spends large hidden reasoning budgets billed as output tokens. Low-volume planning and merge calls (`coordinator`) consume only a small fraction of total tokens, so output judgment quality outweighs per-token price there.

## 2. December 2026 model survey

Pricing and context figures below come from live provider documentation, the synced OpenRouter catalog in `~/.local/share/sourceprep/ui_config.json`, and December 2026 coding benchmarks (DeepSWE, Terminal-Bench, AA-LCR). Direct Anthropic API is the target path for Claude models; OpenRouter is reserved for non-Claude models.

### Anthropic direct API lineup

All current Claude models have a 1,000,000-token context window and 128,000-token max output. Pricing on Sonnet, Opus and Fable is flat across the full 1M window (no long-context surcharge). Haiku 5.5 has a 5x pricing step above 100,000 input tokens.

| Model (direct API ID) | Input / output per 1M | Cache read per 1M | Positioning |
| :--- | :--- | :--- | :--- |
| Claude Haiku 5.5 (`claude-haiku-5-5`) | $0.10 / $0.50 (<=100K); $0.50 / $2.50 (>100K) | $0.01 / $0.05 | Fast extraction and coding subagent tier; beats `glm-5.3-flash` on coding benchmarks, with a 100K pricing cliff |
| Claude Sonnet 5.5 (`claude-sonnet-5-5`) | $2.00 / $10.00 | $0.10 | Production coding and synthesis balance (~71.0% DeepSWE, 70.6% Terminal-Bench 4.0) |
| Claude Opus 5.5 (`claude-opus-5-5`) | $4.00 / $20.00 | $0.20 | Highest solve rate and architectural synthesis quality |
| Claude Fable 5.2 (`claude-fable-5-2`) | $8.00 / $40.00 | $0.20 | High-cost reasoning tier; unnecessary for routine indexing |

### Subquadratic (`api.subq.ai`)

`subq-savant-1.4` provides a 4,194,304-token context window (catalog `max_output` capped at 65,536 tokens) at $0.10 input, $0.01 cached input and $0.50 output per 1M tokens. Published org defaults are 10 concurrent requests, 5M concurrent input tokens, 250 RPM, 5M input TPM and 500K output TPM.

On benchmarks, Savant 1.4 scores 84.5% on AA-LCR (cross-document dependency reasoning) and 66.4% on DeepSWE. Operational constraints relevant to slot selection:

* Reasoning is always on (`reasoning_effort: "none"` returns HTTP 400) and reasoning traces are hidden.
* Time to first token scales with prompt size (about 10s at 1M tokens and 45s at 4M).
* `small` and `code` slots enforce a 120s HTTP timeout (`src/prep/server.py:646`), making Savant unsuitable for those slots.
* Developer feedback flags occasional partial spec completion and hidden reasoning budget exhaustion on tight `max_tokens`, while rating whole-repository comprehension highly.

### Flat-rate upgrades already on Default Ollama (`:cloud`)

Three newer 1M-context models are already listed on the local `Default Ollama` endpoint in `~/.local/share/sourceprep/ui_config.json` and carry zero marginal token cost on the Ollama Cloud plan (subject to Ollama Cloud's 16K output cap and fixed-plan concurrency):

* `deepseek-v4.1-flash:cloud` (1M ctx): December 2026 release with strong coding and structured output scores (~72% to 73% on internal coding suites). Stronger drop-in candidate for `small` than `glm-5.3-flash:cloud`.
* `kimi-k3.1-pro:cloud` (1M ctx): 3T-class sparse MoE (~67.5% DeepSWE, 88.3% Terminal-Bench 2.1, ~93.5% GPQA Diamond). Large context and capability jump over the current `kimi-k2.7-code:cloud` (262K ctx).
* `glm-5.3:cloud` (1M ctx): full non-flash GLM-5.3 (~66.9% DeepSWE, SOTA open-weight on Terminal-Bench 3.0). Stronger candidate for `code` or `coordinator` on flat-rate testing than `glm-5.3-flash:cloud`.

### Notable non-Claude pay-per-token models (OpenRouter / direct)

| Model | Context | Input / output (cache read) per 1M | Fit in SourcePrep |
| :--- | ---: | :--- | :--- |
| `qwen/qwen4-35b-a3b` | 1.05M | $0.024 / $0.144 ($0.0012) | Ultra-cheap smoke and regression testing |
| `z-ai/glm-5.3-flash` | 1.05M | $0.074 / $0.24 ($0.02) | Fast low-cost `small` slot on adaptive concurrency |
| `z-ai/glm-5.3` | 1.05M | $0.07 / $1.40 ($0.069) | High input-heavy value (~$0.80 per 0.8M repo on `large`); strong `code` or `coordinator` |
| `deepseek/deepseek-v4.1-flash-1214` | 1.05M | $0.15 / $0.60 ($0.003) | Fast `small`/`code` or lean `large` with 98% cache-read discount |
| `openai/gpt-6-luna` | 1.05M | $0.10 / $0.50 ($0.01) | Budget 1M model without Haiku's 100K pricing cliff |
| `moonshotai/kimi-k3.1-pro` | 1.05M | $0.21 / $8.10 ($0.18) | Cheap input offsets high output at 50:1 (~$3.00 on `large`, ~$0.30 on `coordinator` only) |
| `google/gemini-3.6-flash` / `3.7-flash` | 1.05M | $0.75 / $3.75 ($0.075) | High throughput over 1M context for `coordinator` or fast `large` |
| `openai/gpt-6.1-terra` | 1.05M | $1.00 / $5.00 ($0.05) | Mid-tier `coordinator` or `code` at half Sonnet 5.5's price |
| `x-ai/grok-4.20` | 2.00M | $1.25 / $2.50 ($0.20) | Only commercial >1M alternative to Savant, at roughly 12x Savant's input price |
| `openai/gpt-6.1-sol` / `6.2-sol` | 1.05M | $2.00 / $10.00 ($0.10) | Direct parity alternative to Claude Sonnet 5.5 |

## 3. Slot-by-slot placement for Claude

Using the Labor Ethics token counts (uncached worst case) shows where Anthropic credits pay off and where they burn quickly during testing:

| Slot | Model option | Est. cost per ~0.8M repo | Assessment |
| :--- | :--- | :--- | :--- |
| `coordinator_model` (`inherit_from_large: false`) | Sonnet 5.5 / Opus 5.5 | ~$1 to $2 (Sonnet); ~$2 to $4 (Opus) | Best primary Claude slot. Runs only swarm planning and merge calls across `group_reasoning`, `clustering`, `atlas` and `concepts`. High effect on architectural output at low token volume. |
| `code_model` (`inferred_edges`) | Sonnet 5.5 / Haiku 5.5 | ~$0.19 (Sonnet); ~$0.01 (Haiku) | Lowest-cost always-on Claude slot because `inferred_edges` sent only 84K in / 2.5K out. |
| `frontier_archeology` / `frontier_archeology_coordinator` | Sonnet 5.5 / Opus 5.5 | Opt-in only ($0 on regular runs) | Defined at `src/prep/server.py:562-563`. Never triggered by standard pipeline builds or UAT loops, so safe to leave configured full-time. |
| `large_model` (all 6 deep stages) | Sonnet 5.5 / Opus 5.5 | ~$18 (Sonnet); ~$36 (Opus) | Too expensive for routine dev/test runs, and scales poorly on 2M to 6M repos. If Claude is wanted on only 1 or 2 user-facing synthesis stages (such as `atlas` or `concepts`), use `assignment_mode: "mapped"` (`src/prep/server.py:760-837`). |
| Blind evaluation judge | Opus 5.5 | Pennies per sample | Fits item 4 of the Phase 155e comparison plan in `06` (a third model outside both the DeepSeek and Savant runs). |

## 4. Small slot: `glm-5.3-flash:cloud` vs Claude Haiku 5.5 at 100K

Keep `glm-5.3-flash:cloud` (or test `deepseek-v4.1-flash:cloud` on Ollama Cloud) rather than replacing it with Haiku 5.5 capped at 100K.

Benchmarks put Claude Haiku 5.5 ahead of `glm-5.3-flash` on general intelligence, coding accuracy and output speed (while full `glm-5.3` beats Haiku). However, `src/prep/core/augmenter.py:1810-1920` applies explicit window thresholds during `catalogue`:

* Batch size is output-bounded (`output_bounded_max_items` at `augmenter.py:1812-1818`), capping calls to 32 files on Ollama Cloud's 16K output limit or up to 100 files on 64K to 128K output APIs. `catalogue` therefore does not fill a full 1M-token prompt.
* Below 200K context (`large_win = False` at `augmenter.py:1900`), `augmenter.py` falls back to reading only the first 30 lines and last 20 lines of each file (`head_lines = 30`, `tail = 20`) and truncates symbol lists to 500 characters.
* Below 250K context (`augmenter.py:1868`), `augmenter.py` omits `shared_tree_prefix` (the repository file tree) and falls back to smaller static batch sizes.
* At 1M context (`glm-5.3-flash:cloud` or `deepseek-v4.1-flash:cloud`), `augmenter.py` reads up to 4,000 lines per file (effectively full files), preserves 2,000 characters of symbol names, and injects up to 64K characters of shared repository file tree.

Capping Haiku 5.5 at 100K to stay below its 5x pricing cliff strips away full-file reading and the repository file tree while spending paid API credits on a stage that costs $0 marginal on Ollama Cloud. `small` does not need 1M tokens per prompt, but it benefits substantially from a window of at least 250K to 1M so `augmenter.py` stays in full-file mode.

## 5. Anthropic direct integration and prompt caching findings

### Using Claude for `coordinator_model` right now

No code changes are required to run Claude in `coordinator_model`:

* `coordinator_model` is already configured with `inherit_from_large: false`, isolating it from `large_model`.
* `SwarmOrchestrator` makes only a handful of planning and synthesis calls per swarm stage with distinct inputs, so prompt caching does not affect coordinator spend.
* `src/prep/data/swarm_models.json:17-34` matches any Anthropic model containing `sonnet` or `opus` for swarm coordination (`tier: "both"` / `"coordinator"`).
* `src/prep/core/llm_client.py:1790` reads `anthropic-ratelimit-requests-remaining` for adaptive concurrency pacing, and `src/prep/core/swarm_orchestrator.py:374-380` forces `think=False` on coordinator and synthesis calls so structured JSON returns quickly.

Two setup details when adding the Anthropic endpoint:

1. Save the endpoint URL as `https://api.anthropic.com` without a trailing `/v1`. `llm_client.py:1781` constructs `f"{self.endpoint_url}/v1/messages"` directly (while `/models` probing uses `_normalize_openai_v1_base`).
2. Set the endpoint's context window override (at least 250,000, up to 1,000,000) so `group_reasoning.py:905-906` uses the richer 1,500/2,000-character synthesis views (`coord_win >= 250_000`) instead of falling back to the 24K unknown-window floor. Because `llm_client.py` calls raw non-streaming `POST /v1/messages` (bypassing the official Anthropic SDK's client-side 10-minute streaming check) and `prompt_budget.py:82` reserves `0.05 * window` as `max_tokens` (50,000 at 1M, or 12,500 to 20,000 at 250K to 400K), verify the daemon log on the first run to confirm the server accepts the computed `max_tokens` without requesting streaming.

### Why Anthropic prompt caching currently misses on batched stages

In `src/prep/core/llm_client.py:1764-1773`, `cache_control: {"type": "ephemeral"}` is attached only to `payload["system"]` when `prompt_cache_key` is set. Inspecting the actual pipeline prompts shows why this yields zero cache hits on Anthropic today:

* Anthropic silently ignores any cached block below its minimum threshold (1,024 tokens on Sonnet/Opus, 2,048 tokens on Haiku). Every batched `system` prompt in SourcePrep is 57 to 328 tokens (`BATCHED_FILE_SYSTEM` ~59 tokens, `MODULE_SYNTHESIS_SYSTEM` ~57 tokens, `BATCHED_EPISTEMIC_CODE_SYSTEM` ~88 tokens, `BATCHED_INFERRED_EDGES_SYSTEM` ~328 tokens).
* The large shared prefixes warmed by `PrefixCacheGate` (`shared_tree_prefix` in `augmenter.py`, `known_text` in `inferred_edges.py`, `shared_prefix` in `concept_seeder.py`, `concept_generate_swarm.py`, `concept_validate_swarm.py`, `cluster.py`, `audit/synthesizer.py`, `atlas/generator.py`, `epistemic_enrichment.py`) are concatenated into the single `user` `prompt` string before `call_llm_with_cache` is called.
* Anthropic's prompt caching (both explicit and top-level automatic caching) matches prefixes strictly at content-block boundaries. Adding `cache_control` only to the combined `messages[0]` block in `llm_client.py` would fail: batch 1 would cache `shared_prefix + batch_1` (paying the +25% cache write surcharge) and batch 2 (`shared_prefix + batch_2`) would miss because no block boundary separates the shared prefix from the batch items.

### Plan if Claude is later placed on batched fan-out slots

Fixing Anthropic caching cleanly is a ~10-file plumbing change (not a 5-line client edit), deferred until Claude is wanted on batched stages:

1. Add an optional `cacheable_prefix: Optional[str] = None` parameter to `call_llm_with_cache` (`src/prep/core/prefix_gate.py:43`) and `LLMClient.generate` (`src/prep/core/llm_client.py:876`).
2. In `llm_client.py`'s Anthropic branch, send `system` as plain text and structure `messages[0]["content"]` as two text blocks when `cacheable_prefix` is present, attaching `cache_control: {"type": "ephemeral"}` to block 1 only when `len(cacheable_prefix) >= 4000` (roughly 1,000+ tokens). On non-Anthropic providers (OpenAI, SubQ, DeepSeek, Ollama, Google), prepend `cacheable_prefix` to `prompt` as before.
3. Pass the already-built `shared_prefix` / `known_text` / `shared_tree_prefix` variable through `call_llm_with_cache` at the ~9 batched call sites instead of concatenating it into `prompt` upstream.
4. Optionally add SSE streaming to `llm_client.py`'s Anthropic branch so `PrefixCacheGate`'s `on_first_chunk` fires as soon as prefill finishes (rather than waiting for full response completion) and large `max_tokens` requests never hit streaming guardrails.

## 6. Swarm on a 3M-token codebase and the 4 Opus vs 4 SubQ crossover

### Why a 4M model still needs multiple calls and swarm

Even when an entire 3M-token codebase (such as DebateHaus at ~2.8M tokens) fits in a single `subq-savant-1.4` input pass, output capacity and per-item focus force multiple calls:

* Read-vs-write asymmetry (~64:1): Savant reads 4.19M tokens, but its catalog `max_output` is 65,536 tokens. Because reasoning is always on, `prompt_budget.py:158-163` reserves 16,000 tokens for reasoning before sizing batches, leaving roughly 39K to 49K usable visible tokens per call.
* Per-entity stages (`catalogue`, `enrichment`, `deepening`, `clustering`, `concept_seeder`, `concept_validate`) emit roughly 350 to 600 tokens of structured JSON per file or cluster, bounding each call to roughly 40 to 100 items (`cluster.py:2073-2075`). Labor Ethics (0.8M tokens) already produced 65 clusters; a 3M codebase produces far more.
* Stages with small outputs and large inputs (`atlas`, `group_reasoning` synthesis, `audit` reports, `concept_generate`) no longer need lossy input chunking. In the current code (`group_reasoning.py:1230`, `cluster.py:2438`, `atlas/generator.py:686`), swarm still fires whenever `len(items) >= 3` and `swarm_tier.can_coordinate` is true, which preserves per-subsystem depth and output headroom while letting each worker see full context.
* SubQ concurrent-input physics: the 5M concurrent input token cap allows only 1 call in flight at 3M tokens per prompt (`3M * 2 > 5M`), at 1 to 2 calls per minute under the 5M input TPM limit. Sharing a 2M to 3M prefix works well for 4 to 12 calls (such as Concept Generate or Audit's 5 reports); high fan-out stages (40+ calls) still benefit from scoped worker prompts (~500K or less) so all 10 concurrent slots stay busy.

### Cost and visibility crossover: 4 Opus calls vs 4 SubQ calls

The crossover sits at roughly 500K to 800K tokens of input (whether the context fits cleanly in a 1M window in one pass).

| Scenario (4 calls) | SubQ Savant 1.4 | Claude Sonnet 5.5 | Claude Opus 5.5 | Winner and reason |
| :--- | :--- | :--- | :--- | :--- |
| Raw 3M codebase (split 4 x 750K on 1M models vs 4 x 3M shared prefix on Savant, ~30K visible out) | ~$0.45 cached (~$1.26 uncached); every call sees 100% of repo | ~$6.30 uncached (0% cache reuse across distinct chunks); each call sees 25% of repo | ~$12.60 uncached (0% cache reuse); each call sees 25% of repo | SubQ Savant: 10x to 25x cheaper and 4x better global visibility |
| Distilled / post-extraction context (4 x 200K input, ~32K out — covers a 3M repo after worker stages) | ~$0.12 | ~$1.92 uncached (~$0.90 cached) | ~$3.84 uncached (~$1.76 cached) | Claude Sonnet/Opus: 100% visibility of the distilled graph in 1 pass, where judgment, prioritization and synthesis prose justify $2 to $4 |
| Small-to-medium repo (<500K raw tokens) one-off reference build | ~$0.15 to $0.25 | ~$2 to $4 | ~$4 to $8 | Claude Opus when maximum quality outweighs single-digit dollar spend |

This yields the "wide reader + frontier editor" split for 1M to 4M repos: SubQ Savant in `large_model` performs exhaustive raw-code recall and grounding across millions of tokens cheaply, and Claude Sonnet 5.5 or Opus 5.5 in `coordinator_model` plans and merges the compressed 100K to 400K summaries into final modules, Atlas and concepts.

## 7. Candidate configuration setups

| Setup | `small` | `code` | `large` | `coordinator` | `frontier_archeology` | Est. cost per ~0.8M repo |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1. Dev and pipeline testing (no paid API burn) | `deepseek-v4.1-flash:cloud` or `glm-5.3-flash:cloud` | `kimi-k3.1-pro:cloud` or `glm-5.3:cloud` | `deepseek-v4-pro:cloud` or `kimi-k3.1-pro:cloud` | `glm-5.3:cloud` | Unset or Claude (opt-in only) | $0 marginal (Ollama Cloud flat plan) |
| 2. SubQ 4M + surgical Claude (target production) | `glm-5.3-flash:cloud` or `deepseek-v4.1-flash:cloud` | `claude-sonnet-5-5` or `glm-5.3` | `subq-savant-1.4` | `claude-sonnet-5-5` | `claude-opus-5-5` | ~$2 to $3 |
| 3. Lean pay-per-token (adaptive concurrency) | `qwen/qwen4-35b-a3b` or `z-ai/glm-5.3-flash` | `z-ai/glm-5.3` | `subq-savant-1.4` or `deepseek/deepseek-v4.1-flash-1214` | `z-ai/glm-5.3` or `openai/gpt-6.1-terra` | `claude-sonnet-5-5` | ~$0.60 to $1.20 |
| 4. Reference / high-spec build | `deepseek-v4.1-flash:cloud` | `claude-sonnet-5-5` | `subq-savant-1.4` (optional mapped `atlas`/`concepts` on Sonnet 5.5) | `claude-opus-5-5` | `claude-opus-5-5` | ~$5 to $8 |

## 8. Next steps and deferred work

1. Run the planned Labor Ethics benchmark on `subq-savant-1.4` (`large_model` only) from `06` to establish the clean Savant vs DeepSeek baseline.
2. Add the direct Anthropic endpoint (`https://api.anthropic.com`), assign Claude Sonnet 5.5 (or Opus 5.5) to `coordinator_model` (`inherit_from_large: false`) alongside `subq-savant-1.4` on `large_model`, check daemon logs for `max_tokens` acceptance, and measure the synthesis quality delta and cost on Labor Ethics and a 2M to 3M repo (DebateHaus).
3. Use Claude Opus 5.5 as the third-party blind judge for the 20-file, concept and audit pairwise read in `06`.
4. Keep dev/regression runs on Setup 1 (Ollama Cloud) or Setup 3 so testing does not consume Anthropic credits; consider adding named Test vs Production model presets in settings so switching back does not risk leaving a paid frontier model active on a bulk slot.
5. Keep the `cacheable_prefix` and Anthropic SSE streaming changes in Section 5 deferred until Claude is actually assigned to a batched fan-out slot.
