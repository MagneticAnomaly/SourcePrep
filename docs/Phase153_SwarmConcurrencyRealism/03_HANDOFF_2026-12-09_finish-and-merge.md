# Phase 153 handoff: finish the repair, then merge

Written 2026-12-09 for the next agent. The session that ran this work stopped when its implementer agent hit a usage limit part-way through the second repair round. You need nothing from that session; everything is in this file and in git.

## Status

**Not mergeable yet.** One repair round is done and independently reviewed. The second review found four blockers. The second repair round had barely started when work stopped.

| Step | State |
|---|---|
| Draft committed as found | Done: `cb6a353e` |
| Independent review of the draft | Done: 13 findings, 10 reproduced by probes |
| Repair round 1 and the provider generalization | Done: 9 commits, `69946935` to `b1d13ff9` |
| Independent re-review | Done: all 13 fixed; 4 new blockers, 5 minors |
| Repair round 2 | **Not done.** Only `88c4b9d9` landed (a test re-anchor). Everything in "Remaining work" below is open. |
| Third independent review | Not started. Required before merge. |
| Merge to `main` | Not started |

Eric's instruction: finish this, merge it if the work is complete, then start the Phase 145 live verification. Do not push without his explicit word.

## Where things are

- **Branch:** `feat/p153-frontier-byok`, tip `88c4b9d9`, 11 commits on top of `02a71c45`. The worktree at `.claude/worktrees/p153-frontier-byok` is clean. `node_modules` is symlinked into it for the UI tests.
- **"Base"** in this file means `cb6a353e~1` (`02a71c45`), the code before Phase 153.
- **`main`** has moved 6 commits past the branch's base (tip `a78e9563` when this was written). Three files changed on both sides: `src/prep/core/llm_client.py`, `src/prep/api/routers/compute.py`, `packages/ui/src/index.ts`. Expect conflicts when you rebase.
- **What was built** is described section by section in `02_FRONTIER_BYOK_IMPLEMENTATION_PLAN.md` on the branch (not the copy in the main checkout, which is the draft's older version). Read it first.

### The main checkout still holds the draft, and another stream is built on it

The Phase 153 draft files are still uncommitted in the main checkout. Most are byte-identical to `cb6a353e`. Four are not:

| File | State in the main checkout |
|---|---|
| `src/prep/core/concept_validate_swarm.py` | +385 / −32 against `HEAD`, edited 2026-12-08 23:59 |
| `src/prep/core/concept_generate_swarm.py` | +27 / −3, edited 2026-12-09 00:11 |
| `src/prep/services/pipeline/workers/__init__.py` | +85 / −10, edited 2026-12-09 00:00 |
| `src/prep/core/llm_client.py` | differs from both the draft and `HEAD`; `main` changed it in `457410a7` |

The first three belong to a separate, active stream: the **concepts overhaul** (`docs/handoffs/2026-12-08-concepts-overhaul-findings-and-prompt-architecture-plan.md`, new `src/prep/core/concept_editorial_curator.py`, `tests/test_concepts_overhaul.py`, all uncommitted). It is layered on the draft's version of the Concepts worker and calls `WorkerFactory._concepts_capacity`, which this branch deleted and replaced with `_concepts_fanout`.

**Do not restore, overwrite or delete those files in the main checkout.** Doing so destroys someone else's uncommitted work. See "Merge procedure" for how to handle them.

The running daemon loads the main checkout's working tree. Since its last restart it runs the unrepaired draft plus the concepts-overhaul edits, not this branch.

## Rules

From Eric, for this phase:

1. **Ollama is done.** Ollama Cloud (fixed plan concurrency, never lowered by a 429, a plan change takes effect at once) and local Ollama must behave exactly as on base. Do not edit the Ollama tier table. Its 1/3/10 values are the older plan structure; Ollama's pricing page now lists 3 concurrent requests for Pay-as-you-go and Pro and 10 for Max and Team. Eric has been told and has not asked for a change.
2. **Cloud concurrency is discovered, never hard-coded from plan tiers.**
3. **One adaptive strategy for every cloud endpoint that is not Ollama Cloud**, with an optional user-set ceiling. A new provider must need no code change.
4. **No settings migration.** A saved `cloud_concurrency > 0` is a hard ceiling. `0` means Auto.

Working rules:

- Work in a worktree. Never `git stash`, never `git commit --amend`, never push without Eric's word. Commit per logical unit. No `Co-Authored-By` trailer and no "Generated with" line.
- **Never make a real provider call.** `tests/test_swarm_stress.py::TestLiveCloud` sends real requests through local Ollama to Ollama Cloud whenever Ollama is listening, which it is on this machine. On this branch those tests need `PREP_LIVE_TESTS=1`; never set it. On `main` they are not gated yet, so always pass `--deselect tests/test_swarm_stress.py::TestLiveCloud` and never collect that file by glob.
- Never call or restart the daemon on :8400 as part of this work.
- Run Python tests as `PYTHONPATH="$PWD/src:$PWD" /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest -q -p no:cacheprovider <files>` from the worktree. UI: `npm --workspace=packages/ui run test -- --run <paths>` and `npm --workspace=packages/ui run typecheck`; dashboard: `cd src/prep/dashboard && npx tsc --noEmit -p .`.
- Tests must not monkeypatch an attribute a fixture already patched, and at least one test per seam must use the real scheduler, slot and request gate.
- Use a separate agent, or a fresh context that has not seen the implementation being written, for the review. Each review round here found defects the author's own tests passed over.

## What the branch does

- **One authority for provider behaviour.** `src/prep/services/pipeline/provider_profile.py` maps an endpoint to a profile. `src/prep/data/concurrency_limits.json` (version 2) carries the behaviour: `capacity_model` is `fixed_plan` for `ollama_cloud` only, `adaptive` for every other cloud entry (Google and Kimi included), and `local`. It also carries match rules, a default entry for unknown cloud hosts, and the list of local host forms.
- **One slot definition.** `ComputeSlot.capacity_model` replaces the draft's two flags. The scheduler's `CLOUD_PROVIDERS` set is gone.
- **Cloud or local by host.** An OpenAI-compatible endpoint is cloud only on a clearly public host. Hosts are classified by name and address form, never resolved by DNS.
- **Adaptive discovery tied to load.** The limit grows only while requests wait at the gate, in steps of `max(1, limit // 8)`, and never above `ceil(1.25 × peak in-flight)`. A Custom value bounds the limit, the seed, hydration and what is persisted.
- **Retries.** `src/prep/core/cloud_retry.py` classifies each response as `success`, `rate_limited`, `transient` or `neutral`. A retry wait releases the gate lease and can be aborted.
- **Concepts stage.** On an adaptive endpoint it submits every task and the request gate throttles them. Other endpoints keep base pool sizes (Generate 3, Validate 5).
- **UI.** `packages/ui/src/components/llm/providerProfile.ts` reads the same table. `tests/fixtures/provider_profile_cases.json` is asserted by both pytest and vitest so the two matchers cannot drift.
- **Ollama characterization.** `tests/test_p153_ollama_characterization.py` compares 21 scenarios against `tests/fixtures/p153_ollama_baseline.json`, generated from base by `tests/p153_characterize.py`. The reviewer regenerated it independently and found no differences.

Measured on `b1d13ff9`: the draft's 13 backend files 343 passed; six new Phase 153 files 269 passed; `packages/ui` 704 passed; both typechecks and the dashboard build clean. The full Python suite (live tests excluded) showed nothing newly failing except the three hold-guard anchors that `88c4b9d9` then fixed.

## Remaining work: repair round 2

The reviewer's probe scripts for this round were in a session scratch folder that has since been deleted. Rebuild them as regression tests from the descriptions here.

### Blocker 1. Auto does not settle on a low-capacity account

Auto is the recommended setting, and on small accounts it does worse than base. The reviewer simulated a Concepts-style workload with the real scheduler, request gate, retry and reporting code against an in-memory provider with compressed time. Cells are items completed / items failed. "Base" is the pre-153 default for the same endpoint: a gate of 3 or the custom value, a pool of 5, and retries of 5 s then 10 s that hold the lease.

| Provider | Setting | Branch | Base |
|---|---|---|---|
| Takes 1 at once | Auto | 11 / 49 | 30 / 30 |
| Takes 1 at once | Custom 1 | 60 / 0 | 50 / 10 |
| Takes 2 at once | Auto | 23 / 37 | 47 / 13 |
| 20 requests per minute, no `Retry-After` | Auto | 40 / 60 | 87 / 13 |
| 20 requests per minute, `Retry-After` to window end | Auto | 28 / 72 | 88 / 12 |
| 20 requests per minute | Custom 1 | 100 / 0 | 100 / 0 |
| 3 per minute and 1 at once (Kimi's lowest tier) | Auto | 3 / 12 | 6 / 9 |
| 3 per minute and 1 at once | Custom 1 | 6 / 9 | 9 / 6 |
| Healthy, takes 10 | Auto | 400 / 0 in 3.3 min | 400 / 0 in 9.5 min |

Causes, with locations on `b1d13ff9`:

- The limit has a floor of 3 (`scheduler.py` near 1522 and 1611).
- A rejection with in-flight under half the limit only pauses growth (near 1600–1606).
- A retry wait releases the lease and the gate hands it to another request at once (`llm_client.py` near 848–859).
- The Concepts stage submits everything on up to 32 threads.
- A `Retry-After` longer than 30 s is not waited for (`cloud_retry.py` near 210).

A failed item surfaces as `requests.HTTPError`. Validate archives those candidates and Generate still marks itself fresh.

Decisions already made for the fix:

- **Auto can go down to 1.** Remove the floor of 3 for adaptive endpoints. When capacity is under 3, swarm stages use their existing non-swarm fallback.
- **A rate-limit rejection always lowers something.** With in-flight well below the limit, bring the limit down to what is in flight. Rejections that continue at or below in-flight reduce it multiplicatively, down to 1. Recovery stays slow and gated on demand.
- **A rate limit paces the whole endpoint.** After a rejection, the endpoint's gate admits no new request until the hint has passed (`Retry-After` when present, otherwise the backoff). A retry that released its lease must not let another request straight in.
- **Honour hints of at least a full per-minute window.** Raise the single-wait cap to cover 60 s windows. Keep a total bound and keep the wait abortable.
- **A rate-limited item waits and succeeds.** Bound rate-limit retries by total elapsed time per request, not by two attempts. Keep the small attempt bound for 5xx and timeouts. State the chosen bound in the plan doc.

Acceptance: rebuild the simulation. In every low-capacity row, Auto completes at least as many items as base with no more failures. Custom 1 is not worse than base. The healthy row stays clearly faster than base.

### Blocker 2. Limits learned before Phase 153 hydrate unbounded on Auto

`scheduler.py` near 555–576 bounds a hydrated limit by the floor and the user's ceiling only, and Auto has no ceiling. Reproduction: on base, an OpenAI endpoint on "Auto-detect" ran 600 healthy calls and persisted a limit of 320. The branch then starts at 320, hands a swarm budget of 320, and admits 320 at once. Against a provider that takes 10, a hydrated 320 on 32 threads ended 150 completed / 50 failed and stayed at 320; a fresh Auto ended 200 / 0 at a limit of 9.

Fix both halves. Give the persisted record an algorithm version and ignore records without the current one. Make the limit converge downward: it must not stay above `ceil(1.25 × peak in-flight)` after a full round, and blocker 1's rate-limit rule must bring it down.

### Blocker 3. A pause or hold during Concepts truncates the output and records the stage complete

`_bind_pipeline_abort` (`workers/__init__.py` near 1653–1674) aborts calls waiting at the gate. The worker then invalidates the manifest and returns a normal result (near 1865–1870 and 1936). `build_orchestrator.py` near 420–437 marks that COMPLETED, the pipeline records the stage, and Resume does not run it again. Base ignored pause and holds here and finished every call. Reproduction: 20 candidates, a hold after 3 calls, 3 saved and 17 dropped with a normal return. Separately, abort is not consulted when capacity is free, so a cancelled run still sent 8 of 8 calls.

Fix: an abort must produce the pipeline's existing outcome for its cause. A hold follows the hold-pause contract from Phase 145 M3c Gate 1 (see how other workers return a paused result or raise `HoldPausedError`; the contract is in `docs/Phase145_Pipeline-UI-Reliability/PROPOSAL_m3c-soft-hold-pause-v1.md`, Gate 1). A user pause pauses. A cancel cancels. It never completes. Consult abort before every dispatch. State whether the stage re-runs or resumes afterwards and what happens to candidates already validated. Add a test that drives the real `_concepts_worker` through a hold and through a cancel. Because this changes what a stage outcome can be, `CLAUDE.md` requires a REFERENCE changelog row in the same change.

### Blocker 4. `OverflowError` in the hold arithmetic

`scheduler.py` near 1614–1621 computes `60.0 * 2 ** (n - 1)` with an unbounded `ceiling_confirmations`. It overflows at n = 1025, about 51 minutes of rejections 3 s apart on Custom 1. After that every rate-limited report raises and the ceiling and hold bookkeeping stop. Bound the exponent, cap the counter, and test well past the cap.

### Minors (all small; fix them in the same round)

5. **A stated ceiling starts at the ceiling.** A saved tier or Custom N on an adaptive endpoint starts discovery at N and backs off below it. Today it starts at 5, so Gemini tier 10 gets a swarm budget of 5 and Kimi tier 50 needs 424 successes to reach 50. Auto keeps its conservative start.
6. **Local endpoints exactly as base.** A local OpenAI-compatible or LM Studio server with stored `cloud_concurrency` 8, 10 or 16 now admits that many at its gate; base admitted 5 (`scheduler.py` near 279–281). Restore base behaviour and add those cases to the characterization.
7. **Host classification.** Add the LAN suffixes `.fritz.box`, `.home`, `.corp`, `.intranet`, `.localdomain`. Handle `127.1`, `0x7f.0.0.1`, `//host` and invalid octets such as `256.1.1.1`. The TypeScript and Python matchers disagree on those four; make them agree and add the cases to the shared fixture.
8. **Strict gate.** On an adaptive slot a call now waits at the gate with no 120 s escape. `remove_node` strands such waiters forever: wake them and fail them cleanly. Chat and agent calls that carry no pipeline abort hook must get a bounded wait ending in a clear typed error, without bypassing the ceiling.
9. **Tests.**
   - `tests/test_p153_retries_and_gate.py` followed by `tests/test_queue_status_state.py` fails twice with `KeyError`, because `src/prep/api/routers/queue.py:24` binds the scheduler singleton at import while it is monkeypatched. Remove the order dependence.
   - `test_a_learned_ceiling_never_goes_under_the_swarm_floor` and `test_a_request_that_needs_no_retry_ignores_abort` assert the behaviours behind blockers 1 and 3. Rewrite them.
   - `tests/test_p153_hygiene.py::test_live_cloud_tests_still_need_ollama_when_opted_in` sets `PREP_LIVE_TESTS` inside the test. Make sure it cannot reach the network, or remove it.
   - Cover more than 8 ceiling confirmations.
10. **Dashboard.** `ConcurrencyHealth.tsx`'s reason union lacks the new history reasons (`growth_paused`, `user_ceiling`, `config_reset`, and any you add), so they render without tone or arrow.

### Added by `main` moving

11. **Rebase onto `main`** and resolve `llm_client.py`, `compute.py` and `packages/ui/src/index.ts`. `457410a7` added about 100 lines to `llm_client.py`; check that its new code reports throughput and retries through the branch's shared path, not around it.
12. **A fourth copy of the provider rules.** `91833e24` added a new AI Models settings page. Its `packages/ui/src/components/llm/models/provider-capacity.ts` says it "mirrors the rules in EndpointManager", and `ProviderSheet.tsx` renders `PlanDropdown` from it. Convert both to `providerProfile.ts` and the limits table, and extend `tests/test_p153_hygiene.py`'s guard (or add a vitest equivalent) so no UI module keeps its own provider map.
13. **Re-check the hold-guard anchors.** `tests/test_llm_direct_sites_hold_guarded.py` pins `llm.generate` call sites by line number in `cluster.py`, `group_reasoning.py`, `atlas/generator.py` and `concept_seeder.py`. Re-run it after the rebase and after any edit to those files.

## Merge procedure

1. Finish round 2 on the branch. Update `02_FRONTIER_BYOK_IMPLEMENTATION_PLAN.md` to match.
2. Get an independent review of `b1d13ff9..HEAD` and of the rebase result. Ask it to attack the low-capacity simulation, the strict gate, lease accounting during retry waits, the abort-to-pause path, and Ollama's unchanged behaviour. Repeat repair and review until the verdict is "ready to merge".
3. Run the full Python suite on the branch with `--deselect tests/test_swarm_stress.py::TestLiveCloud`, and compare failures by test id with `main` run the same way. `main` carries about 50 failures that predate this work, and the branch already fixes about a dozen of them (scheduler and request-gate tests). A Playwright-based file (`tests/test_phase145_invariants.py`) errors as a block under heavy machine load and passes alone.
4. Run the whole `packages/ui` suite, both typechecks, and the dashboard build.
5. **Sort out the main checkout before merging.** A fast-forward fails while the draft files are dirty there.
   - For each draft file that is still byte-identical to `cb6a353e` (compare with `git show cb6a353e:<path> | cmp - <path>`), restoring it to `HEAD` loses nothing, because the draft is committed.
   - The concepts-overhaul files are different. Agree with Eric, or with whoever owns that stream, on the order: either that stream is committed to its own branch first and rebased onto the Phase 153 result, or it waits and is re-applied after the merge. Either way `workers/__init__.py`, `concept_validate_swarm.py` and `concept_generate_swarm.py` need a three-way merge whose common ancestor is the draft (`cb6a353e`), and its use of `_concepts_capacity` must move to `_concepts_fanout`.
   - Never stash, and never check a file out over uncommitted work that is not in a commit somewhere.
6. Fast-forward `main` (rebase first if it moved). Commit locally only.
7. Tell Eric it is merged, what the reviews found, and that the daemon must be restarted to pick it up. Ask before pushing.

## After the merge

- **Docs that describe the old behaviour:** `docs/Phase119_ConcurrencyStability/05_Cross_Provider_Concurrency_Design.md` still says Gemini and Kimi are fixed-cap and describes the 24-hour lock. The docs-site pages `websites/apps/docs/src/app/guides/models/page.tsx` and `guides/byok-batching/page.tsx` describe plan tiers. Contract changes to record: `GET /llm/plan-limits` is version 2 with `capacity_model`, `match`, `default_cloud_provider`, `default_local_provider` and `local_hosts`, and no `discovery_mode`; scheduler status nodes gain `capacity_model`, `waiting_requests` and `saw_predictive_headers`; retries cover 408, 429, 5xx and 402 with a hint, and no longer 409; Azure and Gemini now retry and report.
- **Deferred by design, for a later phase:**
  - Group reasoning, clustering, atlas and audit size their pools from capacity, so only the Concepts stage drives discovery.
  - `abort_check` is bound for Concepts only.
  - The endpoint fingerprint that triggers a reset is kept in memory only, so an API key changed while the daemon is stopped keeps the learned limit.
  - Endpoint API keys are visible in the DOM of the endpoint editor despite the password input type. This predates Phase 153.
- **Owner decision still open:** candidates that Validate never reached (timeout or abort) are not saved, and the Generate manifest is dropped so the next run regenerates. The alternatives were archiving them or sending them to triage.
- **Then Phase 145 live verification**, which Eric wants next. See `docs/Phase145_Pipeline-UI-Reliability/ROADMAP_state-ownership_2026-10-06.md` and `HANDOFF_2026-11-17_regressions-and-coordination.md`. Nothing in the pipeline has been verified against a live daemon since 2026-10-29. The daemon must run merged code first.

## Provider facts behind the design

Researched from provider documentation on 2026-12-04. The full report was not saved; this table is what the design relies on.

| Provider | On exceeding the limit | `Retry-After` | Notes |
|---|---|---|---|
| Ollama Cloud | Queues server-side; a 429 is reported only after about 5 minutes | Not found | The only provider that queues. A fixed plan ceiling is correct. |
| OpenAI | 429; 503 when overloaded | Sometimes | Failed requests count against the per-minute limit. A separate 429 fires for ramping up too fast. Billing 429s never clear by waiting. |
| Anthropic | 429; 529 when overloaded | Not on every 429 | Ramp limits return 429 under the steady-state limit. May send `x-should-retry`. |
| Google Gemini | `429 RESOURCE_EXHAUSTED`; 503 | Not found (a delay in the error body is reported) | No rate-limit headers. |
| OpenRouter | 429; 402 `in_flight_budget_exhausted` | On that 402, and on 429 only when every upstream gave a hint | No rate-limit headers on success. Other 402s are not retryable. |
| Moonshot / Kimi | 429 `rate_limit_reached_error` | Described, header not named | Publishes a concurrency number per tier. The lowest tier is reported as 1 at once and 3 per minute. |
| DashScope (Qwen) | 429 with several codes | Not found | Burst limit returns 429 under the per-minute limit. Its `insufficient_quota` is a retryable token-rate throttle. |
| DeepSeek | 429 above a high concurrency cap | Not found | Below the cap it holds the connection open for up to 10 minutes, so load shows up as latency. |
| Groq, Mistral, Together, xAI | 429 (Together also 503) | Groq and Mistral yes; others not found | — |

Conclusions the code depends on: use `Retry-After` when present and back off with jitter otherwise; some throttles are 402, 503 or 529; some 429s never clear, which bounded retries handle well enough without per-provider error tables; fast probing is punished, so discovery grows slowly.

## Review history

**Review 1, of the draft `cb6a353e`.** All fixed in round 1 and pinned by tests on the branch:

1. Auto growth not tied to in-flight load (a limit of 640 from single-flight successes).
2. One failure with one request in flight dropped Auto to 1 and locked it for 24 hours.
3. OpenAI-compatible endpoints addressed by name classified as cloud.
4. Non-retryable 4xx counted as success for growth.
5. Two capability flags with conflicting readers.
6. Ollama behaviour changed (local throughput ignored, Concepts pool sizes).
7. A branch released a lock it never acquired.
8. Retry waits held the gate lease, could not be cancelled, and could last 90 s.
9. The Concepts stage could not drive discovery and keyed on provider name.
10. Provider-prefix paths treated compatible endpoints as local.
11. Reset gaps on key change and on two of three save paths.
12. Tests passing for the wrong reason.
13. Jumpstart exceeded a Custom ceiling in the stored limit.

The reviewer also established that the old F-74 deadlock cannot recur (`_lock` is an `RLock`, and the scheduler never calls the orchestrator).

**Review 2, of `b1d13ff9`.** Confirmed all 13 fixed and Ollama base-identical in the characterized scenarios. Found blockers 1–4 and minors 5–9 above. Verified sound: no lease leak across 600 mixed calls; across 20,000 random steps per ceiling the limit never exceeded Custom, growth never passed `ceil(1.25 × peak)`, and the swarm budget never exceeded the gate.
