# Phase 155: context scaling to 1M-4M windows and model-handling consolidation

Date: 2026-12-11
Status: Draft, revision 2. Replaces revision 1 of this file, written earlier the same day. Updated 2026-12-14 with the branch state (sections 4.5 and 11) and the survey findings left out of the first pass (section 8).
Scope: connecting Subquadratic (`subq.ai`), making the regular 15-stage pipeline scale its prompts with the assigned model's context window, and reducing the number of places that hold model knowledge.

Revision 2 follows a review of revision 1 against the code and against seven open-source agent harnesses in `/Volumes/Thunderbolt/AI/OSS/_harnesses`. Line numbers refer to the main checkout's working tree on 2026-12-11, committed as `daefcd7e`. That commit holds the unrepaired Phase 153 draft and the concepts overhaul, and has been on local `main` since 2026-12-14 (section 4.5). The numbers will drift when `feat/p153-frontier-byok` merges.

---

## 1. Decisions proposed

1. Scale the regular pipeline. Archeology stays a separate opt-in pass. Unchanged from revision 1.
2. Replace revision 1's Phase 1 (more rows in existing tables) and Phase 2 (a four-tier budget table) with two resolvers: one for model capabilities, one for prompt budget. Both are formulas over resolved values. Neither adds a table keyed on model names.
3. Derive each stage's call count from corpus size and input budget. A 4M-token model then needs no separate mode.
4. Benchmark twice. Run 1, after the compatibility work, measures Savant on the prompts the pipeline builds on 2026-12-11. Run 2, after the budget work, measures what the larger window adds.
5. Simplify model slots as a later step with its own config migration.

---

## 2. Subquadratic API reference

Carried over from revision 1. These values were not checked against Subquadratic's documentation during the review.

Subquadratic exposes an OpenAI-compatible API at `https://api.subq.ai/v1` with `Authorization: Bearer <key>` authentication.

| Model ID | Alias | Context window | Pricing (per 1M tokens) | Default org rate limits | Usable in SourcePrep |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `subq-savant-1.4` | `subq-savant-latest` | 4,194,304 | $0.10 in / $0.01 cached / $0.50 out | 250 RPM, 5M input TPM, 500K output TPM, 10 concurrent | Yes (`/v1/chat/completions`) |
| `subq-snap-1.3` | `subq-snap-latest` | 384,000 | $0.04 in / $0.00 out | 1,200 RPM, 6M TPM, 100 concurrent | No (proprietary `/v1/systemone` API) |

Behaviour of `subq-savant-1.4` that affects the pipeline:

* Time to first token grows with prompt size: about 10 seconds at 1M tokens and 45 seconds at 4M.
* Reasoning cannot be disabled. `reasoning_effort: "none"` returns HTTP 400 (`unsupported_value`). Supported levels start at `"low"`.
* `max_tokens` caps reasoning and answer tokens together. A small value can return HTTP 200 with `content: null` and `finish_reason: "length"`. Subquadratic recommends omitting `max_tokens` or setting it above 16,000.
* No embedding model.

Two facts are unverified and both change the design in section 5.4:

* Whether cached input tokens count against the 5M input TPM limit.
* Whether `/v1/models` returns a context-window field. The live config has no window recorded for any `subq` model (section 3).

---

## 3. Live configuration on 2026-12-11

Read from `GET /global/config` on the local daemon. `assignment_mode` is `structured`.

| Slot | Endpoint | Model | Window in `model_context_cache` |
| :--- | :--- | :--- | :--- |
| `embedding` | `default_ollama` (`source: "endpoint"`) | `nomic-embed-text` | 2,048 |
| `small_model` | `default_ollama` | `glm-5.3-flash:cloud` | 1,048,576 |
| `code_model` | `default_ollama` | `kimi-k2.7-code:cloud` | 262,144 |
| `large_model` | `default_ollama` | `deepseek-v4-pro:cloud` | 1,048,576 |
| `coordinator_model` | `default_ollama` | `glm-5.3-flash:cloud` (`inherit_from_large: false`) | 1,048,576 |
| `frontier_archeology_model` | unset | unset | none |

| Endpoint | Provider | `cloud_concurrency` |
| :--- | :--- | :--- |
| Default Ollama (`localhost:11434`) | `ollama` | 10 |
| OpenRouter | `openai-compatible` | 1 |
| Subquadratic (`api.subq.ai`) | `openai-compatible` | 20 |

`model_context_cache` holds 709 entries, most of them from OpenRouter's model list. None has `subq` or `savant` in its key, and the largest value is 2,000,000. The pipeline therefore treats Savant's window as unknown.

Two settings to change before any benchmark, both from revision 1:

* Set `embedding.source` to the built-in ONNX embedder (`"huggingface"`, `nomic-embed-text-v1.5`). Capture the baseline after this change, because switching the embedder re-embeds the corpus.
* Re-save the Subquadratic endpoint as auto (`cloud_concurrency: 0`, `plan_tier: "auto"`). The saved value of 20 is twice Savant's 10-concurrent org limit.

---

## 4. Findings from the code review

### 4.1 Corrections to revision 1

| Revision 1 said | Finding |
| :--- | :--- |
| Inferred edges truncates each file to 4,000 characters. | Stale since commit `abad5969`. `MAX_SOURCE_CHARS` is the floor. The budget is 60% of the window at 4 characters per token (`src/prep/core/inferred_edges.py:145-154`, `:201`). With an unknown window the floor applies, which is Savant's case. `MAX_KNOWN_FILES = 100` still holds (`:203`). |
| Register `subq-savant`, `glm-5.3` and `deepseek-v4` in the batch-profile regex table. | Wrong remedy. `resolve_profile` prefers the context window over the regex table (`src/prep/core/batch_profiles.py:453`). Savant reaches the regex catch-all and gets `COMPACT` only because its window is unknown. Ollama `:cloud` models get `CLOUD_SMALL` (3 to 8 items per call) whatever their window, on the strength of a 16K output limit recorded in 2025-Q4 (`:282`, `:126`). |
| Add `concepts`, `group_reasoning` and `advisor` to `_LONG_TIMEOUT_TASKS`. | That set is read only in mapped mode (`src/prep/server.py:820`). In structured mode the timeout follows the slot: 600 seconds for large and coordinator, 120 seconds for small and code (`:641-642`). The three stages already get 600 seconds. |
| The coordinator inherits Savant for about two calls per swarm. | The coordinator is never called. `src/prep/data/swarm_models.json` matches models by substring: `kimi`, `sonnet`, `opus`, `gpt-5`, `gemini`, `grok`. `deepseek-v4-pro:cloud`, `glm-5.3-flash:cloud` and `subq-savant-latest` all resolve to `unsuitable`, so group reasoning, clustering, atlas and the concept seeder take the non-swarm path (`src/prep/core/group_reasoning.py:1105-1119`, `src/prep/services/pipeline/scheduler.py:66-90`). |
| Question 5: should `_is_cloud_endpoint()` check the URL hostname? | `src/prep/services/pipeline/scheduler.py:95-112` already does. `src/prep/core/llm_client.py:54` is a second function with the same name that checks only the provider name. |
| Concept synthesis truncates the Atlas summary to 3,000 characters. | True at `HEAD`. The uncommitted working tree has 12,000 (`src/prep/core/concept_synthesizer.py:474`). |
| `_is_cloud_endpoint()` returning `False` for Subquadratic changes pipeline behaviour. | The `llm_client.py` version sets swarm timeouts and wall-time budgets in four callers (`group_reasoning.py:588`, `cluster.py:1602`, `atlas/generator.py:1148`, `concept_seeder.py:642`). With swarm off for these models it has no effect on Run 1. |

### 4.2 Gaps revision 1 did not list

* The window-scaled inferred-edges budget is per file. The batched path applies it to every file in a batch of up to 50 (`src/prep/core/inferred_edges.py:328-344`), so one prompt can exceed the window.
* `finish_reason` is never read. `choice.get("message", {}).get("content", "")` returns `None` for a JSON `null` (`src/prep/core/llm_client.py:1100`), so a Savant reply truncated by reasoning surfaces as a JSON parse failure.
* No `reasoning_effort` is sent on the OpenAI-compatible path. Savant runs at the API default on every stage.
* OpenAI-compatible requests are non-streaming with one read timeout (`src/prep/core/llm_client.py:1081-1085`). A multi-million-token Savant call has to finish reasoning and output inside 600 seconds.
* `compute_num_ctx` clamps Ollama's `num_ctx` to 262,144 for every model outside its Qwen table (`src/prep/core/context_config.py:236`). Revision 1 listed this in its audit and left it out of its fixes. It has no effect while prompts stay under 262,144 tokens and starts truncating on the Ollama path once the caps in 4.3 are lifted. Whether Ollama applies `num_ctx` to `:cloud` models is unverified.
* Concept Generate fan-out depends on the provider name: 12 workers for `openai`, `anthropic` and `openai-compatible` when the repo has at least 120 rationale rows, 3 workers otherwise (`src/prep/services/pipeline/workers/__init__.py:1783-1791`). On a repo with 120 or more rationale rows, moving the large slot from Ollama to Subquadratic changes the worker count from 3 to 12. `feat/p153-frontier-byok` keys the rule on the endpoint's capacity model instead (4.5), and the difference between the two runs remains.
* `src/prep/core/cost_estimation.py:20-84` has no price for GLM, DeepSeek, Kimi, GPT-5 or Subquadratic models. Cost estimates return nothing for every model in section 3.
* The window cache is keyed by bare model name and written only by the dashboard when it fetches a model list (`src/prep/dashboard/src/hooks/useLLMConfig.ts:78-89`). A slot that names an alias such as `subq-savant-latest` misses a cache entry stored under `subq-savant-1.4`. The regular pipeline does not read the per-endpoint window that Archeology's pre-flight stores (`src/prep/api/routers/archeology.py:428`).
* `resolve_profile` accepts a user override, and no caller passes one (`src/prep/services/pipeline/workers/__init__.py:643`, `src/prep/services/headless_runner.py:184`). No setting pins the batch profile for a benchmark. The headless runner also omits the window, so it always takes the regex path.

### 4.3 Caps from revision 1 that still hold

| Subsystem | Cap | Code reference |
| :--- | :--- | :--- |
| Atlas module list | 50 to 150 modules chosen from local memory, applied to cloud models too | `src/prep/core/context_config.py:240-267`, `src/prep/core/atlas/generator.py:193-199` |
| Static context registry | Unknown models default to 262,144 | `src/prep/core/context_config.py:66-75`, `:236` |
| Inferred edges | 100 known files per prompt | `src/prep/core/inferred_edges.py:203` |
| Epistemic enrichment | A file whose prompt exceeds 200,000 characters is skipped and gets no enrichment; section and reference lists are cut at 10 to 20 items | `src/prep/core/epistemic_enrichment.py:761-768`, `:660-665`, `:1092-1097` |
| Concept synthesis | Source slices of 45 lines and 2,200 characters per file | `src/prep/core/concept_synthesizer.py:360`, `:524` |
| Concept validation | 6 files, 50 lines and 2,000 characters each, 1,200 characters of doc text | `src/prep/core/concept_validate_swarm.py:148-151`, `:425-431` |
| Context-window detection | Live probe is Ollama-only | `src/prep/api/routers/llm.py:268` |

Across `src/prep/core` and `src/prep/services` there are 133 literal slice caps of three or more digits and 58 named `MAX`, `CAP`, `LIMIT` or `BUDGET` constants. Token counts are estimated as `len(text) // 4` in 24 places.

### 4.4 Where model knowledge lives

Context window, five sources:

* `MAX_CONTEXT` in `src/prep/core/context_config.py:66`, eight Qwen entries.
* `llm_config.model_context_cache`, keyed by model name (`src/prep/services/config_manager.py:371`).
* `saved_endpoints[].models[].context_window` and `saved_endpoints[].context_window`, read by Archeology (`src/prep/api/routers/archeology.py:88`).
* `_query_context_window`, an Ollama `/api/show` probe (`src/prep/api/routers/llm.py:268`).
* `GEMINI_ATTENTION_QUALITY_CEILING_TOKENS` and `GEMINI_HARD_CONTEXT_TOKENS` (`src/prep/core/swarm_optimizer.py:30-34`).

Local or cloud, seven predicates. Each cell is that predicate's answer for an `openai-compatible` endpoint at the given host, or for provider `azure-openai`:

| Predicate | Savant (`api.subq.ai`) | vLLM on `127.0.0.1` | Azure OpenAI |
| :--- | :--- | :--- | :--- |
| `llm_client._is_cloud_endpoint` (`src/prep/core/llm_client.py:54`) | not cloud | not cloud | not cloud |
| `scheduler._is_cloud_endpoint` (`src/prep/services/pipeline/scheduler.py:95`) | cloud | not cloud | cloud |
| `model_awareness.is_cloud_provider` (`src/prep/core/model_awareness.py:33`) | cloud | cloud | not cloud |
| `batch_profiles._LOCAL_PROVIDERS` and `is_cloud_model_via_ollama` (`src/prep/core/batch_profiles.py:233`, `:248`) | not local | not local | not local |
| `cost_estimation.LOCAL_PROVIDERS` (`src/prep/core/cost_estimation.py:86`) | not local | not local | not local |
| `model_locality.is_local_model_target` (`src/prep/core/model_locality.py:70`) | not local | not local | not local |
| `orchestrator._is_cloud_node` (`src/prep/services/pipeline/orchestrator.py:2791`) | from the node id prefix `cloud:` | same | same |

Model-name tables, eight:

* `_MODEL_REGISTRY`, 39 regex rows, and `_OLLAMA_CLOUD_PATTERNS` (`src/prep/core/batch_profiles.py:166`, `:238`).
* `MODEL_PRICING` and `_PRICING_PREFIXES` (`src/prep/core/cost_estimation.py:20`, `:58`).
* `MODEL_SIZES_GB`, `KV_CACHE_MB_PER_1K` and `MAX_CONTEXT` (`src/prep/core/context_config.py:41-75`).
* `src/prep/data/swarm_models.json`, last reviewed 2026-04-07.
* `KIMI_MAX_BATCH` and the Gemini constants (`src/prep/core/swarm_optimizer.py:21-34`).
* `OLLAMA_CLOUD_CANDIDATES` (`src/prep/core/ollama_cloud_catalog.py`).
* `src/prep/data/concurrency_limits.json`.
* `_DEFAULT_LIGHT_MODEL` (`src/prep/services/pipeline/endpoint_probe.py:57`).

### 4.5 What the Phase 153 branch changes

The tree reviewed here holds the Phase 153 draft, the same content as commit `cb6a353e`, with the concepts overhaul built on it. `feat/p153-frontier-byok` repairs that draft. It is not merged, and `docs/Phase153_SwarmConcurrencyRealism/03_HANDOFF_2026-12-09_finish-and-merge.md` lists what is open. Checked against the branch tip `88c4b9d9` on 2026-12-11:

* It adds `src/prep/services/pipeline/provider_profile.py`. `resolve_provider_profile(endpoint)` answers cloud or local and a capacity model (`fixed_plan`, `adaptive` or `local`) from `concurrency_limits.json`, and `is_local_host` decides by URL host. The scheduler calls it, and the module-level `_is_cloud_endpoint` in `scheduler.py` is gone. `llm_client._is_cloud_endpoint` remains.
* Concept Generate fan-out comes from `_concepts_fanout`: one worker per category on an `adaptive` endpoint, three elsewhere, with no rationale-row condition. An Ollama endpoint is never `adaptive`, and an OpenAI-compatible host the table does not list is. The baseline still runs three workers and Savant one per category.
* `finish_reason` and `reasoning_effort` appear nowhere in its `llm_client.py`, so the gaps in 4.2 stand.
* Commit `ec99f88e` reworks the endpoint form's plan control in `EndpointManager.tsx` through a new `providerProfile.ts`. It overlaps the form change in section 11.

State on 2026-12-14. The reviewed tree is commit `daefcd7e`, and local `main` was moved to `32d1a04c`, which includes it. `main` is ahead of `origin/main` and not pushed. The unrepaired draft is therefore on local `main`. `03_HANDOFF_2026-12-09_finish-and-merge.md` was written with the draft off `main`, so its merge procedure needs this adjustment:

* `feat/p153-frontier-byok` was 11 commits ahead of `main` and 12 behind at `32d1a04c`. Merging it conflicts wherever its repair commits changed lines the draft added.
* For the 25 files that `daefcd7e` holds byte-identical to `cb6a353e`, the branch's version is the resolution. Check a file with `git show cb6a353e:<path> | cmp - <path>` at `daefcd7e`.
* Five files carry the concepts overhaul or the section 11 form change on top of the draft and need a hand merge with `cb6a353e` as the common ancestor: `src/prep/core/llm_client.py`, `src/prep/services/pipeline/workers/__init__.py`, `src/prep/core/concept_generate_swarm.py`, `src/prep/core/concept_validate_swarm.py` and `packages/ui/src/components/llm/EndpointManager.tsx`. The commit message of `daefcd7e` lists both sets.

---

## 5. Design

### 5.1 Model capabilities resolver

One function, `resolve_caps(endpoint_id, model)`, returns one record. Every consumer in 4.4 calls it.

| Field | Meaning |
| :--- | :--- |
| `context_window` | Input plus output tokens the model accepts, or unknown |
| `effective_context` | Optional user cap below `context_window`, for cost or quality |
| `max_output` | Largest completion the endpoint returns, or unknown |
| `is_local` | Whether inference runs on this machine or LAN |
| `reasoning` | `none`, `optional` or `always`, with the supported effort levels |
| `structured_output` | Whether strict `json_schema` responses are supported, or unknown |
| `price_in`, `price_cached_in`, `price_out` | USD per 1M tokens, or unknown |
| `source` | Per field: `override`, `provider_error`, `listing`, `catalog` or `unknown` |

Resolution order, first hit wins per field:

1. An override on the saved endpoint: a per-model entry first, then the endpoint-level `context_window` that Archeology's pre-flight writes (`_store_window`, `src/prep/api/routers/archeology.py:428`).
2. A limit the provider stated in an error response, such as the maximum context in an HTTP 400.
3. The provider's model listing: `/v1/models`, Ollama `/api/show`, Google `inputTokenLimit` and `outputTokenLimit`.
4. A bundled catalog snapshot refreshed in the background. OpenRouter's `/models` response and models.dev both carry window, maximum output, prices and supported parameters. The dashboard already fetches the OpenRouter list and keeps one field of it.
5. Unknown.

Unknown stays unknown. The stage runs at its floor budget, logs once per `(endpoint_id, model)`, and the dashboard shows the window as missing and asks for it. No default of 262,144.

Entries are keyed by `(endpoint_id, model)`. Existing `model_context_cache` entries are read as a listing-level fallback until the next model-list fetch stores them under the endpoint.

Locality is one predicate. `ollama` and `lm-studio` are local unless the model carries a `:cloud` tag. `openai-compatible` is decided by URL host, using the logic at `src/prep/services/pipeline/scheduler.py:95-112`. A per-endpoint `remote` flag overrides both. Once `feat/p153-frontier-byok` merges, `is_local` is read from its `resolve_provider_profile` and no second host check is written. `model_locality.is_local_model_target` stays as it is: it answers a stricter question (inference provably on this machine) for projects with `require_local_models`, and it fails closed.

### 5.2 Prompt budget

One function over the capabilities record:

```
window         = effective_context or context_window
output_reserve = min(max_output, max(stage_output_tokens, 16_000 if reasoning == "always" else 0, 0.05 * window))
input_budget   = min(0.85 * window, window - output_reserve - 13_000)
```

The three constants live in one module. The 16,000 floor is Subquadratic's recommended minimum for a model that always reasons. When `max_output` is unknown the outer `min` is skipped. When `context_window` is unknown the stage uses its floors (5.1).

A stage declares its inputs as an ordered list with a share of `input_budget` each, and a floor per input equal to the literal it uses on 2026-12-11. Batches are packed by estimated tokens until the budget is full. The embedder already does this with `PREP_EMBED_MAX_BATCH_TOKENS`.

Items per call are bounded separately, by output:

```
max_items = floor(0.8 * max_output / estimated_output_tokens_per_item)
```

The per-item estimates (300 to 500 tokens per catalogue item, 100 to 300 per inferred-edge item) and the 80% margin are the ones documented at `src/prep/core/batch_profiles.py:65-78`. The five named batch profiles reduce to this formula. `CLOUD_SMALL` becomes `max_output = 16_384` on the capabilities record for Ollama Cloud models, if that limit is confirmed to still apply.

Token estimation moves to one function. It starts from characters divided by four and corrects the ratio per model from the `prompt_tokens` each response reports.

Formulas were chosen over revision 1's four tiers for two reasons. A tier table is a ninth place to edit when a model ships. A formula is also easier to test: one property test over four window sizes covers every stage.

### 5.3 Call count from corpus size

For Atlas, Audit, clustering synthesis and concept synthesis:

```
calls = ceil(corpus_tokens / input_budget)
```

On a 1M-token model many repos give `calls = 1`. The chunked-synthesis path (`PREP_SYNTHESIS_CHUNK_MAX_WORKERS`) stays for the case where the result exceeds one call. Revision 1's `ultra` whole-repo mode is the same formula at a larger window.

Swarm eligibility moves from the substring whitelist to the capabilities record: strict structured output, and a window that fits the coordinator prompt. The registry's docstring calls its list "intentionally small and curated". It was last reviewed on 2026-04-07 and matches none of the four models in section 3.

### 5.4 Prompt layout for caching

Stages that send the same corpus to several workers put the shared bundle first, byte-identical across calls, and the worker-specific instruction last. Concept Generate does the opposite on 2026-12-11: its system prompt is built per scope (`build_generate_system_prompt(scope)` in `src/prep/core/concept_generate_prompt.py:114`) and precedes the grounding.

A provider's cache entry becomes readable when the response that wrote it starts streaming. Workers launched together all miss it. The first call therefore runs alone, and the rest start when it has begun to respond. SourcePrep's requests are non-streaming, so the gate waits for the first call to finish unless the OpenAI-compatible path moves to streaming.

For Savant with a 2.4M-token shared prefix, the 5M input TPM limit allows two calls per minute whatever the concurrency setting, so twelve Concept Generate workers take at least six minutes. Those 12 calls send 28.8M input tokens, which costs about $0.50 with 11 cache hits and $2.88 with none. Throughput is the constraint.

Use the shared prefix for stages that make about a dozen calls or fewer (Concept Generate, Audit's five reports). Filter per worker for stages with higher fan-out (Concept Validate per candidate, per-file enrichment). If Subquadratic counts cached tokens against TPM, the six-minute floor stands; if it does not, the limit applies only to the first call.

### 5.5 Request handling

* Read `finish_reason`. `length` with empty content raises a truncation error that names the output reserve. Retrying the same request is skipped.
* Send `reasoning_effort` per role: low for fast and code, high for deep. Clamp to the nearest level the capabilities record lists. Omit the field when support is unknown. Never send `"none"` to an endpoint whose support is unknown.
* When a provider rejects a named parameter with HTTP 400, resend once without it and remember the rejection per `(endpoint_id, model)`.
* Derive the read timeout from prompt size, or stream on the OpenAI-compatible path so the timeout applies between chunks. The stream hang recorded as F-59 (`src/prep/core/llm_client.py:897-918`) was on the Ollama path.

### 5.6 Model selection

On 2026-12-11 the config has four slots, two Archeology slots, two inherit flags and two assignment modes. An `enabled` flag is ignored by the client resolver (`src/prep/server.py:619-621`) and honoured by the model-identity resolver (`:867`). The fall-back-to-small rule is written three times (`src/prep/server.py:789`, `:868`, `src/prep/services/pipeline/workers/__init__.py:611`).

Proposed shape:

* One required default model.
* Optional roles `fast`, `code` and `deep`, each `{endpoint_id, model, fallbacks[]}`. An unset role uses the default.
* `frontier` for Archeology. It does not inherit: an unset frontier role refuses the run, as `src/prep/server.py:559-561` requires.
* Per-task overrides resolved by the same function. This replaces mapped mode as a second code path.
* No coordinator role once swarm eligibility comes from capabilities (5.3).

Migration: the default is `large_model` when set, otherwise `small_model`. This reverses the direction of today's fallback for installs that configured only the small slot, which is why it is a separate step. Admin policy checks pass a slot name to `is_model_allowed` (`src/prep/server.py:768`), so role names need a mapping to the policy's slot names.

### 5.7 What is removed

* `MAX_CONTEXT` and the clamp in `compute_num_ctx`.
* The memory-based rule in `compute_module_cap` for non-local models.
* `_MODEL_REGISTRY`, `_OLLAMA_CLOUD_PATTERNS` and the named batch profiles.
* `MODEL_PRICING` and `_PRICING_PREFIXES`.
* `swarm_models.json` and the Gemini and Kimi constants in `swarm_optimizer.py`.
* Six of the seven locality predicates.
* `model_context_cache` as a separate store.

---

## 6. Benchmark plan

### Run 1: Savant on the 2026-12-11 prompts

Change one slot: `large_model` to `subq-savant-latest`. Leave `code_model` on `kimi-k2.7-code:cloud` and the coordinator as it is. This answers revision 1's question 1.

Tasks on the large slot: `enrichment`, `group_reasoning`, `clustering`, `atlas`, `deepening`, `audit`, `goalposts`, `advisor`, `concepts` (`TASK_TO_SLOT`, `src/prep/server.py:711-729`).

Moving the large slot from Ollama to Subquadratic changes four things besides the model. Record each in the results, or hold it constant where a control exists:

| Variable | Baseline (`deepseek-v4-pro:cloud`) | Savant | Control |
| :--- | :--- | :--- | :--- |
| Batch profile | `CLOUD_SMALL`: 3 to 8 items per call | `COMPACT` with an unknown window, `LARGE` (15 to 100 items) once 4,194,304 is recorded | None; the workers pass no override. Record the resolved profile. |
| Concept Generate workers | 3 | 12 | None without a code change. Record `worker_count`. |
| Reasoning | Ollama `think` handling with `max_thinking_budget` | Always on, API default effort | Send `reasoning_effort` (5.5). |
| Swarm path | Off | Off | Same in both runs. |

### Run 2: after the budget work

Same slot assignment, with stages converted to the prompt budget. The difference between Run 1 and Run 2 is what the window adds. Swap `code_model` to `glm-5.3:cloud` as a third run, because the code slot's 120-second timeout and 262,144-token window both change with it.

---

## 7. Work plan

Any step that adds or changes a pipeline state, event, `stage_results` value or status field also updates `docs/Phase145_Pipeline-UI-Reliability/REFERENCE_canonical-pipeline-behavior.md` with a changelog row.

### Step 0: before any benchmark

* Finish and merge Phase 153. The concepts overhaul and the unrepaired Phase 153 draft are on local `main` in `daefcd7e`. The repaired code is on `feat/p153-frontier-byok` with repair round 2 open, and it touches `llm_client.py`, `scheduler.py`, `workers/__init__.py` and the `concept_*.py` files this phase edits. `03_HANDOFF_2026-12-09_finish-and-merge.md` gives the merge order, and section 4.5 says how the conflicts resolve. Local `main` is not pushed.
* Rebuild `src/prep/dashboard` so the endpoint-form fix in section 11 is live.
* Apply the two settings in section 3.
* Record Savant's window. Until step 1 lands, add `"subq-savant-latest": 4194304` to `llm_config.model_context_cache`, under the exact model string the slot uses.

Acceptance: `GET /global/config` shows `embedding.source: "huggingface"` and `cloud_concurrency: 0` on the Subquadratic endpoint. The daemon log line `Batch profile for openai-compatible/subq-savant-latest` reports detection via the context window.

### Step 1: capabilities resolver and request handling

* Add `resolve_caps` (5.1). Route these consumers through it: batch-profile detection, the inferred-edges window lookup, `compute_num_ctx`, Archeology's `_window_tokens`, cost estimation, and every locality predicate except `model_locality`.
* Add the request handling in 5.5.

Acceptance:

* Tests resolve a window from an override, from a listing, and to unknown. No path returns 262,144 for an unlisted model.
* One test classifies `https://api.subq.ai/v1` as remote and `http://127.0.0.1:8000` as local for provider `openai-compatible`.
* A mocked reply with `content: null` and `finish_reason: "length"` raises the truncation error.
* A mocked HTTP 400 naming `reasoning_effort` produces one resend without the field, and the next call omits it.

Run 1 follows this step.

### Step 2: prompt budget

Add the budget function and token packing (5.2). Convert stages in this order:

1. Inferred edges: per-prompt budget in the batched path, and the known-files list.
2. Epistemic enrichment: the 200,000-character skip and the list cuts.
3. Atlas: the module cap.
4. Concept synthesis and validation: source slices and evidence windows.
5. Group reasoning: neighbour file context.

Replace batch-profile item counts with the output-bounded formula.

Acceptance:

* For windows of 131,072, 262,144, 1,048,576 and 4,194,304, every converted stage assembles a prompt within `input_budget`.
* At 131,072 each converted stage's prompt contains at least what the 2026-12-11 literals allowed.
* A batch of 50 files of 400,000 characters each stays within `input_budget` in inferred edges.

### Step 3: call count and cache layout

* Apply `calls = ceil(corpus_tokens / input_budget)` to Atlas, Audit, clustering synthesis and concept synthesis.
* Reorder multi-worker prompts so the shared bundle comes first, and add the first-call gate (5.4).
* Derive swarm eligibility from capabilities.

Acceptance:

* On a repo whose source fits one `input_budget`, Atlas and each Audit report make one call, and the log states the computed call count.
* On an endpoint that reports cached tokens, calls 2 to N of Concept Generate report a non-zero cached count.

Run 2 follows this step.

### Step 4: model roles

Implement 5.6 with its config migration and the dashboard change.

Acceptance: a config with only `small_model` set, and one with only `large_model` set, each resolve every task to the same endpoint and model before and after migration.

### Step 5: Archeology shares the bundler and the budget

Revision 1's Phase 3, unchanged. Archeology reads `resolve_caps` and the budget function, and may merge small Louvain clusters into fewer calls when the window allows. Its pre-flight authorization, hard token ceiling, Reflexion verifier and red-team pass stay.

---

## 8. Patterns from other harnesses

Seven repos in `/Volumes/Thunderbolt/AI/OSS/_harnesses` were surveyed on 2026-12-11 by four subagents: hermes-agent, qwen-code, openclaw, ZCode, cdesktop, warp and open-claude-code. Each file below was confirmed to exist with the named function or constant. Paths are relative to each repo's root.

| Pattern | Where |
| :--- | :--- |
| Window resolver in one function: user override, endpoint-scoped value, disk cache keyed `model@base_url`, live `/models`, catalog, then a warned default that is never cached | hermes-agent `agent/model_metadata.py:2184` (`get_model_context_length`) |
| Bundled models.dev snapshot refreshed in the background; an unknown model returns `undefined` | qwen-code `packages/core/src/models/model-catalog.ts`, `packages/core/src/core/tokenLimits.ts:413` |
| Budget as `min(0.85 * W, W - reserve - 13K)` | qwen-code `packages/core/src/services/chatCompressionService.ts:175-197`; openclaw `packages/ai/src/utils/compaction-threshold.ts` |
| Output reserve that grows with the window: `max(21K, 8% of W)` | ZCode `apps/zcode-cli/packages/core/src/compact/policy.ts:75-87` |
| Locality from the URL host, with an explicit `remote` override | openclaw `src/agents/model-provider-local.ts`; hermes-agent `agent/model_metadata.py:686` |
| Reasoning effort clamped to the nearest supported level | hermes-agent `agent/reasoning_effort.py:171` |
| Resend without a rejected parameter, remembered per route | hermes-agent `agent/auxiliary_client.py:7367-7376` |
| Window parsed from a context-length error | qwen-code `packages/core/src/utils/contextLengthError.ts` |
| First-call gate for prompt-cache warm-up | hermes-agent `agent/subagents/prefix_gate.py:41` |
| Trait for running agent CLIs as workers: spawn, follow-up, normalized result, exit signal | cdesktop `crates/executors/src/executors/mod.rs:228`, `crates/executors/src/executors/claude.rs` |

ZCode's comment above its reserve formula records the failure a fixed reserve caused: with 21K reserved and summaries capped at 20K, 1M-window models compacted at about 960K input, and reasoning plus summary were cut off by `length`.

### Further findings

Added 2026-12-14 from the same four survey reports. Each file was confirmed to exist on that date. A line number is given only where it was re-checked; the other rows rest on the subagent's reading.

| Finding | Where | Bears on |
| :--- | :--- | :--- |
| Every role is a `"provider/model"` string or `{primary, fallbacks[]}`, and an unset role inherits the primary | openclaw `src/config/zod-schema.agent-model.ts:20`, `src/agents/model-selection-config.ts`; qwen-code `packages/core/src/utils/sideQuery.ts` (`override ?? fast ?? main`) | 5.6 |
| A task declares its difficulty and a router picks the model, in place of named slots | warp `app/src/ai/custom_model_routers.rs`; cdesktop `crates/executors/src/profile.rs` | 5.6 |
| Auxiliary calls run on the main model at its lowest reasoning level, with no separate fast model | ZCode `apps/zcode-cli/packages/core/src/model/auxiliary-model-options.ts` | 5.6 |
| A secondary model is used only when its window fits the payload; otherwise the call returns to the main model | qwen-code `packages/core/src/config/config.ts` (`compactionModel`) | 5.6, `fallbacks[]` |
| Token counts start from the last usage the provider reported, and only content added since is estimated | openclaw `src/agents/embedded-agent-runner/run/preemptive-compaction.ts`; qwen-code `packages/core/src/services/tokenEstimation.ts` | 5.2 |
| Only a limit the provider states in an error is adopted and stored. Guessed step-down tiers were dropped | hermes-agent `agent/model_metadata.py:1223` | 5.1, order item 2 |
| Capability flags have three states: yes, no, unknown | hermes-agent `agent/models_dev.py` | 5.1 |
| A model row carries an effective window below the native one, and prices tiered by prompt size | openclaw `src/config/zod-schema.core.ts:286` (`contextTokens`), `:266` (`tieredPricing`) | 5.1 |
| A catalogue record per model with `context_window` minimum, maximum and default, and unknown left at zero | warp `app/src/ai/llms.rs:406` | 5.1 |
| The system prompt is split at a literal marker into a stable prefix and a volatile suffix | openclaw `packages/ai/src/utils/system-prompt-cache-boundary.ts:5` | 5.4 |
| Rate limits come from the provider's 429 and `Retry-After` responses, keyed by endpoint, model and credential, with no plan table | openclaw `src/llm/provider-rate-limit.ts`; ZCode `apps/zcode-cli/packages/adapters/src/model/request-admission.ts` | `concurrency_limits.json`, outside this phase |

Two of these change the design text:

* The capabilities record in 5.1 has one price per direction. A provider that charges more above a prompt-size threshold needs openclaw's tiered form. Subquadratic's prices in section 2 are flat, so the flat fields are enough for both benchmark runs.
* A role's `fallbacks[]` in 5.6 need the window check: a fallback whose `input_budget` is smaller than the prompt is skipped.

open-claude-code had nothing to copy. Its window is a fixed 180,000 (`v2/src/core/context-manager.mjs:11`), and its rate limiter and prompt-cache code are not called from the agent loop.

Not copied:

* Model-family tables: hermes-agent's `DEFAULT_CONTEXT_LENGTHS` and qwen-code's `normalize()` regexes need an edit per model release, as `_MODEL_REGISTRY` does.
* openclaw's per-model compatibility object of about 45 flags, and ZCode's expression-language option maps.
* Budget ceilings fixed at 200K-era values. hermes-agent's tool-result caps and openclaw's tool-result tiers stop growing at 200K. None of the seven repos scales prompts past that except by formula.

Running an external agent CLI as a pipeline worker fits Archeology's exploratory per-subsystem passes: the harness manages its own context and reports its own window. It does not fit the 15 stages, which need schema-checked output, resumable checkpoints and the `require_local_models` gate. cdesktop's trait, command builder and process handling are about 1,300 lines.

SourcePrep's scheduler already implements additive-increase, multiplicative-decrease concurrency. ZCode keys the same algorithm per `(provider, model)` in `apps/zcode-cli/packages/dynamic-workflow/src/engine/concurrency.ts`. Simplifying `scheduler.py` (3,121 lines) and `concurrency_limits.json` is outside this phase.

---

## 9. Answers to revision 1's review questions

1. Variable isolation. Swap only `large_model` in Run 1. Section 6 lists what else changes with the provider.
2. Budget granularity. Continuous formulas (5.2).
3. Shared prefix or per-worker filtering. Shared prefix for stages making about a dozen calls or fewer, with the first-call gate; per-worker filtering above that (5.4).
4. Reasoning effort. Per role, clamped to supported levels, omitted when support is unknown (5.5).
5. Local or cloud for `openai-compatible`. By URL host, which `scheduler.py:95` already does. Make it the single predicate and add a per-endpoint `remote` flag (5.1).
6. Archeology's scope. Keep it to formal state machines, wire protocols and Reflexion-verified claims. Share the bundler and the budget (step 5).

---

## 10. Open questions

* Does Subquadratic count cached input tokens against the input TPM limit?
* Does Subquadratic's `/v1/models` return a context-window field, and under the alias or the versioned id?
* Does Ollama Cloud still enforce a 16K output limit? `CLOUD_SMALL` rests on it.
* Does Ollama apply `options.num_ctx` to `:cloud` models, or ignore it?
* Should an unset role inherit from the default model (5.6), given that installs with only `small_model` configured rely on the opposite direction?

---

## 11. Work already completed

From revision 1. These edits are in commit `daefcd7e`, on local `main` since 2026-12-14 and not pushed. The "Add New Endpoint" form showed a legacy `Concurrent API Requests: 1` selector for `OpenAI Compatible`. With the changes below, manual concurrency controls appear only for providers whose cap cannot be discovered over the API: local Ollama, Ollama Cloud and LM Studio.

* `packages/ui/src/components/llm/EndpointManager.tsx`: hides the concurrency section for `openai`, `openai-compatible`, `anthropic`, `google` and `azure-openai`, and saves those providers with `cloud_concurrency: 0` and `plan_tier: "auto"`.
* `packages/ui/src/components/llm/models/ProviderSheet.tsx`: the same rule in the provider sheet.
* `packages/ui/src/components/llm/__tests__/EndpointManager.test.tsx`: three tests covering `openai-compatible`, local Ollama and LM Studio.

Revision 1 reported `npm test -- --run src/components/llm/` passing (7 files, 64 tests) and `npm run build` exiting 0 in `packages/ui`. `src/prep/dashboard` has not been rebuilt.

Commits made during the review, all on local `main` and none pushed:

* `daefcd7e`: the main checkout as found on 2026-12-11 (77 files) and this handoff. No test suite was run on it. Its 40 Python files byte-compile.
* `2aa5e1bd` and `32d1a04c`: `.gitignore` rules for agent tooling and skills that exist on one machine.

Nothing in sections 5 to 7 is implemented. Three SourcePrep dogfood findings from the review are saved in the project's observation store under the `dogfood:` prefix.
