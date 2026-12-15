# Review of the 03 handoff (main pipeline and SubQ remediation)

Date: 2026-12-15
Reviews: [`03_MAIN_PIPELINE_AND_SUBQ_REMEDIATION_HANDOFF.md`](03_MAIN_PIPELINE_AND_SUBQ_REMEDIATION_HANDOFF.md)
Reviewed at: `9e7355f5` (`main`, same commit as `feat/p155e-main-pipeline-remediation`), against baseline `65ec9fd7`
For: the session that wrote the 03 handoff. Section 5 lists what it should research or fix.

## Scope of this review

This was a quick review, not a line-by-line audit of 3,700 changed lines.

* Read in full: the diffs of `deepening.py`, `concept_seeder.py`, `workers/__init__.py`, `prompt_budget.py`, `scheduler.py`, `llm_client.py`, `routers/system.py`, `audit_log.py`, `budget_enforcement.py`, `cost_estimation.py`, `build_orchestrator.py`, `orchestrator.py`, `pipeline_checkpoint.py`, `trace_routes/enrichment.py`, `concept_validate_prompt.py`, `concept_validate_swarm.py`, `concept_generate_prompt.py`, `docs_grounding.py`.
* Not read: `atlas/generator.py` (540 changed lines), `cluster.py`, `epistemic_enrichment.py`, `augmenter.py`, `group_reasoning.py`, `swarm_orchestrator.py`, `inferred_edges.py`, `batch_prompts.py`, `concept_synthesizer.py`, the custodian and goalposts files, and every UI file. Most of Wave 3 is therefore unreviewed here.
* Ran: the targeted test matrix and the full backend suite (section 4).
* Nothing was run against a live daemon or a live model.

## 1. What checked out

* Every commit hash in the handoff resolves. `main` is a fast-forward of the working branch and is 27 commits ahead of `origin/main`. Nothing is pushed.
* W1.1: `DeepeningLoop.run` raises on pause and cancel in the sequential path and in the pooled path. The pooled path's `except` clauses catch only `HoldPausedError` and `FutureTimeoutError`, so `PipelinePausedError` and `PipelineCancelledError` reach the caller (`deepening.py:606-650`).
* W1.2: `seed_concepts` re-raises all four control-flow exceptions, checks the cancel token before falling back to the sequential path, and passes the armed client through (`concept_seeder.py:220-263`).
* W1.3: `_bind_pipeline_abort` and the locality gate are applied inside `_get_llm_client_for_task`, `_get_llm_client` and `_get_coordinator_llm_client`, and stages 2, 3, 6 and 9 pass `project_root`, `slot` and `project_id`. Stages 2, 3, 6 and 9 had no locality gate before this change, so a local-only project could reach a cloud model there.
* W2.1: the always-reasoning reserve is added to the desired output and then clamped to `max_output`; `output_bounded_max_items` subtracts the reserve and keeps at least 4,096 usable tokens.
* W2.2: `release_request(refund_tpm=True)` removes the rejected attempt's entry from `_input_tpm_window`. The 400-strip loop makes at most three attempts and raises on a fourth 400.
* W2.4: `PUT /global/config` keeps `models`, `model_details`, `model_overrides`, `context_window` and `blocked` when the incoming endpoint object omits the key. A key that is present, such as `blocked: []`, still overwrites.
* W2.5: `get_token_usage` aggregates in SQL with no row limit.
* W3.2: removing the `[:2000]` and `[:1000]` chops in `concept_validate_prompt.py` does not overflow small models. The only caller, `concept_validate_swarm.py:457-466`, sizes excerpts by window (2,000 and 1,200 characters below 250K) and enforces an evidence budget.
* `pipeline_budget.record_usage` had no caller at `65ec9fd7`, so the Phase 26 throttle never saw usage. It does after this change, but only when `pipeline_config.budgets.enabled` is set. The default is still unlimited.
* The three p155e test files assert behaviour. They do not grep source text.

## 2. Findings

### 2.1 The destroy routes write a barrier and clear antibodies before they check for a running pipeline

`_selective_reset_with_barrier` (`trace_routes/enrichment.py:899-924`) writes the reset barrier, then clears the antibody store when asked, then calls `_selective_delete`. The running-pipeline check lives inside `_selective_delete` (`enrichment.py:835-846`). So `DELETE /projects/{id}/deep-enrichment/destroy` on a project with a live run returns 409 `PIPELINE_RUNNING` after it has already written an `enrichment`-scope barrier and wiped the project's antibodies. The barrier stays until the next deep enrichment run finishes stage 10, and it tells selfheal and the stage reuse paths to ignore outputs that were never deleted. `atlas_destroy` and `group_reasoning_destroy` have the same ordering without the antibody wipe.

`_scoped_full_reset` does this in the other order (pre-flight at `enrichment.py:1055-1072`, barrier at `:1076`). It also calls `_raise_if_rollback_in_progress`, which the helper skips. The REFERENCE contract says scoped resets refuse while a rollback holds the project's fence (§5.3a).

The handoff describes this change as aligning the routes with `_scoped_full_reset`'s signature. The routes no longer call `_scoped_full_reset` at all. No test covers the three routes; the only other reference is `packages/ui/src/api/client.ts`.

Confirmed by reading the code. Not reproduced against a daemon.

Suggested fix: run the pre-flight checks (rollback fence, running pipeline, live stage threads) before `write_reset_barrier`, and add one route test per endpoint that asserts a 409 leaves no barrier file and an untouched antibody store.

### 2.2 The budget start gate refuses without a reason and is missing from the pipeline contract

`_budget_blocks_start` (`orchestrator.py:2991`) is called from both group-start paths (`:2468`, `:3040`). When the admin-policy budget is exceeded, the start returns `False` and logs a warning. The locality gate, which sits one line above it, carries a reason to the route and the route answers 403 `MODEL_LOCALITY_BLOCKED` (REFERENCE line 218). The budget gate has no equivalent, so a Run click on an over-budget project does nothing visible.

`CLAUDE.md` requires a change to `REFERENCE_canonical-pipeline-behavior.md`, with a changelog row, whenever a pipeline action changes. This branch touched no file under `docs/` outside the Phase 155 folder. The contract should gain at least: the budget start gate, the Stage 9 and Stage 13 pause and cancel behaviour (a pause there used to record the stage as completed), the `STAGE_OUTPUTS` change in `pipeline_checkpoint.py`, and the new scope of `clear_project` (§5.3 describes it as dropping the project's runs).

### 2.3 The catalog request limit is a hard cap on cloud concurrency (decided 2026-12-15: seed discovery)

`ComputeSlot.dynamic_capacity` takes `min(base_cap, model_concurrent_limit)` for adaptive slots (`scheduler.py:296-297`). `model_concurrent_limit` comes from `caps.rate_limits.concurrent_requests`, which for `subq-savant-1.4` is the literal `10` in `model_capabilities_catalog.json:28`. `concurrency_limits.json:135-143` adds a tier row, "Org Default (10 concurrent)".

`docs/Phase82_CloudPipelineConcurrency/01_Latency_Aware_Discovery.md` rejects configured cloud concurrency ceilings: the ceiling is discovered from latency and 429s, and plan-tier numbers do not belong in code. An organisation whose SubQ limit is above 10 would be held at 10 until someone adds a `model_overrides.rate_limits` entry on the endpoint.

The handoff calls this a "ceiling hint", which undersells it. At `9e7355f5` it is a hard ceiling: capacity is the smaller of the two values, and it overrides a higher ceiling the user saved. The 5M concurrent-input-token and input-TPM limits from 155A are the same kind of catalog constant, but there is no discovery mechanism for token limits, so they are a different case.

The two options were: keep the hard cap as a documented exception for providers that publish a per-org limit, or seed discovery with the catalog value and let 429s move it.

Decision (Eric, 2026-12-15): seed discovery. The catalog value is where a fresh SubQ slot starts. It is not a ceiling. The scheduler's growth and 429 handling move the limit from there, as they do for every other adaptive cloud provider. R5 has the change this implies.

Two consequences to state in the handoff:

* An organisation whose SubQ limit is above 10 is no longer held at 10. It needs no `model_overrides.rate_limits` entry.
* An organisation whose limit is exactly 10 will get a 429 when queued demand pushes the limit past 10. The scheduler then learns a ceiling below the in-flight count at the rejection and holds it (`scheduler.py:1724-1740`). That probe is the price of discovery, and it is why 2.5 (what a rejected request costs in input TPM) matters more after this change.

### 2.4 Rate limits are stored per endpoint but overwritten per request from the calling model

`LLMClient` calls `configure_node_token_limits(..., overwrite=True)` before every request on an adaptive node (`llm_client.py:934-940`). With `overwrite=True`, a `None` argument clears the stored limit (`scheduler.py:1625-1639`). The node id is `cloud:{endpoint_id}` (`llm_client.py:748-754`), which every model on that endpoint shares.

On an endpoint that serves one rate-limited model and one model with no catalog limits, each request from the second model clears the 2D token gate, the TPM limit and the request ceiling, and each request from the first restores them. Whichever model called last decides the limits for both. `in_flight_input_tokens` keeps counting across the flips.

The SubQ endpoint in the runbook has one chat model, so the 4M benchmark is not affected. The Wave 3 test at `test_p155e_wave3_ultra_context_utilization.py:441-456` covers a model switch on one node. No test covers two models in use at once.

### 2.5 The TPM refund treats 5xx like 429

`release_request(lease.token, refund_tpm=True)` runs for every retryable status (`llm_client.py:1075`). A 429 means the provider rejected the request before counting it. A 5xx may arrive after the provider counted the input tokens. Refunding there undercounts the 60-second window, and with multi-megatoken prompts a single undercounted request is a large share of a 5M limit. The cost is an extra 429 and a retry, so this is low severity, but it is the opposite of the double-charge the fix was written for.

### 2.6 Smaller items

* `STAGE_BUILD_TYPES` excludes `BuildType.INDEX` as well as `ARCHEOLOGY` (`build_orchestrator.py:79-81`). The two orchestrator call sites (`orchestrator.py:2706`, `:5140`) therefore stop clearing a scope index build's slot, which they cleared before. No pipeline stage maps to `INDEX`, so this is probably fine, but the handoff only mentions archeology. Confirm it is intended.
* `max_source_chars` and `max_doc_chars` on `build_validate_prompt` have no caller that passes them.
* `estimate_usage_cost` uses the summed exact cost for a model as soon as any row for that model has `cost_usd`. Rows for the same model without `cost_usd` (older rows, or a failed cost lookup) then count as zero.
* `match_batch_results_by_id` gained path-key fallbacks (`file_path`, `file`, `path`). The handoff does not mention this change.
* The new `except Exception as exc: ... raise` in the sequential deepening path re-raises in every branch. It adds the partial write and nothing else, which is fine, but it reads as if some exceptions were swallowed.

### 2.7 Test coverage relative to the claims

The three p155e files hold 23 tests for 62 changed source and test files. Wave 3 has 6 tests for about 1,900 inserted lines, and one of them (`test_w3_stages_2_3_6_7_14_and_w35`) covers W3.4 and W3.5 together. Claims with no test that I could find: the three destroy routes (W1.5), the budget start gate (W2.5), pause propagation in stages 2, 6, 7 and 11 as run through the orchestrator (W1.4), and two models sharing one scheduler node (W2.2).

## 3. Corrections to the handoff text

* The status line says "Verified & Merged to `main`". Section 5 says "NEXT SESSION ONLY — DO NOT RUN BEFORE REVIEW & MERGE" and "Once this remediation branch is reviewed and merged". The merge happened before any review outside the authoring session. The status line should say which review it means.
* There are two sections numbered 5.
* The full suite was run at `75c932f8`. The tip is two commits later. The handoff should say the tip was covered only by the targeted run, or carry a full run at the tip (section 4 has one).
* "13 order-dependent tests passing in isolated runs" is offered as a reason to ignore them. The handoff does not show that the same 13 fail in a full run at `65ec9fd7`, and "order-dependent" is not established: the one ordering I tried did not reproduce the `test_augmenter.py` failure (section 4). A full run at the tip also has a 14th such failure that the handoff does not list. See research item R1.
* "Dev destroy routes ... align with `_scoped_full_reset`'s current signature" should describe what was built: a separate helper that does not call `_scoped_full_reset`.
* "`max_concurrent_requests` ceiling hint" describes a hard cap at `9e7355f5`. Once R5 is done it should say "discovery seed" (2.3).

## 4. Test runs from this review

Both runs at `9e7355f5` in the main checkout, with the handoff's commands.

Targeted matrix (the section 4 command plus `test_phase153_concept_capacity.py` and `test_llm_task_resolver.py`): 199 passed, 3 failed in 6.7 s. The 3 failures are `test_llm_task_resolver.py::TestStructuredMode` (`test_inferred_edges_falls_back_to_small`, `test_enrichment_falls_back_to_small`, `test_returns_none_when_nothing_configured`), the ones the handoff lists as pre-existing. Two of them fail because the resolved client is `qwen3:32b` where the test expects `qwen3:4b` or no client, which looks like the test reading this machine's real LLM config. The same 3 fail at `65ec9fd7` (run from a `git archive` of that commit's `src/prep` and `tests`: 32 passed, 3 failed), so they are pre-existing.

Full backend suite (`--deselect tests/test_swarm_stress.py::TestLiveCloud tests/`): 39 failed, 6805 passed, 29 skipped, 4 deselected, 3 xfailed in 756 s. The handoff's numbers predict 38 at the tip (40 at `75c932f8` minus the 2 fixed in `0361c726`). The 39 split as follows.

* 25 fail when their file is run alone. They are the 25 the handoff lists. I ran the same 20 files one at a time from a `git archive` of `65ec9fd7`, and the same 25 tests fail there by name, with no test failing in one tree and passing in the other. The "25 pre-existing" claim holds.
* 13 fail only in the full run and pass when their file is run alone: 6 in `test_mcp_server.py`, 6 in `test_phase145_run_session.py`, 1 in `test_augmenter.py`. These are the 13 the handoff calls order-dependent.
* 1 fails only in the full run and is not in the handoff: `test_phase153_concept_capacity.py::test_generate_on_auto_is_throttled_by_the_gate_and_grows_it` (`:291`, "5 -> 6: one round of successes with a queue"). It passed in the targeted matrix and 5 times out of 5 alone. It tests adaptive concurrency growth in the scheduler, which this branch changed.

Two probes on the 14 full-run-only failures, both at the tip:

* Running the 65 files that come before and include `test_augmenter.py`, in full-run order, gives 4 failures (the pre-existing ones in those files) and `test_augmenter.py` passes. The same run from the `65ec9fd7` tree gives the same result. So that failure does not come from the files that run before it.
* Running each of `test_augmenter.py`, `test_mcp_server.py` and `test_phase145_run_session.py` together with each p155e test file, and with the p155a to p155c files, gives no failures in the three files. The test files this branch added do not break them, at import or by running first.

I did not run the full suite at `65ec9fd7`, so I cannot say whether the 14 also fail in a full run there.

## 5. Items for the original session

R1. Establish the baseline for the 14 full-run-only failures (section 4). Run the full suite at `65ec9fd7` with the same command and diff the failure list against the list at the tip. Section 4 rules out two causes: the files that run before `test_augmenter.py`, and the test files this branch added. What is left is load or timing sensitivity, or a test that runs between `test_augmenter.py` and the two later files. Give `test_generate_on_auto_is_throttled_by_the_gate_and_grows_it` its own answer: it is not in the handoff, and it exercises scheduler growth, which this branch changed (`model_concurrent_limit`, `overwrite=True`).

R2. Done in this review. The 25 failures are the same tests by name at `65ec9fd7` and at the tip (section 4). Correct the handoff's count for the tip from 38 to 39.

R3. Fix 2.1 and add the route tests. Decide whether the three routes should call `_scoped_full_reset` or keep the selective helper, and say why in the handoff.

R4. Give the budget start gate a reason and a route answer (2.2), then update `REFERENCE_canonical-pipeline-behavior.md` with a changelog row for everything listed in 2.2.

R5. Decided: seed discovery, no hard cap (2.3). Implement it:

* Remove the `min(base_cap, model_concurrent_limit)` clamp from `ComputeSlot.dynamic_capacity` (`scheduler.py:296-297`).
* Use `caps.rate_limits.concurrent_requests` as the starting `current_limit` of a fresh adaptive cloud slot, in place of `_ADAPTIVE_INITIAL_LIMIT` (5, `scheduler.py:1557`). A user ceiling (`max_concurrent > 0`) and a hydrated `ConcurrencyStore` record keep precedence over it, as they do over the default seed (`scheduler.py:551-606`).
* Do not put the catalog value in `discovered_ceiling`. A held ceiling blocks growth until the hold expires (`scheduler.py:1458-1466`, `:1510-1511`), which would be the cap again under another name. This is my reading of "seed"; say so in the handoff if you choose otherwise.
* The catalog value is known per model and the slot is per endpoint (2.4). Apply the seed once, when the slot is created or first learns its model, not on every request. That also takes the request dimension out of the `overwrite=True` path R6 covers.
* `test_p155e_wave2_subq_scheduler_cost.py::test_scheduler_refund_tpm_on_retry_and_concurrent_requests_hint` pins the clamp ("Cap requests via concurrent_requests hint even when user saved 20", `:83`). Replace that half of it. New tests: a slot with a catalog value of 10 starts at 10 and grows past 10 under queued demand; a 429 lowers and holds it; a user ceiling of 4 wins over a catalog value of 10; a user ceiling of 20 is not pulled down to 10.
* `concurrency_limits.json:140-142`: the `auto_detect_reason` text says "10-concurrent org ceiling", and the tier row "Org Default (10 concurrent)" feeds the plan dropdown (`GET /llm/plan-limits`, `PlanDropdown.tsx`). The other adaptive providers have `"tiers": []`. Check what the dropdown selects for a new SubQ endpoint. Auto has to be the default; a tier the user picks is a user ceiling and is allowed.
* In the 4M benchmark output, record the limit the scheduler reached and any 429s, so the result says what concurrency it ran at.
* Handoff text: "ceiling hint" becomes "discovery seed".

R6. For 2.4, decide where per-model limits belong: keyed by (node, model) in the scheduler, or resolved per request without mutating shared slot state. Add a test with two models on one node in flight at once.

R7. For 2.5, check what SubQ counts against input TPM on a 5xx. If the provider documents it, follow that. If not, refund on 429 only.

R8. Wave 3 needs a second reviewer. This review did not read `atlas/generator.py`, `cluster.py`, `epistemic_enrichment.py`, `augmenter.py`, `group_reasoning.py` or `swarm_orchestrator.py`. The question to answer for each: does a 32K local model get the same prompt sizes it got at `65ec9fd7`?

R9. Fix the handoff text per section 3.

## 6. Follow-up status (2026-12-15, evening)

The original session answered R1 to R9 on `main` in `af9dfdde`, `833f3469` and `129292a8`, and recorded the results in the 03 handoff (`a0799aa9`).

Checked by this reviewer afterwards, at `e32444f3`:

* The targeted matrix from the 03 handoff, without `test_concepts_overhaul.py`: 221 passed, 0 failed.
* R5 as landed. `ComputeSlot.dynamic_capacity` no longer reads a model limit, `seed_adaptive_initial_limit()` seeds a fresh Auto slot once, and the `subquadratic` row in `concurrency_limits.json` has `"tiers": []`.

Not checked by this reviewer: the rest of the two fix commits (about 1,370 added lines), and the full suite at the new tip. The 03 handoff reports 38 failures at `65ec9fd7` and the same 38 by name at `129292a8`.

Open before the SubQ benchmark:

* The saved Subquadratic endpoint has `cloud_concurrency: 20`. A user ceiling takes precedence over the seed, so the slot starts at 20, twice the published limit of 10. Re-save the endpoint as Auto (`cloud_concurrency: 0`).
* The PowerMateReborn result on disk is from 2026-12-09, before Wave 3. Its catalogue telemetry records a 13,647-token model window for `glm-5.3-flash:cloud`; the same model on this code records 307,450. Comparing it with a SubQ run would mix the code change with the model change. It needs a fresh run on the Ollama Cloud models first.
* A rerun overwrites `.sourceprep/`. Copy the baseline folder aside before the SubQ run.

The first live run on this code is Labor Ethics (`/Volumes/Thunderbolt/AI/bad-abuse`), started by auto-run at 18:18 on the Ollama Cloud models. Fast sync completed in 90 seconds with 262 of 263 catalogue items parsed. Deep enrichment was in progress when this was written.
