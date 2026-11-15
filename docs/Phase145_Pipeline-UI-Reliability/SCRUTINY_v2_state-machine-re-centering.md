# Scrutiny of PROPOSAL v2 (M1) — independent pass, 2026-10-17

**Reviewer:** an independent agent that did not write the plan, in a disposable worktree with git read-only (corpus rule; the June self-scrutiny named author bias as R14). It reviewed an export of `69167533`; `main` had moved to `4505e0b6` by the time it reported (text anchors still apply).

**Verdict: READY WITH EDITS.** Tasks 1–8 apply to `69167533` and pass once one teardown line is fixed. Three correctness problems would have shipped as written (S2–S4), and S3 needed a product decision. Every finding has an amendment in the plan's **v2.1** section.

## Findings

| # | Sev | Task | Finding | Amendment |
|---|---|---|---|---|
| S1 | major | 1 | The Step 2 fixture calls `po._chain_deep.clear()`, which 357f9123 removed. Teardown error. | A1 |
| S2 | major | 2 | The journal records a user cancel as `"failed"`. `_cancel_group` fires CANCEL (→ CANCELLING), and the slot fails synchronously with "Cancelled by user". The failure branch then writes the live verdict as `user_stopped`, but `_journal_stage_failed` runs unconditionally, before `run_cancelled`. Probe output: `LIVE {'rules': 'user_stopped'}` / `JOURNAL {'rules': 'failed'}`. After a restart, `last_runs` would paint the cancelled stage as an error. REFERENCE §1.1 and E10 are wrong on this. | A2 |
| S3 | major, decision | 2 | Workers with no LLM return `{"skipped": True, "reason": "no_llm"}`, and the orchestrator records `"completed"`. On a no-LLM project, catalogue, knowledge, enrichment, clustering and deep_knowledge would all render `warning`, and both rollups would be "mixed", for a known, reported skip. | A3 (decision: worker skips become `skipped` verdicts in S1 and S10) |
| S4 | major | 2 | Journal verdicts are served while a pipeline is active. A forced Fast rebuild's `sync` barrier clears at the fast boundary, after `_wipe_rebuild_caches` has emptied the concept and antibody stores and dropped finalize's state machine. So for the whole deep phase, an old journal finalize run renders concepts and antibodies `complete` over empty stores. | A4 |
| S5 | minor | 2 | The "same snapshot, no race" claim is false: counts are read before `status()`. | A5 |
| S6 | minor | 4 | Solo finalize runs: R8 overclaims (`status()` surfaces a solo run only while it is active or paused). Rows after the solo stage render `not_built` while it runs. | A6 |
| S7 | minor | 5/7 | A PAUSED live run (restart hydration pauses by default) now anchors positional rules: downstream rows with prior data render `not_built`. Consistent with harness I3, but untested through `pipelineGroups`. | A7 |
| S8 | minor | 6/7 | The dead `error && isRebuilding` StageRow branch becomes reachable. | A8 |
| S9 | minor | 2 | Barrier suppression also hides `failed` verdicts, including the one that explains a stuck barrier. | A9 |
| S10 | minor | all | Stale base: M1.5 has shipped; lint/mypy diffs must be taken against the execution base; dry-run test counts have moved. | A10 |
| S11 | minor | 8 | REFERENCE §7.5 #7 maps `skipped → complete`; Task 8 leaves `skipped` out of I16. | A11 |
| S12 | minor | 2 | The journal never records `skipped` or `restored_from_backup`. `_journal_last_runs` returns the latest run only if that run finished. | A3, A12 |
| S13 | minor | 9/6 | The Task 9 "known gaps" list omits two direct writes; the Task 6 Step 5 rationale does not hold for a scoped Deep rebuild. | A13 |

## Scrutiny prompts (answers, condensed)

1. **Can a live run hold a verdict for its current stage?** Yes, but only briefly and benignly: freshness skip, disabled skip, restore, and `user_stopped` while CANCELLING. No path returns to RUNNING with a stale current-stage verdict; START clears `stage_results`.
2. **Does anything read the `failed:` prefix?** No consumer does. `stage_results` readers compare to `completed` only (playwright_smoke, I14, `is_effectively_settled`). The real vocabulary split is on the journal side (S2).
3. **Is `_ZERO_OUTPUT_DEFECT_COUNT_KEYS` right?** Not as written: see S3. `knowledge` counts all documents, fast and deep, so it is empty exactly when catalogue produced nothing.
4. **Parity under a stuck barrier after a restart:** confirmed. Every row is cold, as today. Caveats are S8 and S9.
5. **Stories:** render as before. They pass no phase or current-stage props, so they exercise none of the new paths.
6. **Behavioral tests against pre-M1 code:** R1–R5 all fail on real assertions. The R5 guard is pinned (re-run with only the guard removed: `complete≠warning`).

## Anchor table (condensed, at `69167533`)

- **Moved:**
  - `orchestrator.py:3069` overwrite → `:3217` (`:3264` at `4505e0b6`).
  - `promoteForRebuild` `:1088–:1089` → `:1089–:1090`.
  - REFERENCE §1.1 line cites `:2263/:4424/:4364/:4451/:3062/:3069` → `:2429/:4575/:4515/:4605/:3210/:3217`.
- **Broken:** `_chain_deep` / `_chain_finalize` (now `_explicit_runs`); the R8, E10 and REFERENCE §1.1 durable-mirror text (S6, S2).
- **Still valid:** the 30 codemod call sites, the `freezeGreen.ts` ranges, the reducer, `useEnrichment`, `App` and `useDashboardPanels` anchors, `invariants.py` `ALL_INVARIANTS` and its test pins, and `journal.get_latest_run`. The 4 `test_pipeline_journal.py` failures are pre-existing.

## What the reviewer ran

- Tasks 1, 2 and 8 applied by script: 464 passed and 4 failed after the S1 fix; the 4 are the pre-existing journal failures.
- Ruff: +1 finding (`UP006`). Mypy: 7 → 7.
- Tasks 3–7 applied: codemod 30/0/0, `packages/ui` vitest 513/513, `tsc` clean, dashboard 36/36.
- R1–R5 against the pristine component.
- A cancel → journal probe (S2).
- Dry-runs of the S2, S4 and S5 edits: 48 status-endpoint tests pass.

Not run: the full suite, the live daemon / UAT (Task 10), Storybook.
