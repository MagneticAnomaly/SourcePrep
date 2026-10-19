# Phase 145 UAT Scorecard — 2026-10-18 (harness H1–H6 re-run)

> **CONTEXT.** Re-run of the M1 session (`SCORECARD_uat_m1_2026-10-18.md`) after the harness follow-ups H1–H6 (branch `claude/inspiring-einstein-4357aa`, harness-only, final commit `45400640`). The product is unchanged: the daemon on :8400 is the M1 daemon (main `fafc957c`, up since 17:10Z, not restarted; warp's long-parked `fast_sync` pause stayed in the queue throughout). The dashboard dev server on :5274 had stopped; it was restarted alone from the main checkout (clean at `fafc957c`). Same project and ops, one iteration each. PowerMateReborn's repo state matched the M1 record and was not touched.
>
> **Three sessions, this table is the last.**
> - Session `2026-10-18T184149Z` (H1–H6 as first committed): 5/5 pass, 7 one-poll desyncs (`run_20261018T18{4207,4423,4524,4754}Z`, `run_20261018T185013Z`). An adversarial review then found gate holes (dropped streaks at exit, re-emission floods, group-keyed chaining, streaks across a reload), fixed in `9b37a447`.
> - Session `2026-10-18T190514Z` (after `9b37a447`): Op-5 **FAIL**, one scored `api_paused_dom_not_paused` on group_reasoning (`run_20261018T191344Z`). The pause POST blocked the loop 30.6 s on the worker flush, so the overdue resume fired one poll after the pause landed. The unpainted paused row on that one poll and a stale `paused` API sample after Resume chained into 2 ticks across the resume. Harness defect, fixed in `45400640`: a pause/resume ends desync streaks, and the 30 s paused window starts when the pause POST returns. The same session caught a live A2-shape transient (Op-2) and a concepts→audit D3/D4 pair (Op-3).
> - Session `2026-10-18T192104Z` (final harness): the Results below. Evidence: `tests/eval/ui_smoke/run_20261018T19{2122,2420,2522,2810,3140}Z/`.

**Project:** `6955793f-d824-4e1c-8cb6-417a08bd6669`
**Iterations per op:** 1
**Operations:** Op-1, Op-2, Op-3, Op-4, Op-5
**Session id:** 2026-10-18T192104Z
**Out root:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/tests/eval/ui_smoke`
**Iterations recorded:** 5/5 (complete)

> **Coverage:** Op-5 runs 1 iteration; ≥3 recommended — each iteration samples one pause point.

**Status legend:** `pass` = all invariants held; `FAIL` = at least one invariant fired OR smoke exited non-zero; `ERR` = subprocess crash / missing summary; `skip` = daemon /health unreachable. A desync or anomaly counts only when it holds for 2 consecutive polls (harness H1, 2026-10-18; earlier scorecards counted single samples); one-poll hits show as `transient …` in Notes.

## Results

| Op | Iter | Status | I1 | I2 | I3 | I13 | I14 | I15 | Notes |
|---|---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|---|
| Op-1 Rebuild All clean | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient invariant×1 (I13×1) · I16 evaluated 63 of 71 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-2 Incremental Update | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient anomaly×1 (group_completed_but_stage_dom_running×1) · I16 evaluated 5 of 15 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-3 Mid-rebuild refresh | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×2 (api_complete_dom_still_running×1, api_running_dom_not_running×1) · I16 evaluated 56 of 64 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-4 Update during Rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×1 (dom_claims_running_while_api_idle×1) · transient anomaly×1 (group_completed_but_stage_dom_running×1) · I16 evaluated 78 of 86 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-5 Pause/resume mid-rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×1 (api_paused_dom_not_paused×1) · I16 evaluated 78 of 86 polls (grace/recovery skipped), vacuous 0, transient 0 |

## Rolled-up trends

- All recorded iterations passed every invariant. No trends to report.

## Mapped to findings

| Failure | Maps to | Evidence file(s) |
|---|---|---|
| _(no failures)_ | _(n/a)_ | _(n/a)_ |

## Triage — what the final harness saw

Every hit lasted one 2 s poll (`ticks: 1`), so none scored. Each maps to a class the M1 triage settled; the H5 context (`group_phase`, `stage_result`, `group_finished_at`) is what separates them. Times are seconds into the iteration.

| Op | t (s) | Event | Stage | API / DOM | H5 context | Class |
|---|---:|---|---|---|---|---|
| Op-1 | 72.3 | invariant_transient I13 | (deep_enrichment) | indicator missing | phase running | handoff skew |
| Op-2 | 4.2 | anomaly_transient `group_completed_but_stage_dom_running` | structural | — / running | fast_sync completed, finished 174 s earlier | run-start skew: the DOM saw the new incremental run before the API sample did. Not the post-completion race |
| Op-3 | 71.8 | desync_transient `api_complete_dom_still_running` | atlas | complete / rebuilding | finalize running · completed | D3 (handoff skew) |
| Op-3 | 71.8 | desync_transient `api_running_dom_not_running` | rules | running / not_built | finalize running | D4 (same tick) |
| Op-4 | 175.8 | desync_transient `dom_claims_running_while_api_idle` | audit | idle / rebuilding | finalize completed 2.3 s earlier · completed | **D5** (P2 post-completion flicker) |
| Op-4 | 175.8 | anomaly_transient `group_completed_but_stage_dom_running` | audit | — / rebuilding | same | **A2** (companion of D5) |
| Op-5 | 92.8 | desync_transient `api_paused_dom_not_paused` | enrichment | paused / rebuilding | deep_enrichment paused | resume handoff: API sample still paused 3.6 s after Resume, DOM already running |

- **D6 gone (H2), now over a real window.** Op-5 paused deep_enrichment at 28.7 s. The pause POST returned at 59.1 s, the resume was deferred to 89.1 s and fired at 89.3 s (seconds from the iteration's start; the harness logged the deferral as `resume_at_s` 85.7 on its own watch clock), so 15 polls observed the paused state. No paused-row disagreement.
- **A1 gone (H3).** No barrier anomaly or transient in any rebuild op, with the rebuild barrier up: the RebuildingRow is in the screenshots, e.g. `run_20261018T184207Z/rebuild/015_deep_enrichment_deepening_start.png` ("Rebuilding All stage 9/15").
- **P2 caught live, not failing.** D5 + A2 (Op-4) are the post-completion flicker; under the 2-poll gate they are counted transients, as H1 intended. D1 (Op-2 atlas @67%) did not recur; the same rule covers it.
- **D7 (P1, idle row after Resume) did not recur.** A D7 that outlasts one poll still fails: `TestWatchLoopTransientVsPersistentDesyncH1::test_persistent_disagreement_still_fails_the_iteration`, `TestOp5LiveRunFixes::test_a_paused_row_that_never_paints_still_fails`, `TestGateReviewFixes::test_disagreement_starting_on_the_settle_poll_still_fails`.
- **Invariants not blind.** Shipped invariants were vacuous on 4–6 of 56–78 evaluated polls per rebuild op (the settle polls). I2 was vacuous on 20 of 78 in Op-5 (no running row while paused). Op-2 was mostly idle (I1/I2/I3/I13 vacuous 5 of 5).
- **Product observation (P1 evidence, not harness).** In sessions 2 and 3 the pause POST took 30.6 s and 30.4 s: the route's full worker-flush wait. In session 2, screenshot `run_20261018T191344Z/rebuild/012_desync_seen_group_reasoning_api_paused_dom_not_paused.png` shows the queue card "Paused" while the AI Gateway still shows a Group Reasoning thinking call and the row still spins. That fits ROADMAP §9's ghost worker under PAUSED (P1 in the M1 scorecard). P1 removes the re-dispatch variant only; a worker still mid-call after the 30 s flush wait runs on under PAUSED (ROADMAP §9 P1 row, "Not changed"). So a 30 s pause POST in a later run is not by itself a P1 regression.

## DIFF vs `SCORECARD_uat_m1_2026-10-18.md`

Same daemon, project, ops and iteration count. Only the harness changed.

| Measure | M1 (16:18Z, pre-H1–H6) | Final run (19:21Z, H1–H6) | Δ |
|---|---|---|---|
| Status | 2 pass, 3 FAIL (Op-2, Op-4, Op-5; desync-only) | 5 pass | +3 pass |
| I1 / I2 / I3 / I13 / I14 / I15 failures | 0 / 5 ops | 0 / 5 ops | 0 |
| I16 | 0 failures; passes not recorded (199 of 241 polls, reconstructed) | 0 failures; recorded: evaluated 280 of 322 polls, vacuous 0, transient 0 | now observable (H4) |
| Scored desyncs | 7 | 0 | −7 |
| One-poll desyncs (`desync_transient`) | not separated (all 7 scored) | 4 (Op-3 2, Op-4 1, Op-5 1) | counted, not failing |
| One-poll invariant failures (`invariant_transient`) | not recorded | 1 (I13, Op-1) | now observable |
| A1 `barrier_active_but_indicator_absent` | 204 (47 / 51 / 49 / 57) | 0 | −204 (H3) |
| A2 `group_completed_but_stage_dom_running` | 2 scored | 0 scored, 2 transient (Op-2 run-start skew, Op-4 D5 companion) | −2 |
| Paused-row desync (D6) | 1 (Op-5) | 0 over 15 paused polls | −1 (H2) |
| Op-5 paused polls observed | ~13 (scheduled 55 s resume) | 15 (resume 30 s after the pause POST returned) | window now survives a slow pause |

**Net:** the M1 FAILs were all single-sample disagreements. Under the 2-poll gate the same mechanisms (handoff skew D2–D4, the post-completion flicker D5/A2, the resume handoff) are counted transients, and every op passes. No shipped invariant changed. A disagreement that holds for 2 polls still fails, and session 2 showed it. That FAIL was a harness defect, found and fixed before the final run. This is not evidence about the product: P1/P2 are untouched, and P2 fired here as transients.
