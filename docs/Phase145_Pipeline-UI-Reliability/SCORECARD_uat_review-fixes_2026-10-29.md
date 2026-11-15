# Phase 145 UAT Scorecard — 2026-10-29

**Project:** `6955793f-d824-4e1c-8cb6-417a08bd6669`
**Iterations per op:** 1
**Operations:** Op-1, Op-2, Op-3, Op-4, Op-5
**Session id:** 2026-10-29T145828Z
**Out root:** `tests/eval/ui_smoke`
**Iterations recorded:** 5/5 (complete)

> **Coverage:** Op-5 runs 1 iteration; ≥3 recommended — each iteration samples one pause point.

**Status legend:** `pass` = all invariants held; `FAIL` = at least one invariant fired OR smoke exited non-zero; `ERR` = subprocess crash / missing summary; `skip` = daemon /health unreachable. A desync or anomaly counts only when it holds for 2 consecutive polls (harness H1, 2026-10-18; earlier scorecards counted single samples); one-poll hits show as `transient …` in Notes.

## Results

| Op | Iter | Status | I1 | I2 | I3 | I13 | I14 | I15 | Notes |
|---|---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|---|
| Op-1 Rebuild All clean | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×2 (api_complete_dom_still_running×1, api_running_dom_not_running×1) · I16 evaluated 70 of 78 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-2 Incremental Update | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · I16 evaluated 15 of 25 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-3 Mid-rebuild refresh | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×1 (dom_claims_running_while_api_idle×1) · transient anomaly×2 (group_completed_but_stage_dom_running×1, rebuild_barrier_without_active_run×1) · I16 evaluated 91 of 99 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-4 Update during Rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×3 (api_running_dom_not_running×2, api_complete_dom_still_running×1) · transient anomaly×1 (group_completed_but_stage_dom_running×1) · transient invariant×2 (I13×1, I3×1) · I16 evaluated 65 of 73 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-5 Pause/resume mid-rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×1 (api_running_dom_not_running×1) · transient anomaly×1 (group_completed_but_stage_dom_running×1) · transient invariant×1 (I3×1) · I16 evaluated 110 of 118 polls (grace/recovery skipped), vacuous 0, transient 0 |

## Rolled-up trends

- All recorded iterations passed every invariant. No trends to report.

## Mapped to findings

| Failure | Maps to | Evidence file(s) |
|---|---|---|
| _(no failures)_ | _(n/a)_ | _(n/a)_ |

## Context

Repeat live UAT after the review of the 3e5f6924 merge and its three fix rounds (local `main` at `961c096a`, not pushed). Fresh daemon (started 2026-10-29T14:56:59Z after a machine reboot; `/health` `code.stale` false), queue empty, PowerMateReborn idle with no barrier. Dashboard: a fresh vite dev server on :5276 from the main checkout (`.claude/launch.json` `dashboard-uat`), confirmed to serve the merged modules. Session B (Op-5 × 3) is [`SCORECARD_uat_review-fixes_2026-10-29_op5.md`](SCORECARD_uat_review-fixes_2026-10-29_op5.md).

Op-5 pause coverage: all four Op-5 iterations (this session's and Session B's three) logged `scheduled_pause_fired` then `scheduled_resume_fired`.

Not covered by this UAT: the harness drives the dev dashboard, which renders under React.StrictMode, so the production-only config-load fix (1dd7d821) is pinned by its tests, not by this run.

## DIFF vs SCORECARD_uat_followups_2026-10-19 (`9bfc8922`)

| | 2026-10-19 | 2026-10-29 |
|---|---|---|
| Iterations passed | 8/8 | 8/8 |
| I1–I15 (2-poll rule) | clean | clean |
| Op-5 iterations with pause and resume fired | 4/4 | 4/4 |
| One-poll transient invariant hits | 0 | 5, in 4 of 8 iterations (I3×3, I13×2) |
| One-poll transient desyncs / anomalies | present | present (similar counts) |

The new one-poll invariant hits are group-handoff paints: I3 saw finalize running at `atlas` while `rules` still showed its previous run's `complete` for one poll; I13 saw a running deep_enrichment with no current-stage marker for one poll. Neither held for a second poll. They join the open one-poll handoff observation in ROADMAP §9; a plausible source is the dashboard now dropping more bodies marked superseded (version-moved builds and the still-building stub), which keeps the previous body on screen for a poll. Watch item, not a failure.
