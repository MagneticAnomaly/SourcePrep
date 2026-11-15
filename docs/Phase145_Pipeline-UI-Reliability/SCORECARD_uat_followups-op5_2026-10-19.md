# Phase 145 UAT Scorecard — 2026-10-19

> **CONTEXT.** The Op-5 × 3 companion of `SCORECARD_uat_followups_2026-10-19.md`, on the same code (`9bfc8922`) and the same daemon start. All 3 iterations pass, and each observed its paused window (14 paused polls). The context and results are in the companion scorecard.


**Project:** `6955793f-d824-4e1c-8cb6-417a08bd6669`
**Iterations per op:** 3
**Operations:** Op-5
**Session id:** 2026-10-19T044245Z
**Out root:** `tests/eval/ui_smoke`
**Iterations recorded:** 3/3 (complete)

**Status legend:** `pass` = all invariants held; `FAIL` = at least one invariant fired OR smoke exited non-zero; `ERR` = subprocess crash / missing summary; `skip` = daemon /health unreachable. A desync or anomaly counts only when it holds for 2 consecutive polls (harness H1, 2026-10-18; earlier scorecards counted single samples); one-poll hits show as `transient …` in Notes.

## Results

| Op | Iter | Status | I1 | I2 | I3 | I13 | I14 | I15 | Notes |
|---|---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|---|
| Op-5 Pause/resume mid-rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×1 (api_running_dom_not_running×1) · transient anomaly×1 (group_completed_but_stage_dom_running×1) · I16 evaluated 55 of 63 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-5 Pause/resume mid-rebuild | 2 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient invariant×1 (I13×1) · I16 evaluated 59 of 67 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-5 Pause/resume mid-rebuild | 3 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · I16 evaluated 60 of 67 polls (grace/recovery skipped), vacuous 0, transient 0 |

## Rolled-up trends

- All recorded iterations passed every invariant. No trends to report.

## Mapped to findings

| Failure | Maps to | Evidence file(s) |
|---|---|---|
| _(no failures)_ | _(n/a)_ | _(n/a)_ |
