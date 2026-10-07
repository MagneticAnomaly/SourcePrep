# Phase 145 Evidence — Code re-verification of the state-machine corpus

**Status:** Static evidence capture, 2026-10-06. Not edited after capture.
**Base commit:** `3596543a` (2026-10-05, `fix(pipeline): chain fast→deep→finalize unconditionally on group completion`).
**Method:** Every load-bearing claim in [`SYNTHESIS_2026-06-18_did-the-state-machine-drift.md`](SYNTHESIS_2026-06-18_did-the-state-machine-drift.md), [`EVIDENCE_s1-vs-everyone-sync-table.md`](EVIDENCE_s1-vs-everyone-sync-table.md), [`EVIDENCE_findings-replayed-against-pure-s1.md`](EVIDENCE_findings-replayed-against-pure-s1.md), [`REFERENCE_canonical-pipeline-behavior.md`](REFERENCE_canonical-pipeline-behavior.md), [`PROPOSAL_state-machine-re-centering-v1.md`](PROPOSAL_state-machine-re-centering-v1.md) and [`SCRUTINY_v1_state-machine-re-centering.md`](SCRUTINY_v1_state-machine-re-centering.md) was re-read against the code at the base commit. Direct reads only (`grep`, `sed`, `git blame`, `git log -S`), no reliance on the June citations. Every row below cites file:line at the base commit.
**Why this exists:** v1 of the re-centering proposal failed scrutiny mostly on code claims nobody had checked. Three and a half months later, more of those claims have moved. The v2 proposal and the roadmap are written against this document, not against the June corpus.

---

## 0. Headline

- **The drift hypothesis still holds.** The scheduler (S7), watcher (S9) and resume detector still contain zero references to `stage_results`, `PipelineState`, `PipelineGroupStateMachine` or `.transition(`. The UI still derives every row from manifest-backed fields.
- **26 corrections.** Six of them change what the v2 plan must do (E2, E4, E6, E7, E8, E18). Four change Phase 148's proposal (E12, E19, E20, E15). The rest are documentation fixes.
- **Five new defects in v1** that the June scrutiny did not catch (D12–D16, §3).
- **Two June risks are now cleared** (R11 wave dispatch, RT1.6 stage-in-two-groups), and one June defect is downgraded (D4).

---

## 1. Corrections, cited

| # | June claim (where) | Code at `3596543a` | Consequence |
|---|---|---|---|
| **E1** | `ACTIVE_STATES = {RUNNING, PAUSING, PAUSED, CANCELLING, RECOVERING}` (REFERENCE §1) | `ACTIVE_STATES = {QUEUED, RUNNING, PAUSING, CANCELLING, RECOVERING}` — `state_machine.py:202`. PAUSED is not active; QUEUED is. | REFERENCE §1 wrong. Anything keyed on "active" must say which definition (see E15). |
| **E2** | The freshness skip fires `STAGE_COMPLETED`, writing `"completed"`; S1 has no `"skipped"` (EVIDENCE-replayed §2a, REFERENCE §1/§6.3, OQ1) | Freshness skip writes `run.stage_results[stage] = "skipped"` directly (`orchestrator.py:4424`, present since `72cd9104`, 2026-04-04) and advances the index by hand ("not via transition, since this isn't a STAGE_COMPLETED event", `:4451`). The disabled-by-config skip does the same (`:4364`, `3da3109f`, 2026-08-24). `is_effectively_settled` already accepts `"skipped"` (`state_machine.py:316`). | **OQ1 was answered in code before June.** S1 owns `"skipped"`. But both skip paths bypass `Event`: no `TransitionRecord`, no `_on_transition` callback. |
| **E3** | RECOVERING is a first-class reachable state; UI should render `recovering` (SYNTHESIS §2.4, REFERENCE §6.7, v1 helper) | `Event.CRASH_DETECTED`, `RECOVERY_SUCCEEDED`, `RECOVERY_FAILED` have **zero** firing sites outside `state_machine.py`. `IDLE → RECOVERING` is the only way in. | RECOVERING is unreachable. REFERENCE §6.7 describes a dead path. The `'recovering'` branches in the dashboard and harness are harmless dead code. |
| **E4** | v1 helper returns `'failed'`, `'skipped'`, `'paused'`, `'recovering'`, `'not_yet_reached'` | `StageState` = `disabled \| waiting \| queued \| running \| rerunning \| rebuilding \| complete \| stale \| error \| idle \| not_built \| warning` — `GraphEnrichmentPipeline.tsx:178`. None of the five exist. | **v1's helper would not typecheck.** v2 must map onto the existing vocabulary (`failed → error`, etc.). New defect D12. |
| **E5** | Six `compute*State` functions (EVIDENCE §5, v1 T1) | Ten: `computeTraceState`, `computeInferredEdgesState`, `computeAugmentState`, `computeValidationState`, `computeEpistemicState`, `computeModuleState`, `computeAtlasState`, `computeDeepeningState`, `computeFastKnowledgeState`, `computeDeepKnowledgeState` (`:381–:707`), plus `finStageState` (`:1573`) and an inline group-reasoning IIFE. | v1 left the whole fast group out of scope. |
| **E6** | T1 = "one helper + one line per `compute*State`" | Every row's state **and** every row's stats line already passes through `i3SafeStageState(promoteForRebuild(computed), id, currentStage, phase)` (`freezeGreen.ts:159`). 15 state sites + 15 stats sites. The component receives **no** `stage_results` prop. Data path: `useEnrichment.ts` (three `SYNC_RUNNING` producers, ACTIVE sets at `:68`, `:262`, `:634`) → `enrichmentReducer.ts` → `App.tsx` → `useDashboardPanels.tsx` → props. `PipelineGroupRun` already types `stage_results` (`packages/ui/src/types.ts:1135`). | **The insertion point is the resolver, not the compute functions.** Upgrade one function; replace 30 mechanical call sites; add one prop. Precedent: §9.3 #28/#29 plumbed `fastSyncPhase` through the same five files. |
| **E7** | T1 would *introduce* zero-output masking (SCRUTINY D1) | `freezeGreen.ts:177`: `if (groupPhase === 'completed') return 'complete';` shipped with PR-D (§9.3 #28/#29) and is pinned by `freezeGreen.test.ts` "coerces idle/not_built to complete when groupPhase is completed". | **The masking D1 feared is already in production.** A zero-output stage renders ✓ while its group's in-memory run exists, then reverts to "Not run" after a daemon restart. Same stage, two answers. New defect D13 (against current code, not v1). |
| **E8** | S1 re-centering fixes the UI (implicit in T1) | `orchestrator.status()` (`:1568`) returns `None` for any group with no in-memory run. Completed runs stay in `_runs` until replaced, but a daemon restart drops all of them; only paused runs are re-hydrated. | Any S1-only fix is invisible after a restart. New defect D14. **Durable mirror exists:** `pipeline_journal.get_latest_run(project_id, group)` (`pipeline_journal.py:417`) returns that run's `stage_results`. |
| **E9** | Nine state stores (SYNTHESIS §3, REFERENCE §3) | Add **S10** `pipeline_journal` (SQLite `pipeline_runs`, with a `stage_results` column — `pipeline_journal.py:198`), **S11** `pipeline_run_history` (SQLite, per-run summary — `pipeline_history.py:146`). **S8 is stateful**, not a pure derivation: `wasCompleteRef`, `lastGoodStatsRef`, `rebuildSnapshotRef` carry memory across renders. **Soft-holds are in-memory** in the scheduler (`scheduler.py:345`), not disk flags as REFERENCE's S6 row says. | Inventory is 11 stores plus UI memory. IQ5 ("a tenth may surface") resolved: two did. |
| **E10** | `user_stopped` can coexist with a RUNNING machine and should render `paused` (SCRUTINY D4, v1 helper) | `user_stopped` is written only when state ∉ {PAUSING, PAUSED, QUEUED} — the early return at `orchestrator.py:3028`. The pause path always transitions to PAUSING before the worker stops, so pause never writes it. The cancel path runs `CANCEL` then `STAGE_STOPPED` synchronously (`_cancel_group`, `:3216`), so `user_stopped` lands on a CANCELLED machine. | **D4 downgraded:** "RUNNING + user_stopped" is not reachable on current paths. In practice `user_stopped` means "interrupted by cancel"; mapping it to `paused` was wrong. New defect D16. |
| **E11** | D3: `"failed"` is overwritten with `"failed: <detail>"` | Still true: `orchestrator.py:3069`. The journal stores plain `"failed"` and keeps the detail in its `error` column (`pipeline_journal.py:295`). | Live S1 and durable S10 disagree on vocabulary. v2 splits the detail into its own field. |
| **E12** | (not in June corpus) | `HoldPausedError` ("Dispatch paused on soft-hold…", `holds.py:47`) is caught inside eight `core/` worker modules but **nowhere at the build boundary**. `BuildOrchestrator`'s generic `except Exception` (`build_orchestrator.py:418`) turns any escape into `BuildPhase.FAILED` → `STAGE_FAILED`. | A soft-hold, documented as "pause, retry", can hard-fail a run. Step 5 of `FINDING_reset-barrier-stuck-on-failed-finalize.md` §5 is the live instance. **Blocks Phase 148:** any drain built on holds inherits it. |
| **E13** | R11 (wave dispatch), RT1.6 (stage in two groups), RT1.2 (RESET clears results) open | Dispatch is strictly sequential through `current_stage_index` (`_advance_pipeline`, `:2351`); no wave logic in the orchestrator. Each stage id appears in exactly one group list (`stages.py`). `START` and `RESET` both clear `stage_results` (`state_machine.py:387`, `:425`). | All three cleared. |
| **E14** | Helper can use `current_stage_index` | Solo finalize runs (`run_single_stage`) register under `(project_id, <stage>)` with `stages=[<stage>]`, so their index is 0 for any stage, and are surfaced through the `finalize` slot only while active or paused (`status()`). | Positional logic must key on the `current_stage` **name** against a static group order. New defect D15. |
| **E15** | (not in June corpus) | Three different "active" sets: S1 `ACTIVE_STATES` (queued, running, pausing, cancelling, recovering); dashboard `useEnrichment.ts` (running, queued, pausing, recovering) at three sites; harness `ACTIVE_PIPELINE_PHASES` (running, pausing, paused, recovering, cancelling — `invariants.py:103`). | Each has a reason; none is documented against the others. v2 names a fourth, explicit set for positional rules and documents all four. |
| **E16** | (not in June corpus) | `atlasRunning` is computed from the **deep** group (`useEnrichment.ts:103`, `:280`, `:652`), but atlas is a finalize stage. Finalize rows use `finStageState`, so `atlasRunning` only feeds forward-progression hints. | Effectively dead wiring. Cleanup item, roadmap M2. |
| **E17** | T2.a can read output presence from S4 manifests | `trace_epistemic_manifest.json` records `quality` and `output_files.*.item_count`; `antibodies`, `concepts` and `group_reasoning` manifests record neither (inspected on this repo's `.sourceprep/`). | No generic manifest field for output size. The status endpoint already computes a per-stage count for 13 of 15 stages (`pipeline.py:620–965`). |
| **E18** | Zero output = "ran but produced nothing" = warn (SCRUTINY D1 fix) | Zero is legitimate for some stages: `computeInferredEdgesState` treats 0 edges as success (`:434`); 0 audit findings and 0 derivable antibodies are valid results (FINDING §2n scenario d). Zero is a defect for others: 0 enriched nodes is §2l-A. | Zero-output handling must be a **per-stage policy**, not a blanket warning. |
| **E19** | Phase 148 §3: `ActiveProjectGuard` checks `is_project_active()`; split `config.active` into serve/build; Free-tier limit applies to serve | Delivered in a different shape by the auto-run single-authority work (spec `docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md`; commits `1421d7b7`, `f7df02b5`, `50e4a85c`): Serve over MCP is exposure only; `auto_rebuild.enabled` owns automation; only archived projects block pipelines. `ActiveProjectGuard` now checks `is_project_locked` (`state_machine.py:234`). The spec: "There is no Free tier any more." | **Phase 148 §3 and its Phase B are superseded.** S0 needs a v2 before external review. |
| **E20** | Phase 148 §2.1: `pause_all()` pauses every `run.is_active` run | `is_active` includes QUEUED, CANCELLING, RECOVERING. There is no `(QUEUED, PAUSE)` transition, so those calls are rejected. Its PAUSED_ALL definition ("all S1 PAUSED or terminal") is unreachable while any run is QUEUED. | S0 v2 must decide QUEUED handling (dequeue + hold, or `CANCEL`). |
| **E21** | (my 2026-09-22 note) archeology S2 would collide with T1 in `GraphEnrichmentPipeline.tsx` | Landed `2a12a97c` (2026-09-10). When `archeology.enabled`, the three waves replace the stage list. | Not a collision; a coexistence rule. T1 applies only to the stage-list branch. |
| **E22** | REFERENCE §6.1 describes completion without chaining | `3596543a`: on `ALL_STAGES_DONE`, fast→deep and deep→finalize always chain; failed and cancelled runs do not; budget exhaustion is the only skip for non-explicit chains (`:2442`, `:2495`). | REFERENCE §6.1 needs chain rows. |
| **E23** | Thread B: barrier clears only on success | The orchestrator still clears only on `ALL_STAGES_DONE` (`:2433`, `:2476`, `:2487`). The API also clears when a forced run fails to start (`pipeline.py:307`, `:384`), on `/rebuild/stop`, and on force-reset. | A run that **fails after starting** still leaks the barrier. Thread B and `PROPOSAL_rebuild-pre-registration-hang-and-barrier-safety-v1.md` A1 both specify the failure-path clear. Merge them. |
| **E24** | T2.d: watcher decisions invisible | Still true. `/watch/status` returns enabled, state, stale, pending, timestamps (`watcher.py:186`). Three-gates v2 added `_consecutive_trigger_failures` and backoff but exposes neither. | T2.d still needed, now smaller. |
| **E25** | REFERENCE §8: I1–I12 aspirational | Shipped: I1, I2, I3, I13, I14, I15 (`ALL_INVARIANTS`, `invariants.py:538`). I14 checks "Not run" **text** against `stage_results == "completed"`; nothing checks row **state** against `stage_results`. | v2 adds I16 (row state agrees with S1 terminal verdicts). |
| **E26** | README §2q: "three-gates v1, awaiting scrutiny" | `PROPOSAL_auto-incremental-three-gates-v2.md`: "Status: Implemented." | Ledger stale. Fixed in the same commit series as this doc. |

---

## 2. What still holds (re-verified, not carried forward)

- **S7, S9 and the resume detector ignore S1.** `resume.py`, `scheduler.py`, `watcher.py`: zero references each (grep at base commit).
- **The status endpoint merges S1, S4, S5, S6 and S7 into one payload with no source labels** (`pipeline.py:574–1200`).
- **Hydration trusts S3 and writes prior-stage results directly.** `recovery.py:1515–1526`: `START`, then `current_stage_index = resume`, then `stage_results[...] = "completed"` for each prior stage, then `PAUSE`, `STAGE_FLUSHED`. No S4 cross-check.
- **The resume path writes prior-stage results inside the journal `try` block** (`orchestrator.py:2237–2266`). If the journal write raises, the S1 entries for prior stages are never written either.
- **Five `STAGE_FAILED` call sites with different cleanup paths** (`:1887`, `:3000`, `:3064`, `:3163`, `:3198`).

---

## 3. Defect ledger addendum to SCRUTINY_v1

| # | Severity | Defect | Evidence |
|---|---|---|---|
| **D12** | Critical (v1) | v1 helper returns five states that don't exist in `StageState`; would fail `npm run typecheck`. | E4 |
| **D13** | Important (current code) | Zero-output masking already ships through the `groupPhase === 'completed'` coercion; same stage renders ✓ before restart and "Not run" after. | E7, E8 |
| **D14** | Important (v1) | S1-only reading is invisible after a daemon restart; v1 had no cold-path source. | E8 |
| **D15** | Important (v1) | v1 helper compares `current_stage_index`; solo finalize runs re-index from 0. | E14 |
| **D16** | Minor (v1) | v1 maps `user_stopped` to `paused`; in practice it marks a cancel. | E10 |
| D4 | Downgraded Important → Minor | "RUNNING + user_stopped" unreachable on current paths; the bypass of `Event` remains a hygiene issue (history, callbacks). | E10 |
| R11 | Cleared | Sequential dispatch confirmed. | E13 |
| OQ1 | Resolved by code | `"skipped"` is already an S1 value. | E2 |

---

## 4. Where this goes

- The v2 implementation plan: [`PROPOSAL_state-machine-re-centering-v2.md`](PROPOSAL_state-machine-re-centering-v2.md).
- The cross-phase roadmap (145 / 148 / 150): [`ROADMAP_state-ownership_2026-10-06.md`](ROADMAP_state-ownership_2026-10-06.md).
- REFERENCE was corrected in place against this document; its changelog lists the rows that moved.
