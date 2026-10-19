# Phase 145 UAT Scorecard — 2026-10-19

> **SUPERSEDED** by `SCORECARD_uat_followups_2026-10-19.md` (+ `-op5`). This session tested `4aea216e`, the three merged follow-ups plus the first review-fix round. It also scored 8/8 pass with I1–I15 and I16 clean. The later review round (`20829a0f..9bfc8922`) changed the pause/restart paths, so the live check was repeated on the newer code.


**Project:** `6955793f-d824-4e1c-8cb6-417a08bd6669`
**Iterations per op:** 3
**Operations:** Op-5
**Session id:** 2026-10-19T025504Z
**Out root:** `tests/eval/ui_smoke`
**Iterations recorded:** 3/3 (complete)

**Status legend:** `pass` = all invariants held; `FAIL` = at least one invariant fired OR smoke exited non-zero; `ERR` = subprocess crash / missing summary; `skip` = daemon /health unreachable. A desync or anomaly counts only when it holds for 2 consecutive polls (harness H1, 2026-10-18; earlier scorecards counted single samples); one-poll hits show as `transient …` in Notes.

## Results

| Op | Iter | Status | I1 | I2 | I3 | I13 | I14 | I15 | Notes |
|---|---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|---|
| Op-5 Pause/resume mid-rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×1 (api_running_dom_not_running×1) · I16 evaluated 62 of 70 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-5 Pause/resume mid-rebuild | 2 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · I16 evaluated 57 of 65 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-5 Pause/resume mid-rebuild | 3 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×2 (api_complete_dom_still_running×1, api_running_dom_not_running×1) · I16 evaluated 82 of 90 polls (grace/recovery skipped), vacuous 0, transient 0 |

## Rolled-up trends

- All recorded iterations passed every invariant. No trends to report.

## Mapped to findings

| Failure | Maps to | Evidence file(s) |
|---|---|---|
| _(no failures)_ | _(n/a)_ | _(n/a)_ |
