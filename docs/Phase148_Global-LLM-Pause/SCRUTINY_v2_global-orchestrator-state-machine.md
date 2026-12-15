# Scrutiny of the S0 v2 proposal

**Status:** independent scrutiny pass, 2026-11-17. **Verdict: needs a v3.** Not ready for external review or implementation. The seven product questions at the end were decided on 2026-12-01 (DEC-9), so v3 can start.
**Subject:** [`PROPOSAL_global-orchestrator-state-machine-v2.md`](PROPOSAL_global-orchestrator-state-machine-v2.md) (draft 2026-11-14, code baseline `46ad74e9`).
**Method:** a fresh agent that had not seen the proposal being written read it against the code at `327e2cf8`. It was read-only on git and ran in an isolated worktree. The orchestrator, scheduler, state machine and recovery files are unchanged through `8c6dcd33`, so the line numbers below hold on local `main`. The session that commissioned the pass re-read the code behind the three critical findings (S0-D1, S0-D2 (a), S0-D3) and confirmed each one.

## Summary

The proposal names the right constraints: there is no `(QUEUED, PAUSE)` transition, a global resume must not resume a user's own pause, and a restart must fail closed. Three of its integration choices conflict with the current code, and each can strand work or damage a rebuild:

- the admission gate sits after the destructive part of a start,
- a scheduler-level gate cannot hold a queued run the way the proposal says,
- the claim that a global pause needs no parked successor is false for rebuilds.

It also keeps pause ownership in a new store when S1 and the pause marker already carry it. The proposal predates M3c Gate 1 and the drain-timer fix (`8d67ff94`, 2026-11-15), so v3 has to be written against the current code.

## Defects

| ID | Severity | What is wrong | Evidence | Fix for v3 |
|---|---|---|---|---|
| S0-D1 | Critical | The gate in `_start_group` runs after a start's destructive work, and a refusal there is reported as "up to date". | `run_fast_sync` writes the barrier (`orchestrator.py:795`) and wipes caches (`:831`) before `_start_group` (`:1227`). `run_deep_enrichment` runs selfheal (`:1401`), the wipe (`:1410`) and the manifest touch (`:1439`) before `:1460`. The wipe drops paused runs (F-87b), and `rebuild_blocker` allows that (`:1761-1790`). A starter that returns False with no `_gate_refusals` entry reads as "nothing to do" (`:1856`), and the route answers 409 `PIPELINE_UP_TO_DATE` (`pipeline.py:354-358`). So under PAUSED_ALL a Rebuild wipes caches, drops paused runs (S0's and the user's), and is then refused as up to date. | Check S0 where the start is decided, before any write: in `_start_blocker`/`rebuild_blocker`, in each starter beside the locality gate (recording the refusal the way `:1265-1322` do), and in the rebuild route before it writes the barrier (`pipeline.py:735-745`). Keep a check in `_start_group` under the lock as a backstop. Add a `PipelineStart("system_paused")` outcome with its own 409 code. |
| S0-D2 | Critical | A gate in `PipelineScheduler.acquire` cannot hold a queued run. | (a) `acquire` returns True for stages that need no slot before any policy runs (`scheduler.py:2148`), so validation, rules and antibodies dispatch during PAUSING_ALL, and a "rust" toggle cannot be enforced there. (b) A refusal lands in the U4 path (`orchestrator.py:3565-3613`), whose `release()` (`:3588`) dequeues an entry even when nothing was released (`scheduler.py:2253`, `del queue[...]` at `:1786`) and discards it, leaving another run QUEUED with no entry. (c) `release()` removes the entry before `_resume_queued_pipeline` runs, so "keep the queue entry" cannot be done at that point. (d) Nothing dispatches held entries on `resume_all` or a toggle turning on, because entries leave the queue only on a release. | Follow M3c's hold handling: check S0 and resource gates in `_advance_pipeline` before `acquire`, next to `hold_refusal` (`:3541-3561`), with its own refusal reason and no U4. Skip held entries in `_dequeue_next_locked` (as `:1770` does). Add an admission pump that `resume_all` and toggle-on call. Cheaper alternative: add `(QUEUED, PAUSE) → PAUSED`, remove the entry with `release_queued_stage`, and treat the run as an S0-owned pause. That loses FIFO position but needs no pump and survives restart. |
| S0-D3 | Critical | "No parked successor is needed" is false for rebuilds, and an ordinary chain is dropped. | `_pause_group(resuming=False)` passes `park_next=_rebuild_continues_past(...)` (`:5207-5210`). In a Rebuild All the forced next starter wipes and writes the barrier, then parks inside `_start_group` (`:3057-3061`). An S0 gate there refuses the park after the wipe: deep caches gone, a scope `all` barrier up, nothing parked, and nothing for `resume_all` to resume. `_parked_starts` exists to prevent exactly this (`:3106-3118`). A normal chain that reaches the gate during PAUSING_ALL is dropped, so the user's Run never reaches deep enrichment or finalize. | Let the gate admit park-only starts, which dispatch nothing. S0 records the parked successor as its own, as `_parking.system_pause_key` does (`:3172-3174`). Under S0 a chain parks instead of stopping. |
| S0-D4 | Important | The proposed ownership set competes with stores that already hold ownership, and restart matching breaks. | The proposal keeps an in-memory set plus a "persisted ownership set" that its own persistence list omits. S1 already holds `pause_origin`/`pause_run_id` (`state_machine.py:362-366`); the pause marker stores `origin`/`run_id` (`recovery.py:482-506`); hydration defaults origin to `user` (`recovery.py:1559`). `_pause_group` writes `user` markers (`:5120` early, with no run id; `:5268-5270`). After a restart every S0 pause would come back user-owned, and one interrupted mid-flush has no run id to match. | S0 pauses write `origin="global"` and the S0 generation to the marker and to S1. `resume_all` selects runs by origin and generation. The S0 file holds only mode, reason, generation, toggles and drain outcome. Draft the REFERENCE §4 rows now (DEC-1): "May work start system-wide?" → S0; "Who owns this pause?" → S1 `pause_origin`, persisted by S6. |
| S0-D5 | Important | A `system_resume` that S0 refuses leaves the run with no owner. | `system_resume` pops `_system_paused` before calling `resume_paused` (`:2311-2320`). If `swap_model`, `hot_scope_reload` or the LLM mode switch spans a `pause_all`, the run stays PAUSED with a `user` marker, and neither `resume_all` nor anything else resumes it. | When S0 refuses a system resume, hand the run to S0 ownership. |
| S0-D6 | Important | The drain-timeout rule either destroys work the user asked for or never ends. | The only "infrastructure cancel, no revert" today is `cancel_live_runs` (`:2195-2225`), which cancels every active and paused run of the project, user-paused ones included, and closes their journal rows and markers. A cooperative cancel cannot force a thread to exit, so "stay PAUSING_ALL until the slot is accounted for" may never end. The proposal gives no deadline value. | Cancel only the slot: `BuildOrchestrator.cancel(pid, bt, reason=<S0 marker>)`, ignored by `_on_build_transition` the way `_SLOT_RESET_ERROR` is (`:4098`). S1 stays PAUSED and S0-owned. Set the deadline and a terminal state, for example PAUSED_ALL with `drain_incomplete=[…]`. |
| S0-D7 | Important | Restart gaps. | Held QUEUED runs write no marker. Those past stage 0 hydrate as user-owned PAUSED with no run id and cannot be matched; those at stage 0 vanish, and with auto-recover gated nothing restarts them after `resume_all`. The proposal does not say S0 loads before `startup_recovery` (`server.py:1103`, whose auto-recover can start deep enrichment) and `_startup_auto_run` (`:1306`). The fail-closed path for a corrupt file names no state and does not say whether a manual Run is allowed. | Write global-origin markers for held queued runs, specify the load order, and name the fail-closed state. |
| S0-D8 | Important | Pause All does not cover everything that runs. | PAUSED_ALL counts only S1 runs. Archeology (`archeology.py:435`, its own `BuildType`, not through `_start_group`) and the post-flight CodeIndex build (`post_flight.py:211`) keep running and can still start. Phase 150 makes Pause All the Compact view's one control (Phase 150 README:154). | Gate both, or document the exclusion and show them in the drain counts. |
| S0-D9 | Important | There is no S0 transition table. | Undefined: `resume_all` during PAUSING_ALL (the sequential drain loop keeps pausing its snapshot unless each `_pause_group` re-checks the generation), and a repeated `pause_all`. DEGRADED and EMERGENCY have no trigger before Phase D, so they are unreachable. "Restore the toggles captured before the pause" is left over from v1 §4.4; v2's pause does not change toggles. `_pause_group(project, group)` takes no run identity, so S0 can pause a run that replaced the one it meant. | Write the full table, add an identity-checked pause, and defer DEGRADED and EMERGENCY to Phase D. |
| S0-D10 | Minor | Stale or wrong code claims. | Line citations have drifted (`_resume_queued_pipeline` is now `:5536`, `acquire` `:2134`, `cancel` `:2316`). "A user cancel removes its queue entry" is false: `_cancel_group` (`:4348-4410`) leaves an orphan entry. "Do not call `resume_paused` on QUEUED" is out of date: it now accepts QUEUED runs with `queued_by_hold` (`:2337-2361`), a path S0 must gate. "`can_start` keeps status and dispatch in agreement": it has no live caller, only the stub at `core/scheduler.py:22`. The PAUSED_ALL definition omits CANCELLING. | Rebase onto `8d67ff94` or later and correct each claim. |
| S0-D11 | Minor | API and UI gaps. | No refusal codes for Run, Resume or Regenerate under PAUSED_ALL, or for a generation mismatch. `resume-all` takes no expected generation, which the proposal's test 14 needs. A per-pause generation cannot order events within one pause, so a transition sequence number is needed too. The `/system/pipeline-queue` timeout fallback returns empty data (`queue.py:216-217`), so the dashboard must not read NORMAL from an empty answer. Neither the GET state nor S1's `to_dict` (`state_machine.py:639-660`) exposes `pause_origin`, so a run cannot be shown as "paused by Pause All". Watcher refusals back off up to 300 s (`watcher.py`), so `resume_all` should nudge the watchers. | Specify each, using `ok()`/`ApiException` (`envelope.py`). |

## Claims that hold

- There is no `(QUEUED, PAUSE)` transition (`state_machine.py:200-279`).
- `ActiveProjectGuard` blocks only archived projects (`state_machine.py:314-331`).
- An orphaned queue entry is dropped when no QUEUED S1 run matches it.
- `scheduler.cancel` discards every queue entry for the project and releases its slots.
- Swarm and exclusive refusal live in `PipelineScheduler.acquire`; `ComputeSlot.acquire` has no global policy.
- `_pause_group` waits 30 s for the flush (`:5139`), then forces PAUSED anyway.
- `_finish_completed_run(continue_pipeline=False)` exists (`:3224`).
- `system_pause`/`_system_paused` behave as described (`:2283-2320`).
- The `STAGE_QUEUE_TYPE` mapping is correct (`stages.py:165-181`).
- Two groups of one project can hydrate PAUSED, and `resume_paused` has no cross-group check.
- Hydration never auto-resumes (`recovery.py:1411-1419`).
- Dropping v1 §3 (the serve/build split) matches roadmap M4.

## Tests v3 must specify

- Forced and Deep rebuild, Regenerate and chained starts under PAUSED_ALL: no barrier write, wipe, F-87b drop, selfheal or manifest touch, and the S0 error code.
- A slotless-stage advance during PAUSING_ALL does not dispatch.
- An S0 or resource refusal never enters U4 and never loses another run's queue entry.
- `resume_all` and toggle-on dispatch held QUEUED runs on idle nodes.
- A Rebuild All whose flush finishes a group: the parked successor is S0-owned and resumed, and the barrier stays consistent.
- `swap_model`, `hot_scope_reload` and the mode switch spanning `pause_all`/`resume_all`.
- `resume_all` during PAUSING_ALL: generation checks inside the drain loop.
- Restart: S0-owned, user-owned, mid-flush-interrupted and held-queued runs are each classified correctly; S0 loads before recovery and startup auto-run.
- A drain timeout leaves S1 PAUSED and the project's other paused groups untouched.
- Archeology and CodeIndex builds under PAUSED_ALL.
- Watcher pending paths fire promptly after resume.
- A user Cancel of a held queued run removes its queue entry.

## Product questions (DEC-9, decided 2026-12-01)

Eric accepted the recommended answer to each question on 2026-12-01. The questions:

1. Should a global pause keep the requested chain going (park the next group), or end the pipeline at the group boundary?
2. If a user pauses a run that Pause All already paused, does the user take ownership, so that Resume All leaves it paused?
3. Should Pause All cover archeology and the embedding/CodeIndex builds, to be a true "global LLM pause"?
4. Drain timeout: what value, and should it stop the worker (losing its in-flight batch) or wait indefinitely?
5. Is losing FIFO position for held queued runs acceptable (convert them to PAUSED), or should v3 build the hold-plus-pump design?
6. With a corrupt S0 state file, are manual starts blocked too?
7. Should DEGRADED and EMERGENCY stay out of Phase A?

The decisions v3 must implement:

| # | Decision | Why |
|---|---|---|
| 1 | A global pause **parks the next group**. After Resume All the requested chain continues. | A user's Run should still reach finalize. |
| 2 | A user's Pause on a run that Pause All paused **takes ownership**. Resume All leaves that run paused. | The later, explicit action wins. |
| 3 | Pause All **covers archeology and the CodeIndex build**. Both are gated and counted in the drain. | The dashboard offers one global control. |
| 4 | The drain has a **fixed deadline**. When it passes, S0 cancels only the build slot; the run stays PAUSED and S0-owned, and the worker's in-flight batch is lost. | Waiting indefinitely can never end, and cancelling the run would destroy work the user asked for. v3 sets the value (the existing pause flush waits 30 s). |
| 5 | A held queued run is **converted to PAUSED** and loses its FIFO position. | Simpler than a hold-plus-pump design, and it survives a restart. |
| 6 | With a corrupt S0 state file, **manual starts are allowed and automatic starts are refused**. | The user can always get work done; nothing starts unattended in an unknown state. |
| 7 | **DEGRADED and EMERGENCY stay out of Phase A** and are deferred to Phase D. | Nothing triggers them before the LLM probe exists. |
