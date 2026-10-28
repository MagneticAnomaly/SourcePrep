# Phase 145 Reference — Canonical pipeline behavior

**Status:** Living reference. Created 2026-06-18; **re-derived against code 2026-10-06** at `3596543a` (see changelog). §1.1, §4's failure row, §6.2, §6.3, §6.6, §7, §8 and §9 OQ7 were re-cited 2026-10-17 at `7a8f6157` (branch `phase145-m1`, milestone M1); text added for the M1 final review, the P1 fix, its reviews, its follow-up and the review of that follow-up's merge (2026-10-18 to 2026-10-28) names functions instead of lines; other line cites are still at `3596543a`. Where it documents what *is*, it cites code. Where it documents what *should be*, the row or section says **(target)** and names the milestone that delivers it.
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
| 2026-10-17 | §1.1: the `"failed: <detail>"` row is shipped history (M1 Task 1): S1 keeps `"failed"` and the detail is in `stage_errors`; older daemons may still send the prefix and the UI and harness I16 tolerate it. The two `"skipped"` rows merge into one listing freshness, disabled-by-config and worker-reported skips, all journaled. `"user_stopped"` is journaled since M1 1b. Line cites re-taken at `7a8f6157`. | test_phase145_m1_stage_errors.py, test_phase145_m1_worker_skip.py, test_phase145_m1_user_stop_journal.py |
| 2026-10-17 | §4, §6.2 and §6.3: "Why did stage X fail?" reads S1 `stage_errors` (shipped, no longer target); the worker-error row writes `"failed"`, and user stops and skips are journaled. §6.2's `STAGE_FAILED` call sites re-cited; the write-guard site marks the wrong stage and the stuck-slot reset lands on the user-stop row (both pre-existing, ROADMAP §9). | test_phase145_m1_stage_errors.py, test_phase145_m1_worker_skip.py, code read |
| 2026-10-17 | §6.6: the restart row is what is, not target: `last_runs` is served and the dashboard resolves rows from it. Its rules are listed in one place (A4, A12, wipe stamps, legacy cancels, the finalize newest-run overlay from the M1 review fixes, A9), next to the live-side overlay in `status()`. | test_phase145_m1_status_last_runs.py, test_phase145_m1_solo_verdict_overlay.py, test_phase145_m1_rebuild_wipe_marker.py |
| 2026-10-17 | §3, §4, §7.1–§7.3: the resolution order is shipped (M1 Tasks 4–6). §7.1 describes the dashboard data path (reducer `pipelineGroups` / `pipelineLastRuns` / `zeroOutputStages`) and how each group view is built: a live run whose `group` differs from its slot key gives verdicts only (A6), and no journal view while any live run is in an S1 active phase (A4); freeze-green and per-group rebuild flags (A7, U3, A8). §7.2: the paused attribute marks the paused stage's row only. §7.3: the reducer drops a flag whose verdict changed. | stageResolver.test.ts, GraphEnrichmentPipeline.resolver.test.tsx, GraphEnrichmentPipeline.verdicts.test.tsx, enrichmentReducer.pipelineGroups.test.ts |
| 2026-10-17 | §7.5 #7 drops `skipped → complete` (A11: `skipped` and `user_stopped` are absent from I16 by design). §8: I16 is implemented (M1 Task 8). §9 OQ7: the `state_machine.py` docstring pointer landed in M1 Task 9. | test_phase145_invariants.py |
| 2026-10-17 | §1.1: a worker skip under PAUSING writes `"skipped"` on the still-current stage, which `_on_build_transition` re-dispatches at once with the verdict set, and Resume again unless a skip on the run's last stage has settled the run, and a plain completion under PAUSING loops the same way (pre-existing, not fixed: ROADMAP §9 gains the row, which alone describes the loop; §1.1 and §5.2 point to it, PROPOSAL scrutiny prompt 1 says the same); the stuck-slot reset's `user_stopped` renders the retried stage `idle` while it runs (also §6.2, §7.2). §5.3: `user_stopped` is written inside `_cancel_group`, not when the worker reports. §6.2: the post-structural sanity site also marks the next stage (`inferred_edges`) failed and writes no journal row (pre-existing, ROADMAP §9). §6.6: the `:767` empty-entry rule runs after the finalize overlay. Status line names every section re-cited at `7a8f6157`; the standalone per-section commit lines in §1.1, §6.2 and §7 go (docs-step review fixes). | code read; state-machine replay START → STAGE_COMPLETED → STAGE_FAILED; scratch run (real BuildOrchestrator, PipelineOrchestrator, journal): a finalize worker returning under PAUSING was re-dispatched about 130 times in 0.5 s before PAUSED, with `{"skipped": True}` and with `{"ok": True}`; a second, with the pre-dispatch window widened: a re-dispatch started under PAUSED, a Resume over it wrote `user_stopped` on a RUNNING run, and a skip on the last stage left the run COMPLETED, so Resume refused |
| 2026-10-17 | M1 final review. §1.1: a Recover restore records `"restored_from_backup"` live and in the journal (`record_stage_restored`, `stage_restored`), so a failed row turns complete once restored; a failure that lands while CANCELLING is the user stop; the durable mirror covers a hydrated run once resumed (`_open_journal_for_resumed_run`) and maps pre-M1 worker skips journaled `completed` (skip signature on disk). §3 S10 and §6.2 follow. §6.6: the hydration row covers any partial state, including a stage that failed past its group's first stage, which renders as the paused run's current stage, not `error` (gap, ROADMAP §9); rule 6 gains the legacy skip mapping. §7.1: collapsed rollups take the per-group rebuild flag. §7.2: a live paused run's paused stage is painted paused even when complete. §7.3: deep_knowledge's live verdict waits for its manifest; an empty knowledge build is a skip. | test_phase145_m1_stage_restore_verdict.py, test_phase145_m1_resume_journal.py, test_phase145_m1_user_stop_journal.py, test_phase145_m1_worker_skip.py, test_phase145_m1_status_last_runs.py, GraphEnrichmentPipeline.resolver/verdicts tests |
| 2026-10-17 | M1 final-review fixes. §1.1, §6.6 rule 6, §7.3: a pre-M1 empty knowledge build journaled `"completed"` is served as `"skipped"` by the empty-build signature (trace_augmented, trace_epistemic and trace_modules all missing or empty), since neither knowledge stage has an output file for the manifest signature to match; without it, an upgraded no-LLM project flagged both knowledge rows `warning` with Recover until each group ran again. §1.1: the knowledge worker's skip return carries `_stage_timing`, so "a skip return has no `_stage_timing`" excludes it. | test_phase145_m1_status_last_runs.py (`test_legacy_completed_empty_knowledge_build_is_served_as_skipped`, `test_no_llm_project_pre_m1_rows_flag_nothing_at_the_status_endpoint`) |
| 2026-10-18 | §8: I16 first live run recorded (0 failures over 199 evaluated polls). M1 is merged to `main` and live-verified. | SCORECARD_uat_m1_2026-10-18.md |
| 2026-10-18 | P1 (SCORECARD D7): the ROADMAP §9 pair is fixed. §2 gains (PAUSING, `STAGE_COMPLETED`) → PAUSING: a worker that returns while PAUSING writes `"completed"` and advances the index, `_on_build_transition` advances a run only while RUNNING, and `_pause_group` settles it PAUSED at the next stage, or COMPLETED with nothing chained when that was the last stage (§1.1 `"skipped"`, §5.2, §6.1). The stuck-slot reset cancels with its own marker (`_SLOT_RESET_ERROR`); `_on_build_transition` ignores it, so the retried stage gets no verdict and keeps its scheduler slot and heartbeat timer, and a superseded worker's exit no longer reports on the reused slot (`BuildOrchestrator._run_worker`) (§1.1 `"user_stopped"`, §6.2, §7.2). | test_phase145_p1_pausing_and_slot_reset.py, test_pipeline_state_machine.py |
| 2026-10-18 | §7.1 gains "Stale bodies" (follow-up P2): `/pipeline/status` serves or joins a cached build only for the current `status_version`, and the reducer drops a whole status body or SSE event that is an older view of a run it holds (`PIPELINE_SNAPSHOT`, `isStaleGroupRun`). §7.1 data-path cites name functions instead of lines. §3 S8 and §7.1 gain the project-switch rule (follow-up P3): the panel records nothing on the switch render, and App's atlas, activity and provenance payloads are project-scoped; the other panels' hooks hold project data in `useProjectBoundState`. | test_phase145_p2_status_cache.py, test_pipeline_status_cache.py, enrichmentReducer.staleSnapshot.test.ts, useEnrichmentStaleSnapshot.test.tsx, GraphEnrichmentPipeline.projectSwitch.test.tsx, useProjectScopedState.test.tsx, useProjectBoundState.test.tsx, projectScopedHooks.test.tsx |
| 2026-10-18 | §8: I16's passes are recorded since harness H4 (`invariant_counters` in summary.json; per-row counters in the scorecard Notes). | SCORECARD_uat_harness-h1-h6_2026-10-18.md |
| 2026-10-18 | Review of the merged P1/P2/P3 follow-ups. §2 gains (PAUSING, `ALL_STAGES_DONE`) → COMPLETED: when the stage that completed under PAUSING was the run's last, `_pause_group` settles the run from PAUSING, so no status read can reconcile a PAUSED-but-done run without the completion bookkeeping and have the pause recorded at the last stage. Inside a rebuild whose barrier clears past that group (Rebuild All, from fast_sync or deep enrichment), the next group starts parked, PAUSED at its first stage, instead of leaving the barrier up with no run (§5.2, §6.1). A pause that a cancel or a stage failure overtook during the flush records nothing (§5.2). The pause route reports `paused`, `phase` and `paused_group`, and the dashboard marks a group paused only when it is (§5.2). §6.1's PAUSED / CANCELLING row keeps a worker skip's `"skipped"`; §6.2 narrows where a failed stuck-slot retry fails the stage. §7.1: `status_version` also covers `journal_run_id` and `error`; S1 serves `transition_seq`, and the reducer drops a body of a run behind the one it holds by it, or of an older run of the same group. `useProjectScopedState` drops a late value for another project. The batched epistemic worker raises on a pause in its last tier instead of returning a partial stage. | test_phase145_p1_pausing_and_slot_reset.py, test_phase145_p1_epistemic_batched_pause.py, test_phase145_p2_status_cache.py, test_pipeline_state_machine.py, test_pipeline_stage_endpoint.py, enrichmentReducer.staleSnapshot.test.ts, useEnrichmentPauseOutcome.test.tsx, useProjectScopedState.test.tsx |
| 2026-10-18 | Second review of the P1 fix round. §5.2: `_pause_group` settles PAUSING in one step (`settle_pause`: `ALL_STAGES_DONE` with no stage left, else `STAGE_FLUSHED`, under the run's lock) after giving a returned worker's listener a bounded moment to record the stage; `pause_outcome` reports `paused` only for a PAUSED run; the pause and resume routes answer with the three group runs (`groups`) read after the action. §6.1: `_advance_pipeline` completes a run only when `ALL_STAGES_DONE` is accepted from RUNNING or QUEUED and dispatches only while RUNNING or QUEUED, so a start or park another actor overtook dispatches nothing; a chain that only parks is not budget-throttled. §5.4: a forced rebuild that drops a paused run clears its pause marker and closes its paused journal row. §6.6: a finalize with a recorded pause (marker or U23 journal row) hydrates PAUSED, so a finalize parked by a Rebuild All pause survives a restart. §7.1: S1 serves `run_ordinal` and `boot_id`, and runs of one group are ordered by the ordinal within one daemon process, not by `started_at`; the hook applies the pause and resume answers as snapshots. The batched epistemic worker stops a concurrent tier on a pause (queued batches cancelled, in-flight ones kept) and returns when its last tier finished. | test_phase145_p1_pausing_and_slot_reset.py, test_phase145_p1_epistemic_batched_pause.py, test_pipeline_state_machine.py, test_pipeline_stage_endpoint.py, enrichmentReducer.staleSnapshot.test.ts, useEnrichmentPauseOutcome.test.tsx |
| 2026-10-18 | P1 follow-up (the two `_pause_group` rows of ROADMAP §9). A system pause (`system_pause`: `swap_model`, `hot_scope_reload`, the LLM mode switch) whose flush finished the group's last stage completes the run and continues the pipeline as an uninterrupted last stage would, with the group it continues into parked at its first stage; `system_resume` resumes that group once the caller's change is in, where the chain was lost before (§5.2, §6.1). A user's Pause is unchanged. The pause records its marker and `run_paused` under the lock `_cancel_group` transitions under, and only on a run still PAUSED, so a Cancel accepted just after `STAGE_FLUSHED` is no longer overwritten (§5.2, §5.3). | test_phase145_p1_pausing_and_slot_reset.py |
| 2026-10-19 | Third review of the P1 fix round. §5.3: a cancel closes the run's paused journal row as cancelled when the run has no row of its own (hydrated at startup): the group's latest row, if paused (`_close_paused_journal_row`, shared with §5.4's F-87b drop). Before, a cancelled hydrated run journaled nothing, so the row of the pause it was hydrated from (a park's, or the user's) stayed paused, the U23 backstop rebuilt a marker from it on the next restart, and the cancelled run came back PAUSED; finalize too, since it hydrates on a recorded pause (§6.6). | test_phase145_p1_pausing_and_slot_reset.py |
| 2026-10-20 | P2/P3 tidy-up. §7.1 "Stale bodies": a project has at most one `/pipeline/status` build running and one queued (a queued build reads `status_version` when it starts); a fallback body built for an older version is marked `snapshot_superseded`, which the reducer drops once it holds any run and the harness does not score. §7.1 "Project switch": the deep-analysis schedule is saved only on a user edit, to that edit's project. | test_pipeline_status_cache.py, test_phase145_p2_status_cache.py, enrichmentReducer.staleSnapshot.test.ts, useEnrichmentStaleSnapshot.test.tsx, useDeepAnalysisAutosave.test.tsx, test_phase145_run_session.py (`TestSupersededStatusBodies`) |
| 2026-10-21 | The P1 follow-up merged onto the second review's settle: a system pause that settles `ALL_STAGES_DONE` calls `_finish_completed_run(continue_pipeline=True, park_next=True)`, and the deep_enrichment continuation, like fast_sync's, parks the group it starts when `park_next` is set (§6.1). The pause's locked marker and `run_paused` writes follow the `STAGE_FLUSHED` check (§5.2). | test_phase145_p1_pausing_and_slot_reset.py |
| 2026-10-28 | Review of the 3e5f6924 merge. §5.2: `system_resume` resumes only the run its own system pause left paused (`_system_paused`): the run itself when it landed PAUSED, or the run its settle's continuation parked, recorded by `_park_started_run` in the park's own lock hold; a later pause of that run spends the record; with nothing recorded, or a recorded run no longer registered and PAUSED, it returns False. Before, it resumed the project's first paused group (`pause_outcome`'s `paused_group`), which after a restart could be a hydrated group nobody had resumed. The mode switch pauses and resumes only the groups its own `system_pause` took and reports only what `system_resume` resumed. A pause records nothing on a run that is no longer the registered one (a forced rebuild's F-87b drop, or the F-84 revert), closes its journal row cancelled while the row reads running and clears its own marker unless a newer run of the group is PAUSING or PAUSED; `_park_started_run` records only on the registered run, in the hold that lands the park (§6.1). The revert retires none of the runs it drops, so a row that already reads `paused` stays so and a restart can still hydrate the run (gap, ROADMAP §9). §5.3: a zombie-card cancel during a rebuild reverts outside the orchestrator lock; before, it deadlocked whenever a backup existed. §6.6: fast_sync and deep enrichment can both hydrate PAUSED (gap, ROADMAP §9). §7.1 "Stale bodies": a build whose `status_version` moved while it ran, the request's own or a joined one, and the still-building stub are marked `snapshot_superseded`; the reducer drops a marked body once it holds a group run, a last run or a zero-output flag; `useTraceSystem`'s hydration skips a marked body and asks once more after 2 s. §7.1 "Project switch": `useTraceSystem` holds trace status, coverage, crashed runs and `projectLoading` with their project; `useProjectBoundState`'s reset clears an in-flight flag after returning to its project; the project config loads in a production build (it never did since `6be624f8`), a pending edit is bound to its project (`pendingSaveRef`) and edits are refused until `configLoadedFor` names the selection, Settings' project pages wait for the load and offer a Retry, the deep-analysis schedule is read only from the selected project's loaded config, and a Run click on a trace-off project sends only the trace diff. | test_phase145_p1_pausing_and_slot_reset.py, test_pipeline_orchestrator.py, test_pipeline_status_cache.py, test_phase145_p2_status_cache.py, enrichmentReducer.staleSnapshot.test.ts, useTraceSystemRun.test.tsx, projectScopedHooks.test.tsx, useProjectBoundState.test.tsx, useProjectManagerConfig.test.tsx, saveConfigRefresh.test.tsx, useDeepAnalysisAutosave.test.tsx, projectPagesLoading.test.tsx |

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
| `"completed"` | `transition(STAGE_COMPLETED)` (`state_machine.py:450–454`) | yes | Worker finished and the orchestrator advanced. **Says nothing about output size** — see §7.3. |
| `"completed"` | resume-path prior stages (`_start_group`, `orchestrator.py:2601`), paused-run hydration (`recovery.py:1524`) | **no** | Stage finished in an earlier run; this run resumes after it. |
| `"skipped"` | freshness skip (`_should_skip_stage_freshness`, `orchestrator.py:4808`), disabled-by-config skip (`_skip_stage_disabled_by_config`, `:4746`), worker-reported skip (`_on_build_transition`, `:3300`; M1 A3) | **no** | Freshness and disabled: the stage did not run because its output is current or it is disabled; the index is advanced by hand (`:4840`, `:4778`). Worker-reported: the worker ran and returned `{"skipped": True}` (`_worker_skip_reason`, `:278`). The write follows `STAGE_COMPLETED`: when that event is accepted (RUNNING, QUEUED, or PAUSING since P1) it has already written `"completed"` and advanced the index, and `"skipped"` replaces that verdict; under PAUSED or CANCELLING the event is rejected and the index stays, so `"skipped"` lands on the still-current stage. Under PAUSING nothing is dispatched: `_pause_group` settles the run PAUSED at the next stage, or COMPLETED when the skipped stage was the run's last (inside a rebuild that clears past the group, with the next group parked; §6.1). Before P1 (2026-10-18) the event was rejected under PAUSING too, so the stage was re-dispatched at once with the verdict set and its row rendered `complete` over a running cold state. All three are journaled as `"skipped"` (`stage_skipped`; M1 1c). |
| `"failed"` | `transition(STAGE_FAILED)` (`state_machine.py:462–466`) | yes | Worker failed. The detail is in `stage_errors[stage]` (`:466`), cleared with the map and exposed by `to_dict()` (`:536`). |
| `"failed: <detail>"` | pre-M1 daemons only: `_on_build_transition` overwrote `"failed"` with the error text until M1 Task 1 (`61dfbf66`) | — | **No longer written**: the value stays `"failed"` and the detail lives in `stage_errors`. An older daemon may still send the prefix; the UI reads it as `failed` (`normalizeVerdict`, `packages/ui/src/components/trace/stageResolver.ts:75`), as does harness I16 (`tools/phase145_uat/invariants.py:602`). |
| `"user_stopped"` | `_on_build_transition` (`orchestrator.py:3410`) | **no** | Worker ended with a user-stop marker while the machine was not PAUSING/PAUSED/QUEUED, or failed for any reason while the machine was CANCELLING: only a user cancel reaches CANCELLING, a worker can fail between its `CANCEL` and the slot cancel, and (CANCELLING, `STAGE_FAILED`) has no rule (M1 final review). On a user cancel the machine is CANCELLING at the write; `STAGE_STOPPED` → CANCELLED follows in the same `_cancel_group` call (`:3594`, `:3600`, `:3604`). `_advance_pipeline`'s stuck-slot reset is not a stop: it cancels with its own marker and writes nothing (§6.2; until P1, 2026-10-18, it wrote `"user_stopped"` on the retried stage, which rendered `idle` while it ran). Not a pause. Journaled as `"user_stopped"` since M1 1b (`stage_stopped`, called at `:3450`). |
| `"restored_from_backup"` | backup restore during recovery (`recovery.py:859`) | **no** | Stage output restored from a snapshot instead of re-running; index + 1 (`:860`). Not journaled. |
| `"restored_from_backup"` | Recover restore: `POST /pipeline/stages/{id}/restore` → `PipelineOrchestrator.record_stage_restored` → `PipelineGroupStateMachine.record_restored_from_backup` (M1 final review) | **no** (under the run's lock, no history) | The Recover panel restored the stage's files after its run ended. Written into each ended in-memory run that covers the stage (its group's slot and, for a finalize stage, its solo Regenerate run), index unchanged, `stage_errors[stage]` dropped; an active or paused run is left alone. Journaled (`stage_restored`) into the latest row of each of those keys when it finished and no active or paused run holds the key. Without it a failed verdict kept the restored row `error`, and kept offering Recover, until the group ran again. |
| *absent* | — | — | Stage not reached in this run. |

`START` and `RESET` both clear the map and `stage_errors` (`state_machine.py:447–448`, `:488–489`).

**Durable mirror.** The journal (store S10) records per stage, for every run started through `_start_group` and for a run hydrated at startup once it is resumed, `"completed"` and `"failed"` (`stage_completed`, `stage_failed`), `"skipped"` for freshness, disabled-by-config and worker-reported skips (`stage_skipped`), `"user_stopped"` for a user cancel mid-stage (`stage_stopped`), and `"restored_from_backup"` for a Recover restore (`stage_restored`), not for recovery's restore during a run. Hydration opens no journal row; `resume_paused` opens one for a run that has none, with the verdicts of the stages before the current one (`_open_journal_for_resumed_run`, M1 final review). Before that fix a resumed hydrated run journaled nothing, and after a later restart `last_runs` served the group's previous row, often a stale failure. Rows written before M1 1b journaled a user cancel as `"failed"`; `/pipeline/status` serves those as `"user_stopped"` when the run's status is `cancelled` (A2). Rows written before M1 1c journaled a worker-reported skip as `"completed"`; `/pipeline/status` serves one as `"skipped"` while the stage's files still carry the skip signature: a manifest with no `finished_at` (a worker skip return other than the knowledge worker's has no `_stage_timing`, every success return does) over a missing or empty output file (`_has_worker_skip_signature`, M1 final review; the resume detector reads the same signature as "not run"). Knowledge and deep_knowledge have no output file, and rows written before the M1 final review journaled their empty build as `"completed"` with a timed return; for them the signature is the empty build's: trace_augmented, trace_epistemic and trace_modules all missing or empty, the only inputs KnowledgeIndex reads, so the build had nothing to embed.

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
| PAUSING | STAGE_COMPLETED | PAUSING | advances `current_stage_index`; nothing is dispatched, the pause flush settles the run (P1) |
| PAUSING | ALL_STAGES_DONE | COMPLETED | `_pause_group`, when the stage that completed under PAUSING was the run's last (P1 review) |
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
| S8 | Dashboard stage derivation | `GraphEnrichmentPipeline.tsx`, `stageResolver.ts`, `freezeGreen.ts` | **memory, stateful** | Per-row state, resolved from S1/S10 verdicts first since M1 (§7.1); carries `wasCompleteRef`, `lastGoodStatsRef`, `rebuildSnapshotRef` across renders, recording none of them on the render where `projectId` changes (§7.1) |
| S9 | `AutoRebuildWatcher` | `core/watcher.py` | memory | enabled, state, pending paths, trigger backoff (backoff not exposed) |
| **S10** | Pipeline journal | `pipeline_journal.py`, SQLite `pipeline_runs` | disk | Every run started through `_start_group`, and a hydrated run once resumed (§1.1): status, stages, `stage_results` (completed / failed / skipped / user_stopped / restored_from_backup, §1.1), error, checkpoint |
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
| Why did stage X fail? | S1 `stage_errors[X]` (M1 Task 1, `state_machine.py:466`; an older daemon sends the suffix of `"failed: …"` instead) | S10 `error` |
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

**The resolution order (M1).** The dashboard resolves each row by consulting, in order: the terminal verdict for the stage (S1 for a live run, else S10 via `last_runs`) → S1's positional facts for a live run → the cold-state derivation from artifact counts. The full order, in the real UI vocabulary, is §7.1.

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
| RUNNING | `PAUSE` → PAUSING; worker flushes; `STAGE_FLUSHED` → PAUSED (or, when the flush finished the run's last stage, `ALL_STAGES_DONE` → COMPLETED, §6.1) | pause marker (S6), checkpoint, journal, scheduler release | Pausing… then Paused at stage N (or completed; in a Rebuild All, the next group Paused at its first stage; for a system pause, the next group runs once the caller resumes) |
| PAUSING / PAUSED | no-op | — | — |
| QUEUED | **no transition exists** | — | Offer Cancel instead |
| PAUSED + Resume | `RESUME` → RUNNING | clears pause marker | Running |

The pause marker is written before any worker interaction (Phase 118 U23); the journal records `run_paused` once the stage flushes (`orchestrator.py:3843`). A worker that returns normally while PAUSING finished its stage: `STAGE_COMPLETED` records it and advances the index, nothing is dispatched, and the flush settles the run PAUSED at the next stage, which the pause marker names, or, when that was the run's last stage, COMPLETED with nothing chained (§6.1; inside a rebuild that clears past the group, or after a system pause, the next group starts parked instead). Until P1 (2026-10-18) the stage was re-dispatched with an unpaused cancel token, and that worker could still be running once the run was PAUSED. A pause that a cancel or a stage failure overtook during the flush (`STAGE_FLUSHED` rejected) clears the pause marker, journals nothing and returns False, so the route answers 409 `NOT_RUNNING`; before the P1 review it wrote the marker again and journaled `run_paused` over `cancelled`. Once PAUSED, the pause writes its marker and journals `run_paused` under the lock `_cancel_group` and `resume_paused` transition under, and only while the run is still PAUSED and still the registered run of its group (below): a Cancel accepted in between leaves `cancelled` and no marker, and the pause returns False (P1 follow-up; before, it overwrote them the same way). The flush settles PAUSING in one step under the run's own lock (`settle_pause`): `ALL_STAGES_DONE` → COMPLETED when no stage is left, `STAGE_FLUSHED` → PAUSED otherwise, so a completion that lands between the check and the transition can no longer leave a PAUSED run whose stages are all done, and a cancel in the settle's marker and barrier I/O is not journaled completed (second P1 review). A worker that returned leaves its slot COMPLETED before its listener records the stage, so the settle first waits (at most 2 s) for the index to move. The route waits out the flush and reports what it left: `paused` (true only while the group's run is PAUSED; false when the run settled COMPLETED, or a cancel or a Resume moved it since), the group's `phase`, `paused_group`, the project's paused group if any (`pause_outcome`), and `groups`, the three group runs as `/pipeline/status` serves them, read after the settle. `POST /pipeline/resume` answers with `groups` too. The dashboard applies `groups` as a snapshot ordered by `transition_seq` (§7.1), so a poll body read before a resume is dropped instead of setting the paused flag back; from a daemon without `groups` it sets only the named group's flag (`SET_GROUP_PAUSED`). A poll sets the paused flags too, so a settled run is never left looking paused.

**System pauses.** `swap_model` and the LLM mode switch (`api/routers/llm.py`) pause a running group so its next stage reads a new LLM config, and `hot_scope_reload` so the trace graph can be rebuilt with a new scope; each resumes right after. They pause with `system_pause` (`_pause_group(resuming=True)`) and resume with `system_resume`. Such a pause lands like a user's, except when the flush finished the group's last stage: the run then completes and the pipeline continues, the group it continues into parked at its first stage (§6.1). Before the P1 follow-up the resume found nothing paused and the next group never started.

`system_resume` resumes only the run its own pause left paused, recorded per (project, group) in `_system_paused`: the run itself when it landed PAUSED (written in the pause's locked record block), or the run the settle's continuation parked, which `_park_started_run` records in the same lock hold that lands and records the park (the pause hands it its key on the `_parking` thread-local, so a run another thread parks meanwhile is never taken for it). A later pause of that run, a user's included, spends the record, since the run ran again since, and the park's record exists before the parked run is the user's to resume, so a user's pause of it always finds the record to spend; before, a user who resumed and paused that run in between (from another tab, say, during the seconds the mode switch spends unloading models) had the pause undone by the system resume. A later system pause of the same group replaces the record once its `PAUSE` is accepted. With nothing recorded (the pipeline had nothing left to run, or stopped before a group another actor holds), or when the recorded run is no longer the registered run of its group or no longer PAUSED, it returns False and resumes nothing. Before the review of the 3e5f6924 merge (2026-10-28) it resumed `pause_outcome`'s `paused_group`, the project's first paused group, on the reasoning that no other group can be paused beside the one that ran (F-64). Hydration breaks that (§6.6): with fast_sync and deep enrichment both hydrated PAUSED, the user resumes fast_sync, a system pause settles its last stage, the continuation stops at the paused deep run (`_start_blocker`), so nothing is parked, and `system_resume` resumed the hydrated deep run nobody had resumed (`swap_model` reported `swapped=True`). `system_resume` checks the record under the lock, but `resume_paused` looks the group's run up again after it is released (gap, ROADMAP §9).

The LLM mode switch pauses and resumes only the groups its own `system_pause` took, and reports as resumed only what `system_resume` resumed. Before, it listed every active group for the resume whatever the pause returned and reported each listed group resumed: a user's Pause in flight refuses the system pause, settles deep enrichment's last stage inside a Rebuild All and parks finalize for the user's Resume, and the switch then resumed it (before `system_resume` kept its own record), or reported a group resumed that nothing had resumed.

A pause records nothing on a run that is no longer the registered run of its group. A forced rebuild drops a PAUSED run (F-87b, §5.4), and the F-84 revert after a rebuild's cancel every run of the project, a PAUSING one included, both under the lock and without moving the run out of its state. The record block checks registration under that lock, so either the drop came first and the pause returns False, or the pause recorded first and the drop finds it recorded (F-87b's drop then retires it, `_retire_dropped_run`; the revert retires none of the runs it drops). A pause whose run was dropped closes the run's journal row cancelled (`_close_unrecorded_pause_row`, only while the row reads running) and clears the group's pause marker, the early U23 one it wrote, unless a newer run of the group is PAUSING or PAUSED, whose marker it then is; the check and the clear share one lock hold, under which that run's pause and park transition. `_park_started_run` applies the same check in the hold that lands the park: a run dropped since `_start_group` registered it records nothing, and the row its start opened is closed. Before, the pause wrote the marker and journaled `run_paused` for the dropped run (with the revert, the early marker stayed too) and the park recorded after its hold with no check, so a restart hydrated the dropped run PAUSED, for a Resume to run it over a half-rebuilt fast_sync or the reverted data. A row that already reads `paused` stays `paused` when the revert drops the run: the row of a pause or park recorded before the revert, and the row of a run paused and resumed earlier in the process, which `resume_paused` leaves `paused` (it opens a row only for a run with none, and `stage_started` and `stage_completed` leave the status alone). The revert clears no marker either, and where the pause cleared it the U23 backstop in `hydrate_paused_runs_from_disk` rebuilds one from that row, so a restart can still hydrate the dropped run PAUSED over the reverted data (gap, ROADMAP §9). A settle that finds no stage left does not check registration: it still completes a run the revert dropped (gap, ROADMAP §9).

### 5.3 Click **Cancel**

| Group state | Event | UI |
|---|---|---|
| QUEUED | `CANCEL` → CANCELLED | leaves queue |
| RUNNING / PAUSING | `CANCEL` → CANCELLING, then `STAGE_STOPPED` → CANCELLED in the same call | Cancelled; the interrupted stage's entry becomes `user_stopped` inside the same call, while CANCELLING (§1.1) |
| PAUSED | `CANCEL` → CANCELLED | Cancelled. The pause marker is cleared and the journal row closed cancelled; a run hydrated at startup has no row of its own, so the group's latest row is closed when it is paused, and a restart does not hydrate the cancelled run again through the U23 backstop (§6.6; third P1 review) |
| Terminal | rejected | no-op |

A Cancel that lands while a pause is still settling wins: the pause records nothing and returns False, whether the cancel came during the flush wait (`STAGE_FLUSHED` rejected) or just after it, before the pause wrote its marker and `run_paused` (§5.2).

A Cancel for a group with no run while the project is mid-rebuild (the dashboard dismissing a zombie card) reverts the rebuild (F-84, `_revert_rebuild_to_backup`) once `_cancel_group` has released its lock; the run lookup and the `CANCEL` transition stay under it. Before the review of the 3e5f6924 merge (2026-10-28) it reverted while still holding that lock, a plain `threading.Lock` that the revert takes to drop the project's runs whenever a backup source exists, so the cancel never returned and every later pipeline call, status reads included, hung on the lock (present since the revert started dropping runs, 2026-04-14).

### 5.4 Danger Zone rebuilds, **Force Reset** and **Clear barrier**

**Rebuild** (Settings → Danger Zone) is the `force_from_start` path: `POST /pipeline/fast` (sync), `POST /pipeline/deep` (enrichment) and `POST /pipeline/rebuild` (all, via `start_pipeline(force_from_start=True)`). All three apply `rebuild_blocker` **before** writing the reset barrier, and the orchestrator applies it again before setting the rebuild flag, wiping caches or clearing the concept/antibody stores:

| Situation | What happens | API answer |
|---|---|---|
| any group active (solo finalize stages included) | refused; the live run, its barrier and its state machine are untouched | 409 `PIPELINE_ALREADY_RUNNING` |
| fast_sync PAUSED | refused (`_start_group` will not replace it; cancel it to start over). A Deep rebuild discards a hydration snapshot of it (Phase 118 G3). | 409 `PIPELINE_PAUSED` |
| a deep or finalize run PAUSED | dropped (F-87b): the rebuild redoes its stages | started |
| started, then refused for another reason | the route clears the barrier it wrote, unless a run that started meanwhile now owns it | as §5.1 |

F-87b's state-machine cleanup inside `_wipe_rebuild_caches` never deletes an active run. For each run it drops it clears the group's pause marker and, for a paused one, closes its paused journal row as cancelled (the group's latest row for a run hydrated without one), so a restart during the new rebuild does not hydrate the dropped run beside it (two paused groups, F-64; second P1 review). A run whose pause had not recorded itself when the drop landed is left to that pause, which records nothing and closes the row (§5.2). A non-forced fast_sync drops a leftover rebuild flag (`_force_from_start_runs`) only when no group is active or paused, so a watcher save during a rebuild cannot strip it.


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
| PAUSING, not last stage | `STAGE_COMPLETED` | `stage_results[stage] = "completed"`, index + 1, **nothing dispatched** (`_on_build_transition` advances only while RUNNING). `_pause_group` then sets PAUSED, writes the pause marker for the next stage and journals `run_paused`; Resume starts the next stage (P1) |
| PAUSING, last stage | `STAGE_COMPLETED` | as above, then `_pause_group` finds no stage left: `ALL_STAGES_DONE` → COMPLETED straight from PAUSING (P1 review: through PAUSED, a status read could reconcile the run first and the pause was then recorded at the last stage), chosen and fired in one step (`settle_pause`), then `_finish_completed_run(continue_pipeline=False)`, journal completed, S3 finalized, scheduler slot released, pause marker cleared, and **no chain** (no next group, deepening or coverage re-trigger): the user asked to stop. The rule `reconcile_if_settled` applies to any PAUSED run whose stages all finished. **Exception, a rebuild barrier that clears past this group** (`_rebuild_continues_past`: Rebuild All's scope `all` clears at finalize): the continuation runs as usual (start gates, force flag, deep manifest invalidation), but the group it starts is parked (`_parked_starts`, `_park_started_run`): PAUSED at its first stage, pause marker written for it and journal `run_paused` in the lock hold that lands the park, only while the run is still the registered one (a run a rebuild dropped since its START records nothing and has its row closed, §5.2), nothing dispatched; the token-budget throttle does not apply, since nothing is spent. A park that another actor overtook (a cancel or pause between START and the park) dispatches nothing and journals that actor's outcome. A parked finalize survives a restart (§6.6). Resume continues the rebuild; otherwise the barrier stayed up with nothing running or paused (P1 review) **Exception, a system pause** (`system_pause`, §5.2: `swap_model`, `hot_scope_reload`, the LLM mode switch): `_finish_completed_run(continue_pipeline=True, park_next=True)`, so the run completes and continues as one that completed while RUNNING does (the `fast_sync COMPLETED` and `deep_enrichment COMPLETED` rows: chain, budget and explicit-run rules; the deepening and coverage re-triggers), except that the group the continuation starts is parked (`_parked_starts` follows `park_next`), and the park records it for `system_resume` in the same hold; `system_resume` resumes it after the caller's change (P1 follow-up), and only it (§5.2, review of the 3e5f6924 merge). Not checked in this row: a run the F-84 revert dropped during the flush is still completed and journaled completed, and inside a Rebuild All it can park finalize over the reverted data (ROADMAP §9) |
| any, `_advance_pipeline` reached | — | completes the run only if `ALL_STAGES_DONE` is accepted from RUNNING or QUEUED, and dispatches the next stage only while RUNNING or QUEUED. A run another actor moved first (a cancel, a pause, a failure) is that actor's: no completion bookkeeping, no worker (second P1 review). |
| PAUSED / CANCELLING | `STAGE_COMPLETED` rejected | journal and manifest record the completion; S1 keeps no verdict (a worker skip still writes `"skipped"` on the still-current stage, §1.1) and the index stays; nothing is dispatched (Resume or the cancel decides) |
| fast_sync COMPLETED | — | **always** `_continue_pipeline(deep_enrichment, finalize)`: deep starts, or finalize if deep has nothing to do. Skipped only when the token budget is exhausted and the run was not an explicit Run (`_explicit_runs`). Incremental and forced runs invalidate deep manifests first; a forced run carries force into the continuation. |
| deep_enrichment COMPLETED | — | **always** `_continue_pipeline(finalize)`. |
| FAILED or CANCELLED | — | no chain. |

### 6.2 Worker fails

Bare line cites in this section are `orchestrator.py`.

| State | Result |
|---|---|
| PAUSING / PAUSED / QUEUED | ignored as a pause/swap artifact; scheduler slot released (`:3376–3386`) |
| RUNNING / CANCELLING, error text contains a user-stop marker; or CANCELLING, any error (M1 final review) | `stage_results[stage] = "user_stopped"`, no event (`:3402–3410`); journaled `"user_stopped"` (`:3450`); slot released, heartbeat timer stopped. On a user cancel the machine is CANCELLING; `STAGE_STOPPED` → CANCELLED and the journal's `run_cancelled` follow in the same `_cancel_group` call. |
| any, slot error is `_SLOT_RESET_ERROR` | `_advance_pipeline`'s stuck-slot reset cancelled the busy slot to re-dispatch the stage on it at once: ignored, before every other row. No verdict, no journal row, scheduler slot and heartbeat timer kept for the retried stage. A worker the reset superseded never reports again: once `start()` hands the slot to a newer thread, `BuildOrchestrator._run_worker` drops the old worker's progress and exit. If the retry cannot start, `_advance_pipeline` raises `RuntimeError`: after a stage completion the advance-exception site fails the stage; from Resume (`resume_paused`) or a group start (`_start_group`) it propagates to the caller (the resume route answers 500) and the run is left RUNNING, unfailed, with no worker (ROADMAP §9). Until P1 (2026-10-18) the reset's "Cancelled by user" text landed on the row above while the run carried on |
| RUNNING, real error | `STAGE_FAILED` → FAILED (`:3412`); `stage_results[stage] = "failed"` with the error text in `stage_errors[stage]` (M1 Task 1); journaled `"failed"` with the error (`:3452`); slot released. **The reset barrier is not cleared** (Thread B / rebuild-safety A1, M3). |

Five call sites fire `STAGE_FAILED` with different cleanup: force-reset of a stale run (`:2169`), write-guard block (`:3348`), worker error (`:3412`), post-structural sanity (`:3517`), advance exception (`:3552`). The write-guard site fires after `STAGE_COMPLETED` (`:3269`) has advanced the index, so S1's `"failed"` and `stage_errors` land on the next stage (on none when the guarded stage was the last), while the journal marks the guarded stage failed (`:3356`) — pre-existing, ROADMAP §9. The post-structural sanity site (`:3517`) also fires after `STAGE_COMPLETED`, so `"failed"` and the 0-nodes detail land on `inferred_edges` while structural keeps `"completed"`. It writes nothing to the journal, so S10 keeps the run `running`, its journal heartbeat thread still beating, until a daemon start more than `HEARTBEAT_TIMEOUT_S` (60 s) after its last beat marks it `crashed` — pre-existing, ROADMAP §9. A `HoldPausedError` that escapes a worker reaches this row as a real error (E12; target M3: convert at the build boundary).

### 6.3 Freshness or config skip

| Today | Target (M2) |
|---|---|
| `stage_results[stage] = "skipped"`, journaled `"skipped"` (M1 1c), S3 records the reason, index advanced by hand; the freshness path also releases the scheduler slot (`orchestrator.py:4808–:4841`; disabled: `:4746–:4779`, at `7a8f6157`) | `Event.STAGE_SKIPPED` performs the same changes under the lock with a history record; the reason travels as `detail` |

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
| Partial fast_sync / deep_enrichment state on disk (paused, interrupted, or failed past the group's first stage) | `hydrate_paused_runs_from_disk` rebuilds S1 as PAUSED from S3 + pause marker for any partial state with a resume index above 0, not only a paused run; prior stages written `"completed"` directly; S4 not consulted. The hydrated run fills the group's slot, so `last_runs` serves nothing for the group (rule 2). A stage that failed past the group's first stage is where the resume detector stops (F-67 renamed its manifest when it started), so it renders as the paused run's current stage, with its cold state, not `error`. Hydration opens no journal row; Resume opens one (§1.1). Finalize hydrates only on a recorded pause, its pause marker or the U23 journal row `paused`, never on partial state alone, at the marker's stage under the same marker-index rule (a stale marker is cleared when the detector reports the group complete), and not while an earlier group of the project hydrated (F-64): a finalize parked by a Rebuild All pause, or paused by the user, survives a restart, and Resume runs the rebuild's finalize (U22 restores the rebuild flag from the barrier) and clears the barrier (second P1 review). Fast_sync and deep enrichment are not held to F-64: both hydrate PAUSED when both have partial state, `resume_paused` does not check for another paused group, and a Resume of fast_sync runs it with deep enrichment PAUSED beside it (gap, ROADMAP §9); `system_resume` resumes only its own pause's run (§5.2). | **(target, M3 / OQ6)**: cross-check S4 before hydrating; refuse into a visible state on mismatch. Gap: carry the group's latest journal `failed` verdict for the resume stage into the hydrated run (ROADMAP §9) |
| No live run | `status()` returns `null` for the group; `/pipeline/status` serves `last_runs.<group>` from S10 (M1 Task 2, rules below) and the dashboard resolves the group's rows from its verdicts (M1 Tasks 5–6, §7.1), so the terminal verdicts of journaled runs (§1.1) survive the restart. The journal is cleared on full reset. | Gap: with no finalize entry served, a failed forced Regenerate's row falls back to cold state (ROADMAP §9) |

**`last_runs` rules** (`_journal_last_runs`, `src/prep/api/routers/pipeline.py:690–785` at `7a8f6157`). Every group key is present, `null` or `{source: "journal", run_id, status, finished_at, stage_results, error}`. In order:

1. **Any group running → all null** (A4, `:741`): S1 `any_running`, a fast, deep or finalize-slot run (a solo Regenerate included) in an `ACTIVE_STATES` phase. A forced Fast rebuild empties the concept and antibody stores and its `sync` barrier clears at the fast boundary, so an old finalize run would otherwise read complete over empty stores for the whole deep phase.
2. **A group with an in-memory run gets none** (`:750`); its live S1 run is served instead.
3. **Latest row only, and only if it finished** (A12, `:752–754`): the group's newest journal row, served when its status is completed, failed or cancelled. A newer paused, crashed or running row, or a resolved crash, hides older finished ones.
4. **Group wipe stamp** (`:756`): null when the row finished at or before its group's `rebuild_wiped_at.json` stamp (§4). `_wipe_rebuild_caches` stamps only `finalize`, on forced Fast and Deep rebuilds (`orchestrator.py:103`, `:3934`). The stamp is written before the wipe, so a tie counts as before it.
5. **Per-stage wipe stamp** (`:673–687`): a verdict that finished at or before its `finalize.<stage>` stamp, written when a forced solo Regenerate wipes that stage's files (`orchestrator.py:3020–3021`), is dropped.
6. **Legacy rows** (`_journal_row_verdicts`): in a row whose status is `cancelled`, `"failed"` is served as `"user_stopped"` (A2; FAILED + CANCEL has no transition, so it can only be the stop). A `"completed"` verdict whose stage still carries the worker-skip signature on disk (for knowledge and deep_knowledge, the empty-build signature) is served as `"skipped"` (§1.1; M1 final review), so a no-LLM project's pre-M1 rows do not read `warning` or `complete` over nothing until each group runs again.
7. **Finalize: newest finished run per stage** (M1 review fix U1, `:759–766`): each finalize stage's own latest journal row (a solo Regenerate, journaled under the stage id) replaces that stage's verdict when it finished after the finalize row, under rules 3, 5 and 6 applied to its own row. With no finalize entry, solo rows alone are not served. An entry whose row had verdicts but that rules 5–7 leave with none is null (`:767`).
8. **Reset barrier** (A9, `:769–774`): only `"failed"` verdicts are kept, so a stuck barrier still shows the failure that explains it; an entry with none left is null.

`status`, `error` and `finished_at` describe the group's journal row as recorded and may refer to a verdict rules 5, 7 or 8 dropped or replaced, so UI code reads only `stage_results` (`PipelineLastRun`, `packages/ui/src/types.ts`).

The live side applies rule 7 too. Once a solo Regenerate and the finalize group run have both ended, `status()` overlays the solo run's verdict onto a copy of the group run's `stage_results` when the solo run finished later, newest per stage; a failed verdict brings its `stage_errors` detail and any other drops the old one (`_overlay_newer_solo_verdicts`, `orchestrator.py:126–163`, called at `:1883–1891`). An active or paused solo run takes the `finalize` slot itself (`:1873–1881`) and contributes verdicts only (A6, §7.1).

### 6.7 Crash detected mid-run

**Unreachable today.** Nothing fires `CRASH_DETECTED`. Crash handling actually runs through the journal (`recover_crashed_runs`) and the crashed-runs banner. **(decision, M2)**: delete the RECOVERING state and its three events, or wire them to the journal path.

---

## 7. UI rendering contract

### 7.1 Resolution order (M1 — `resolveStageState` in `packages/ui/src/components/trace/stageResolver.ts`)

**How the dashboard gets S1 and S10 (M1 Task 5).** `useEnrichment` dispatches the three raw S1 group runs (`PIPELINE_GROUPS`) from the hydrate, the poll and every SSE event, and `last_runs` with `zero_output_stages` (`PIPELINE_DURABLE`) from the hydrate and the poll only, since SSE carries neither (`src/prep/dashboard/src/hooks/useEnrichment.ts`: `_hydratePipelineStatus`, `refreshStageDataFromPipeline` and the SSE effect). The reducer holds them as `pipelineGroups`, `pipelineLastRuns` and `zeroOutputStages` (`state/enrichmentReducer.ts:80–82`). `App.tsx` and `useDashboardPanels.tsx` pass the three to `GraphEnrichmentPipeline` (`useDashboardPanels.tsx:1145–1147`).

**Stale bodies (follow-up P2, 2026-10-18).** A status body or SSE event can be older than what the reducer already holds. The completion refresh was served a `/pipeline/status` body cached while the group still ran, and the finished rows went back to running for up to a poll (SCORECARD_uat_m1_2026-10-18 D1/D5); a poll can also overtake an SSE event. Three guards:

- **Server.** Each `/pipeline/status` cache entry and in-flight build is tagged with `PipelineOrchestrator.status_version(project_id)`, read before the build: the state, stage index, started/finished times, last transition time and verdicts of the project's runs (the transition time keeps pause-then-resume from returning the pre-pause token). The version also covers each run's `journal_run_id` (set after START, once the journal row opens) and `error` (P2 review). A request for another version neither takes the entry nor joins the running build; it queues one build behind the running one, or joins the one already queued, which reads the version only when it starts. So a project has at most one build running and one waiting, and a build that started earlier never replaces a newer entry (`_cached_status`, `src/prep/api/routers/pipeline.py`; P2 tidy-up 2026-10-20: before it, each new version started its own build at once). The version moves only when a run's state, index, timestamps, verdicts, journal run id or error change (verdict writes and index moves that fire no event included), not on progress inside a stage, so polls inside a stage still hit the cache. When a build overruns the request's wait (`_STATUS_BUILD_TIMEOUT`, 2 s) or fails, the newest entry is served. Every body served from a build, the request's own, a joined one's or that fallback entry, is compared with the version read as it is served (`version_fn`), and one built for another version is marked `snapshot_superseded` (`_mark_superseded`). So is the endpoint's "still building" stub (nothing cached and the first build over the wait: every group null, `any_running` true), which reflects no state. The client below drops a marked body once it holds pipeline data, and the UAT harness does not score it (a `status_superseded` note). Before the mark, a pre-start body (an empty slot) or a stale solo Regenerate after its slot emptied got past the run-order guard. Before the review of the 3e5f6924 merge (2026-10-28), only the fallback was compared, and with the version the request arrived with: a build that finished inside the wait was served unmarked even when the next group STARTed after its snapshot (a dispatch, or a park by a system pause's settle), and its empty slot replaced the one SSE had filled, so the running or parked group read idle and the hook fell back to the 10 s idle poll; and the unmarked stub wiped every slot, `last_runs` and `zero_output_stages` on a dashboard that held them.
- **Client.** Everything one body or event derives (group runs, running and paused flags, stage statuses) reaches the reducer as one `PIPELINE_SNAPSHOT`. The reducer drops it whole when a group run in it is an older view of the run it holds (`isStaleGroupRun`): the same run (`group` and `started_at`) in a non-terminal phase after a terminal one, at a lower `current_stage_index`, or at a lower `transition_seq` (S1's count of accepted transitions this run, served by `to_dict()` since the P2 review; it orders a paused body in flight before a resume, or a running one before the pause, which share an index); or an older run of the same group. Runs are ordered by `run_ordinal`, a process-wide count S1 takes at START and serves with the daemon process's `boot_id`, when both runs carry the same `boot_id`; across a restart nothing is ordered; a daemon that serves neither is ordered by `started_at` (second P1 review: a wall clock stepping back between two runs made every body of the newer run stale, and nothing undid it). S1 terminal states only leave through RESET, which clears `started_at`; neither the index nor `transition_seq` decreases within a run; and the daemon holds one run per (project, group), each start a new one with a higher `run_ordinal`. So a fresh body is never dropped. The pause and resume routes' `groups` (§5.2) reach the reducer the same way. Runs of different groups are not ordered: the finalize slot returns to the group run after a solo Regenerate ends (A6), and the solo run's group is its stage id. A body marked `snapshot_superseded` is dropped whole once the reducer holds a group run, a journal last run or a zero-output flag (`holdsPipelineData`); while it holds none (a fresh mount) it is applied as the best available. Until the review of the 3e5f6924 merge it was dropped only while a group run was held, and an idle dashboard after a restart holds only the other two, so it applied the stub and lost them until a poll answered in time.
- **Trace hydration.** `useTraceSystem`'s hydration reads `/pipeline/status` for the fast_sync building flag and the crashed runs. A marked body sets neither: the hydration asks once more after 2 s (`SUPERSEDED_RETRY_MS`, the daemon's build wait), under the same abort and unmount guards, and applies that answer only if it is unmarked. Before, on an idle project an old cached "fast_sync running" body set `traceStatus.building`, nothing cleared it (no SSE event comes for an idle project), and the 8 s `/trace/coverage` filesystem-scan poll ran on indefinitely.

**Project switch (follow-up P3, 2026-10-18).** On the first render for a new project, the panel's status props still describe the outgoing project, since the dashboard resets them from an effect. In the dashboard that render is a mount: `<ModularDashboard key={selectedProjectId}>` (`App.tsx`) remounts every panel on a switch. `GraphEnrichmentPipeline` treats a mount as a project change (its previous-project ref starts at a sentinel), and on a project change it records nothing into `wasCompleteRef` or `lastGoodStatsRef` and captures no rebuild snapshot (`rebuildSnapshotDecision`). A freshly mounted panel records from its second render on. Before this, a rebuild restored the outgoing project's last good stats onto the new project's wiped rows (SourcePrep's "751 modules · 751 files" on PowerMateReborn, SCORECARD Op-3). `App.tsx` holds the `/atlas`, activity and provenance payloads in `useProjectScopedState`, so they read null for a new selection from the switch render on, instead of waiting for the 250 ms hydration debounce to reset them. The other panels' hooks keep their project data in `useProjectBoundState`. Its setter is bound to the project of the render that created it, so a late response for the previous project is dropped, and the value reads as initial until it was written for the current project. The hooks fed the debounced id also get `visibleProjectId: selectedProjectId`, which hides the previous project's data for the debounce window. These are the audit, spaghetti, goalposts, roadmap, opportunities, architecture and concept hooks, plus `useDeepAnalysis`, `useAtlasLens` and `useStageRegenerate`. `useDeepAnalysis` saves the schedule only after a user edit, to the project the edit was made on, and never arms the project-config autosave: its old autosave fired on its own loads and resets, so a switch wrote the default schedule to the next project and armed App's whole-config autosave, which saved `DEFAULT_CONFIG` over that project's globs, trace and auto-run settings whenever its config had not loaded (with a slow fetch; in a production build, always, below).

`useTraceSystem` holds `traceStatus`, `traceCoverage`, `crashedRuns` and `projectLoading` in `useProjectBoundState` too (review of the 3e5f6924 merge, 2026-10-28). Their writers outlive a switch: the SSE completion refreshes fire at +0/+1/+3 s from timeouts that are never cleared, and `fetchTraceCoverage` takes 1–45 s. Each wrote the previous project's trace counts and coverage into the next project's panel, and since nothing refreshes an idle project, `GraphEnrichmentPipeline` then recorded them as that project's stats; a next project whose two status answers both came back marked superseded kept the previous one's crashed runs. `projectLoading` starts true, so the switch render and the first mount show the loading state, not the "Initialize Trace Graph" hero (with its Build button) that the empty `traceStatus` drew there. An in-flight flag set before an await and cleared in a `finally` (`useStageRegenerate`'s `regenerating`, `useRoadmapSystem`'s `loadingSprint`) is cleared with the hook's third element, a reset: unlike the setter it still applies once the project has moved on, but only while the single entry is still that project's, and it writes only the initial value, which any other project reads anyway. With the setter (since `706c320e`), a run that ended while another project was shown left the flag set on returning: ConceptsPanel showed "Generating..." with its button disabled until a reload, the audit read running again, and Suggest Sprint stayed loading. The entry is single, so a project whose run is still going reads not running on returning to it when another project's run was started meanwhile (gap, ROADMAP §9).

**Project config.** `useProjectManager` loads the selected project's config in its self-hydrate effect, which owns its `AbortController` and aborts it on the next switch or unmount. From `6be624f8` (2026-04-02) until the review of the 3e5f6924 merge (2026-10-28) it read the hydration controller's signal, which App passed in before the controller ran; the controller aborts that signal during the switch render, so in a production build (the daemon-served `/ui`, the Tauri app) every `getProject` answer was dropped and `projectConfig` stayed `DEFAULT_CONFIG` for every project, the first selection included (StrictMode's dev double render hid it). Settings showed the default globs, trace and auto-run, an edit saved `DEFAULT_CONFIG` plus the edit, and every Run click (`ensureTraceEnabled` read the placeholder's `trace.enabled=false`) marked the config dirty, so the autosave wrote `DEFAULT_CONFIG` over the project. The load retries (after 2 s, then 4 s) and first waits for the project's own config PUT in flight, if any (`savesInFlightRef`), since the daemon runs a GET beside a PUT. `configLoadedFor` names the project whose server config `projectConfig` holds, null while the selection's loads. A pending edit is bound to the project it was made on (`pendingSaveRef`), and follows that project's local config while it is on screen; App's 500 ms autosave, restarted by every edit (`configEditRev`), saves it to that project, leaving the project saves it at once, and nothing saves it over the placeholder. Before, a switch reset `projectConfig` to `DEFAULT_CONFIG` but left `configDirty` set until the next project's config landed, so an edit or a Run click followed by a switch inside the debounce was lost when the next config loaded fast, and saved `DEFAULT_CONFIG` over the next project when it loaded slowly. Edits, and the `setConfigDirty` that `handleEnableTrace` calls, are refused until `configLoadedFor` names the selection, and an edit made on an earlier selection's config (a Detect Stack answer that arrives after a switch) is dropped. While a project's delete is in flight its edit is held (`deletingRef`): dropped once the delete succeeds, saved if it fails. The Sources, Trace & Indexing and Deep Analysis pages show a loading state until the config has loaded, and a Retry once every attempt failed (`configLoadFailed`, `retryConfigLoad`). `useDeepAnalysis` reads the project's schedule only from a config loaded for the selected project, the global default only for one whose loaded config has none, and refuses edits until then; before, the next project showed the previous project's schedule (on the switch render App's `projectConfig` is still the previous project's), then the global, which every schedule edit writes, and an edit in that window saved those fields to it. A Run or Update click on a project with trace off (`ensureTraceEnabled`) sends only the trace diff and updates the local config without marking it dirty, and does nothing while the config loads. The leftovers (a load does not wait for a delete in flight, the schedule's own PUT is not waited for, `handleEnableTrace` still saves the whole config, and others) are ROADMAP §9's.

**How the panel resolves a row (M1 Task 6).** `GraphEnrichmentPipeline` builds one group view per group with `groupRunViewsFrom` and sends every row's state and stats line through `resolveRow` → `resolveStageState` (`GraphEnrichmentPipeline.tsx:1114–1128`); `i3SafeStageState` and `promoteForRebuild` are gone. The group view, per group (`stageResolver.ts:116–160`):

- a live S1 run in the group's slot → `{phase, currentStage, stageResults, source: 'live'}`. A live run whose `group` differs from its slot key (a solo finalize-stage run surfaced through the `finalize` slot) contributes **verdicts only**, `{stageResults, source: 'live'}` with no phase, so no positional rules (A6, `:135`). While it is active or paused `status()` puts only that run in the slot (§6.6), so the other finalize rows get no verdict from it and resolve from cold state;
- else `last_runs.<group>` → `{stageResults, source: 'journal'}`, verdicts only. **No journal view while any live run is in an S1 active phase** (`ACTIVE_PHASES` = queued, running, pausing, cancelling, recovering, `:68–70`; A4, `:126`, `:143`): live runs arrive by SSE and `last_runs` only by poll, so without this a run that just started would pair with the previous poll's journal verdicts;
- else, only for a caller that passes no `pipelineGroups` at all (Storybook, older tests), the legacy phase and current-stage props (`:145–152`);
- else an empty view, so the row keeps its cold state.

Inputs per row: the cold-state value from the row's `compute*State` / `finStageState` function; the row's group view; whether the backend lists the stage in `zero_output_stages`; whether a rebuild is in progress (`isPipelineRebuilding(barrier)`).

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

`RUNNING = {running, rerunning, rebuilding}`, `PENDING = {queued, waiting}`, `COMPLETE = {complete, stale, warning}`, `POSITIONAL = {queued, running, pausing, paused, cancelling}` (`stageResolver.ts:50–62`; code at `:162–210`). Step 2 never uses journal data. A paused run anchors positional rules too, so after a restart (hydration pauses by default) the rows downstream of the paused stage render `not_built` (A7, risk R10). The current stage keeps its cold state on purpose: no documented finding needs it promoted, and promoting it would change fixtures that pin the current behavior.

**Freeze-green and the rebuild flag.** Freeze-green never repaints a row that has a step-1 verdict, and it anchors on the resolver's own `positionalAnchor`, so it cannot repaint a row step 2 left `not_built` (A7, `GraphEnrichmentPipeline.tsx:1849–1856`). A group's rows get StageRow's rebuild flag only when the barrier's scope covers that group (`'sync'` fast, `'enrichment'` deep, `'all'` every group; U3, `fastRowsRebuilding` / `deepRowsRebuilding` / `finalizeRowsRebuilding`), and so does a collapsed group's rollup, `CondensedGroupRow` (M1 final review; before it, a collapsed out-of-scope group drew a rebuild bar under its rollup): a stale failed verdict outside the scope renders plain `error`, while a failed verdict inside it takes StageRow's `error && isRebuilding` branch (rebuild bar, failed overlay, current-stage indicator; A8).

### 7.2 Row states (the real `StageState` vocabulary)

| State | Shown when |
|---|---|
| `running` / `rerunning` / `rebuilding` | the group's current stage when its cold state says so (rebuild variant during a barrier-backed rebuild); never more than one per group |
| `queued` | the group's current stage while the group is QUEUED |
| `complete` | verdict completed/restored with acceptable output, `skipped` over a running or pending cold state, a live run's upstream row whose cold state still says running, a completed live group's rows that have no verdict, or cold state finds data |
| `warning` | completed with an empty artifact on a stage where empty is a defect (§7.3), or cold-state low confidence |
| `stale` | cold-state partial data |
| `error` | verdict failed (live S1 or journal) |
| `not_built` | downstream of the current stage in a live run, or cold state finds no data |
| `disabled` / `waiting` / `idle` | cold-state upstream-not-ready; `idle` also marks a stage interrupted by cancel (§1.1). Until P1 (2026-10-18) it also marked a stage retried after `_advance_pipeline`'s stuck-slot reset while it ran (SCORECARD D7) |

StageRow renders `data-stage-state="paused"` on the paused stage's row only (`isStagePaused` per group); the group's other rows keep their resolved state. A live PAUSED run's paused stage (`livePausedStage`, `stageResolver.ts`) is painted paused whatever its resolved state, and it does not count toward the group being settled (`status()` already moves a settled PAUSED run to COMPLETED). With no live run, the paused-stage prop paints only a row that is not `complete` or `disabled`, which guards against a stale paused stage carried across a restart (M1 final review: an incremental run paused at catalogue used to show catalogue complete, with no paused row and no current-stage indicator).

### 7.3 Zero-output policy

`completed` means the worker finished, not that it produced anything. The **backend** decides, in the same `/pipeline/status` build that reads the verdicts, which completed stages have an empty artifact where empty means a silent failure, and returns them as `zero_output_stages`. Computing it in one snapshot matters: SSE delivers verdicts before the poll delivers counts, so a UI-side check would pair a fresh `completed` with a pre-run count of 0 and flash a warning on every first build.

| Stages | Artifact count key (`stages.<id>`) | Empty means | Row |
|---|---|---|---|
| structural, catalogue, knowledge, enrichment, clustering, deep_knowledge | `stats`, `augmented_nodes`, `chunks_embedded`, `enriched_nodes`, `module_count`, `deep_chunks_embedded` | a silent failure | `warning` |
| all others | — | a valid empty result (0 inferred edges, 0 findings, 0 antibodies) or no count available | `complete` |

The counts are on-disk artifact totals, not "items this run produced", so an incremental run with nothing new is not flagged. The table lives in `src/prep/api/routers/pipeline.py` (`_ZERO_OUTPUT_DEFECT_COUNT_KEYS`, `_zero_output_stages`). `_build_status` reads the live verdicts before any count (A5), so the worst case is an older verdict with a newer count. One count is written after its verdict: deep_knowledge's comes only from `deep_knowledge_manifest.json`, which the orchestrator writes after `STAGE_COMPLETED` has set the live verdict, so a live verdict for it is not judged while that manifest is absent (`live_count_pending`, decided where the count is read; a journal verdict still is). With that, a fresh `completed` is never paired with a pre-run count for any stage (M1 final review). Membership of group_reasoning, deepening and concepts is a recorded decision (ROADMAP DEC-2).

A skip is never flagged, and two skips used to read as completions (M1 final review): an empty knowledge build (KnowledgeIndex embeds only LLM outputs, so with none on disk it returns `status: "empty"`) is reported by the knowledge worker as a skip (`reason: "no_documents"`), and a pre-M1 journal `completed` with the worker-skip signature is served as `skipped` (§6.6 rule 6), the knowledge stages' with the empty-build signature, since they have no output file. Without those, every no-LLM project flagged knowledge and deep_knowledge on every run, and after upgrading its pre-M1 rows flagged them, catalogue, enrichment and clustering until each group re-ran.

Between polls, SSE keeps replacing the verdicts. The reducer's `PIPELINE_GROUPS` drops a stage's flag once the verdict it was paired with, or the run carrying it, changes, until the next poll brings a fresh list (`enrichmentReducer.ts:186–198`, `:259–275`; M1 Task 5 review). Otherwise a re-run that now has output would keep the previous run's warning.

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
7. A row with a terminal live S1 verdict renders the matching canon state: completed/restored → complete (`stale` and `warning` count as complete); failed → failed. `skipped` and `user_stopped` are absent on purpose: their row depends on cold state (§7.1). The paused stage's row of a paused or pausing group is exempt. (I16, M1 Task 8: `tools/phase145_uat/invariants.py:561–617`)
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
| I16 | row canon state agrees with S1 terminal verdicts | **implemented in M1** (`390d0047`, `cac11f28`). First live run 2026-10-18 (v2 Task 10): 0 failures over 199 evaluated polls, not vacuous (reconstructed then, before passes were recorded). Passes are recorded since H4 (`invariant_counters` in summary.json): `SCORECARD_uat_harness-h1-h6_2026-10-18.md`, 0 failures over 280 evaluated polls, 0 vacuous. It gets a Results column when this row marks it shipped, which adds it to `SHIPPED_INVARIANTS` (`tools/phase145_uat/run_session.py`); until then its counters are a Notes line on every scorecard row and its failures still fail the iteration. |
| I4 | queued project visible in the queue widget | proposed, M5 (Phase 150 queue) |
| I5 / I6 | barrier written on reset; absent after a failed terminal run | proposed, M3 (Thread B) |
| I7 | knowledge row stat matches files processed | proposed, M3 (§2j) |
| I8 | Update on a current project gives feedback | proposed, M1.5 |
| I9 | watcher fires or explains within 60 s | proposed, M3 (T2.d) — diagnostic, not CI-grade (timing) |
| I11 | worker failure renders error with reason | partly covered by I16 |
| I12 | capacity change never fails a stage | proposed, M3 (Thread A) — pytest, not Playwright |

The shipped invariants run inside the UAT harness against a live daemon (`tools/playwright_smoke.py`, `uat-orchestrator` skill). None run in CI today. The UAT scorecard's Results columns and trend lines are the invariants this table marks shipped (`SHIPPED_INVARIANTS`, `tools/phase145_uat/run_session.py`); I16 runs too, and its failures reach the scorecard's Notes until it is marked shipped here.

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
| OQ7 | Who keeps this document current? | **Proposed mechanism (scrutiny D10):** list it in `CLAUDE.md` as a must-update file for pipeline state changes, and point the `state_machine.py` docstring at it. The docstring half landed in M1 Task 9 (`state_machine.py:47–49`); the `CLAUDE.md` line is ROADMAP DEC-4. |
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
