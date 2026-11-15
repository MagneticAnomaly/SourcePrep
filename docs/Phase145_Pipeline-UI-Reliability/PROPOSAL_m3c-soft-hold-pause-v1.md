# Proposal M3c: soft-hold pause without false completion

Status: Gate 1 implemented on 2026-11-15 pending live verification; Gate 2 deferred. The implementation follows the reviewed pause-only scope.
Type: explanation of the proposed behavior, failure boundaries and delivery gates.
Code baseline: `46ad74e9`.

## Scope after adversarial scrutiny

M3c has two gates. Gate 1 makes a hold interruption a resumable pause instead of a failure or a completed stage, with explicit Resume. Gate 2 adds automatic retry only after the scheduler can arbitrate hold-paused work without bypassing its queue.

Do not ship the v1 design of enqueueing a PAUSED run, transitioning it to RUNNING before acquisition, or relying on capacity callbacks. A scheduler queue entry names only project and stage; release removes the selected entry before `_resume_queued_pipeline` runs. A paused run cannot be found by that callback, and an early RESUME bypasses arbitration (`scheduler.py:1719-1767`, `:2223-2240`; `orchestrator.py:5355-5404`).

Do not ship a hold check only in `resume_paused` or `_resume_queued_pipeline`. `PipelineScheduler.acquire` does not consult `_holds`, and `_advance_pipeline`'s U4 branch releases and retries an acquisition failure (`orchestrator.py:3487-3533`). A hold refusal fed into U4 could redispatch against the hold.

## Gate 1: pause honestly, preserve output, resume explicitly

### Build-boundary conversion

Make `HoldPausedError` a hold-specific subtype of `PipelinePausedError`, preserving project, endpoint and pause metadata. Catch it before the generic exception handler in `BuildOrchestrator._run_worker` (`build_orchestrator.py:411-447`).

When a worker returns a mapping with `paused is True`, convert it to the same outcome before assigning `slot.result` or COMPLETED. Carry `pause_info`. Catalogue must preserve the `pause_info` it currently drops (`workers/__init__.py:854-909`).

Notify the pipeline listener with a hold-specific inactive-slot outcome, not a generic FAILED error. The listener returns immediately after hold-pause recording; it must not run generic failure/stop journaling, heartbeat cleanup or forced-flag removal.

### Recording-only pause for an already-flushed worker

`_run_worker` invokes listeners synchronously after making the slot inactive. Calling the ordinary `_pause_group` at that point cannot request a flush, and `BuildOrchestrator.pause` returns false on an inactive slot. Reusing its worker wait or last-stage behavior would be incorrect.

Use a recording-only hold-pause operation that:

* Accepts RUNNING to PAUSING only for the registered run and current stage reported by this slot.
* Does not signal a token, wait for a worker, or settle `ALL_STAGES_DONE`. The hold outcome already proves the worker stopped before completing that stage.
* Settles PAUSED with no new stage verdict, creates a checkpoint where appropriate, writes hold-origin marker and journal pause, stops heartbeat, releases scheduler/models, and emits status.
* Performs I/O and scheduler calls outside the orchestrator lock. It does not synchronously resume another queued run before the marker/journal record; notify eligible queue candidates only after that record commits.
* Leaves a user PAUSING, CANCELLING, terminal or replacement run alone. The first accepted owner wins. A user cancel after the hold pause owns the final state.

Add a real-thread test for slot exit to synchronous listener to hold recording. A hold outcome is not a generic FAILED event and must not write `user_stopped`, `failed`, a completed manifest, a golden checkpoint or a downstream chain.

### Hold-origin persistence and explicit Resume

Extend the pause marker with origin, attempt/run identity, stage identity, project and endpoint metadata. Hydrate that origin onto S1. Legacy markers and journal-only pause rows have no hold origin; do not silently convert them to hold-owned automatic work.

The journal must reflect a retry's RUNNING state. `_open_journal_for_resumed_run` opens a row only when none exists, and `stage_started` does not change an existing paused row (`orchestrator.py:2373-2413`; `pipeline_journal.py:260-272`). Define a resume journal transition or row so a crash during retry cannot masquerade as a fresh pause.

`resume_paused` must consult the scheduler's atomic hold-aware acquisition for the run's full required endpoint set. It leaves a hold-owned run PAUSED and its marker intact while a hold exists. An explicit Resume after the hold clears retries the stage. Gate 1 does not promise automatic retry on hold removal.

Persist enough metadata for a recovered hold-owned pause to be user-resumable when its scheduler hold did not survive restart. Do not auto-dispatch merely because the hold disappeared during the daemon's downtime.

### Preserve the output contract of each worker

Suppressing the orchestrator's later manifest is not enough. Catalogue writes `trace_augment_manifest.json` after a paused result (`augmenter.py:2527-2564`); that manifest has no paused status or `finished_at`, and resume detection treats a present manifest as complete (`resume.py:84-96`).

For each supported worker, distinguish reusable checkpoint files from completion evidence. A paused run may retain incremental output only if resume reads it as incomplete and the retry does not wipe it. A partial manifest must be marked incomplete and rejected by the resume detector, or withheld. A pre-pause manifest must not make the interrupted attempt look complete.

Add narrow conversions and tests for these paths:

* Catalogue: preserve valid checkpointed augmentations, suppress or invalidate the partial completion manifest, and return pause_info.
* Enrichment: preserve its paused result before the zero-result failure heuristic (`workers/__init__.py:1088-1127`).
* Group reasoning: retain valid partial entries only where the barrier permits reuse. A rebuild disables that reuse; Gate 1 must state whether the partial files survive and are deliberately recomputed or are reused under a hold-specific exception.
* Clustering: preserve `paused` and `pause_info` from `cluster.py:2155-2180` before its wrapper's failure heuristic.
* Deepening: return the paused outcome that `deepening.py:622-682` produces and `_deepening_worker` drops (`workers/__init__.py:1512-1527`).
* Concepts: return immediately when seeding returns `status="paused"`; do not continue Generate, Validate or Gate, and do not swallow an escaping hold into sequential fallback (`concept_seeder.py:220-237`, `:978-1000`). Document that its completed worker results are recomputed unless a durable checkpoint is added.
* Atlas: stop at the paused swarm boundary before ordinary generation, routing, role caching and markdown-link writes. A previously saved root atlas must remain prior output or be explicitly incomplete, never evidence of a complete interrupted stage (`atlas/generator.py:427-554`, `:1235-1257`; `workers/__init__.py:1290-1399`).
* Audit: an escaping hold must not be consumed as an optional Tier-2 synthesis failure (`workers/__init__.py:2014-2027`).

Concepts' deliberate discard of in-memory completed workers is acceptable for Gate 1 only because no partial completion evidence is persisted. It is not a claim of checkpoint resumability.

### Rebuild retry must not repeat its stage-start wipe

`_advance_pipeline` wipes the current stage's outputs whenever the project has the rebuild flag (`orchestrator.py:3547-3570`). A same-stage hold Resume would delete the partial work it claims to preserve.

Retrying the same registered hold pause must skip that stage-start rebuild wipe once, while retaining the rebuild flag, barrier and attempt ownership. A later ordinary stage start takes the normal wipe. If a worker cannot reuse partial output under its rebuild barrier, explicitly document that its retry starts that stage over and preserves no checkpoint benefit; do not describe it as incremental.

Gate 1's rebuild tests must inspect actual partial files before and after Resume, not just set membership and barrier presence.

### Acquisition refusal cannot trigger U4 recovery

Add a scheduler acquisition refusal reason that distinguishes a hold from capacity or another project's exclusive/swarm gate. `can_start`, `acquire` and queue selection use the same predicate for every endpoint the stage may dispatch against. `_advance_pipeline` must not run its U4 force-release/retry branch for a hold refusal and must perform the hold check before stage-start wipes or other destructive effects.

A hold-paused run in Gate 1 remains PAUSED until explicit Resume. A normal QUEUED run selected while held stays queued; the scheduler must not remove its queue entry and then claim it stayed queued. Gate 1 requires that selection rule even without automatic hold-paused retries.

Coordinator and worker endpoints are both relevant for swarm work. Clearing the primary stage node or the worker endpoint alone is not proof that dispatch is safe.

## Gate 2: automatic retry after hold removal

Defer this until a separate implementation review proves the arbitration design. The scheduler must retain blocked queued entries through selection, identify a specific registered run and stage, and admit a hold-paused run into queue arbitration without setting it RUNNING before acquisition.

A hold-clear notification publishes affected project/endpoint pairs after the scheduler lock is released. It asks only eligible hold-owned work to join arbitration. It does not call `resume_paused` directly, resume user-owned pauses, or bypass priority/FIFO. Repeated notifications are idempotent.

The selected callback rechecks registered run identity, current stage, full endpoint set and hold before dispatch. Duplicate selections cannot create duplicate workers. Clearing one endpoint must not release work that still needs another.

The existing capacity callback notifies active slots only (`scheduler.py:2035-2073`). It cannot wake a hold-paused run after its slot is released. The existing `_resume_queued_pipeline` cannot find a PAUSED run. Both require a deliberate queue contract rather than an extra predicate.

Drain timeout behavior cannot be acceptance evidence until the separately handed-off `strong_self.cancel(pid)` defect is fixed. A paused target releases its scheduler slot and is removed from swarm drain tracking (`scheduler.py:2212-2218`); assert the intended lifecycle rather than assuming repeated timeout cancels.

## Required tests

Use real BuildOrchestrator, S1, scheduler and journal instances. Existing soft-hold tests prove worker metadata; P1 tests prove user pause/cancel ordering. Neither covers the synchronous hold-outcome chain.

1. An escaping hold exception and a paused result each produce PAUSED at the same stage with no failure/stop journal, completion manifest, golden checkpoint or downstream dispatch.
2. A genuine worker exception still fails; a user pause remains user-owned; a cancel before or after hold settlement wins.
3. A hold at acquisition causes no worker, stage wipe or U4 force-reset/retry. A held entry selected by release remains queued with ordering intact.
4. A paused catalogue manifest and restart hydration leave the stage incomplete. A pre-pause manifest is not mistaken for completion of the interrupted attempt.
5. Each named worker stops later phases and returns its hold outcome. Concepts does not fall back sequentially; atlas does not run ordinary generation or post-processing.
6. Same-stage hold Resume under each rebuild scope does not repeat its rebuild wipe. Tests specify which actual partial files survive or are intentionally recomputed.
7. Hydrated hold-origin markers with a surviving hold, absent hold and journal-only pause preserve the intended explicit-Resume behavior. A retry's journal no longer reads paused while it runs.
8. Coordinator-held/worker-clear and the inverse cannot dispatch.
9. Gate 2 only: two competing projects preserve priority/FIFO, the selected identity dispatches exactly once after clear, and duplicate notifications create no duplicate worker.
10. No scheduler or orchestrator lock is held across marker, journal, checkpoint or listener I/O.

Run existing soft-hold, stale-hold, held-state, P1, state-machine and worker tests, then compare the broader suite by test id against the handoff baseline. Live checks use PowerMateReborn only after UAT pre-flight and a daemon queue check.

## Dependencies and acceptance

M3c Gate 1 must agree with M3a's attempt ownership and failure boundary. M2 remains separate. Phase 148 S0 v2 preserves user-owned and soft-hold-owned pauses and must not resume every paused run as v1 proposed.

Gate 1 is complete when no hold-aware path hard-fails or falsely completes an interrupted stage, partial output has an explicit resume contract, and a continuing hold blocks explicit Resume without destructive retry.

Gate 2 is complete only when automatic retry observes queue identity, endpoint coverage and priority/FIFO under competing work. It may ship later; Gate 1 must not claim it.


## Implementation record

Gate 1 is implemented in the build boundary, scheduler hold gate, pause-marker hydration, worker hold-result conversions, and the same-stage retry wipe exemption. Focused M3c tests cover hold pause, user-pause ownership, cancel winner, explicit resume while held, queue handoff, coordinator holds, hydration and rebuild retry preservation. Verification: `239 passed` across the hold, state-machine, P1 pause, deepening, restart, atlas, solo-stage and bounded-repair suites; the M3a/P1/orchestrator set passed `183`. Python compilation and `git diff --check` passed. No live daemon run has been performed. Gate 2 remains unimplemented: hold-clear callbacks do not automatically resume a hold-paused run.