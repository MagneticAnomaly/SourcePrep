# Run capture and comparison tools

Date: 2026-12-15, 20:32 EST, with the check of 07 added at 20:37 EST and the request fixes at 20:56 EST
Follows: [`06_BENCHMARK_SETUP_AND_DEFERRED_2026-12-15.md`](06_BENCHMARK_SETUP_AND_DEFERRED_2026-12-15.md) and [`07_MODEL_CONFIG_AND_CLAUDE_SUBQ_STRATEGY_2026-12-15.md`](07_MODEL_CONFIG_AND_CLAUDE_SUBQ_STRATEGY_2026-12-15.md)

Results of the first SubQ run, and the three faults it found: [`09_FIRST_SUBQ_RUN_RESULTS_2026-12-15.md`](09_FIRST_SUBQ_RUN_RESULTS_2026-12-15.md)

Results of the three runs after it: [`10_SUBQ_RUNS_2_TO_4_RESULTS_2026-12-16.md`](10_SUBQ_RUNS_2_TO_4_RESULTS_2026-12-16.md)

Two commands measure a pipeline run and compare two runs. They were built for the Labor Ethics run on `subq-savant-1.4`, and the later runs in 07 (Claude on the coordinator slot, a larger repo) use them unchanged with another label. No pipeline code changed, so the daemon does not need a restart.

## What was built

* `tools/pipeline_run_capture.py` saves one finished run of a registered project into a folder: a copy of `.sourceprep/`, one row per LLM call from the audit log (`llm_calls.jsonl`), those rows grouped by stage and model (`stage_summary.json`), the concepts and audit findings from the daemon, the pipeline status, the scheduler's limit-change history, and the model slots and endpoint concurrency settings with no credentials (`capture.json`). It refuses to run while a pipeline group is active, queued or paused, unless the run window is passed with `--since` and `--until`.
* `tools/pipeline_run_compare.py` reads two capture folders and writes `comparison.md` and `comparison.json`. With `--pairs N` it also writes `blind_pairs.md`, the two runs' output for N files, the concepts and the audit summary, labelled X and Y in random order with model names removed, and `blind_pairs_key.json`.
* `tests/test_pipeline_run_tools.py` has 16 tests. The audit rows in them are written by the daemon's own `AuditLog`, and one test runs a capture end to end against a stubbed daemon and loads the result with the comparison tool.

Captures go under `tests/eval/results/`, which is git-ignored, so they stay on this machine.

The Labor Ethics baseline folder has the full set of records: 173 LLM calls over 13.2 minutes. The PowerMateReborn baseline has its snapshot and concepts only. The audit log holds no call rows for that project and its run window is unknown.

## Running the Savant test

1. In the dashboard, set Deep reasoning to the Subquadratic endpoint with the model id `subq-savant-1.4`. Leave the other three slots.
2. Rebuild Labor Ethics from scratch and wait for all three groups to finish.
3. Capture it before anything else runs, and before restarting the daemon (the limit-change history is kept in memory):

   ```bash
   .venv/bin/python -m tools.pipeline_run_capture --project "Labor Ethics" --label LaborEthics_savant-large_2026-12-15 --out tests/eval/results/p155_subq_benchmark
   ```

4. Compare it with the baseline:

   ```bash
   .venv/bin/python -m tools.pipeline_run_compare tests/eval/results/p155_subq_benchmark/LaborEthics_current-models_2026-12-15 tests/eval/results/p155_subq_benchmark/LaborEthics_savant-large_2026-12-15 --pairs 20
   ```

5. Set Deep reasoning back to `deepseek-v4-pro:cloud`. Switch auto-run back on for Labor Ethics and Applifier when the benchmark is over.

## What the report contains

* Per stage, for each run: calls, input tokens, the largest prompt, output tokens, reasoning tokens, cached input tokens, wall seconds (from the pipeline log's `stage_end` events) and recorded cost.
* Stages that did not complete, stages with zero output, the number of log lines inside the run window that report a rate limit, and every change of a slot's concurrency limit in the run window with its reason. A limit that was lowered is a rate limit the scheduler reacted to.
* Counts on each stage's output, and how many of its references name a file, folder or symbol that is in the run's own structural graph: the catalogue's related files, enrichment cross references, group blast radius, concept anchors, and the paths cited in the audit reports.
* Agreement between the two runs: catalogue roles, related files, inferred edges, architecture layers, and which files share a module. Catalogue and inferred edges keep their models in the Savant run, so their agreement figures are the run-to-run noise to read the rest against.

## The baseline, as the report shows it

| Stage | Calls | Input tokens | Largest prompt | Seconds |
| :--- | ---: | ---: | ---: | ---: |
| inferred_edges | 1 | 84,008 | 84,008 | 14.2 |
| catalogue | 39 | 864,666 | 418,765 | 65.2 |
| enrichment | 7 | 892,955 | 351,533 | 144.4 |
| group_reasoning | 5 | 42,566 | 16,401 | 46.1 |
| clustering | 68 | 3,602,596 | 86,315 | 51.3 |
| deepening | 25 | 396,567 | 210,920 | 123.8 |
| concepts | 24 | 997,963 | 149,372 | 172.9 |
| audit | 4 | 2,293,565 | 573,421 | 127.4 |

Reference checks on the baseline: 96.3% of 327 catalogue related files resolve, 92.8% of 542 enrichment cross references, 86.0% of 57 concept anchors, 92.3% of 702 paths cited in the audit reports, and 68.9% of 45 group blast-radius entries (of the 14 misses, 8 are font files and 3 are SVG assets, which are not in the graph, 2 are Firebase rules files, and 1 is a sentence where a path belongs). The run has 65 modules, 52 of them with one file, and 14 concepts, 12 active. No limit was lowered and no log line reports a rate limit. Cost is not recorded for Ollama Cloud models, which are on a flat plan.

## What the code will do on Savant

These figures were computed with `resolve_caps` and `compute_prompt_budget` on the saved config. They are not observed.

| | `deepseek-v4-pro:cloud` | `subq-savant-1.4` |
| :--- | ---: | ---: |
| Input budget per call, tokens | 891,289 | 3,565,158 |
| Output cap, tokens | 16,384 | 65,536 |
| Items per call at 350 to 600 output tokens each | 21 to 37 | 66 to 113 |

The largest baseline prompt is 573,421 tokens, below both budgets, so Labor Ethics does not test the larger input budget. The output cap is what changes on this repo: stages that batch per file or per cluster fit about three times as many items in a call, so enrichment's 99 files should take one or two calls where the baseline took seven. Whether clustering's 68 calls and concepts' 24 drop depends on how those stages batch, which the run will show.

Savant's calls are priced from the catalog: the estimator returns $0.105 for 1M input and 10K output tokens. The reasoning effort is chosen by slot in `_reasoning_effort_for` (`src/prep/core/llm_client.py`): `high` for the large and coordinator slots, `low` for small and code, and the lowest effort the model supports (`low` on Savant) for a call that asks for no thinking.

## Settings that change this without a code change

All four are read by the pipeline today. The budget figures were computed the same way as the table above.

* The endpoint's concurrency (Custom N or Auto), in the dashboard. Saved at 10 for Subquadratic.
* `model_overrides["subq-savant-1.4"].effective_context` on the endpoint caps the window used for budgeting. At 1,048,576 the input budget is 891,289, the same as deepseek's, and at 2,000,000 it is 1,700,000. This is the setting for comparing many 1M calls against a few 4M calls on a large repo.
* `model_overrides[...].max_output` changes how many items fit in a call: 26 at 32,768 against 79 at 65,536, for items of 500 output tokens.
* `model_overrides[...].context_window` replaces the window itself.

`PUT /global/config` keeps `model_overrides` when an endpoint is saved (`_PRESERVED_EP_META` in `src/prep/api/routers/system.py`). No dashboard control edits them, so setting one means writing the endpoint list through the API. 07 section 3 names `assignment_mode: "mapped"` as the way to put a model on single stages; that was not checked here.

Not settings today: the reasoning effort per slot or stage, and the constants in `src/prep/core/prompt_budget.py` (the 0.85 input fraction, the 16,000-token reasoning floor, the 0.8 fill factor on output).

## 07 checked against the code and the API reference

Checked on 2026-12-15 at 20:37 EST. The Claude facts are from Anthropic's API reference as bundled with Claude Code (its model table is dated 2026-11-03). No request was sent to Anthropic, and no Anthropic endpoint is saved in the settings.

What holds:

* Every code citation in 07 points at what it says: the slot timeouts (`server.py:646`), the frontier slots (`server.py:562`), mapped mode (`server.py:762`), the catalogue's window thresholds (`augmenter.py:1815`, `:1866`, `:1900`), the swarm triggers, the output-bounded batch sizes, and the Anthropic request path (`llm_client.py:1764`, `:1781`, `:1790`). One detail 07 leaves out: with a window between 200K and 1M tokens the catalogue reads 600 lines per file, not 4,000.
* The Claude model ids, the 1M window, the 128K output cap and the prices match the reference, including Haiku 5.5's step above 100K input tokens and the cache-read prices.
* The cost arithmetic for the code and large slots matches the baseline counts: $0.19 and $0.01 for inferred edges on Sonnet and Haiku, $18 and $36 for the large slot on Sonnet and Opus, uncached and before thinking tokens.
* The three Ollama Cloud models it names are in the Default Ollama endpoint's model list.
* Section 6's 39K to 49K usable output tokens per call on Savant: the computed figure is 49,536.

What does not hold:

* "No code changes are required to run Claude in `coordinator_model`." The Anthropic branch (`src/prep/core/llm_client.py:1753-1792`) sends `temperature` on every request. The default is 0.1 and the coordinator passes 0.4 and 0.5. The reference says Claude Opus 5.5 answers any sampling parameter with a 400, and Claude Sonnet 5.5 and Haiku 5.5 answer any non-default value with a 400. The branch does not strip the parameter and does not tolerate that 400.
* "`swarm_orchestrator.py:374-380` forces `think=False` ... so structured JSON returns quickly." The Anthropic branch reads neither `think` nor `reasoning_effort`. It sends no `thinking` and no `output_config.effort`, so the model thinks at its default effort (high on Sonnet 5.5, medium on Opus 5.5), and neither model accepts `thinking: disabled`. Thinking tokens count against `max_tokens` and bill as output, and the branch records `reasoning_tokens` as 0.
* The capability catalog has no entry for any Claude 5 model. `resolve_caps` returns no window, no output cap and reasoning `unknown` for `claude-sonnet-5-5` and `claude-opus-5-5`, and the cost estimator finds no price, so the comparison report would show "not recorded" for a Claude run's cost. The endpoint's context-window override that 07 recommends covers the window only. Loading the endpoint's model list in the dashboard does supply the window and the output cap, because the listing code reads Anthropic's `max_input_tokens` and `max_tokens` (`src/prep/api/routers/llm.py:1439`). The catalog's entries for Claude 4.6 and 4.7 say 200K where the reference says 1M.
* The caching minimums. 07 gives 1,024 tokens for Sonnet and Opus and 2,048 for Haiku. The reference gives 512 for the Claude 5 models, and says to check the caching documentation before relying on that. 07's conclusion stands either way, because the batched system prompts are 57 to 328 tokens.
* The coordinator's cost. 07 estimates $1 to $2 on Sonnet and $2 to $4 on Opus for a repo of this size. In the baseline the coordinator's model made 4 calls outside the catalogue stage, 2 in group reasoning and 2 in clustering, with 29,966 input and 5,763 output tokens. That is $0.12 at Sonnet 5.5 prices and $0.24 at Opus 5.5 prices, before thinking tokens. The small and coordinator slots held the same model in that run, so reading those 4 calls as the coordinator's is an inference from the stages they ran in. Atlas was skipped, and the concepts stage made no call on that model.
* 07's large-slot input total is 8,225,813. The captured calls sum to 8,226,212.

Not checked: the benchmark scores, the time-to-first-token figures, and the prices of the non-Claude pay-per-token models.

The first three items under "What does not hold" were fixed the same evening, along with a fault on the Subquadratic path that the check of 07 did not find. Both are in the next section. The `cacheable_prefix` change and the Test and Production presets that 07 proposes are not needed for either run and were not built.

## Request fixes made before the run

Fixed on 2026-12-15 at 20:56 EST, with tests in `tests/test_p155e_provider_request_rules.py`.

The Savant run could not have worked as the code stood. The client sent `temperature` on every chat request, 0.1 unless a stage chose another value, and Subquadratic accepts only 1. A request sent to `api.subq.ai` with `temperature: 0.1` came back as:

```
400 {"error":{"message":"Unsupported value: 'temperature' must be 1.","type":"invalid_request_error","code":"unsupported_value","param":"temperature"}}
```

The client did not treat `temperature` as a parameter it could drop, so every call would have raised. The audit log holds no call to a Subquadratic model from before this fix. The dashboard's test button sends no `temperature`, so it passed while the pipeline's requests would have failed.

What changed:

* The capability catalog has an `accepts_temperature` field. It is false for `subq-savant-1.4`, the four Claude 5 models and Claude Opus 4.7, and the client leaves `temperature` out for those.
* A 400 that names `temperature` is answered by sending the request again without it, and the client remembers that for the model until the daemon restarts. This covers models the catalog does not list, on OpenAI-compatible endpoints and on Anthropic.
* The Anthropic path sends `output_config.effort` to models catalogued as always reasoning, chosen by `_reasoning_effort_for` as on the OpenAI-compatible path. A call that asks for no thinking gets `low`, because Claude Opus 5.5 and Sonnet 5.5 reject `thinking: disabled`. Older Claude models get no effort field, since Sonnet 4.5 and Haiku 4.5 reject it.
* The Anthropic path raises `max_tokens` to 16,000 for those models, the floor the OpenAI-compatible path uses, and holds it to the model's output cap. Thinking tokens count against `max_tokens`.
* Anthropic usage counts cached input in the prompt total and records `usage.output_tokens_details.thinking_tokens` as reasoning tokens.
* The catalog has entries for `claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5` and `claude-haiku-5-5`: a 1M window, a 128K output cap, and prices for the first three. Haiku 5.5 has no price, because its price steps up above 100K prompt tokens and the catalog holds one price per model. Claude Opus 4.7's window is corrected from 200K to 1M.

Checked live against Subquadratic through the fixed client: a plain call, a JSON-mode call and a streamed call each returned 200. `response_format`, `reasoning_effort: low`, `stream` and `stream_options` were accepted, and reasoning tokens and cost were recorded. The three calls used 123 input and 92 output tokens.

Not checked live: the Anthropic path. No Anthropic endpoint is saved. Anthropic's wording for a rejected `temperature` is not in the reference, so the retry is tested against a made-up error body that names the field.

Limits that remain on the Anthropic path:

* It does not stream. A call that writes tens of thousands of output tokens can outlast the 600-second timeout. The coordinator's calls are small. A large-slot run on Claude needs streaming, or a lower `max_output` override, first.
* A reply with `stop_reason: refusal` is returned as empty text.
* Cache writes are costed at the base input price. Anthropic bills them at 1.25 times that.
* A Haiku 5.5 run shows no cost.

Four tests fail with and without this change: `tests/test_agent_core.py::TestPrepReadAccess::test_save_observation_delegates` and three in `tests/test_llm_task_resolver.py::TestStructuredMode`.

## Limits of the tools

* A reference that resolves names something real. That does not make the sentence around it correct. The blind sheet is for that, and sending it to a judge model is not automated.
* The report does not show the code in a 429 body, so it cannot tell `rate_limit_exceeded` from `model_rejected_request`. It shows that a limit was lowered and when. Since `c60ea975` the daemon's retry log line names the code.
* A call row has token counts and no latency. Stage seconds come from the pipeline log.
* `GET /projects/{id}/audit/findings` returned 100 of the baseline's 145 findings. The full list is in the snapshot at `audit/findings.json`. Those findings come from the structural analyzers. The model's audit output is the five reports in `audit/`.

## Deferred

* A command or dashboard control that sets `model_overrides`.
* A reasoning effort setting per slot or stage.
* Reading the 429 body's code in `llm_client.py`.
* Streaming on the Anthropic path, and handling `stop_reason: refusal`. Needed before a large-slot run on Claude.
* A price that depends on prompt size, for Haiku 5.5.
* One live request to Anthropic once an endpoint is saved.
* Sending the blind sheet to a judge model and scoring the answers.
* A second baseline of PowerMateReborn on the current slots, if that project is used.
