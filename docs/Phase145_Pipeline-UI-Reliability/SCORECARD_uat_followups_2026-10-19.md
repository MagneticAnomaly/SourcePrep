# Phase 145 UAT Scorecard — 2026-10-19

> **CONTEXT.** This is the combined live check after merging the three M1 follow-ups into `main` (local, not pushed): P1 (no dispatch under PAUSING, the stuck-slot reset is not a user stop), P2/P3 (the status cache is keyed to `status_version`, stale bodies are dropped, and the cross-project stats leak is fixed) and H1–H6 (harness hardening). It also includes the two review-fix rounds after the merge (`5e81a3b0..9bfc8922`): settle a pause from PAUSING; park a Rebuild All's next group, and hydrate a parked finalize; keep a cancelled hydrated run cancelled. Code under test: `9bfc8922`. The daemon was restarted on it at 04:31:22Z, and the dashboard dev server on :5274 served the same checkout. The suites on this commit show 0 new failures (Python 5617 passed, 56 baseline failures; UI 563/563; dashboard 96/96; both `tsc` clean).
>
> **RESULT.**
> - **Pass rate:** 8/8 iterations pass, counting this session (Op-1..Op-5 × 1) and its Op-5 × 3 companion (`SCORECARD_uat_followups-op5_2026-10-19.md`). The M1 scorecard had 3 desync FAILs.
> - **Invariants:** I1–I15 held everywhere. I16 was evaluated on every op, never vacuously, with 0 failures; this is now recorded by the harness (H4).
> - **Pause/resume:** every Op-5 iteration fired its pause and observed the paused window (14 paused polls each). The D7 idle-while-running render did not recur: no DOM `idle` row appeared while the API said running.
> - **What remains:** single-poll transients only, unscored by H1. They are handoff skew (`api_complete_dom_still_running` / `api_running_dom_not_running`) and the completion-settle companions (`group_completed_but_stage_dom_running`). One transient `I13` appeared in Op-5 iter 2.
> - **New observation:** in Op-4 (update during a rebuild), deepening and deep_knowledge painted `disabled` for one poll while the API said running. That is the cold-state prerequisite rule during a forced rebuild's per-stage wipe, seen within a handoff lag. It is unscored and was first seen in this run. Follow-up: decide whether a downstream `disabled` cold state under a positional run should resolve to `not_built`.


**Project:** `6955793f-d824-4e1c-8cb6-417a08bd6669`
**Iterations per op:** 1
**Operations:** Op-1, Op-2, Op-3, Op-4, Op-5
**Session id:** 2026-10-19T043136Z
**Out root:** `tests/eval/ui_smoke`
**Iterations recorded:** 5/5 (complete)

> **Coverage:** Op-5 runs 1 iteration; ≥3 recommended — each iteration samples one pause point.

**Status legend:** `pass` = all invariants held; `FAIL` = at least one invariant fired OR smoke exited non-zero; `ERR` = subprocess crash / missing summary; `skip` = daemon /health unreachable. A desync or anomaly counts only when it holds for 2 consecutive polls (harness H1, 2026-10-18; earlier scorecards counted single samples); one-poll hits show as `transient …` in Notes.

## Results

| Op | Iter | Status | I1 | I2 | I3 | I13 | I14 | I15 | Notes |
|---|---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|---|
| Op-1 Rebuild All clean | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×1 (dom_claims_running_while_api_idle×1) · transient anomaly×2 (group_completed_but_stage_dom_running×2) · I16 evaluated 46 of 54 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-2 Incremental Update | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · I16 evaluated 4 of 14 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-3 Mid-rebuild refresh | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×2 (api_complete_dom_still_running×1, api_running_dom_not_running×1) · I16 evaluated 50 of 58 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-4 Update during Rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · transient desync×4 (api_complete_dom_still_running×2, api_running_dom_not_running×2) · transient anomaly×1 (group_completed_but_stage_dom_running×1) · I16 evaluated 42 of 50 polls (grace/recovery skipped), vacuous 0, transient 0 |
| Op-5 Pause/resume mid-rebuild | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean · I16 evaluated 55 of 63 polls (grace/recovery skipped), vacuous 0, transient 0 |

## Rolled-up trends

- All recorded iterations passed every invariant. No trends to report.

## Mapped to findings

| Failure | Maps to | Evidence file(s) |
|---|---|---|
| _(no failures)_ | _(n/a)_ | _(n/a)_ |
