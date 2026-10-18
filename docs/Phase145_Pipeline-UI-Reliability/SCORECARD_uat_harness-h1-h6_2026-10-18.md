# Phase 145 UAT Scorecard — 2026-10-18 (harness H1–H6 re-run)

> **CONTEXT.** Re-run of the M1 session (`SCORECARD_uat_m1_2026-10-18.md`) after the harness follow-ups H1–H6 landed (branch `claude/inspiring-einstein-4357aa`, commits `09abb42a`..`88233856`, harness-only). The product is unchanged: the daemon on :8400 is the M1 daemon (main `fafc957c`, up since 17:10Z, not restarted; warp's long-parked `fast_sync` pause is still in the queue). The dashboard dev server on :5274 had stopped; it was restarted alone, from the main checkout (clean at `fafc957c`). Same project, same ops, one iteration each. PowerMateReborn's repo state matched the M1 record (`.DS_Store`, `.gitignore`, untracked tool dirs, `AGENTS.md`); nothing was touched. Evidence: `tests/eval/ui_smoke/run_20261018T18{4207,4423,4524,4754}Z/`, `run_20261018T185013Z/`.

**Project:** `6955793f-d824-4e1c-8cb6-417a08bd6669`
**Iterations per op:** 1
**Operations:** Op-1, Op-2, Op-3, Op-4, Op-5
**Session id:** 2026-10-18T184149Z
**Out root:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/tests/eval/ui_smoke`
**Iterations recorded:** 5/5 (complete)

> **Coverage:** Op-5 runs 1 iteration; ≥3 recommended — each iteration samples one pause point.

**Status legend:** `pass` = all invariants held; `FAIL` = at least one invariant fired OR smoke exited non-zero; `ERR` = subprocess crash / missing summary; `skip` = daemon /health unreachable.

## Results

| Op | Iter | Status | I1 | I2 | I3 | I13 | I14 | I15 | Notes |
|---|---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|---|
| Op-1 Rebuild All clean | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×3 (api_running_dom_not_running×2, api_complete_dom_still_running×1) · transient invariant×1 (I13×1) · I16 evaluated 43/51 polls, vacuous 0, transient 0 |
| Op-2 Incremental Update | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · I16 evaluated 6/16 polls, vacuous 0, transient 0 |
| Op-3 Mid-rebuild refresh | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×1 (api_running_dom_not_running×1) · transient anomaly×1 (group_completed_but_stage_dom_running×1) · I16 evaluated 47/55 polls, vacuous 0, transient 0 |
| Op-4 Update during Rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · I16 evaluated 44/52 polls, vacuous 0, transient 0 |
| Op-5 Pause/resume mid-rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×3 (api_complete_dom_still_running×1, api_paused_dom_not_paused×1, api_running_dom_not_running×1) · I16 evaluated 65/73 polls, vacuous 0, transient 0 |

## Rolled-up trends

- All recorded iterations passed every invariant. No trends to report.

## Mapped to findings

| Failure | Maps to | Evidence file(s) |
|---|---|---|
| _(no failures)_ | _(n/a)_ | _(n/a)_ |

## Triage — what the H1–H6 harness saw

Every hit below lasted one 2 s poll (`ticks: 1`), so none scored; each maps to a class the M1 triage already settled. Times are seconds into the iteration.

| Op | t (s) | Event | Stage | API / DOM | Group phase · stage_result (H5) | M1 class |
|---|---:|---|---|---|---|---|
| Op-1 | 28.3 | desync_transient `api_running_dom_not_running` | enrichment | running / complete | running · — | D2 (sampling skew: DOM ahead of a cached API sample) |
| Op-1 | 34.7 | desync_transient `api_complete_dom_still_running` | group_reasoning | complete / rebuilding | running · completed | D3 (handoff skew; the 2026-07-22 pair) |
| Op-1 | 34.7 | desync_transient `api_running_dom_not_running` | clustering | running / not_built | running · — | D4 (same tick as the row above) |
| Op-1 | 49.2 | invariant_transient I13 | (deep_enrichment) | marked_count 0 | — | handoff skew (no M1 counterpart: M1 did not record one-poll invariant failures) |
| Op-3 | 58.8 | anomaly_transient `group_completed_but_stage_dom_running` | deep_knowledge | — / rebuilding | completed · completed | A2 shape, at the deep→finalize boundary mid-run |
| Op-3 | 58.8 | desync_transient `api_running_dom_not_running` | atlas | running / complete | running · — | D2 (same tick: the boundary handoff) |
| Op-5 | 62.3 | desync_transient `api_paused_dom_not_paused` | enrichment | paused / rebuilding | paused · — | new, from H2: 3.8 s after the Resume POST, the DOM was already running while the API sample still said paused |
| Op-5 | 131.6 | desync_transient `api_complete_dom_still_running` | concepts | complete / rebuilding | running · completed | D3 (concepts→audit, same pair as M1 Op-4) |
| Op-5 | 131.6 | desync_transient `api_running_dom_not_running` | audit | running / not_built | running · — | D4 |

- **D6 is gone (H2).** Op-5 paused deep_enrichment at 28.6 s and resumed at 58.5 s: about 15 polls of the paused row, and none disagreed. M1 raised `api_running_dom_not_running (running / paused)` on that row.
- **A1 is gone (H3).** No barrier anomaly or transient in any rebuild op. The barrier was active: screenshot `run_20261018T184207Z/rebuild/015_deep_enrichment_deepening_start.png` shows the RebuildingRow ("Rebuilding All stage 9/15: Continuous Deepening 87%") and no banner, which is the design the check now expects.
- **Not recurring this run:** D1/D5 (post-completion flicker, P2) and D7 (idle row after Resume, P1). With one iteration per op this is timing, not a fix. Unit tests cover them: a one-poll `dom_claims_running_while_api_idle` or `group_completed_but_stage_dom_running` is a transient (`TestDesyncPersistenceGateH1`), and a disagreement held for 2+ polls still fails the iteration (`TestWatchLoopTransientVsPersistentDesyncH1::test_persistent_disagreement_still_fails_the_iteration`, `TestInvariantObservabilityH4::test_persistent_invariant_failure_still_emits`). A D7 that lasts as long as a retried stage on a big repo would therefore still score FAIL.
- **Invariants not blind.** Shipped invariants were vacuous on 5–6 of 43–65 evaluated polls per rebuild op (the settle polls with no active group); I2 was vacuous on 15 of 65 in Op-5 (no running row while paused). Op-2 (incremental) ran mostly idle: 5 of 6 vacuous for I1/I2/I3/I13.

## DIFF vs `SCORECARD_uat_m1_2026-10-18.md`

Same daemon, project, ops and iteration count; only the harness changed.

| Measure | M1 (16:18Z, pre-H1–H6) | This run (18:42Z, H1–H6) | Δ |
|---|---|---|---|
| Status | 2 pass, 3 FAIL (Op-2, Op-4, Op-5; desync-only) | 5 pass | +3 pass |
| I1 / I2 / I3 / I13 / I14 / I15 failures | 0 / 5 ops | 0 / 5 ops | 0 |
| I16 | 0 failures; passes not recorded (199 of 241 polls, reconstructed) | 0 failures; recorded: evaluated 205 of 247 polls, vacuous 0, transient 0 | now observable (H4) |
| Scored desyncs | 7 | 0 | −7 |
| One-poll desyncs (`desync_transient`) | not separated (all 7 scored) | 7 (Op-1 3, Op-3 1, Op-5 3) | counted, not failing |
| One-poll invariant failures (`invariant_transient`) | not recorded | 1 (I13, Op-1) | now observable |
| A1 `barrier_active_but_indicator_absent` | 204 (47 / 51 / 49 / 57) | 0 | −204 (H3) |
| A2 `group_completed_but_stage_dom_running` | 2 scored | 0 scored, 1 transient (Op-3) | −2 |
| Paused-row desync (D6) | 1 (Op-5) | 0 over ~15 paused polls | −1 (H2) |

**Net:** the three M1 FAILs were all single-sample disagreements; under the 2-poll gate the same mechanisms (handoff skew D2–D4, the deep→finalize boundary) now show as counted transients and every op passes. No shipped invariant changed. Nothing here is evidence about the product: the P1/P2 defects are untouched and simply did not fire in this run.
