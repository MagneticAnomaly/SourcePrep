# SubQ benchmark setup and deferred items

Date: 2026-12-15, 18:35 EST
Follows: [`05_REVIEW_OF_03_HANDOFF_2026-12-15.md`](05_REVIEW_OF_03_HANDOFF_2026-12-15.md)

## State of the daemon and config

The daemon on `:8400` was started at 18:10 EST and reports no source change since.

The Subquadratic endpoint is saved with a custom limit of 10 (`plan_tier: "custom"`, `cloud_concurrency: 10`), the documented default for `subq-savant-1.4` (Eric, 2026-12-15, after reading the provider's documentation below). It had a saved value of 20, and was on Auto for about an hour in between. If the console's Organization page shows another number for this organization, save that number.

After the save the scheduler slot reads `max_concurrent: 10`, `current_limit: 5`, mode `jumpstart`. Capacity is the smaller of the two, so the slot starts 5 wide, doubles to 10 once requests queue and succeed, and cannot pass 10. A daemon restart starts it at 10. Neither has been observed live.

Slots are unchanged, all on the Default Ollama endpoint:

| Slot | Model |
| :--- | :--- |
| small, coordinator | `glm-5.3-flash:cloud` |
| large | `deepseek-v4-pro:cloud` |
| code | `kimi-k2.7-code:cloud` |

## Where the 20 came from

It is a value saved in `ui_config` for that endpoint, present since at least 2026-12-11. The endpoint form writes its concurrency field for any cloud endpoint (`EndpointManager.tsx:137`). It is not a number Subquadratic publishes and not a constant in the code.

The only Subquadratic number in the code is the published limit of 10 concurrent requests, in `model_capabilities_catalog.json`. Since `af9dfdde` it is a starting value and not a ceiling.

## What Subquadratic's documentation says

Read on 2026-12-15 from `https://docs.subq.ai/markdown/using-the-api/rate-limits.md`, the FAQ and the Models API page.

* Limits are counted per organization, across all of its API keys.
* The defaults for `subq-savant-1.4` are 10 concurrent requests, 5,000,000 concurrent input tokens, 250 requests per minute, 5,000,000 input tokens per minute, 500,000 output tokens per minute and 5,500,000 tokens per minute in total. Every limit is checked on each request.
* An organization's own limits are shown on the Organization page of `console.subq.ai`. Higher limits come from support, case by case.
* There is no way to read the limits from the API. `GET /v1/models` returns ids and names only, and model requests return no `Retry-After` or `x-ratelimit-*` headers.
* A request over a limit fails with 429 and is not charged. Per-minute limits reset at the start of each minute.
* A 429 has one of two codes. `rate_limit_exceeded` means the organization went over a limit, and the message names which one. `model_rejected_request` means the model is busy.
* Concurrent input tokens is the sum of the estimated input of the requests in flight. Token limits are checked against an estimate on arrival and corrected on completion.
* Limits attach to the exact model id. An alias such as `subq-savant-latest` does not get the model's own limits; it counts in a shared pool. The slot has to name `subq-savant-1.4`.
* The FAQ's answer for running several agents at once: keep the number of in-flight requests under the concurrent request limit.

So the number of requests that can run at once is `min(concurrent request limit, 5,000,000 / input tokens per request)`: 10 for prompts up to 500K tokens, 5 at 1M tokens, 1 at 4M tokens.

What the code does with this:

* It gates concurrent requests, concurrent input tokens and input tokens per minute. It does not track requests per minute, output tokens per minute or total tokens per minute; a breach of those arrives as a 429.
* It does not read the 429 body. Every 429 lowers the learned request limit, including a busy model and a per-minute breach, where the request limit is not what was exceeded.
* On Auto the slot starts at 10 and tries 11 when work is queued. Subquadratic refuses it, the limit drops below 10 and holds, and the cycle repeats. A saved concurrency equal to the console number keeps the slot at that number with no probing.

## Saved baselines

Under `tests/eval/results/p155_subq_benchmark/` (git-ignored, on this machine only). Each holds a full copy of the project's `.sourceprep/` as `sourceprep_snapshot/`, checked against the source with `diff -rq`.

* `PowerMateReborn_current-models_2026-12-09/`: the result from 2026-12-09, before Wave 3. 224 files, 6 MB.
* `LaborEthics_current-models_2026-12-15/`: the run of 2026-12-15 18:18 on this code. 94 files, 56 MB. It took 13.2 minutes, every stage completed, and no stage had zero output.

## The SubQ run

1. Set the large slot to the Subquadratic endpoint and `subq-savant-1.4`. Leave the other slots.
2. Rebuild the test project from scratch.
3. Capture it next to the baseline before anything else runs, with `tools/pipeline_run_capture.py`. The commands are in [`08_RUN_CAPTURE_AND_COMPARE_2026-12-15.md`](08_RUN_CAPTURE_AND_COMPARE_2026-12-15.md).
4. Set the large slot back to `deepseek-v4-pro:cloud`.

The slot is global, so any project that runs while it is switched uses the Subquadratic key. Labor Ethics and Applifier had auto-run on; it was switched off on both at 18:37 EST on 2026-12-15, and no project has it on. Switch it back on for those two when the benchmark is over.

The PowerMateReborn baseline predates Wave 3. A comparison that isolates the model needs one more run on the current slots first.

## Deferred

* The OpenRouter endpoint has a saved concurrency of 1, the same kind of saved value. Deferred by Eric.
* A saved ceiling on an adaptive endpoint still takes precedence over discovery (`max_concurrent > 0`). Installs keep whatever the form saved. Decide whether to migrate those values to Auto or ignore them.
* The coordinator slot on Savant, as a second SubQ run. The coordinator plans and merges in the swarm stages (`group_reasoning.py:668`, `cluster.py:1772`, `concept_seeder.py:809`) and ran in the Labor Ethics baseline: 4 groups, 65 clusters, 3 concept workers. It is saved with `inherit_from_large: false`, so it does not follow the large slot.
* The small and code slots have a 120-second timeout (`server.py:646`). Savant reasons on every call, so those slots stay on their models until that changes.
* The embedding source stays `endpoint` (Ollama `nomic-embed-text`) for both runs. The 01 handoff asked for the built-in ONNX embedder. It is constant across the runs.
* The comparison scripts in the 03 handoff's runbook have not been checked against these repos. Labor Ethics has no gold queries.
* On the Labor Ethics run, finalize reports `atlas: skipped` while an atlas manifest from `deepseek-v4-pro:cloud` exists. Not traced.
* No live observation yet of: pause, resume and cancel at Stages 9 and 13, the destroy routes' 409 answers, the budget start gate.
* `af9dfdde` and `833f3469` were not read line by line by the external reviewer beyond the R5 change, and the full suite was not re-run at the tip.
* `main` is not pushed.
* The Archeology pipeline: see the 04 handoff.

## Comparison plan: deepseek and Savant on the Deep reasoning slot

Baseline, Labor Ethics on the current slots (2026-12-15, 13.2 minutes). The repo is about 0.8M tokens of tracked text. Token counts are from `GET /projects/{id}/token-usage`, saved as `token_usage.json` beside each snapshot. The route's numbers may be cumulative per project, so the SubQ run's figures are the difference from this file.

| Stage | Slot | Input tokens | Output tokens |
| :--- | :--- | ---: | ---: |
| catalogue | small | 864,666 | 20,347 |
| inferred_edges | code | 84,008 | 2,512 |
| enrichment | large | 892,955 | 42,920 |
| group_reasoning | large | 42,566 | 12,398 |
| clustering | large | 3,602,596 | 17,167 |
| deepening | large | 396,567 | 13,816 |
| concepts | large | 997,963 | 43,816 |
| audit | large | 2,293,565 | 27,842 |

The stages on the large slot sent 8.2M input tokens and received 158K. Swarm stages include the coordinator's tokens.

What to capture from the SubQ run: the `.sourceprep/` snapshot, `token_usage.json`, the scheduler status (limit reached, held ceiling), and the daemon log for the run.

What to compare:

1. Mechanics. Calls per stage, the largest prompt per stage, cached tokens, reasoning tokens against visible output, wall time per stage, cost, the count and code of each 429. No failed stage and no stage with zero output.
2. Noise. Catalogue and inferred edges keep their models, so their outputs should match the baseline closely. How much they differ is the run-to-run noise to read the rest against.
3. Output per large-slot stage, file by file against the baseline: coverage, length, how many cross-file references resolve to a real file or symbol, module count and membership, concept count after dedup and anchor verification rate, audit findings that cite a real file and line.
4. A blind pairwise read of a sample (20 files, plus the concepts and the audit) by a model that is in neither run, and by Eric.

Limit of this test: deepseek's 1M window already holds nearly all of Labor Ethics, so it compares the models at about equal visibility. A repo between 1M and 3.5M tokens is needed to test the window. DebateHaus is about 2.8M tokens of tracked text (raw bytes divided by 3.5, before index exclusions). LinuxBrain is about 6M, which needs two passes on Savant. Eric's decision on 2026-12-15: this benchmark runs on Labor Ethics only; the window test on a larger repo is deferred.

Not confirmed in Subquadratic's documentation:

* The catalog caps Savant's output at 65,536 tokens. The Chat Completions and Models pages state only that input plus `max_tokens` must fit the 4M window. The cap decides how many calls a per-file stage needs.
* Whether cached input counts against the 5M input limits. Nothing read says it is exempt.
* The Models page, in its Markdown form, shows Savant's prices as Free. The catalog has $0.10 input, $0.01 cached and $0.50 output per million tokens.
