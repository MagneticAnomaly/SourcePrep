# Phase 145 Reference — Canonical pipeline behavior

**Status:** Living reference. Created 2026-06-18; **re-derived against code 2026-10-06** at `3596543a` (see changelog). Where it documents what *is*, it cites code. Where it documents what *should be*, the row or section says **(target)** and names the milestone that delivers it.
**Purpose:** One document that answers "which store owns which pipeline question, and what should every layer show for every action and event." The UAT invariant suite asserts against it; the re-centering plan and Phase 148's S0 are checked against it.
**Evidence base:** [`EVIDENCE_2026-10-06_code-reverification.md`](EVIDENCE_2026-10-06_code-reverification.md) (current), [`EVIDENCE_s1-vs-everyone-sync-table.md`](EVIDENCE_s1-vs-everyone-sync-table.md) and [`EVIDENCE_findings-replayed-against-pure-s1.md`](EVIDENCE_findings-replayed-against-pure-s1.md) (June, partly superseded — rows marked in the 2026-10-06 evidence).
**Executed by:** [`PROPOSAL_state-machine-re-centering-v2.md`](PROPOSAL_state-machine-re-centering-v2.md) (milestone M1) and the later milestones in [`ROADMAP_state-ownership_2026-10-06.md`](ROADMAP_state-ownership_2026-10-06.md).

---

## Changelog

| Date | Change | Evidence |
|---|---|---|
| 2026-10-06 | §1: `ACTIVE_STATES` corrected (QUEUED in, PAUSED out). `"skipped"` added to the stage-result vocabulary (written since April). `user_stopped` meaning corrected (cancel, not pause). OQ1 closed. | E1, E2, E10 |
| 2026-10-06 | §2: RECOVERING rows marked unreachable. Direct-mutation writers listed. | E3, E2 |
| 2026-10-06 | §3: inventory grows to 11 stores (journal, run history); S8 marked stateful; soft-holds moved from S6 to S7. | E9 |
| 2026-10-06 | §4: "last finished run" moves from S3 to S10 (journal); "system mode" row added for Phase 148's S0 (target); target invariant restated as the v2 resolution order. | E8, E19 |
| 2026-10-06 | §5.1 (scrutiny D7) re-derived from the single Run button; §5.5 from Update; §5.6 replaced (per-group pills removed). | E27, E28, E19 |
| 2026-10-06 | §5.4 corrected: force-reset fails stale runs, it does not RESET or clear the barrier (`DELETE /pipeline/reset-barrier` does). §7.4 replaced with the rollup the code actually computes (README §4b's priority order was never implemented). | code read, `orchestrator.py:1839`, `pipelineRollup.ts` |
| 2026-10-06 | §6.1 gains chaining rows (`3596543a`); §6.3 records the direct-write skip; §6.4 labeled target (scrutiny D8); §6.7 marked unreachable. | E22, E2, E3 |
| 2026-10-06 | §7 rewritten in the real `StageState` vocabulary with the v2 resolution order and the per-stage zero-output policy. | E4, E6, E7, E18 |
| 2026-10-06 | §8 marks shipped invariants (I1, I2, I3, I13, I14, I15) and adds I16 (proposed). | E25 |
| 2026-10-06 | §9: each OQ given a status and owner; OQ7 gets a mechanism (scrutiny D10). | — |
| 2026-10-06 | §10: precedent framing fixed (scrutiny D11). | — |
| 2026-10-17 | §5.1, §5.5 and §6.1 re-derived from `_continue_pipeline`: one rule crosses every group boundary, a group with nothing to do hands on to the next, and `/pipeline/all` reports its outcome as itself (M1.5 shipped, `357f9123`). Update calls `/pipeline/all` (`05af7dbb`). | FINDING_pipeline-stops-at-group-boundaries |
| 2026-10-17 | §5.1 and §4: finalize's incremental hatch fires once per changeset (`finalize_consumed_changeset.json`); S1 gains `resumed_from`. | test_finalize_changeset_consumed.py |
| 2026-10-17 | §5.4 gains the forced-rebuild rule: all three Danger Zone rebuilds refuse over an active run before any barrier, wipe or store clear, and drop a paused run they redo (`e01953a5`, `4866c0bf`, Rebuild all follow-up). | same, §8 |
| 2026-10-17 | §1.1 durable mirror: the journal now records `"skipped"` (freshness, disabled and worker skips) and `"user_stopped"` (user cancel) alongside completed/failed; still not `restored_from_backup` (M1 amendments A2, A3). | test_phase145_m1_user_stop_journal.py, test_phase145_m1_worker_skip.py |
| 2026-10-17 | §4: S6 gains `rebuild_wiped_at.json`. A forced Fast or Deep rebuild stamps finalize (its concept and antibody stores are emptied); `/pipeline/status` does not serve a journal run that finished before its group's wipe (M1 Task 2 follow-up). | test_phase145_m1_rebuild_wipe_marker.py |
| 2026-10-17 | §4: a forced solo finalize-stage run (Regenerate) also stamps finalize, since U15 deletes its files and a failed worker leaves them deleted. §6.6: `last_runs` is served (Task 2) and lists when it is not: any group running (A4), barrier keeps only `failed` (A9), the wipe marker (M1 Task 2 review fixes). | test_phase145_m1_rebuild_wipe_marker.py, test_phase145_m1_status_last_runs.py |
| 2026-10-17 | §4, §6.6: a forced solo Regenerate stamps only its own stage (`finalize.<stage>`), so `last_runs` drops just that stage's older verdict; the other finalize verdicts, an unrelated failure included, are still served (M1 Task 2 hardening). | test_phase145_m1_rebuild_wipe_marker.py, test_phase145_m1_status_last_runs.py |
| 2026-10-17 | §4, §6.6: a finalize stage's verdict is the newest finished run's that covered it. `status()` overlays a solo Regenerate's verdict (and failure detail) onto a copy of a terminal finalize group run's when it finished later; `last_runs.finalize` does the same from the stage's own journal row. A wipe stamp hides a run or verdict that finished at it, not just before (M1 review fixes U1, M). | test_phase145_m1_solo_verdict_overlay.py, test_phase145_m1_status_last_runs.py, test_phase145_m1_rebuild_wipe_marker.py |
| 2026-10-17 | §1.1, §6.2: `"user_stopped"` is written while the machine is CANCELLING, not after it is CANCELLED (`BuildOrchestrator.cancel` notifies `_on_build_transition` synchronously; `STAGE_STOPPED` follows in the same `_cancel_group` call). §1.1 gains the worker-reported `"skipped"` row (A3), including what happens when a pause has `STAGE_COMPLETED` rejected (M1 Task 9 review fixes). | test_phase145_m1_user_stop_journal.py, test_pipeline_state_machine.py |

---

## 0. How to read this document

- **§1–§3 describe what is**, cited to code at the revision date.
- **§4 is the ownership rule**: one canonical store per question.
- **§5** is the (user action × group state) matrix. **§6** is the (system event × group state) matrix.
- **§7** is the UI rendering contract. **§8** is the invariant catalog. **§9** is the open-question ledger.

**Naming.** "S0–S11" in this document are *state stores*. Phase 150 uses "S0–S9" for unrelated *work scopes*; Phase 148 uses "S0" for its proposed global state machine, which this document adopts as store S0 (target). When citing across phases, write "store S1", "scope S3", etc.

---

## 1. The state machine vocabulary (what is)

`src/prep/services/pipeline/state_machine.py` — one `PipelineGroupStateMachine` per (project, group) run.

```
PipelineState (10):
    IDLE  QUEUED  RUNNING  PAUSING  PAUSED  CANCELLING  CANCELLED  COMPLETED  FAILED  RECOVERING

Event (15):
    START  ENQUEUE  CAPACITY_AVAILABLE  STAGE_COMPLETED  ALL_STAGES_DONE  STAGE_FAILED
    PAUSE  STAGE_FLUSHED  RESUME  CANCEL  STAGE_STOPPED
    CRASH_DETECTED  RECOVERY_SUCCEEDED  RECOVERY_FAILED  RESET

TERMINAL_STATES = {COMPLETED, FAILED, CANCELLED}                        (:195)
ACTIVE_STATES   = {QUEUED, RUNNING, PAUSING, CANCELLING, RECOVERING}    (:202)
```

PAUSED is neither active nor terminal. `is_paused` is its own property.

### 1.1 Stage-result vocabulary (`stage_results: Dict[str, str]`)

| Value | Writer | Via `Event`? | Meaning |
|---|---|:--:|---|
| `"completed"` | `transition(STAGE_COMPLETED)` (`state_machine.py:396`) | yes | Worker finished and the orchestrator advanced. **Says nothing about output size** — see §7.3. |
| `"completed"` | resume-path prior stages (`orchestrator.py:2263`), paused-run hydration (`recovery.py:1524`) | **no** | Stage finished in an earlier run; this run resumes after it. |
| `"skipped"` | freshness skip (`orchestrator.py:4424`), disabled-by-config skip (`:4364`) | **no** | Stage did not run because its output is current or it is disabled. The index is advanced by hand (`:4451`). |
| `"skipped"` | worker-reported skip (`_on_build_transition`, after `STAGE_COMPLETED`; M1 A3) | **no** | The worker ran and returned `{"skipped": True}`. When `STAGE_COMPLETED` was accepted (RUNNING or QUEUED) this overwrites its `"completed"` and the index has advanced; in any other state, PAUSING included, the event is rejected, so nothing is overwritten and the index stays. |
| `"failed"` | `transition(STAGE_FAILED)` (`:408`) | yes | Worker failed. |
| `"failed: <detail>"` | `_on_build_transition` (`orchestrator.py:3069`) | after the event | Overwrites `"failed"` with the error text. **(target, M1)**: detail moves to a separate `stage_errors` map; the value stays `"failed"`. |
| `"user_stopped"` | `_on_build_transition` (`:3062`) | **no** | Worker ended with a user-stop marker while the machine was not PAUSING/PAUSED/QUEUED. On a user cancel the machine is CANCELLING at the write; `STAGE_STOPPED` → CANCELLED follows in the same `_cancel_group` call. `_advance_pipeline`'s stuck-slot reset also cancels a slot, which writes it while RUNNING until the retried stage's verdict replaces it. Not a pause. |
| `"restored_from_backup"` | backup restore during recovery (`recovery.py:859`) | **no** | Stage output restored from a snapshot instead of re-running. |
| *absent* | — | — | Stage not reached in this run. |

`START` and `RESET` both clear the map (`state_machine.py:387`, `:425`).

**Durable mirror.** The journal (store S10) records per stage for every run `"completed"` and `"failed"` (`pipeline_journal.py:274`, `:321`), `"skipped"` for freshness, disabled-by-config and worker-reported skips (`stage_skipped`, `:295`), and `"user_stopped"` for a user cancel mid-stage (`stage_stopped`, `:344`). It still does not record `"restored_from_backup"`.

---

## 2. The valid transition table (what is)

From `_TRANSITIONS`. Anything absent is rejected (`transition()` returns False; no raise).

| From | Event | To | Note |
|---|---|---|---|
| IDLE | START | RUNNING | |
| IDLE | ENQUEUE | QUEUED | |
| QUEUED | CAPACITY_AVAILABLE | RUNNING | |
| QUEUED | CANCEL | CANCELLED | |
| QUEUED | STAGE_COMPLETED | RUNNING | Phase 48-F8 race cover |
| QUEUED | ALL_STAGES_DONE | COMPLETED | Phase 48-F8 |
| QUEUED | STAGE_FAILED | FAILED | Phase 48-F8 |
| RUNNING | STAGE_COMPLETED | RUNNING | advances `current_stage_index` |
| RUNNING | ALL_STAGES_DONE | COMPLETED | |
| RUNNING | ENQUEUE | QUEUED | between-stage queuing |
| RUNNING | PAUSE | PAUSING | |
| RUNNING | CANCEL | CANCELLING | |
| RUNNING | STAGE_FAILED | FAILED | |
| PAUSING | STAGE_FLUSHED | PAUSED | |
| PAUSING | STAGE_FAILED | FAILED | |
| PAUSING | CANCEL | CANCELLING | |
| PAUSED | RESUME | RUNNING | |
| PAUSED | ALL_STAGES_DONE | COMPLETED | self-heal for settled paused runs (`reconcile_if_settled`) |
| PAUSED | CANCEL | CANCELLED | |
| CANCELLING | STAGE_STOPPED | CANCELLED | `_cancel_group` fires this synchronously after CANCEL |
| IDLE | CRASH_DETECTED | RECOVERING | **unreachable: no caller fires CRASH_DETECTED** |
| RECOVERING | RECOVERY_SUCCEEDED | RUNNING | **unreachable** |
| RECOVERING | RECOVERY_FAILED | FAILED | **unreachable** |
| COMPLETED / FAILED / CANCELLED / PAUSED / QUEUED | RESET | IDLE | |

**Not transitions, but state changes:** the skip paths and the resume/hydration paths change `current_stage_index` and `stage_results` by direct assignment (§1.1). They produce no `TransitionRecord` and no `_on_transition` callback. **(target, M2)**: an `Event.STAGE_SKIPPED` and a `mark_prior_stages_completed()` method so every change goes through the lock and the history.

**Not representable:** `(QUEUED, PAUSE)`. A queued run can only be cancelled or reset. Phase 148's `pause_all()` must account for this (EVIDENCE E20).

---

## 3. The state-store inventory (what is)

| # | Store | Where | Persistence | What it knows |
|---|---|---|---|---|
| **S0** | Global orchestrator state machine **(target, Phase 148)** | proposed `services/global_state.py` | disk | System mode: NORMAL / PAUSING_ALL / PAUSED_ALL / DEGRADED / EMERGENCY |
| **S1** | `PipelineGroupStateMachine` | `state_machine.py` | memory; lost on restart except hydrated paused runs | Run phase, current stage, `stage_results`, history |
| S2 | `BuildOrchestrator` slot | `build_orchestrator.py` | memory | Per build-type slot phase, progress, error text |
| S3 | `pipeline_run_metadata.json` | `<index>/` | disk, **one file overwritten by each group run** | Most recent group run: per-stage status incl. `skipped` + reason, quality summary |
| S4 | `<stage>_manifest.json` | `<index>/` | disk | Per-stage provenance. Contents vary by stage: some record `quality` and `output_files.item_count`, many do not (E17) |
| S5 | `provenance.state` | `pipeline_provenance.py` | derived | Model match/drift/missing/recovered vs current config. **Not** output presence |
| S6 | Disk flags | `<index>/` | disk | `.reset_barrier`, `.guard_rejections.json`, pause markers, `.checkpoints/` |
| S7 | Scheduler | `scheduler.py` | memory | Node load, queue, AIMD limits, **soft-holds** (`_holds`, `:345`) |
| S8 | Dashboard stage derivation | `GraphEnrichmentPipeline.tsx`, `freezeGreen.ts` | **memory, stateful** | Per-row state; carries `wasCompleteRef`, `lastGoodStatsRef`, `rebuildSnapshotRef` across renders |
| S9 | `AutoRebuildWatcher` | `core/watcher.py` | memory | enabled, state, pending paths, trigger backoff (backoff not exposed) |
| **S10** | Pipeline journal | `pipeline_journal.py`, SQLite `pipeline_runs` | disk | Every run: status, stages, `stage_results` (completed/failed), error, checkpoint |
| **S11** | Run history | `pipeline_history.py`, SQLite `pipeline_run_history` | disk | Every finished run: totals, quality, models |

---

## 4. The ownership rule

> **For each pipeline question exactly one store is canonical. Other stores are mirrors, caches or derivations. When two disagree, the canonical one wins, and the disagreement is a bug in the other.**

| Question | Canonical | Mirrors / derivations |
|---|---|---|
| What mode is the whole system in? | **S0 (target, Phase 148)** | — |
| Is this group's run active? | S1 (`phase`) | S2 slot phase |
| Which stage is current? | S1 (`current_stage`, by **name**) | S2 |
| How did stage X end, in the live run? | S1 (`stage_results[X]`). For a finalize stage, the newest finished run that covered it: a terminal finalize group run's verdict gives way to a solo Regenerate's (run under the stage id) that finished later, overlaid by `status()` on read (M1 review fix U1) | S10 at write time; S3 for skips |
| How did stage X end, when no live run exists? | **S10** (`get_latest_run(...).stage_results[X]`). For a finalize stage, the stage's own latest row (`get_latest_run(pid, stage)`, a solo Regenerate) when it finished after finalize's (U1) | S11 summary |
| Why did stage X fail? | S1 `stage_errors[X]` **(target, M1)**; today the suffix of `"failed: …"` | S10 `error` |
| How much output does stage X's artifact hold? | The stage's own artifact count, as computed by `/pipeline/status` (§7.3) | S4 `output_files.item_count` where present |
| What model built stage X? | S4 `model` | S5 derives match/drift |
| Is a reset in progress? | S6 `.reset_barrier` | — |
| Is this stage waiting for compute? | S7 queue | S1 mirrors via `ENQUEUE` → QUEUED |
| Is a dispatch held? | S7 `_holds` | — |
| What is the watcher doing? | S9 | (target: expose decisions via `/watch/status`, M3) |
| What ran most recently, with skip reasons? | S3 | — |
| Is this project's pipeline a forced rebuild? | orchestrator memory `_force_from_start_runs` — **not an S-store; candidate to move onto S1 (M2)**. Dropped by a non-forced start only when no group is active or paused. | S6 `.reset_barrier` (scope) |
| Has finalize processed the current changeset? | S6 `finalize_consumed_changeset.json` (written by a full finalize run) | — |
| Which groups' outputs did the last rebuild wipe, and when? | S6 `rebuild_wiped_at.json` (`{group or group.stage: epoch}`; a group key is written by `_wipe_rebuild_caches`, a `finalize.<stage>` key by a forced solo finalize-stage run) | `/pipeline/status` `last_runs` omits journal runs that finished at or before their group's stamp, and stage verdicts that finished at or before their stage's stamp (the stamp is written before the wipe, so a tie counts as before it) |
| Was the current fast_sync started by an explicit Run? | orchestrator memory `_explicit_runs` — read once at fast_sync completion; only exempts the run from the Phase 26 budget throttle. Chaining never depends on it. | — |

**Target invariant — the resolution order (M1).** The dashboard resolves each row by consulting, in order: S1's terminal verdict for the stage → S1's positional facts for a live run → the cold-state derivation from artifact counts. The full order, in the real UI vocabulary, is §7.1.

---

## 5. (User action × group state) matrix

### 5.1 Click **Run** (stages 1–15)

The single Run button is shown only when auto-run is off. It calls `POST /projects/{id}/pipeline/all` → `start_pipeline` → `_continue_pipeline` over all three groups (`run_all` is a bool wrapper). Before each group, `_start_blocker` reads S1: an active or paused run of any group, or an archived project, stops the run. A group with nothing to do hands on to the next.

| Situation | What happens | API answer |
|---|---|---|
| any group active | nothing starts, no starter or selfheal runs | 409 `PIPELINE_ALREADY_RUNNING`, naming the group |
| any group PAUSED (and not settled) | nothing starts; Resume is its own action (§5.2) | 409 `PIPELINE_PAUSED`, naming the group |
| fast_sync has work | fast starts; deep and finalize continue from its completion (§6.1) | 200, `first_group: fast_sync` |
| fast current, deep has work | deep starts; finalize continues from its completion | 200, `first_group: deep_enrichment` |
| fast and deep current, finalize stale, incomplete or with changeset adds/modifies | finalize starts | 200, `first_group: finalize` |
| locality gate refuses a group | stops there, reason carried in the result | 403 `MODEL_LOCALITY_BLOCKED` |
| every group current | nothing starts | 409 `PIPELINE_UP_TO_DATE`; the dashboard shows it as info |

Finalize's own up-to-date gate re-runs it once for each changeset with added or modified files (`_finalize_has_incremental_work`). A full finalize run, one that started at stage 11, records the changeset's `run_id` in `<index>/finalize_consumed_changeset.json`, so the next Run reports up to date instead of re-running five LLM stages for the same changes (2026-10-17).

### 5.2 Click **Pause** / **Resume** on a group

| Group state | Event | Other writes | UI |
|---|---|---|---|
| RUNNING | `PAUSE` → PAUSING; worker flushes; `STAGE_FLUSHED` → PAUSED | pause marker (S6), checkpoint, journal, scheduler release | Pausing… then Paused at stage N |
| PAUSING / PAUSED | no-op | — | — |
| QUEUED | **no transition exists** | — | Offer Cancel instead |
| PAUSED + Resume | `RESUME` → RUNNING | clears pause marker | Running |

The pause marker is written before any worker interaction (Phase 118 U23); the journal records `run_paused` once the stage flushes (`orchestrator.py:3843`).

### 5.3 Click **Cancel**

| Group state | Event | UI |
|---|---|---|
| QUEUED | `CANCEL` → CANCELLED | leaves queue |
| RUNNING / PAUSING | `CANCEL` → CANCELLING, then `STAGE_STOPPED` → CANCELLED in the same call | Cancelled; the interrupted stage's entry becomes `user_stopped` when the worker reports |
| PAUSED | `CANCEL` → CANCELLED | Cancelled |
| Terminal | rejected | no-op |

### 5.4 Danger Zone rebuilds, **Force Reset** and **Clear barrier**

**Rebuild** (Settings → Danger Zone) is the `force_from_start` path: `POST /pipeline/fast` (sync), `POST /pipeline/deep` (enrichment) and `POST /pipeline/rebuild` (all, via `start_pipeline(force_from_start=True)`). All three apply `rebuild_blocker` **before** writing the reset barrier, and the orchestrator applies it again before setting the rebuild flag, wiping caches or clearing the concept/antibody stores:

| Situation | What happens | API answer |
|---|---|---|
| any group active (solo finalize stages included) | refused; the live run, its barrier and its state machine are untouched | 409 `PIPELINE_ALREADY_RUNNING` |
| fast_sync PAUSED | refused (`_start_group` will not replace it; cancel it to start over). A Deep rebuild discards a hydration snapshot of it (Phase 118 G3). | 409 `PIPELINE_PAUSED` |
| a deep or finalize run PAUSED | dropped (F-87b): the rebuild redoes its stages | started |
| started, then refused for another reason | the route clears the barrier it wrote, unless a run that started meanwhile now owns it | as §5.1 |

F-87b's state-machine cleanup inside `_wipe_rebuild_caches` never deletes an active run. A non-forced fast_sync drops a leftover rebuild flag (`_force_from_start_runs`) only when no group is active or paused, so a watcher save during a rebuild cannot strip it.


- `POST /pipeline/force-reset` → `force_reset_stale_runs` (`orchestrator.py:1839`): any run whose current stage's build slot has been idle for more than 600 s is moved to FAILED with `STAGE_FAILED` ("Force-reset: worker crashed"). It does not fire `RESET` and does not touch the barrier.
- `DELETE /pipeline/reset-barrier` clears `.reset_barrier` (S6). Safe no-op when none is active.
- Target unchanged from June: after either action the user can see what changed (run state, barrier state).

### 5.5 Click **Update** (Graph Scope card)

Visible when files are queued for tracing. Takes the Run path (`POST /pipeline/all`, §5.1), so queued files go through all 15 stages; before 2026-10-16 it called `POST /pipeline/fast`.

### 5.6 Toggle **Auto-run** (project level)

Per the 2026-09-15 auto-run single-authority spec: `config.auto_rebuild.enabled` owns automation (watcher, startup catch-up, chains). It fires no S1 events. Toggling it on does not start a run immediately. The per-group Auto/Manual pills no longer exist (`2339bb0e`).

### 5.7 Toggle **Serve over MCP**

Exposure only. No pipeline, watcher, priority or write-guard side effects (`1421d7b7`).

### 5.8 Toggle **Star** (priority boost)

Persists `priority_level`; the scheduler reads it on the next allocation. No S1 events.

---

## 6. (System event × group state) matrix

### 6.1 Worker finishes a stage

| State | Event | Result |
|---|---|---|
| RUNNING, not last stage | `STAGE_COMPLETED` | `stage_results[stage] = "completed"`, index + 1, next stage dispatched |
| RUNNING, last stage | `STAGE_COMPLETED`, then `ALL_STAGES_DONE` | COMPLETED; journal completed; S3 finalized; scoped barrier cleared for this group (`:2433`, `:2476`, `:2487`) |
| fast_sync COMPLETED | — | **always** `_continue_pipeline(deep_enrichment, finalize)`: deep starts, or finalize if deep has nothing to do. Skipped only when the token budget is exhausted and the run was not an explicit Run (`_explicit_runs`). Incremental and forced runs invalidate deep manifests first; a forced run carries force into the continuation. |
| deep_enrichment COMPLETED | — | **always** `_continue_pipeline(finalize)`. |
| FAILED or CANCELLED | — | no chain. |

### 6.2 Worker fails

| State | Result |
|---|---|
| PAUSING / PAUSED / QUEUED | ignored as a pause/swap artifact; scheduler slot released (`:3028`) |
| RUNNING / CANCELLING, error text contains a user-stop marker | `stage_results[stage] = "user_stopped"`, no event. On a user cancel the machine is CANCELLING; `STAGE_STOPPED` → CANCELLED follows in the same `_cancel_group` call |
| RUNNING, real error | `STAGE_FAILED` → FAILED; `stage_results[stage] = "failed: <error>"`; slot released. **The reset barrier is not cleared** (Thread B / rebuild-safety A1, M3). |

Five call sites fire `STAGE_FAILED` with different cleanup: force-reset of a stale run (`:1887`), write-guard block (`:3000`), worker error (`:3064`), post-structural sanity (`:3163`), advance exception (`:3198`). A `HoldPausedError` that escapes a worker reaches this row as a real error (E12; target M3: convert at the build boundary).

### 6.3 Freshness or config skip

| Today | Target (M2) |
|---|---|
| `stage_results[stage] = "skipped"`, S3 records the reason, scheduler slot released, index advanced by hand (`:4424–:4455`) | `Event.STAGE_SKIPPED` performs the same changes under the lock with a history record; the reason travels as `detail` |

### 6.4 Scheduler `capacity_changed` — **(target; today's behavior is the §2k cancellation)**

| State | Target |
|---|---|
| RUNNING | Worker semaphores resize. Never cancel work in flight. No S1 event. |
| QUEUED | `CAPACITY_AVAILABLE` when the budget allows. |

Owned by Thread A (M3).

### 6.5 Watcher trigger

The watcher calls `trigger_build` → `run_fast_sync`. Since three-gates v2 the trigger result is honest, refusals back off exponentially, and the coverage cooldown is only spent on a successful trigger. **(target, M3)**: the last N decisions (fired / refused-with-reason / coalesced) are exposed on `/projects/{id}/watch/status`.

### 6.6 Daemon restart

| Disk state | Today | Target |
|---|---|---|
| Paused run on disk | `hydrate_paused_runs_from_disk` rebuilds S1 from S3 + pause marker; prior stages written `"completed"` directly; S4 not consulted | **(target, M3 / OQ6)**: cross-check S4 before hydrating; refuse into a visible state on mismatch |
| No live run | `status()` returns `null` for the group; `/pipeline/status` serves `last_runs.<group>` from S10 (M1 Task 2), but the UI does not read it yet and falls back to cold state | **(target, M1)**: the UI resolves rows from `last_runs.<group>` so terminal verdicts survive the restart. Not served: all null while any group runs (M1 A4); under a reset barrier only `failed` verdicts are kept, and an entry with none left is null (A9); a run that finished at or before its group's `rebuild_wiped_at.json` stamp (§4) is null, a verdict that finished at or before its stage's stamp is dropped, and an entry that drop leaves empty is null. A finalize stage's verdict is the newest finished run's: the stage's own latest journal row (a solo Regenerate, journaled under the stage id) replaces finalize's verdict when it finished later, under the same rules; with no finalize entry, solo rows alone are not served (U1). The journal is cleared on full reset. |

### 6.7 Crash detected mid-run

**Unreachable today.** Nothing fires `CRASH_DETECTED`. Crash handling actually runs through the journal (`recover_crashed_runs`) and the crashed-runs banner. **(decision, M2)**: delete the RECOVERING state and its three events, or wire them to the journal path.

---

## 7. UI rendering contract

### 7.1 Resolution order (target, M1 — `resolveStageState` in `packages/ui/src/components/trace/stageResolver.ts`)

Inputs per row: the cold-state value from the row's `compute*State` / `finStageState` function; the row's group view `{phase, currentStage, stageResults, source: 'live' | 'journal'}`; whether the backend lists the stage in `zero_output_stages`; whether a rebuild is in progress.

```
1. verdict = normalize(stageResults[stage])          # "failed: x" → failed
   failed               → 'error'
   completed | restored → 'warning' if zeroOutput
                          else cold if cold ∈ {warning, stale}      # keep quality signals
                          else 'complete'
   skipped              → 'complete' if cold ∈ RUNNING∪PENDING else cold
   user_stopped         → 'idle'     if cold ∈ RUNNING∪PENDING else cold
2. if source == 'live':
   phase == 'completed'                     → 'complete'            # §9.3 #28/#29, unchanged
   phase ∈ POSITIONAL and same group as currentStage (by name):
     stage == currentStage → 'queued' if phase == 'queued' else cold
     stage downstream      → 'not_built' if cold ∈ COMPLETE∪RUNNING else cold   # I3 + I1
     stage upstream        → 'complete'  if cold ∈ RUNNING else cold            # §2r
3. return cold
finally: if rebuilding and result ∈ {running, queued} → 'rebuilding'
```

`RUNNING = {running, rerunning, rebuilding}`, `PENDING = {queued, waiting}`, `COMPLETE = {complete, stale, warning}`, `POSITIONAL = {queued, running, pausing, paused, cancelling}`. Step 2 never uses journal data. Freeze-green never repaints a row that has a step-1 verdict. The current stage keeps its cold state on purpose: no documented finding needs it promoted, and promoting it would change fixtures that pin the current behavior.

### 7.2 Row states (the real `StageState` vocabulary)

| State | Shown when |
|---|---|
| `running` / `rerunning` / `rebuilding` | the group's current stage when its cold state says so (rebuild variant during a barrier-backed rebuild); never more than one per group |
| `queued` | the group's current stage while the group is QUEUED |
| `complete` | S1 verdict completed/skipped/restored with acceptable output, or cold state finds data |
| `warning` | completed with an empty artifact on a stage where empty is a defect (§7.3), or cold-state low confidence |
| `stale` | cold-state partial data |
| `error` | S1 verdict failed |
| `not_built` | downstream of the current stage in a live run, or cold state finds no data |
| `disabled` / `waiting` / `idle` | cold-state upstream-not-ready; `idle` also marks a stage interrupted by cancel |

The StageRow renders `data-stage-state="paused"` for the whole row when its group is paused (`GraphEnrichmentPipeline.tsx:824`).

### 7.3 Zero-output policy

`completed` means the worker finished, not that it produced anything. The **backend** decides, in the same `/pipeline/status` build that reads the verdicts, which completed stages have an empty artifact where empty means a silent failure, and returns them as `zero_output_stages`. Computing it in one snapshot matters: SSE delivers verdicts before the poll delivers counts, so a UI-side check would pair a fresh `completed` with a pre-run count of 0 and flash a warning on every first build.

| Stages | Artifact count key (`stages.<id>`) | Empty means | Row |
|---|---|---|---|
| structural, catalogue, knowledge, enrichment, clustering, deep_knowledge | `stats`, `augmented_nodes`, `chunks_embedded`, `enriched_nodes`, `module_count`, `deep_chunks_embedded` | a silent failure | `warning` |
| all others | — | a valid empty result (0 inferred edges, 0 findings, 0 antibodies) or no count available | `complete` |

The counts are on-disk artifact totals, not "items this run produced", so an incremental run with nothing new is not flagged. The table lives in `src/prep/api/routers/pipeline.py` (`_ZERO_OUTPUT_DEFECT_COUNT_KEYS`). Membership of group_reasoning, deepening and concepts is a recorded decision (ROADMAP DEC-2).

### 7.4 Group rollup (what is — `pipelineRollup.ts`)

In order: every row `complete` → **complete**; every row `disabled` → **disabled**; every row `waiting`/`queued` → **idle**; any RUNNING row and no `error` → **running** ("running stage N of 5"); any `error` → **error**; otherwise → **mixed** ("expand to inspect").

Consequence for M1: a zero-output `warning` row or a cancel-interrupted `idle` row makes its group **mixed**. That is intended — the header stops claiming complete — but it is a visible change.

### 7.5 Invariants the contract enforces

1. At most one row per group renders a RUNNING state. (I1)
2. A running row shows no prior-run chip. (I2)
3. No row downstream of a live run's current stage renders a COMPLETE state. (I3)
4. A live run's current stage carries the current-stage decoration. (I13)
5. No row says "Not run" against a `completed` verdict. (I14)
6. No percent chip exceeds 100%. (I15)
7. A row with a terminal S1 verdict renders the matching canon state: completed/skipped/restored → complete; failed → failed. (I16, proposed in M1)
8. A queued group is visible somewhere. (§2f/§2p; delivered with Phase 150's queue rebuild, M5)

---

## 8. Invariant catalog

Canon mapping: `tools/phase145_uat/constants.py` `DOM_STATE_TO_CANON`.

| # | Invariant | Status |
|---|---|---|
| I1 | ≤ 1 running row per active group | **shipped** |
| I2 | running row has no stale chip | **shipped** |
| I3 | nothing downstream of current renders complete | **shipped** |
| I13 | current stage has its decoration | **shipped** |
| I14 | no "Not run" text against `completed` | **shipped** |
| I15 | no percent chip > 100% | **shipped** |
| I16 | row canon state agrees with S1 terminal verdicts | **proposed, M1** |
| I4 | queued project visible in the queue widget | proposed, M5 (Phase 150 queue) |
| I5 / I6 | barrier written on reset; absent after a failed terminal run | proposed, M3 (Thread B) |
| I7 | knowledge row stat matches files processed | proposed, M3 (§2j) |
| I8 | Update on a current project gives feedback | proposed, M1.5 |
| I9 | watcher fires or explains within 60 s | proposed, M3 (T2.d) — diagnostic, not CI-grade (timing) |
| I11 | worker failure renders error with reason | partly covered by I16 |
| I12 | capacity change never fails a stage | proposed, M3 (Thread A) — pytest, not Playwright |

The shipped invariants run inside the UAT harness against a live daemon (`tools/playwright_smoke.py`, `uat-orchestrator` skill). None run in CI today.

---

## 9. Open-question ledger

| OQ | Question | Status |
|---|---|---|
| OQ1 | Should `"skipped"` be an S1 value? | **Closed by code**: yes, since 2026-04-04 (E2). M2 routes it through an event. |
| OQ2 | Should the resume detector read S1? | **M3, with Thread C.** Recommendation stands: consult S4 output presence first (Thread C); S1 cross-check is secondary. |
| OQ3 | Watcher visibility via API or S1 events? | **Decided: API** (`/watch/status` decision history). M3, T2.d. |
| OQ4 | Scheduler ↔ S1 coupling? | **Decided: keep separate**; capacity changes resize, never cancel. M3, Thread A. |
| OQ5 | Per-field source labels on `/pipeline/status`? | **Partly answered in M1**: the new `last_runs` block carries `source: "journal"`; live group blocks are S1 by construction. A full `_provenance` map is deferred to M6. |
| OQ6 | Refuse hydration when S3 and S4 disagree? | **M3.** Recommendation: yes, into a visible needs-recovery state. |
| OQ7 | Who keeps this document current? | **Proposed mechanism (scrutiny D10):** list it in `CLAUDE.md` as a must-update file for pipeline state changes, and point the `state_machine.py` docstring at it (M1 Task 8). Decision ROADMAP DEC-4. |
| OQ8 | Which invariants are CI-grade? | I1, I2, I3, I13, I14, I15, I16 are deterministic given a DOM + payload and could run against fixtures in CI; I9 is timing-dependent. Wiring a CI fixture lane is M6. |

---

## 10. Cross-references

- Hypothesis: [`SYNTHESIS_2026-06-18_did-the-state-machine-drift.md`](SYNTHESIS_2026-06-18_did-the-state-machine-drift.md).
- Current evidence: [`EVIDENCE_2026-10-06_code-reverification.md`](EVIDENCE_2026-10-06_code-reverification.md).
- Plan: [`PROPOSAL_state-machine-re-centering-v2.md`](PROPOSAL_state-machine-re-centering-v2.md). Superseded: [`PROPOSAL_state-machine-re-centering-v1.md`](PROPOSAL_state-machine-re-centering-v1.md), its scrutiny [`SCRUTINY_v1_state-machine-re-centering.md`](SCRUTINY_v1_state-machine-re-centering.md).
- Roadmap: [`ROADMAP_state-ownership_2026-10-06.md`](ROADMAP_state-ownership_2026-10-06.md).
- Global layer: `docs/Phase148_Global-LLM-Pause/PROPOSAL_global-orchestrator-state-machine.md` (store S0, target).
- Automation authority: `docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md`.
- Precedents (similar pattern, different scope): Phase 134 changeset-driven pipeline (runtime state, same module surface — the closer precedent); the `mcpSetup.ts` registry extraction (static configuration).
