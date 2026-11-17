# Proposal: Global orchestrator state machine (S0), v2

Status: draft, 2026-11-14. **Scrutinized 2026-11-17: needs a v3** ([`SCRUTINY_v2_global-orchestrator-state-machine.md`](SCRUTINY_v2_global-orchestrator-state-machine.md)). Not approved for external review or implementation.
Type: explanation of the global pause contract and its integration choices.
Code baseline: `46ad74e9`.
Supersedes: `PROPOSAL_global-orchestrator-state-machine.md` (v1, 2026-09-08).

## Scope

S0 coordinates system-wide execution mode, resource toggles and global pause. S1 retains each group run's phase, stage and verdicts. The scheduler retains slot allocation and its wait queue. The journal retains durable run outcomes.

Drop v1 §3, its serve/build schema migration, Phase B, its free-tier questions, and the associated UI and tests. The 2026-09-15 serving contract already permits an inactive project to build and an unserved project to build; `ActiveProjectGuard` blocks archived projects (`src/prep/services/pipeline/state_machine.py:314-328`). Do not reopen that contract in this design.

Keep resource toggles, global pause, persistence, API and the Phase 150 control surface. The LLM availability probe remains Phase D and may ship after pause and resource controls.

M3c is a prerequisite. S0 must not manufacture scheduler soft-holds for every project and endpoint. Its pause uses S1's pause and queue mechanisms. If any integration later uses soft-holds, it depends on the hold pause and retry contract in `../Phase145_Pipeline-UI-Reliability/PROPOSAL_m3c-soft-hold-pause-v1.md`.

## S0 owns mode, not run state

S0 states remain NORMAL, PAUSING_ALL, PAUSED_ALL, DEGRADED and EMERGENCY.

S0 records a global transition generation, pause reason, resource toggles and drain deadline. The orchestrator records which run identities S0 paused or held queued. The scheduler retains queued stage entries until dispatch. S1 continues to own the run's phase.

`PAUSED_ALL` means no S1 run is RUNNING or PAUSING, no worker intended for an S1 run remains unaccounted for, and no S1 run is dispatched by S0, a watcher, recovery or a queue callback. QUEUED and PAUSED runs may remain. Terminal runs do not block the state.

A persisted S0 state must not be inferred from the presence of queue entries. The scheduler can drop an orphaned queue entry when no QUEUED S1 run matches it (`orchestrator.py:5355-5388`). Conversely, S1 QUEUED state without a matching scheduler entry is a stalled run, not proof of a healthy queue.

## Pause all

### Entry and admission barrier

`pause_all()` changes S0 NORMAL to PAUSING_ALL before iterating runs. Record a monotonically increasing generation for that pause. All starters and resume paths consult S0 before registering or dispatching work. Watcher triggers, manual Run, forced rebuild, solo Regenerate, system resume, startup auto-run and recovery must pass this gate.

S0's scheduler gate rejects new acquisitions for PAUSING_ALL and PAUSED_ALL. The gate belongs at `PipelineScheduler.acquire`, which also handles swarm and exclusive refusal (`scheduler.py:2112-2176`), not inside `ComputeSlot.acquire`, which lacks global policy. `can_start` consults the same predicate so status and dispatch agree.

An admission check and run registration need one orchestrator lock hold, or an equivalent generation check after registration. Otherwise a start accepted just before `pause_all()` can register after its run snapshot and survive the drain. Every start path must pass the gate at `_start_group`, not only at its public wrapper.

### RUNNING runs

Snapshot RUNNING runs under the orchestrator lock, then call `_pause_group` outside it. Record only the runs whose `PAUSE` transition S0 caused. A run already PAUSING for a user pause retains that ownership; S0 waits for it but must not claim it.

A run that finishes its last stage during the pause flush may settle COMPLETED. S0's admission gate prevents the normal chain from starting another group. No parked successor is needed for S0 if `_finish_completed_run` can be told not to continue. Do not use `system_pause`, whose `_system_paused` record and continuation semantics belong to config changes.

If a worker outlives the existing 30-second flush wait, S0 remains PAUSING_ALL until its slot is accounted for or an explicit drain-timeout policy stops it. A PAUSED S1 state beside an active worker does not satisfy PAUSED_ALL. A drain timeout must use an infrastructure cancel with `revert=False`; it must not trigger a rebuild backup overlay. Report that outcome as an incomplete pause with its failed drain details, rather than claiming all partial work was safely flushed.

### QUEUED runs

Do not fire `Event.PAUSE` on QUEUED. That transition does not exist. Do not CANCEL queued work, since global pause must preserve the requested run.

Keep the scheduler entry queued and record its S1 run identity as globally held. The scheduler's global gate prevents its acquisition while S0 is PAUSING_ALL or PAUSED_ALL. `_resume_queued_pipeline` must not turn it RUNNING merely because a slot was released: re-check the S0 gate and keep both S1 and the queue entry in QUEUED.

This is dequeue-and-hold in behavior: the item remains in the scheduler's durable-for-process queue but cannot be dispatched. A literal removal would need a new requeue record and must not reuse `scheduler.cancel(project_id)`, which discards queue entries (`scheduler.py:2281-2291`).

A user cancel of a globally held queued run still cancels it and removes its queue entry. A user per-group Resume does not override PAUSED_ALL. S0 records neither as work it should resume later.

### PAUSING and PAUSED runs

A run already PAUSING is left to its owner and counted as draining. A run already PAUSED is left PAUSED and is not added to S0's resume set. Its user or soft-hold ownership survives global resume.

A run that was paused by S0 and then explicitly cancelled or replaced is no longer eligible for resume. Check identity, not only `(project_id, group)`, when resuming.

### Completion and notification

After each pause settle, completion, cancel or queue change, recompute the drain from S1 and worker slots. Enter PAUSED_ALL only under the contract above. Emit S0's event after committing the state, outside its lock.

Pause operations may run concurrently only if `_pause_group`'s shared bookkeeping is proven safe under that concurrency. Sequential calls are acceptable for the first implementation; the API must expose PAUSING_ALL while they run rather than hold the global lock for the entire wait. Do not hold S0's lock across orchestrator or scheduler calls.

## Resume all

`resume_all()` restores the resource toggles captured before the global pause, subject to any later explicit resource change. It moves S0 to NORMAL or DEGRADED before releasing held work, using the same generation to reject a resume from an older pause.

Resume only runs S0 paused, while their registered identity is unchanged and they are still PAUSED. Release globally held queued runs back to ordinary scheduler acquisition; do not call `resume_paused` on a QUEUED run. Preserve user-paused and soft-hold-paused runs.

Resume each project through its existing `_start_blocker` / scheduler rules. Hydration can leave two groups of one project PAUSED; resuming both would violate their shared-file exclusion. Select at most one eligible group per project, and leave another group queued or paused until the first completes. This depends on the separate ROADMAP §9 fix for `resume_paused`'s cross-group check; do not treat a global loop as proof of safety.

If an S0 pause found nothing active or queued, it may still establish PAUSED_ALL as an admission barrier. Its API result should report `state=paused_all` and an empty ownership set, not `paused=false` as if the request did nothing.

## Resource toggles

Use `STAGE_QUEUE_TYPE` (`src/prep/services/pipeline/stages.py:161-181`) as the resource mapping. A disabled resource prevents acquisition of that queue type. It does not stop an in-flight stage or fabricate a pause by itself.

Global pause uses S1 pause and the S0 scheduler gate, not the resource toggles as its state machine. Capture toggle values when global pause begins. `resume_all()` must not silently undo a resource edit made during the pause; persist explicit edits with their generation and apply the latest intended configuration.

A disabled resource may leave a run QUEUED. It must not produce the FAILED state when a stage cannot acquire compute. Status reports the blocked resource separately from the run's S1 phase.

## Persistence and restart

Persist S0 mode, reason, resource toggles, generation and drain outcome atomically under `$PREP_DATA_DIR`. The file is global state, not embedded project state.

On startup:

* NORMAL restores normal admission.
* PAUSING_ALL restores PAUSED_ALL as an admission barrier, with a recovery-required detail. Do not assume every worker drained before the process died.
* PAUSED_ALL restores PAUSED_ALL and never auto-resumes.
* DEGRADED restores DEGRADED and starts the configured health policy.
* EMERGENCY requires explicit reset.

A corrupt or unreadable state file must fail closed for automatic building: block automatic starts and surface a recovery error. v1's silent NORMAL fallback could restart writes after a user asked for a global stop. An explicit operator reset can return to NORMAL.

S1 pause markers rehydrate paused runs independently. S0's persisted ownership set is advisory until matched to an existing paused run; a missing run is not recreated from S0 alone. Queued scheduler entries do not survive a process restart, so PAUSED_ALL recovery must not claim queued work will resume automatically. Preserve recoverable work through S1/journal semantics and surface queued-work loss.

A user pause made before global pause remains user-owned after restart. Global resume does not clear its marker. This reverses v1 §5.3's decision to supersede user pause ownership.

## API and dashboard contract

`GET /system/global/state` returns S0's status, drain counts, failed drain details and generation. `POST /system/global/pause-all` and `/resume-all` return the committed state and which runs were paused, held queued or resumed. `POST /system/global/resources/{resource}` validates the resource and reports its persisted value.

Add the same status to `/system/pipeline-queue`. SSE `global_state_changed` carries the generation so the dashboard can discard an older event.

Phase 150 owns the chrome and component placement. It renders S0 status and invokes these endpoints. It does not derive global mode from a single selected project's panel or infer a queued run from the scheduler alone. Serve/build controls are absent from this design.

## Concurrency tests

Use real S0, S1, scheduler, journal and build-slot instances with controlled workers and external calls.

1. A RUNNING run enters PAUSING and then PAUSED. Its pause marker, journal and scheduler release agree.
2. A QUEUED run stays QUEUED through global pause, capacity release and global resume. It is never cancelled and never dispatched while S0 is paused.
3. A start racing `pause_all()` either registers before the snapshot and is paused, or is refused by the admission gate. No untracked RUNNING run remains.
4. A queued orphan entry cannot create PAUSED_ALL's proof of work, and cannot resume a terminal or missing S1 run.
5. A user PAUSING or PAUSED run is not claimed by S0. Global resume leaves its pause in place.
6. A soft-hold-owned pause remains under its hold until M3c's retry rules permit it.
7. A run cancelled or replaced after S0 paused it is not resumed by identity confusion.
8. A worker that outlives its flush keeps S0 in PAUSING_ALL. Drain timeout stops it with `revert=False` and reports incomplete flush.
9. A group whose last stage completes during pause does not chain into another group under PAUSED_ALL.
10. Two hydrated paused groups of one project are not both resumed. A later group waits for the first's completion.
11. A global pause with no runs blocks subsequent Run, watcher, recovery, solo-stage and system-resume starts until resume.
12. Restart from PAUSING_ALL or PAUSED_ALL never auto-resumes. Corrupt state fails closed for automatic writes.
13. Resource toggles block only their `STAGE_QUEUE_TYPE`, preserve queued runs, and survive restart.
14. An S0 resume from an older generation cannot release a newer pause.
15. No scheduler or S0 lock is held while `_pause_group`, a listener, journal I/O or checkpoint I/O runs.

Update `../Phase145_Pipeline-UI-Reliability/REFERENCE_canonical-pipeline-behavior.md` §4's S0 row, the action/event matrices, and the dashboard contract. Add the queue and drain invariants to the UAT suite. Live UAT uses PowerMateReborn only after the UAT orchestrator's pre-flight and daemon queue check.

## Delivery order after approval

1. Scrutinize this document with M3c's accepted design and the two-hydrated-groups defect. Resolve pause ownership and restart of queued work before code.
2. Implement S0 admission, resource gates, run ownership and persistence with focused concurrency tests.
3. Add API and SSE status; run pipeline and scheduler regression suites.
4. Integrate the Phase 150 control surface, then verify with the Playwright smoke harness.
5. Add the LLM availability probe only after pause and recovery behavior passes.

No implementation or external review should start from v1's Phase B, its unconditional resume-all loop, or its assumption that a QUEUED run can receive PAUSE.
