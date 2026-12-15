# Phase145 session recovery — 2026-11-16

## Scope and status

Recovered the interrupted `Phase145 pipeline UI reliability` session and continued its explicit, attempt-scoped Stop rollback work under the existing DEC-8 decision. The work is **uncommitted** in the main checkout; no push, daemon restart, live project rebuild, or live UAT was performed.

The original session had committed:

- `7198b96e0 fix(pipeline): record stage verdicts through S1`
- `24e7bac93 fix(pipeline): report incomplete rebuild stops`

Its remaining uncommitted work was an attempt manifest, preview/confirm Stop methods, and a UI confirmation draft that failed because tests called a stateful React component directly.

## Recovered implementation

- `RebuildAttempt` persists a unique attempt ID, requested scope, actual pre-rebuild checkpoint ID, file ownership and pre-/post-write hashes, and unresolved shared-store evidence in `rebuild_attempt.json`.
- Pre-rebuild checkpoints cover declared stage outputs, stage manifests, knowledge stores, and the existing wipe-map extras. Runtime metadata and the attempt manifest are never restored as pipeline outputs.
- The existing pre-rebuild checkpoint function retains its ordinary trace-checkpoint behavior; the attempt-scoped path uses the expanded allowlist.
- Stop preview is read-only. Confirmation rejects a stale/mismatched attempt ID, cancels matching work with `revert=False`, and waits up to 30 seconds for matching live worker threads before restoring files.
- Confirmed restore uses only the matching attempt's checkpoint; no `_golden`, arbitrary run checkpoint, or branch snapshot fallback. Externally changed and uncertain files are preserved and reported.
- Incomplete restoration returns HTTP 409 `REBUILD_ROLLBACK_INCOMPLETE` and retains the barrier and manifest. A complete restoration clears the barrier only after restore succeeds; a remaining barrier returns HTTP 500 `REBUILD_STOP_INCOMPLETE`.
- Restored filenames map back to actual stage IDs and go through `record_stage_restored` before terminal stopped runs are retired. Cancelled rebuild runs are retired without restoring bytes, so a failed restore cannot resurrect them on restart.
- Active Rebuild Stop and interrupted-rebuild Restore prior data use the same DOM-rendered confirmation control. Missing manifests and preview/confirmation failures do not invoke the legacy whole-index Stop path.

## Verification

Executed with `.venv/bin/pytest` and the repository's npm workspaces:

```text
119 passed: tests/test_rebuild_attempt.py,
  tests/test_phase145_p1_pausing_and_slot_reset.py,
  tests/api/routers/test_pipeline_rebuild_stop.py,
  tests/test_pre_rebuild_checkpoint.py, tests/test_checkpoint_stages.py

191 passed, 1 failed in adjacent pipeline tests:
  tests/test_pipeline_orchestrator.py, tests/test_pipeline_journal.py,
  tests/test_recovery_manager.py, tests/test_scoped_full_reset.py,
  tests/test_scoped_full_reset_selfheal_race.py,
  tests/services/pipeline/test_barrier_scope_autoclear.py,
  tests/api/routers/test_pipeline_scoped_rebuild.py, tests/test_checkpoint_stages.py

The sole adjacent failure was
  tests/test_recovery_manager.py::TestCleanShutdownMarker::test_check_marker_read_only.
Its isolated rerun passed (1 passed). The file has a known shared clean-shutdown
startup-snapshot ordering issue documented in COMPLETION_2026-11-15_sonnet-scoped-defects.md.

566 UI tests passed (40 files), including 20 focused confirmation/banner tests.
packages/ui and src/prep/dashboard TypeScript checks passed.
Focused Ruff F/E9 checks and git diff --check passed.
```

The tests use temporary projects, real orchestrators/build slots, and temporary journals where applicable. No real project index was targeted. The full Python repository suite was not run.

## Explicit remaining limitations

1. **Shared SQLite stores are not fully restorable by this file manifest.** If rebuild setup cleared concept or antibody rows, the manifest records missing shared-store evidence. Confirmation reports incomplete and retains the barrier rather than reconstructing unknown rows or claiming complete rollback. A separate scrutinized design is needed for snapshot/restore of those daemon-level stores.
2. **The live daemon is stale.** `/health` reports the five changed backend files. The daemon was not restarted, so these changes have not been exercised through a live HTTP rebuild. A restart requires the UAT skill's queue checks and explicit authorization in the relevant live session. At the final check, `/system/pipeline-queue` was empty; this is a point-in-time observation, not standing approval.
3. **Early-registration setup continuation, automatic hold retry, and M4 are not completed by this recovery.** This work does not claim the entire M3a proposal is accepted or complete.
4. **Worker writes during cancellation remain bounded by cooperative cancellation plus a 30-second drain.** A worker that remains alive refuses rollback. The drain is not a forced thread kill and does not guarantee that arbitrary third-party child processes have stopped.
5. **Interrupted-draft cleanup:** the original direct-call React tests were replaced by real DOM interaction tests. No React mock was added or modified. Several intermediate failing runs were investigated; only the final counts above describe the current tree.

## Next safe step

Review the uncommitted diff and the shared-store limitation before treating DEC-8 as fully delivered. For live verification, use a temporary/fixture project through the UAT harness only after the daemon's code is current and the queue/approval checks pass. Do not target SourcePrep itself or a project with another session's active/paused run.

The follow-up review found four unresolved correctness issues despite the passing suites: unrelated live runs can be cancelled, unrelated terminal runs can be removed during cancellation cleanup, incomplete evidence can delete an unrecorded file, and confirmation state is not bound to project changes. See [the review and preliminary repair plan](2026-11-16-phase145-review-and-repair-plan.md) for evidence, repair phases, regression tests, and acceptance gates. Those findings are not fixed in this checkpoint.

Unrelated pre-existing working-tree changes (marketing/docs pages, launch configuration, skills, and other handoffs) were preserved and are not part of this recovery claim.
