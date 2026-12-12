# Phase145 rollback review and repair plan

**Date:** 2026-11-16
**Review scope:** uncommitted DEC-8 attempt-scoped Stop rollback draft recovered from the interrupted Phase145 session.
**Status:** confirmed review findings; repair plan is preliminary. No findings in this document are fixed yet.
**Related:** [session recovery](2026-11-16-phase145-session-recovery.md), [DEC-8 and M3a proposal](../Phase145_Pipeline-UI-Reliability/PROPOSAL_m3a-barrier-safety-v1.md), [roadmap](../Phase145_Pipeline-UI-Reliability/ROADMAP_state-ownership_2026-10-06.md).

## Intent and current boundary

DEC-8 requires explicit confirmation before restoring a failed rebuild's attempt-owned files, preservation of externally changed or uncertain files, and the same behavior after restart. The recovered draft implements the preview/confirm API and basic attempt manifest, but its green tests do not prove that unrelated work is safe.

This review was read-only. No source, test, website, launch-configuration, or daemon behavior was changed during the review. Existing unrelated working-tree changes remain preserved.

## Confirmed findings

### P1 — Confirmation can cancel unrelated live runs

**Evidence:** `PipelineOrchestrator.confirm_rebuild_rollback()` in `src/prep/services/pipeline/orchestrator.py` around lines 4997–5010 accepts a live run when `rebuild_attempt_id` is `None`, assigns the requested attempt ID to it, and then calls the project-wide `cancel_live_runs(..., revert=False)`. Hydrated runs created by `RecoveryManager.hydrate_paused_runs_from_disk()` do not receive the manifest's attempt ID; their state machine is constructed without that field.

**Failure scenario:** after restart, a paused or ordinary unbound run exists beside a failed rebuild's manifest. Confirming rollback binds that run to the old attempt and cancels it. The requested attempt ID therefore does not establish that the work belongs to the attempt.

**Required invariant:** confirmation must refuse any live run whose ownership is unknown or belongs to a different attempt. Never assign ownership as a side effect of confirmation. Recovery must explicitly hydrate the persisted attempt ID, and a missing ID must produce a safe refusal with a recovery path.

### P1 — Rebuild cancellation removes unrelated terminal runs

**Evidence:** the later `if was_rebuild` block in `_cancel_group()` in `src/prep/services/pipeline/orchestrator.py` around lines 4459–4468 selects every terminal run whose `key[0] == project_id` and `item.is_terminal`. It has no attempt-ID predicate. The earlier cancellation block does filter by the current attempt ID, but the later block discards that protection.

**Failure scenario:** a terminal run belonging to another attempt or a completed historical run remains registered when a rebuild is cancelled. The cleanup loop removes it and retires its marker, changing the run registry and dashboard/history state for work outside the rollback attempt.

**Required invariant:** cancellation cleanup must remove only runs explicitly owned by the cancelled attempt, and only when the intended terminal transition is complete. Unrelated terminal history must remain registered. The two cleanup blocks need one ownership rule, not competing predicates.

### P1 — Incomplete evidence can delete an unrecorded file

**Evidence:** `RebuildAttempt.restore()` in `src/prep/services/pipeline/rebuild_attempt.py` around lines 210–216 deletes a file marked `created_by_attempt` when its current hash matches `last_write_sha256`, **or when `last_write_sha256` is `None`**. `record()` records absence at manifest creation, but `record_write()` is called only for selected outputs after manifest writing. A file created or changed outside that hook can be marked as attempt-created without a recorded write.

**Failure scenario:** a file that did not exist at initial `record()` is created externally, never passes through the attempt's write hook, and remains with `last_write_sha256=None`. If its checkpoint evidence is incomplete, confirmation can delete the external file while reporting an incomplete rollback.

**Required invariant:** absence of a recorded write must never authorize deletion. A created file may be removed only when its current bytes match a recorded attempt write and its ownership evidence is complete. Missing ownership or checkpoint evidence must preserve the file and produce a conflict/incomplete result.

### P2 — Confirmation state survives project changes

**Evidence:** `RebuildRollbackConfirmation` in `packages/ui/src/components/trace/RebuildRollbackConfirmation.tsx` stores preview state and captures `projectId` in async callbacks. There is no effect keyed to project changes and no cancellation/stale-response guard around preview or confirm.

**Failure scenario:** open a preview for project A, switch to project B while the preview request is pending, and let the old response arrive. The old attempt preview can remain visible. Confirming after the switch can call the current project ID with the old attempt ID, or render the old conflicts and missing evidence in the new project's panel.

**Required invariant:** project changes clear the dialog and pending errors, invalidate late responses, and make confirmation impossible until a new preview for the current project is loaded. The attempt ID must remain bound to the project that produced it.

## Preliminary repair plan

### Phase 1 — Establish ownership before touching files or workers

1. Give every rebuild attempt an explicit owner record containing the attempt ID, scope, checkpoint ID, and owning run IDs. Treat the persisted manifest as the restart source of truth.
2. During hydration, resolve the attempt manifest before creating or registering the paused state machine. If the manifest is missing, unreadable, or ambiguous, do not bind the run to an attempt; surface a recovery/refusal state instead.
3. Make `confirm_rebuild_rollback()` validate every live run before cancellation. Reject unknown ownership and mismatched attempt IDs. Do not mutate `rebuild_attempt_id` during confirmation.
4. Replace the project-wide terminal cleanup in `_cancel_group()` with an attempt-scoped predicate shared by the earlier and later cleanup blocks. Never remove unrelated terminal history.
5. Fence completion and barrier clearing by attempt identity as well as scope. A late completion from an older attempt must not retire a newer attempt's manifest or barrier.

### Phase 2 — Make file restoration evidence conservative

1. Require a recorded attempt write and a matching current hash before deleting a file created during the attempt.
2. For pre-existing files, require a real checkpoint entry and verify the current bytes against the recorded write before restoring. If the file was deleted, changed externally, or has no evidence, preserve it and report the conflict.
3. Make preview and restore share one eligibility function so the preview cannot advertise an action that restore would perform differently.
4. Keep the manifest after incomplete restoration and retain the barrier. Do not delete the attempt manifest until the confirmed operation is complete and its report is recorded.
5. Preserve the existing no-fallback rule: no `_golden`, arbitrary `run-*`, or branch snapshot may substitute for the attempt's checkpoint.

### Phase 3 — Make the confirmation UI project-bound

1. Reset `preview`, `busy`, and `error` when `projectId` changes.
2. Use an effect cleanup or request-generation token so late preview responses cannot populate a different project's dialog.
3. Disable confirmation while the project identity is changing or a new preview is pending.
4. Show incomplete/conflict reports without dismissing the dialog or clearing the barrier. A subsequent action must reload the preview rather than reuse a stale attempt ID.
5. Keep both the active Stop row and interrupted-rebuild Restore prior data action on this same control.

### Phase 4 — Resolve shared-store recovery separately

The current file manifest cannot reconstruct concept/antibody rows that rebuild setup cleared from daemon-level SQLite stores. The manifest already records this as missing evidence, causing incomplete rollback and a retained barrier. A separate scrutinized design is required for snapshot/restore of those stores; do not treat file restoration as a complete project rollback.

## Regression tests to add before accepting the repair

| Case | Expected result |
|---|---|
| Unbound live run beside a persisted failed attempt | Confirmation refuses; worker and run remain untouched |
| Live run owned by a different attempt | Confirmation refuses; newer attempt's run and barrier remain untouched |
| Terminal run belonging to another attempt | Cancellation cleanup leaves it registered and retains its history |
| File created externally after initial `record()` with no `record_write()` | Restore preserves it and reports a conflict/incomplete result |
| Pre-existing file whose checkpoint is missing | Restore preserves current bytes and reports missing evidence |
| Deleted pre-existing output with incomplete evidence | Restore reports incomplete; no claim of restoration |
| Externally modified file after a recorded attempt write | Current bytes are preserved and reported as conflict |
| Restart with valid manifest and hydrated paused run | Ownership is explicitly restored; confirmation applies only to that attempt |
| Restart with missing/corrupt manifest | Safe refusal; no whole-index fallback |
| Old attempt completes after a newer attempt starts | No newer manifest, run, or barrier is cleared |
| Preview response arrives after project switch | Old preview is discarded; no dialog for the old attempt appears |
| Confirm clicked after project switch | No request combines the new project ID with the old attempt ID |
| Incomplete rollback response | Dialog stays open with the report; barrier remains; retry reloads preview |
| Missing shared-store evidence | Incomplete result; no claim of complete rollback |

Run the existing 119 focused backend tests and 566 UI tests again after repairs, plus the adjacent pipeline suite. The known file-order-sensitive `test_check_marker_read_only` case should be rerun alone if it fails in a combined suite; its isolated pass is already documented in the recovery handoff.

## Acceptance gate for the next session

Do not call DEC-8 complete from green tests alone. Require the ownership tests, conservative file-evidence tests, restart tests, and project-switch UI tests above. Then perform live verification only with current daemon code and the UAT queue/approval checks. Never target SourcePrep itself or a project with another session's active/paused run.

The recovered work remains uncommitted and unpushed. This handoff documents the review and plan; it does not authorize implementation or a daemon restart.
