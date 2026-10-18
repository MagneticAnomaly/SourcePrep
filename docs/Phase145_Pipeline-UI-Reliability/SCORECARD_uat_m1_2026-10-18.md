# Phase 145 UAT Scorecard — 2026-10-18 (M1 live verification)

> **CONTEXT.** v2 Task 10 for milestone M1 (pipeline state re-centering), run after `phase145-m1` was fast-forwarded into `main` at `88404699`. The daemon was restarted on that code at 16:15:49Z, which the stale-daemon guard had flagged as 6 changed sources. The dashboard dev server on :5274 was restarted and confirmed to serve M1 modules. The queue held one paused run (warp `fast_sync`, a long-parked hydrated pause), which re-hydrated across both restarts. PowerMateReborn's repo had pre-existing local changes (`.DS_Store`, `.gitignore`, untracked tool dirs); they were recorded and not touched. Op-1's start wrote an untracked `AGENTS.md` at 16:18:10Z. That is the product's rules generator, which writes missing rules files at pipeline start; the harness did not write it. It was left in place. No orphaned `prep_smoke_tick.py` remained.
>
> **Task 10 record.**
> - **Step 1, full suites** (branch HEAD `88404699`, identical to main):
>   - Python: 5442 passed, 57 failed. All 57 are in the main-at-`4505e0b6` baseline list; 0 new.
>   - packages/ui vitest: 557/557. Dashboard vitest: 53/53. Both `tsc` runs clean.
>   - Lint unchanged (3 errors + 4 warnings, pre-existing).
>   - Ruff: +1 finding, the deliberate `UP006`. Mypy: no new errors.
> - **Step 2, restart:** done.
> - **Step 3, payload smoke:** `/pipeline/status` carries `last_runs` and `zero_output_stages` on every project. On PowerMateReborn after the restart, all three groups were served from the journal and `zero_output_stages` was `[]`.
> - **Step 4, this session:** see Results and Triage below.
> - **Step 5, restart check (17:09:44Z):** with the dashboard open, rows were recorded before and after a daemon restart. They were identical on all three projects checked:
>   - PowerMateReborn: no live runs after the restart; all 15 rows complete from the journal, including antibodies with count 0.
>   - smoke-test: all 15 complete; antibodies count 0, from the journal.
>   - Applivation-Android: catalogue `error` from its journaled 2026-08-20 failure (an LLM pre-flight error), before and after.
>   - Before M1, an antibodies count of 0 rendered "Not run" (§2n) and the failed catalogue rendered from cold state.
>   - The zero-output warning half of Step 5 could not be exercised live: no project had a stage in `zero_output_stages`. It is pinned by the behavioral tests.

**Project:** `6955793f-d824-4e1c-8cb6-417a08bd6669`
**Iterations per op:** 1
**Operations:** Op-1, Op-2, Op-3, Op-4, Op-5
**Session id:** 2026-10-18T161751Z
**Out root:** `tests/eval/ui_smoke`
**Iterations recorded:** 5/5 (complete)

**Status legend:** `pass` = all invariants held; `FAIL` = at least one invariant fired OR smoke exited non-zero; `ERR` = subprocess crash / missing summary; `skip` = daemon /health unreachable.

## Results

| Op | Iter | Status | I1 | I2 | I3 | I13 | I14 | I15 | Notes |
|---|---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|---|
| Op-1 Rebuild All clean | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean |
| Op-2 Incremental Update | 1 | FAIL | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | desync×1 'dom_claims_running_while_api_idle' · cancel-quiesce: already idle (nothing to cancel) |
| Op-3 Mid-rebuild refresh | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean |
| Op-4 Update during Rebuild | 1 | FAIL | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | desync×4 'api_running_dom_not_running'+'api_complete_dom_still_running'+'dom_claims_running_while_api_idle' · cancel-quiesce: already idle (nothing to cancel) |
| Op-5 Pause/resume mid-rebuild | 1 | FAIL | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | desync×2 'api_running_dom_not_running' · cancel-quiesce: already idle (nothing to cancel) |

## Rolled-up trends

- Op-2: 1/1 iter(s) failed without invariant evidence — see Notes column
- Op-4: 1/1 iter(s) failed without invariant evidence — see Notes column
- Op-5: 1/1 iter(s) failed without invariant evidence — see Notes column

## Mapped to findings

| Failure | Maps to | Evidence file(s) |
|---|---|---|
| _(no failures)_ | _(n/a)_ | _(n/a)_ |

## Triage — M1 Task 10 UAT session (2026-10-18)

> **CONTEXT.** This is the first live UAT of milestone M1 (pipeline state re-centering, HEAD `88404699`). The daemon was restarted on M1 code at 16:15:49Z and the dashboard dev server on :5274 served M1 code. It ran one iteration each of Op-1 to Op-5 against PowerMateReborn (`6955793f`). It is also the first live run of I16 (REFERENCE §8) and the first pause/resume op (Op-5) in any UAT session. Evidence: `tests/eval/ui_smoke/run_20261018T16{1809,2028,2132,2404,2628}Z/`, `PowerMateReborn/.sourceprep/logs/pipeline_20261018_16*.log`, `/tmp/prep_daemon_logs/daemon_20261018_161547.log` and the journal rows. Each item below was read by one analyst and checked by two independent checkers. Where they disagreed, the settled call is stated.
>
> **INTERPRETATION.**
> - **Invariants.** I1/I2/I3/I13/I14/I15 held in all 5 ops, with 0 invariant failures and 0 errors. I16 ran on 199 of 241 polls, compared real rows every time, and emitted no failures (see "I16 status" below).
> - **Why three ops FAIL.** Op-2, Op-4 and Op-5 FAIL on desyncs alone. Every desync is a single-sample detector hit, and none of them is an unintended M1 regression. Of the 7 desyncs:
>   - 3 are sampling skew at a stage handoff (D2, D3, D4).
>   - 2 are a pre-existing race at group completion (D1, D5). The dashboard applies the completion SSE, then its own completion refresh is served a pre-completion snapshot from the 0.5 s `/pipeline/status` cache, and the row goes back to running for up to one poll.
>   - 1 is a harness artifact (D6): the detector calls a paused stage "running".
>   - 1 is M1 behaving as designed (D7). The resolver now shows the pre-existing ROADMAP §9 `user_stopped` write as an `idle` row while workers are actually running.
> - **Anomalies.** `barrier_active_but_indicator_absent` fired 204 times (A1). It is a harness artifact at the same per-tick rate as in June. The 2 `group_completed_but_stage_dom_running` anomalies (A2) are the companions of D1 and D5.
> - **2026-07-22 desyncs.** The atlas@67% desync came back as D1, and its cause is now identified. The group_reasoning/clustering handoff pair was not sampled in Op-2, because group_reasoning took 0.13 s against 14.1 s in July. The same handoff mechanism came back at concepts→audit in Op-4 (D3/D4).

### Per-item triage

| Item | Op | Stage | Subtype (API / DOM) | Classification (settled) | In baseline? | User-visible effect | Fix |
|---|---|---|---|---|---|---|---|
| D1 | Op-2 | atlas | `dom_claims_running_while_api_idle` (idle / running 67) | **pre-existing race** (disputed, settled; see note) | Yes. 2026-07-22 Op-2: same stage, same 67%, one tick, +32 ms after `run_end`. Same group-settle shape in June | After finalize finished, the Atlas spinner at 67% came back and downstream rows showed empty circles, for 1 poll or less (stale at 56.20, clean by 58.10) | Product: follow-up P2. Harness: H1 |
| D2 | Op-4 | enrichment | `api_running_dom_not_running` (running / complete) | **sampling_skew** (3/3) | Yes. About 5 mid-stage June cases, e.g. `run_20260622T190920Z` clustering | None. The DOM was right. The harness's API sample was a 0.49 s-old cached snapshot from before the transition, built by the dashboard's poll | H1. Optional: stamp the cache entry with the verdict-read time, or drop it on stage transition |
| D3 | Op-4 | concepts | `api_complete_dom_still_running` (complete / rebuilding) | **sampling_skew** (3/3, with mechanism corrections) | Yes. 2026-07-22 group_reasoning; pair seen in 34 pre-M1 dirs, including concepts→audit | Concept Seeding kept its rebuild bar for about 0.2–1.2 s after the handoff. The row was below the fold, and the header showed "Structural Audit" by 22.74 | H1 |
| D4 | Op-4 | audit | `api_running_dom_not_running` (running / not_built) | **sampling_skew** (same tick as D3; analyst's mechanism corrected by both checks) | Yes. 2026-07-22 clustering (not_built); 12 June N/N+1 pairs | Structural Audit showed "not built" for the same short window | H1. Drop the analyst's "emit on STAGE_COMPLETED" fix: the SSE bridge already emits on every stage slot transition |
| D5 | Op-4 | antibodies | `dom_claims_running_while_api_idle` (idle / rebuilding) | **pre-existing race** (3/3) | Yes. `run_20260622T190920Z`: same stage, same `rebuilding`, one tick | After completion, Immune System went back to rebuilding and the "Rebuilding All" banner (label "1/15 Structural Graph") stayed up, for up to about 1 s. A complete→running→complete flicker | P2. Harness: H1 |
| D6 | Op-5 | enrichment | `api_running_dom_not_running` (running / paused) | **harness_artifact** (3/3) | No. First pause op. Pre-M1 would also fire, with DOM `complete` (an I3-class leak) | The correct REFERENCE §7.2 render: amber "Paused · 6 / 6 files" plus Resume, for about 26 s | H2 |
| D7 | Op-5 | enrichment | `api_running_dom_not_running` (running / idle 0) | **m1_by_design** (3/3). It exposes the pre-existing ROADMAP §9 defect pair | No. Pre-M1 read no `stage_results` and rendered `rebuilding` (correct, no desync) | After Resume, Deep Reasoning showed a hollow idle circle with "0 enriched ·", while the queue card and AI Gateway said it was running. About 1.3 s here; it lasts as long as the retried stage, which could be minutes on a big repo | P1 (backend) |
| A1 | Op-1/3/4/5 | (barrier) | `barrier_active_but_indicator_absent` ×204 (47/51/49/57) | **harness_artifact** (3/3) | Yes. Fired on 100% of barrier ticks in every June rebuild (3,864 events) | None: the rebuild bar and RebuildingRow replace the banner by design. For up to about 10 s after a trigger neither is shown, because of the `/pipeline/health` 10 s poll | H3 |
| A2 | Op-2 / Op-4 | atlas / antibodies | `group_completed_but_stage_dom_running` ×2 | **pre-existing race** (disputed, settled = D1/D5) | Yes. Same as D1 and D5 | Same as D1 and D5 | P2 + H1 |

**Settlement notes**
- **D1 and A2** (the analyst, both D1 checks and A2 check 1 said sampling_skew; A2 check 2 said product race). Settled as the race. Three checkers show the completion SSE had already been applied before the DOM scrape: the SSE-only `FINALIZE_COMPLETED` burst (61436–61455) is logged before the harness GET. So the DOM went backwards; it was not merely behind. The burst's own `refreshStageDataFromPipeline` (61436) is the only dashboard status response between completion and the scrape. It can carry atlas 67% only as a cache hit on 61317, which was logged next to the atlas LLM response, well within the 0.5 s running TTL (`pipeline.py:69-76`, TTL chosen from the cached payload's `any_running`). The next poll (61458) fixed it. Op-4 has the same shape: poll 52328 logged inside the antibodies window, then completion, then refresh 52335. The D1 checkers rated an overwrite "less likely" only because they missed this cache path. It is not M1-caused: the cache, the TTL, the completion refresh and the unguarded `PIPELINE_GROUPS`/`FINALIZE_RUNNING` reducer are all present at `4505e0b6`. M1's A5 (reading S1 at the top of `_build_status`) makes such snapshots slightly older.
- **D5 carrier.** Check 1 names the cached 52335 refresh; check 2 names a late T1 SSE. The cache path matches D1 and leaves no second burst, so it is the more likely one. Both carriers are pre-existing. The analyst's server-side fix (emit at `ALL_STAGES_DONE` plus a sequence number) does not cover the cache carrier.
- **D3/D4 corrections.**
  - 0.142 s is the tick start, not the scrape. The scrape came 0.17–0.67 s after the transition.
  - D3 is the only *fresh-API* sample within 0.15 s of a handoff. Other ticks that close in got cached pre-transition payloads and agreed.
  - In-group stage moves do get their own `pipeline_status` SSE.
  - The tick ran 1.13 s against 0.1–0.45 s normally. Why the lag ran past the 0.2 s SSE drain is not established: a daemon stall and a dashboard main thread busy with the audit log-line SSE flood both fit.
- **A1 correction.** The analyst's harness fix (require `rebuilding-row` when reason=rebuild) needs a grace period longer than 10 s, or it fires during the health-poll lag.

### DIFF vs `SCORECARD_uat_revalidation_2026-07-22.md`

The only comparator is Op-2 (incremental, 1 iter, same project): pre-M1 harness and code versus M1 HEAD `88404699`.

| Measure | 2026-07-22 (pre-M1) | 2026-10-18 (M1) | Δ |
|---|---|---|---|
| **I1 / I2 / I3 / I13** | 0/1 each | 0/1 each | 0 |
| **I14 / I15** | not shipped | 0/1 (0/5 over all ops) | n/a |
| **I16** (not a scorecard column) | did not exist | 0 failures; 7 polls evaluated in Op-2, 199 over all ops | n/a |
| Desyncs, total | 3 | 1 | **−2** |
| `group_reasoning` `api_complete_dom_still_running` | 1 | 0 | −1. Not sampled: the stage ran 0.13 s against 14.1 s. Mechanism recurs as D3 |
| `clustering` `api_running_dom_not_running` (not_built) | 1 | 0 | −1. Same tick pair; first sampled 1.69 s after start. Mechanism recurs as D4 |
| `atlas` `dom_claims_running_while_api_idle` @67 | 1 | 1 (D1) | 0. Same stage, same 67%, one tick. Cause now identified (completion refresh served from the status cache); not fixed |
| `group_completed_but_stage_dom_running` | 1 | 1 | 0 |
| Status | FAIL (desync-only) | FAIL (desync-only) | 0 |

**Net:** no invariant regressed, and the two missing July desyncs are a timing gap, not a fix. All three July desyncs are now explained, and the same mechanisms show up in Op-4.

**Rebuild ops (no July comparator):** I1/I3 are 0 in Op-1/3/4/5, matching the 2026-06-22 post-I3-fix 0/12. Desync-only counts: Op-1 0, Op-3 0, Op-4 4 (the pre-I3 June Op-4 iterations had 5/4/2), Op-5 2 (no baseline exists). The A1 rate is unchanged from June.

**Caveat:** this is one iteration per op, so the zero counts in Op-1/Op-3 and the missing GR/clustering pair rest on timing luck as much as on behaviour.

### I16 status

- **Wired and ran.** I16 is in `ALL_INVARIANTS`, is called on every poll after the startup grace window, and logged 0 `run_invariants` errors. It ran on 199 of 241 polls: Op-1 44/52, Op-2 7/17, Op-3 48/56, Op-4 46/54, Op-5 54/62. All 42 skipped polls were inside the startup grace window, and no poll fell inside Op-3's reload-recovery window.
- **Not vacuous.** fast_sync's 5 `completed` verdicts were in place before grace ended in every op and stayed in the payload. 5–15 rows were compared on every evaluated poll, with groups expanded.
- **Zero failures emitted.** The sub-2-tick lags it would have seen (Op-2 atlas, Op-4 concepts, Op-4 antibodies) were absorbed by the 2-tick gate. That is inferred, not recorded, because I16 re-scrapes the DOM last.
- **Not provable from artifacts.** Passes are discarded (`playwright_smoke.py:1489-1494`), I16 is not in `SHIPPED_INVARIANTS` so it has no column, and a vacuous pass returns the same thing as a real one. Gate hole: the pending count resets to 1 whenever the evidence signature changes, so a multi-row lag whose signature shifts every tick can avoid emitting.

### Follow-ups

Product (none is an unintended M1 regression; ordered by user impact):
1. **P1 — D7 / ROADMAP §9 backend pair, now visible under M1.** First, do not call `_advance_pipeline` after a completion while the run is PAUSING (`orchestrator.py:3651`); this removes the ghost worker under PAUSED. Second, the stuck-slot reset (`:3311-3318`) must not be classified as a user stop in the FAILED branch (`:3496-3523`).
2. **P2 — post-completion flicker (D1, D5, A2).** Pop `_status_cache[project_id]` when a group reaches a terminal state, as the M1 restore path already does, or let the completion refresh bypass the cache. Also add a client monotonic guard in `useEnrichment.ts` / `enrichmentReducer.ts`: drop an active payload for a `journal_run_id` already stored as terminal, or one whose `current_stage_index` is lower. *Fixed 2026-10-18. A pop alone would leave the in-flight carrier: a build that read the run before completion can be joined by the refresh, or land after the pop. So entries and builds are tagged with `status_version` instead. The client guard keys runs on `group` + `started_at`, since `journal_run_id` is null until the journal row opens. See ROADMAP M1.*
3. **P3 — minor UI and untriaged.**
   - The RebuildingRow label falls back to "stage 1/15: Structural Graph" while paused and after completion, until the 10 s health poll clears the barrier.
   - The sidebar queue card goes stale.
   - A wiped row keeps its frozen last-good stats ("6 / 6 files").
   - After the Op-3 reload, rows showed figures that are not PowerMateReborn's ("751 segments · 2191 files", "751 modules", "9761 chunks" in screenshots 009/011). This is possibly a cross-project leak; baseline unknown. *Triaged 2026-10-18: a real cross-project leak, client-side and pre-existing (present at `4505e0b6`). The figures are SourcePrep's, which the reload had auto-selected before the harness re-selected PowerMateReborn. 009's atlas was App's `/atlas` payload, reset only after the 250 ms hydration debounce. 011's rows were the panel's last-good stats, refilled from SourcePrep's props on the switch render. Both fixed; see ROADMAP M1.*
   - The cause of the extra D3/D4 lag is unestablished.

Harness:
1. **H1.** Add a 2-consecutive-tick gate to desync scoring and to `_check_group_phase_consistency`, and clear `last_desync_sig` when a disagreement clears. Keep single-tick hits as non-failing `desync_transient` events, so P2-class flickers stay countable.
2. **H2.** Give the current stage of a paused group the API verdict `paused`, and treat it as agreeing with DOM `paused`. Add a pinned test in `tests/test_phase145_run_session.py`, and fix the drift in `desync-rules.md`.
3. **H3.** Gate `_check_barrier_ui` on reason. For a rebuild barrier, expect `rebuilding-row`; otherwise expect the banner to be hidden while a group runs. Use a startup grace longer than 10 s, and optionally flag a stuck rebuild barrier separately.
4. **H4.** Make I16 observable: per-invariant evaluated/vacuous/transient counters in `summary.json`, an `invariant_transient` event on pending-clear or signature replacement, and a Notes line in the scorecard until I16 joins `SHIPPED_INVARIANTS`.
5. **H5.** Add the stage's `stage_results` entry and the group phase/`finished_at` to desync and anomaly payloads. Also fix the comment at `playwright_smoke.py:1459-1462`: the invariants re-scrape the DOM.
6. **H6.** Run Op-5 for more iterations. This session is its only data point.
