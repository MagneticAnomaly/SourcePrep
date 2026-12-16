# SubQ benchmark setup and deferred items

Date: 2026-12-15, 18:35 EST
Follows: [`05_REVIEW_OF_03_HANDOFF_2026-12-15.md`](05_REVIEW_OF_03_HANDOFF_2026-12-15.md)

## State of the daemon and config

The daemon on `:8400` was started at 18:10 EST and reports no source change since.

The Subquadratic endpoint is saved as Auto (`plan_tier: "auto"`, `cloud_concurrency: 0`). It had a saved value of 20. After the save the scheduler slot reads `max_concurrent: 0`, `current_limit: 5`, mode `jumpstart`. The first Savant request should seed it to 10 (`seed_adaptive_initial_limit`); that has not been observed live.

Slots are unchanged, all on the Default Ollama endpoint:

| Slot | Model |
| :--- | :--- |
| small, coordinator | `glm-5.3-flash:cloud` |
| large | `deepseek-v4-pro:cloud` |
| code | `kimi-k2.7-code:cloud` |

## Where the 20 came from

It is a value saved in `ui_config` for that endpoint, present since at least 2026-12-11. The endpoint form writes its concurrency field for any cloud endpoint (`EndpointManager.tsx:137`). It is not a number Subquadratic publishes and not a constant in the code.

The only Subquadratic number in the code is the published limit of 10 concurrent requests, in `model_capabilities_catalog.json`. Since `af9dfdde` it is a starting value and not a ceiling.

No limits API is called. An adaptive endpoint's limit moves on demand, on 429 and 503 rejections, and on rate-limit response headers when the provider sends them (`x-ratelimit-remaining-requests`, `llm_client.py:1600`). The 02 audit records that Subquadratic sends no `Retry-After` or `x-ratelimit-*` headers on a 429 and does not charge for the rejected request. For this provider the limit is therefore learned from rejections alone.

## Saved baselines

Under `tests/eval/results/p155_subq_benchmark/` (git-ignored, on this machine only). Each holds a full copy of the project's `.sourceprep/` as `sourceprep_snapshot/`, checked against the source with `diff -rq`.

* `PowerMateReborn_current-models_2026-12-09/`: the result from 2026-12-09, before Wave 3. 224 files, 6 MB.
* `LaborEthics_current-models_2026-12-15/`: the run of 2026-12-15 18:18 on this code. 94 files, 56 MB. It took 13.2 minutes, every stage completed, and no stage had zero output.

## The SubQ run

1. Set the large slot to the Subquadratic endpoint and `subq-savant-1.4`. Leave the other slots.
2. Rebuild the test project from scratch.
3. Copy its `.sourceprep/` next to the baseline before anything else runs.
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
