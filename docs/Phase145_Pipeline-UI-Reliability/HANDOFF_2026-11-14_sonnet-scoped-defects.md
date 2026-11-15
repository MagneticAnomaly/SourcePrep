# Handoff: Phase 145 scoped pipeline defects

Date: 2026-11-14.
Type: how-to guide for bounded implementation tasks, not a product-change approval.
Code baseline: local `main` at `46ad74e9`.
Owner: a follow-up implementation session. Do not start until Eric approves these product changes and the owning proposal where noted.

## Read before editing

* `HANDOFF_2026-11-14_after-3e5f6924-review.md`, especially its operating notes.
* `ROADMAP_state-ownership_2026-10-06.md` §7 and §9.
* `REFERENCE_canonical-pipeline-behavior.md` §5.3 and §5.4 for cancel and rebuild behavior.
* `pipeline-testing` skill. Tests must exercise the real orchestrator, scheduler and journal; do not replace them with mocks to make a test pass.

Do not push, stash, amend on `main`, restart a daemon over active or paused work, or run UAT against SourcePrep. Leave unrelated website edits and launch configuration alone. Commit locally only if Eric requests commits; use no attribution trailers.

## Work partition

This handoff owns only the bounded tasks below. The main session owns the M3c soft-hold proposal, the M3a barrier-safety proposal, and the Phase 148 S0 v2 revision. Do not edit those proposals or implement their designs here.

Several tasks touch `src/prep/services/pipeline/orchestrator.py`. Implement them sequentially and rebase against local `main`, never `origin/main`. Do not run them concurrently with M3a implementation.

## Task 1: triage five known test failures

Difficulty: Sonnet. Files: `tests/test_pipeline_journal.py`, `tests/test_pipeline_stage_endpoint.py`, `src/prep/api/routers/pipeline.py`.

Reproduced on 2026-11-14 at `46ad74e9`: all five fail in 1.26 s. The checkpoint test receives a real checkpoint path; the three journal tests see no run or `resume_crashed_run=False`; the unknown-group route returns 409 instead of 400. This run used temporary test directories and did not touch a live project.

Run these exact test ids:

```bash
.venv/bin/pytest tests/test_pipeline_journal.py::TestPipelineCheckpoint::test_no_checkpoint_for_safe_stage tests/test_pipeline_journal.py::TestOrchestratorJournalIntegration::test_start_group_writes_journal tests/test_pipeline_journal.py::TestOrchestratorJournalIntegration::test_cancel_writes_journal tests/test_pipeline_journal.py::TestOrchestratorJournalIntegration::test_resume_crashed_run tests/test_pipeline_stage_endpoint.py::test_cancel_unknown_group_returns_400 -v
```

`test_no_checkpoint_for_safe_stage` expects no checkpoint for `structural`, but `CHECKPOINT_STAGES` in `src/prep/services/pipeline_checkpoint.py` deliberately includes every stage. Read the checkpoint expansion history before changing either side; do not remove backup coverage merely to satisfy the test.

The three journal integration tests need the active-project fixture used by `tests/test_pipeline_orchestrator.py:40-64`. `get_project_activity_status` returns `locked` for an unregistered project (`src/prep/services/project_helpers.py:230-259`), so `_check_project_active` and ActiveProjectGuard refuse START. Patch project activity to `active` for the test, or register a real temporary project; retain real journal assertions. Patch the `WorkerFactory` re-exported by `prep.services.pipeline_orchestrator`, or the canonical `prep.services.pipeline.orchestrator.WorkerFactory`, and verify both names reach the same object.

`test_cancel_unknown_group_returns_400` conflicts with the cancel route's documented support for ProgressManager task types. `src/prep/api/routers/pipeline.py` `pipeline_cancel` treats unknown groups as task types and returns 409 `NOT_RUNNING` when no task accepts the cancel. Determine whether `not_a_group` should remain a task-type miss (update the test to 409) or the API should validate against a closed task-type set (change the route). Check existing cancel clients and task types first. Do not break `index_build`, `trace_build`, `knowledge_build` or `delta_build` cancellation.

Record each result as stale test or product defect. Any route behavior change requires Eric's approval and a REFERENCE update.

## Task 2: fix the drain-timeout cancel target

Difficulty: Sonnet. Files: `src/prep/services/pipeline/orchestrator.py`, a focused test near the existing soft-hold and drain tests.

`_start_drain_timer` calls `strong_self.cancel(pid)` for each timed-out project. `PipelineOrchestrator` has no `cancel` method. Its cross-group operation is `cancel_live_runs(project_id, revert=...)`.

Route a drain timeout through that operation with `revert=False`. A swarm-drain timeout is an infrastructure stop and must not trigger the F-84 rebuild backup overlay. Do not add a broad alias named `cancel`; its revert default would make an infrastructure cancel destructive.

Tests:

* A timeout project reaches `cancel_live_runs` with `revert=False`.
* A cancel failure is logged and other timed-out projects are still attempted.
* The orphan-hold sweep still runs after a cancel failure.
* The timer reschedules only while a swarm window is active.

Run `tests/test_soft_hold_primitive.py` and the focused drain tests. Do not call a live drain timeout in UAT without the UAT orchestrator's pre-flight.

## Task 3: create the pre-rebuild checkpoint

Difficulty: Sonnet. Files: `src/prep/services/pipeline_checkpoint.py`, `src/prep/services/pipeline/orchestrator.py`, `tests/test_pipeline_journal.py` or a focused checkpoint test file.

`_wipe_rebuild_caches` calls `create_checkpoint(idx_dir, "pre_rebuild_<timestamp>", "pre_rebuild")`, but `create_checkpoint` rejects stage names outside `CHECKPOINT_STAGES`. The first-choice F-84 backup therefore never exists in production.

Add an explicit pre-rebuild checkpoint entry point or a narrowly scoped bypass of the stage gate. Do not add `pre_rebuild` to `CHECKPOINT_STAGES` without checking every consumer of that set. Preserve the stage gate for ordinary calls and the existing empty-checkpoint cleanup.

Tests:

* The pre-rebuild call copies the trace files before the wipe.
* An unknown ordinary stage still returns `None`.
* An empty index does not leave an empty checkpoint directory.
* The F-84 revert selects the newest actual pre-rebuild checkpoint over `_golden`.

Coordinate with Task 4's revert tests. DEC-8 (decided 2026-11-14) requires attempt-scoped file restoration on explicit Stop, not a full-index overlay. The checkpoint supplies pre-attempt bytes; M3a owns the file manifest and conflict rules. Do not use this checkpoint to overwrite unrelated stages or a solo Regenerate's siblings.

## Task 4: stop a solo Regenerate cancel from reverting the whole index

Difficulty: Sonnet. Files: `src/prep/services/pipeline/orchestrator.py`, `tests/test_orchestrator_single_stage.py` and focused cancel tests.

`run_single_stage(force=True)` registers a rebuild-flagged run under a single finalize stage's name. `_cancel_group` then takes the full-index F-84 revert. Prefer no revert for a solo Regenerate cancel. A stage-scoped restore needs its own design: the checkpoint contains multiple stages and a full overlay would overwrite unrelated rebuilt outputs.

In `_cancel_group`, decide `revert` from both a rebuild barrier and a multi-stage group rebuild, not from `_force_from_start_runs` alone. Preserve Regenerate's freshness bypass and per-stage wipe on the run path. A maintenance cancel keeps `revert=False`.

Tests:

* Cancelling a forced solo Regenerate never calls `_revert_rebuild_to_backup`.
* Its run becomes CANCELLED, its journal closes as cancelled, and its pause marker clears.
* Other stage outputs are unchanged.
* A cancel of a genuine forced group rebuild still reverts.

## Task 5: gate rebuild ownership by barrier reason

Difficulty: Sonnet. Files: `src/prep/services/pipeline/orchestrator.py`, recovery/cancel regression tests.

`startup_recovery` re-marks `_force_from_start_runs` for every barrier scoped `all`, `sync` or `enrichment`. Require `reason == "rebuild"` as well. In `_cancel_group`, require a rebuild barrier before taking the F-84 main-path revert. This closes the Rebuild Enrichment case where its barrier clears at stage 10 but the flag follows the chained finalize run.

Do not gate the rebuild flag's ownership or freshness behavior on the barrier alone: the flag covers the registration window and legitimate chained work. The narrow change is which cancel paths may overlay a backup. Read `_revert_runless_rebuild`, `_rebuild_barrier_up`, `_drop_leftover_rebuild_flag` and the integration-review BACK-1/BACK-2 tests before editing.

Tests:

* A restart under `enrichment_reset` or `full_reset` does not mark the project forced.
* A restart under a `rebuild` barrier does.
* Cancelling chained finalize after the deep-enrichment barrier boundary does not revert.
* Cancelling a still-active forced rebuild does revert.
* BACK-1/BACK-2 regression tests still pass.

This task does not decide DEC-8. Do not make Stop rebuild roll back a failed in-session Rebuild All without Eric's explicit decision.

## Completion record

For each task, record the test ids, exact command output summary, files changed and remaining failure modes. Update REFERENCE for every behavior change and ROADMAP §9 with the local commit or the reason the task remains open. A focused test run is not a clean full-suite claim; compare failures by test id with the handoff's baseline.
