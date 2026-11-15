# Proposal M3a: rebuild barrier ownership and terminal launch failures

Status: partial implementation on 2026-11-15 pending live verification. Early-registration setup continuation, attempt-scoped rollback and Stop outcome reporting remain deferred.
Type: explanation of the proposed design and its trade-offs.
Code baseline: `46ad74e9`.
Sources: Thread B of `PROPOSAL_threads-B-and-C-v2-barrier-and-resume-detector.md`; A1/A4/A5 of `PROPOSAL_rebuild-pre-registration-hang-and-barrier-safety-v1.md`; current-code scrutiny on 2026-11-14.

## Decision requested

Approve a single orchestrator-owned rebuild attempt with these rules:

* Mutual exclusion and barrier ownership precede destructive setup.
* S1 and the journal expose a launch before its blocking watcher and coverage calls.
* Terminal failure closes S1, journal, metadata, heartbeat and scheduler resources together.
* Success clears only at the barrier's scope boundary. Failure retains an incomplete rebuild's barrier for an explicit Stop or retry.
* Stop reports cancel, revert and barrier-removal failures instead of unconditional success.

DEC-8 is decided: an explicit Stop after a failed Rebuild All may roll back that attempt's partial outputs, with preservation safeguards. A stage failure does not automatically roll back completed work or erase a retryable partial stage. Stop restores only files the attempt wrote, using its actual pre-rebuild checkpoint, and preserves/reports externally changed or uncertain files. It must not blindly overlay a backup across the whole index. Apply the same rule after a restart. See "Attempt-scoped Stop rollback" below.

## What the older proposals got wrong at this baseline

The rebuild routes already recheck blockers and clear a refused attempt's barrier (`src/prep/api/routers/pipeline.py:466-526`, `:546-606`, `:734-759`). `_start_group` already registers S1 and sets the forced flag in one orchestrator lock hold (`orchestrator.py:2885-2899`). Stop uses `cancel_live_runs` across active, paused and solo runs (`orchestrator.py:2189-2219`; `pipeline.py:1826-1841`). Parked runs carry a rebuild pause across group boundaries.

Those fixes do not close launch and failure ownership:

* Route barrier-write failures are warning-only or swallowed, so a forced rebuild may proceed without its selfheal/reuse barrier.
* Forced Fast performs cache wipes, watcher clearing and coverage inspection before `_start_group` (`orchestrator.py:827-904`, `:1222-1227`). Deep has equivalent pre-registration setup. A blocked call leaves no S1 run or journal row.
* Worker failure, write-guard failure, stale force-reset, post-structural failure and advance exceptions transition S1 without one terminal journal/metadata cleanup path (`orchestrator.py:2415-2469`, `:3889-3916`, `:3989-4035`, `:4082-4105`, `:4125-4146`).
* `_start_group` and `resume_paused` call `_advance_pipeline` without a terminal failure boundary (`orchestrator.py:2373-2382`, `:3010-3023`). A slot-start exception can leave S1 RUNNING with no worker.
* `_journal_run_failed` writes only a stage verdict (`orchestrator.py:5461-5484`). It does not close the journal run as failed.
* Stop ignores a False barrier-clear result and can answer `stopped:true` after failed cleanup (`pipeline.py:1826-1860`; `recovery.py:256-270`).

Thread B's proposal to clear a barrier on every terminal transition is unsafe. A failed Rebuild All has not reached its finalize boundary, and Stop needs the barrier to recognize the incomplete rebuild. Reset operations also own barriers with reasons other than `rebuild`; generic terminal cleanup must not clear them.

## Ownership model

Add a private per-project rebuild-attempt record under the orchestrator lock. It contains an opaque attempt id, requested scope, the registered S1 run identity and its setup/continuation status. It is not an S-store and does not replace S1, the journal or `.reset_barrier`.

The record provides mutual exclusion and fencing. It prevents an older attempt's callback from failing a replacement run or clearing a newer barrier. Terminal `_runs` entries do not block a fresh attempt; active runs and paused runs that the forced start cannot deliberately replace retain the existing refusal behavior.

Forced Fast, Deep and All call a common orchestrator entry. Routes no longer independently write or clear a rebuild barrier. Admission atomically rechecks blockers and installs the attempt before any wipe, store clear or watcher operation.

The ordering is:

1. Admit the attempt and write its `reason="rebuild"`, requested-scope barrier.
2. Register S1 and its existing journal `running` row before blocking watcher/coverage work.
3. Perform guarded rebuild setup and dispatch.
4. Hand the attempt through continuation or a parked run, or close it at a terminal outcome.

A required barrier-write failure refuses the attempt with a real 5xx and releases its ownership. A registration failure removes only that attempt's barrier. Do not write the barrier after destructive setup: the barrier blocks selfheal, backup restoration and reuse (`recovery.py:323-377`, `:783-810`, `:874-905`).

An ordinary continuation of the same attempt does not overwrite the barrier or create a new attempt. A fresh explicit rebuild gets a new id. Cleanup requires both attempt id and current run identity.

## Early registration without a parallel starting state

Use the existing S1 RUNNING registration and journal `running` row, including its heartbeat. Do not add a journal-only `starting` status: duplicate-launch guards read `_runs`, not journal status, and crash recovery does not recognize a new status without a wider migration.

Extract registration and journal creation from `_start_group` into a reusable operation. Preserve ActiveProjectGuard, cross-group exclusion, forced-flag ownership and journal_run_id assignment. A journal write failure must be visible with `logger.exception`; decide at scrutiny whether registration is allowed to continue without a durable row. For a forced rebuild, the safe recommendation is to fail registration rather than make an unjournaled destructive run.

Early registration creates a new reachability window: Pause, Cancel and Stop can act while setup is still running. After every setup step and immediately before dispatch, confirm that the attempt and registered run still own the work and that S1 remains eligible. Another actor's pause, cancel or drop wins; no later wipe or dispatch may follow it.

A pause during setup cannot resume straight into `_advance_pipeline`, because that would skip the unfinished forced preparation. The implementation must either resume a stored setup continuation or keep setup in a cooperatively pausable worker whose slot is visible to `_pause_group`. Choose one with explicit state and tests before implementation. A boolean that says setup completed is insufficient when setup failed halfway through.

This setup-continuation requirement is a blocker for A5. If it cannot be made bounded and testable in this milestone, ship terminal failure and route cleanup first, and leave early registration as a separate gated commit. Do not claim the pre-registration hang is observable until that commit exists.

## Terminal failure boundary

Introduce an idempotent fail-run operation shared by the launch, dispatch and terminal failure paths. It accepts the run, failing stage, error and attempt id where applicable. It performs only work still needed for that run:

* Apply `STAGE_FAILED` from an eligible S1 phase. Do not overwrite PAUSED, CANCELLING or CANCELLED.
* Close the journal run as failed through a real journal terminal method, not only a stage verdict. Preserve its checkpoint for inspection.
* Finalize run metadata as failed, stop heartbeat, release scheduler/models and write the file-log terminal event.
* End forced work according to the attempt's scope and handoff state.
* Log exceptions with `logger.exception` and return a result the caller can surface.

Call it from worker failure, write guard, stale force-reset, post-structural failure, advance-after-completion exceptions, initial dispatch, Resume dispatch and forced setup exceptions. Do not change wrong-stage failure attribution in this milestone; ROADMAP §9 owns that separate defect. Where an earlier stage's post-completion bookkeeping fails, pass the actual failed stage rather than reading an already-advanced index.

Idempotence does not mean a late callback may act on a new run. Attempt and run identity fencing comes first. An old worker's exit after a replacement run must not fail the replacement, discard its flag, remove its marker or clear its barrier.

## Barrier lifecycle by outcome

Success calls `maybe_clear_scoped_barrier` only at the requested scope's boundary. The existing `_finish_completed_run` success path remains the owner of that boundary; consolidate its three call sites without moving them ahead of metadata/journal completion.

Failure of a group before its scope's boundary leaves the rebuild barrier in place for Stop or retry. The status and error response must say the rebuild is incomplete. Failure at or after the boundary requires an explicit ownership rule: if the required group finished and its scoped barrier already cleared, a later ordinary chain failure must not resurrect that barrier.

Cancellation keeps its authorized F-84 revert and clears the barrier only after the synchronous revert finishes. PAUSED is not terminal. A successful park retains an `all` barrier. QUEUED waits retain it. Reset barriers with reasons such as `full_reset` or `enrichment_reset` are outside this cleanup.

Continuation is part of the attempt. If continuation raises, is refused, or leaves no active/paused/queued successor before the `all` boundary, fail visibly and retain the barrier. If finalize is genuinely current and the rebuild contract accepts that as the boundary, success may clear; otherwise return a distinct unfinished result. Do not silently convert a stopped chain into a successful rebuild.

A scoped Fast/Deep success may clear its own barrier while handing the remaining ordinary chain to the normal run lifecycle. A Rebuild All keeps ownership through deep and finalize, including parked starts.

## Stop reports the outcome

Keep `cancel_live_runs` active-first ordering and synchronous cancel/revert before barrier removal. On cancel or revert exceptions, log the traceback and still attempt the authorized cleanup. Do not claim that `try/finally` bounds a hung call; no timeout is in this proposal.

`clear_reset_barrier` returns whether it removed a file. Stop must re-read when it returns False while a barrier was present. An absent barrier remains idempotent success; a remaining barrier or failed cancel/revert produces a 5xx or structured `clear_failed` / `cancel_error` result, not `stopped:true` without qualification.

## Attempt-scoped Stop rollback

The rollback is an explicit Stop operation, not a reaction to an isolated stage failure. A failed group leaves S1/journal failure evidence and valid outputs available for a retry. Completed groups and stages are not discarded automatically.

At attempt admission, record an attempt id and a file-level pre-rebuild checkpoint. The F-87c checkpoint must exist before relying on it. Record each file the attempt writes, deletes or replaces, including stage outputs, manifests and shared derived stores. Shared-store ownership needs a file-level allowlist or stage-specific snapshot, not an assumption that the whole index belongs to the attempt.

On explicit Stop after failure, present the affected-file set and request confirmation. Cancel only the attempt's live runs and wait for their worker slots to become inactive before restoring. The existing cancel does not wait for cooperative workers (`orchestrator.py:4849-4870`); a synchronous cancel alone does not make restoration safe.

Restore only files owned by that attempt:

* A file unchanged since the attempt's last recorded write restores its pre-attempt bytes, or is removed if the attempt created it.
* A file the attempt never touched remains exactly where it is, including a good unrelated segment or later-stage output.
* A file whose current hash differs from the attempt's last write may have been changed by another actor. Preserve it and report a conflict; do not overwrite it.
* A file without a recorded pre-attempt snapshot or ownership entry is uncertain. Preserve it and report that the rollback is incomplete.

The response lists restored, preserved, conflicted and missing-checkpoint files. It does not claim a full rollback when the evidence is incomplete. Do not drop unrelated S1 runs, and do not keep `_force_from_start_runs` alive for future work. Clear the barrier only after the confirmed restore and conflict report; if the report is incomplete, leave the barrier and offer retry/recovery rather than silently exposing mixed state.

Persist the attempt manifest and checkpoint identity across restart. After restart, read the current files against that manifest and apply the same rule. Do not recreate ownership from the barrier alone, and do not fall back to `_golden`, an arbitrary `run-*` checkpoint or a branch snapshot for an attempt whose pre-rebuild checkpoint is missing.

For an active rebuild's Stop, the same attempt-scoped rule supersedes the current full-index F-84 overlay. A solo Regenerate never rolls back other stages. The scoped checkpoint work in `HANDOFF_2026-11-14_sonnet-scoped-defects.md` is a prerequisite; its suggestion of a full-index overlay is superseded by this decision.

## Logging within A4

Replace debug-only or silent catches in forced-launch watcher clearing, coverage checks and barrier reads/writes/clears with `logger.exception` when an exception was caught. Preserve intentional best-effort control flow except for required barrier creation and terminal registration, which must refuse or fail visibly.

No daemon-wide log redesign, thread deadline, watchdog, resume-detector change or soft-hold behavior belongs to M3a.

## Test plan

Use the real PipelineOrchestrator, BuildOrchestrator, scheduler and temporary PipelineJournal fixture from `tests/test_phase145_p1_pausing_and_slot_reset.py`. Route tests assert HTTP behavior; they do not substitute for orchestrator integration.

1. Gate coverage during forced Fast, Deep and All. Assert the attempt, S1/journal row and barrier exist before the gate; a duplicate forced launch cannot wipe or register again.
2. Raise separately from watcher clear and coverage. Assert S1/journal/metadata failed, no worker dispatch, captured traceback and correct scope barrier. A pre-registration failure leaves no run or barrier and returns a real error.
3. Pause and Cancel during gated setup. Release setup and assert no late destructive step or dispatch. Resume executes the unfinished preparation before the worker.
4. Stop during gated setup. Assert cancel and synchronous revert complete before barrier removal, with no replacement-run interference.
5. Parameterize worker failure, write guard, stale reset, post-structural failure, advance exception, initial dispatch failure, Resume dispatch failure and continuation raise/refusal. Assert S1 FAILED, journal run failed, metadata failed, heartbeat stopped and the correct barrier outcome.
6. Repeat failure cases for sync, enrichment and all. Fast/Deep success clears its own scoped barrier; all survives those intermediate boundaries. Wrong-group success calls remain no-ops.
7. Extend parked-pause tests at Fast and Deep's last stages. The `all` barrier survives the park, Resume finishes the chain, and Stop while parked cancels and reverts before clear.
8. Fail Deep after Fast completed and Finalize after Fast and Deep completed. Before Stop, assert the failure alone leaves good outputs intact. On explicit confirmed Stop, assert only attempt-written files restore; untouched and externally changed files survive; a missing checkpoint or unknown owner is reported, not overwritten. Repeat after restart and assert no stale attempt survives.
9. Exercise cancel raises, revert raises, barrier unlink failure/False, no live run, paused-only run, solo Regenerate and a non-rebuild reset barrier. Assert honest errors, cleanup order and no double revert.
10. Deliver an old run's late failure after a replacement run registers. Assert no effect on the new S1 run, forced flag, marker or barrier.
11. Preserve reset tests: generic rebuild cleanup never clears `full_reset` or scoped-reset barriers.

Existing route tests that prescribe route-owned barrier writes must move their assertions to the orchestrator boundary. Preserve the intent of active-run refusal, parked-pause, BACK-1/BACK-2 and reset tests.

Run the focused files plus:

```bash
.venv/bin/pytest tests/test_phase145_p1_pausing_and_slot_reset.py tests/test_pipeline_orchestrator.py tests/test_scoped_full_reset.py tests/test_scoped_full_reset_selfheal_race.py tests/services/pipeline/test_barrier_scope_autoclear.py tests/api/routers/test_pipeline_rebuild_stop.py tests/api/routers/test_pipeline_scoped_rebuild.py -v
```

Compare the broader suite by test id against the baseline. Live UAT uses PowerMateReborn only after the UAT pre-flight and queue check; no SourcePrep rebuild or unapproved daemon restart.

## Delivery gates

1. Resolve early-registration setup continuation and define the attempt file manifest/checkpoint format, including restart ownership and external-change detection.
2. Implement admission and terminal cleanup with failure-path tests.
3. Centralize barrier writes and honest Stop responses.
4. Implement early registration only with pause/cancel/setup-resume coverage.
5. Update REFERENCE §5.3, §5.4 and §6.1–§6.2, ROADMAP §9 and the UAT invariants with actual evidence.

M2 and M3c touch adjacent code but remain separate proposals. Do not run an M2 writer-canonicalization change concurrently with M3a.

## Acceptance

* No failed forced launch or dispatch leaves a RUNNING run without a worker or a running journal row after terminal failure.
* No rebuild proceeds without its required barrier or admits a duplicate destructive attempt.
* Every barrier has an owner through continuation and parked pause; an old owner cannot clean up a replacement.
* Stop's response reflects cancel, revert and barrier-removal outcomes.
* DEC-8 has one documented behavior across daemon restarts: explicit Stop restores only attempt-owned files after confirmation, with conflicts and missing evidence reported.
* Early registration is claimed only after setup pause/resume tests pass.

## Implementation record — 2026-11-15

The following bounded pieces are implemented and covered by focused tests:

* Forced Fast and Deep starts write their rebuild barrier before destructive setup when the route did not provide one. Solo Regenerate does not acquire a group rebuild barrier.
* Drain timeout calls `cancel_live_runs(..., revert=False)` and continues after a cancel failure, including the orphan-hold sweep.
* Startup recovery restores `_force_from_start_runs` only for barriers whose reason is `rebuild`.
* A solo Regenerate cancel does not take the group F-84 revert; forced group cancel requires a rebuild barrier.
* `_fail_run` closes S1, the journal, metadata, heartbeat and scheduler/model ownership for initial and Resume dispatch failures without clearing an incomplete rebuild's barrier. Worker, write-guard, stale-reset, post-structural and advance failure paths finalize their run metadata.
* Stop rebuild reports 500 `REBUILD_STOP_INCOMPLETE` when cancellation or barrier removal fails; the normal and idempotent cases remain successful. Route and P1 verification: 93 passed.
* The full P1 pause/cancel/restart suite passes (`79`), the M3a/P1/orchestrator set passes (`183`), and the hold/pause/worker regression set passes (`239`). Two scheduler AIMD failures remain in the documented baseline, not in the changed hold paths.

No early-registration setup continuation, automatic hold retry, attempt-scoped rollback, live daemon restart or UAT has been performed. Those remain explicit delivery gates.
