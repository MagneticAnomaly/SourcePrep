# Roadmap — Pipeline state ownership (Phases 145 · 148 · 150)

**Status:** Proposed 2026-10-06. Owner: Eric. Sequencing document — it does not replace any phase's own docs; it says what goes in which order and who owns which question.
**Why this exists:** By September three efforts were each pointing at another: Phase 148's S0 proposal declared the nine state stores "Phase 145 T1's scope"; Phase 145's re-centering was a scrutinized-but-unrevised v1 waiting for "Fable"; Phase 150 was waiting on Phase 148's review. No document owned the order. Meanwhile the code moved (auto-run single authority, the chaining fix, archeology), which made parts of all three plans stale. This roadmap is the one place that answers "what is done, what is next, and in what order."
**Grounding:** [`EVIDENCE_2026-10-06_code-reverification.md`](EVIDENCE_2026-10-06_code-reverification.md) (28 corrections, cited E1–E28), [`REFERENCE_canonical-pipeline-behavior.md`](REFERENCE_canonical-pipeline-behavior.md) (the contract, revised the same day).

---

## 0. In one paragraph

The pipeline's UI drift comes from one cause: the per-group state machine (store S1) was meant to be the single source of truth, but eleven stores now answer pipeline questions and the dashboard reads almost all of them except S1. The target is a short hierarchy: **S0** (Phase 148, target) owns *system mode*; **S1** owns *each group's run and how each stage ended*, mirrored durably by the **journal (S10)**; every other store is an internal detail or an explicitly subordinate mirror, listed as such in REFERENCE §4. The work splits into seven milestones. **M0 is done** (corpus re-verified, contract refreshed, plan written). **M1** — the dashboard resolves every row from S1/S10 first — is implemented on branch `phase145-m1` (2026-10-17), pending live verification and merge. **M1.5**, a small independent Run-button fix, shipped 2026-10-16. M2–M6 follow.

---

## 1. Where things stand (2026-10-06; updated 2026-10-17)

| Workstream | State | Evidence |
|---|---|---|
| Drift diagnosis (Phase 145 SYNTHESIS/EVIDENCE/REFERENCE) | **Done**, re-verified today | E-doc §0, §2 |
| UAT harness (`tools/phase145_uat`, `uat-orchestrator` skill) | **Done** — T1–T5, 100 pytest cases | README index |
| UI invariants I1, I2, I3, I13, I14, I15 | **Shipped** | `invariants.py:538` |
| Auto-incremental three gates (§2q) | **Shipped** (v2) | `PROPOSAL_auto-incremental-three-gates-v2.md` |
| Chains always continue on success | **Shipped** `3596543a` (2026-10-05) | E22 |
| M1.5 + one continuation rule (Run reaches finalize; honest `/pipeline/all`; Update pill → `/pipeline/all`) | **Shipped** 2026-10-16 | `FINDING_pipeline-stops-at-group-boundaries.md` |
| Forced rebuilds never start over a live run; Rebuild all writes no barrier over one (part of M3a's barrier safety) | **Shipped** 2026-10-17 (`e01953a5`, `4866c0bf`, follow-up) | same finding, §8–§9 |
| Serve / Build split | **Shipped in a different shape** — auto-run single authority, 2026-09-16 | E19 |
| Archeology three-wave view | **Shipped** `2a12a97c` | E21 |
| vitest + RTL in `packages/ui` | **Shipped** (PR-H/1) | — |
| Dashboard `tsc` / `npm run build` | **Fixed** `014bd021` (2026-10-09), ahead of M1: six TS2322 `current_stage` errors, broken since `4ac5bc2f` (2026-06-22, the June I3 fix). v2 Task 5 Step 5b is now a skip | `014bd021`; dry-run record in the v2 plan |
| Corpus truth (this pass) | **Done** today | §4 M0 |
| S1 re-centering of the dashboard (M1) | **Shipped 2026-10-18**: merged to `main` at `88404699` (local), live-verified (`SCORECARD_uat_m1_2026-10-18.md`). Scope: S1 keeps `"failed"` canonical, detail in `stage_errors`; the journal records user stops and every skip; `/pipeline/status` serves journal `last_runs` and same-snapshot `zero_output_stages`; one resolver (`stageResolver.ts`) for every row, fed by the dashboard reducer; behavioral tests; harness I16; ownership docstring | `PROPOSAL_state-machine-re-centering-v2.md` (scrutinized, amendments A1–A13); REFERENCE §6.6, §7.1 |
| Thread A (concurrency, §2k) | Draft v1, needs diagnostics | `PROPOSAL_thread-A-v1-…` |
| Threads B/C (barrier, resume detector) | Draft v2, never scrutinized | `PROPOSAL_threads-B-and-C-v2-…` |
| Rebuild pre-registration hang (§2v) | Draft v1, awaiting sign-off | `PROPOSAL_rebuild-pre-registration-hang-…` |
| Phase 148 S0 | Draft v1, partly superseded | E19, E20, E12 |
| Phase 150 chrome / sidebar / compact | Scoping; specs S2–S4 not written | Phase 150 TODO |

---

## 2. Target ownership (the contract in one picture)

```
                        ┌─────────────────────────────┐
  system mode ─────────▶│ S0  global state (Phase 148)│  NORMAL / PAUSING_ALL / PAUSED_ALL / DEGRADED / EMERGENCY
                        └──────────────┬──────────────┘
                                       │ admits / holds work
                        ┌──────────────▼──────────────┐       ┌──────────────────────┐
  per group, per run ──▶│ S1  PipelineGroupStateMachine│──────▶│ S10 journal (durable)│
                        │  phase · current_stage ·     │ mirror│  stage_results, error│
                        │  stage_results · stage_errors│       └──────────┬───────────┘
                        └──────────────┬──────────────┘                  │
                                       │ /pipeline/status (+ last_runs, zero_output_stages)
                        ┌──────────────▼──────────────┐                  │
  what the user sees ──▶│ dashboard resolver           │◀─────────────────┘ after a restart
                        │ verdict → position → cold    │
                        └─────────────────────────────┘
  Subordinate: S2 slots, S3 last-run metadata, S4 manifests, S5 provenance, S6 disk flags,
  S7 scheduler + holds, S9 watcher, S11 run history, S8 render memory. Each answers only the
  questions REFERENCE §4 assigns it.
```

**Rule:** no new store, flag file or status field that answers a pipeline question may land without a row in REFERENCE §4 saying which question it owns or which canonical store it mirrors.

---

## 3. Naming — read this before citing anything

| You see | In | It means | Write it as |
|---|---|---|---|
| S0–S11 | Phase 145 REFERENCE | state **stores** | "store S1" |
| S0 | Phase 148 | the global state machine (= store S0, target) | "store S0" or "Phase 148 S0" |
| S0–S9 | Phase 150 reorientation | **work scopes** (ownership decision, chrome spec, …) | "scope S3" |
| T1–T5 | Phase 145 commits `feat(phase145): T1…` | the **UAT harness** tasks (shipped) | "harness T1" |
| T1–T3 | Phase 145 re-centering v1 | the old re-centering **tiers** (superseded) | avoid; use milestones |
| M0–M6 | this roadmap | **milestones** | "M1" |
| E1–E28 / D12–D16 | 2026-10-06 evidence | corrections / new defects | "E8", "D13" |

The harness/re-centering "T1" collision is why the June work looked shipped in `git log` when only the harness was.

---

## 4. Milestones

### M0 — Corpus truth · **DONE 2026-10-06**

- Re-verified every load-bearing June claim against code at `3596543a` → [`EVIDENCE_2026-10-06_code-reverification.md`](EVIDENCE_2026-10-06_code-reverification.md).
- Rewrote [`REFERENCE_canonical-pipeline-behavior.md`](REFERENCE_canonical-pipeline-behavior.md) (applies scrutiny D7, D8, D10, D11; changelog inside).
- Wrote [`PROPOSAL_state-machine-re-centering-v2.md`](PROPOSAL_state-machine-re-centering-v2.md); marked v1 superseded.
- Fixed the README ledger (§2q shipped; new docs indexed) and added cross-phase pointers in Phase 148, Phase 150 and `MASTER_TODO.md`.

### M1 — Dashboard rows resolve from S1/S10 first · **shipped 2026-10-18** (merged to `main` at `88404699`, local; live-verified)

- **Plan:** [`PROPOSAL_state-machine-re-centering-v2.md`](PROPOSAL_state-machine-re-centering-v2.md), Tasks 1–10.
- **Entry gate:** one independent scrutiny pass on v2 (corpus rule; the June self-scrutiny flagged its own author bias as R14). **Done** 2026-10-17: [`SCRUTINY_v2_state-machine-re-centering.md`](SCRUTINY_v2_state-machine-re-centering.md), READY WITH EDITS; the plan's amendments A1–A13 apply it.
- **Contents:** S1 keeps `"failed"` canonical (`stage_errors`); the journal records user stops and every skip (A2, A3); `/pipeline/status` adds journal `last_runs` and same-snapshot `zero_output_stages`; one pure resolver replaces `i3SafeStageState(promoteForRebuild(…))` at 30 sites; five-file dashboard data path; behavioral tests; harness invariant I16; ownership docstring.
- **Closes / narrows:** §2a, §2n, §2l Thread A, §2r, the §9.3 #30 class, and the "same stage, different answer after restart" defect D13.
- **Exit:** v2 Task 10 — full suites green; payload smoke; UAT SCORECARD on PowerMateReborn with **I16 = 0** and I1/I3 no worse than `SCORECARD_uat_revalidation_2026-07-22.md`; restart check passes.
- **Size:** planned as 4 PRs with a two-file backend. As executed on the branch: backend five files (`state_machine.py`, `orchestrator.py`, `pipeline_journal.py`, `pipeline_metadata.py`, `api/routers/pipeline.py`); UI one new module (`stageResolver.ts`) and one mechanical codemod in `GraphEnrichmentPipeline.tsx`, with `freezeGreen.ts`, `types.ts` and `index.ts`; dashboard four plumbing files (`useEnrichment.ts`, `enrichmentReducer.ts`, `App.tsx`, `useDashboardPanels.tsx`); harness `invariants.py`, `constants.py`, `run_session.py` and `playwright_smoke.py`.

- **Shipped 2026-10-18.** Task 10 record: [`SCORECARD_uat_m1_2026-10-18.md`](SCORECARD_uat_m1_2026-10-18.md). Results: 0 new suite failures; I1–I15 held in all five UAT ops; I16 had 0 failures over 199 evaluated polls; the restart check passed.
- **Next, from the live run:**
  - **P1:** fix the §9 pair (re-dispatch under PAUSING; the stuck-slot reset classified as a user stop). M1 now renders it, as an idle row while a worker runs after Resume. **Fixed 2026-10-18** (merged to local `main` 2026-10-18, not pushed); see the two §9 rows.
  - **P2:** the post-completion flicker. The completion refresh is served a pre-completion snapshot from the 0.5 s status cache. **Fixed 2026-10-18** (local, not pushed): the cache is keyed to `status_version` (`f53ce0ee`, `92b6083e`), and the reducer drops a body older than the runs it holds (`56e0bc5d`). REFERENCE §7.1 "Stale bodies".
  - **P3, cross-project stats:** after the Op-3 reload, SourcePrep's atlas, module and deep-knowledge figures were painted on PowerMateReborn. Two client carriers, both present at `4505e0b6`. **Fixed 2026-10-18** (local, not pushed): the panel records nothing on the project-switch render, a remount included (`c502a6f7`, `50e8177c`), and App's atlas, activity and provenance payloads are project-scoped (`fba9692b`). The same leak in the other panels' hooks (audit, spaghetti, goalposts, roadmap, opportunities, architecture, concepts, deep analysis, Atlas lens, stage regenerate) is fixed by `useProjectBoundState` (`58e4a562`, `706c320e`). REFERENCE §7.1 "Project switch". The other P3 items are open.
  - **P2/P3 tidy-up (2026-10-20, local branch `claude/confident-neumann-178f4b`, not merged or pushed).** The pre-existing leftovers of P2/P3: one `/pipeline/status` build per project at a time plus one queued, instead of one per transition (`508ac02c`); a fallback body from before a transition is marked `snapshot_superseded`, dropped by the dashboard (`88e01778`) and not scored by the harness (`05c43331`); the deep-analysis schedule autosaved on its own loads and resets, wrote defaults to the next project on a switch, and armed App's config autosave, which could save `DEFAULT_CONFIG` over a project's globs, trace and auto-run during a slow switch (`00183d20`). REFERENCE §7.1.
  - **H1–H6:** harness hardening (persistence gate on desyncs, a paused API verdict, barrier-UI gating, recorded I16 passes). **Fixed 2026-10-18** (merged to local `main`, not pushed): [`SCORECARD_uat_harness-h1-h6_2026-10-18.md`](SCORECARD_uat_harness-h1-h6_2026-10-18.md).
  - **Live-verified together 2026-10-19** on `main` at `9bfc8922`: [`SCORECARD_uat_followups_2026-10-19.md`](SCORECARD_uat_followups_2026-10-19.md) (8/8 pass, I1–I16 clean, paused windows observed, D7 gone). Open from that run: decide whether a downstream `disabled` cold state under a positional run resolves to `not_built` (a one-poll paint during a rebuild handoff).
  - **Review of the merged P1, P2/P3 and H1–H6 (2026-10-18).** Fixed on local `main`, not pushed: a pause that settles a Rebuild All between groups parks the next group instead of orphaning the barrier, and the settle runs from PAUSING (§9 rows); the pause route reports the outcome and the dashboard believes it; `status_version` covers `journal_run_id` and `error`; S1 serves `transition_seq` and the reducer orders bodies by it and by `started_at`; `useProjectScopedState` drops other projects' values; the batched epistemic worker raises on a pause in its last tier. Harness: the pause POST runs in the background so PAUSING is polled, a pause that left no group paused is noted and is not an Op-5 sample, scored anomalies reach the scorecard Notes, a rebuild barrier with no group active is an anomaly, and a desync streak is the stage's. REFERENCE changelog 2026-10-18.
  - **Second review of that fix round (2026-10-18).** Fixed on local `main`, not pushed: a finalize parked by a Rebuild All pause (or paused by the user) survives a restart; the pause settles in one step under the run's lock; `_advance_pipeline` completes and dispatches only a run that is RUNNING or QUEUED, so an overtaken start or park runs no worker; a parking chain is not budget-throttled; a forced rebuild retires the pause of a run it drops; the pause and resume routes answer with the group runs, which the dashboard applies as ordered snapshots; runs are ordered by a daemon-issued `run_ordinal`; the batched epistemic worker stops a concurrent tier on a pause and keeps a finished one (§9 rows). Harness: the pause body decides the settle, a rebuild settle that parks nothing fails the iteration, a failed run's barrier has its own anomaly subtype, failure summaries lead the Notes, and ERR or skip rows are not pause samples. REFERENCE changelog 2026-10-18.
  - **P1 follow-up (2026-10-18).** Fixed on branch `claude/wonderful-pascal-4f653d`, merged to local `main` 2026-10-21 onto the second review's settle, not pushed: a system pause-then-resume (`swap_model`, `hot_scope_reload`, the LLM mode switch) keeps the chain when the flush finishes the group's last stage, and a Cancel accepted just after the pause landed is no longer overwritten by it (§9 rows). REFERENCE changelog 2026-10-18.
  - **Review of the 3e5f6924 merge (2026-10-21 → 2026-10-28).** The interaction review of the P1 follow-up's merge (`wf_a9d1f0fd`: 22 findings, 15 upheld by 3 refuters each), fixed on four branches merged to local `main` at `2860ff52`, not pushed. `fix/p145-review-pause`: `system_resume` resumes only what its own system pause left paused, not the project's first paused group (a hydrated one, after a restart), and a later pause of that run spends the record; the LLM mode switch resumes and reports only what its own pause took; a pause or park records nothing on a run a rebuild dropped (F-87b) or reverted (F-84). `fix/p145-review-status`: a `/pipeline/status` body whose version moved while it was built, and the still-building stub, are marked superseded, and the dashboard drops a marked body once it holds a run, a last run or a zero-output flag; the trace hydration skips a marked body; `useTraceSystem` keeps its trace data with its project. `fix/p145-review-flags`: an in-flight flag reads clear after returning to its project (`useProjectBoundState`'s reset). `fix/p145-review-config`: the project config loads in a production build, where since `6be624f8` (2026-04-02) it never had, so the `DEFAULT_CONFIG` saves the P2/P3 tidy-up describes were not limited to a slow switch; the load retries; a pending edit is saved to its own project and never over the placeholder, after the last of a burst of edits; the deep-analysis schedule is read only from the selected project's loaded config; a Run click sends only the trace diff. A second round on the same branches: the park records a system pause's run in its own lock hold; a pause on a run the revert dropped clears its own marker; crashed runs and `projectLoading` are held with their project; Settings offers a Retry where the config load failed; a deleted project's edit is held until the delete answers; a load waits for its project's save in flight; an edit made on an earlier selection's config is dropped. Found during the fixes: a zombie-card cancel during a rebuild deadlocked the orchestrator lock (`abf131ba`). §9 rows, the open leftovers included. REFERENCE changelog 2026-10-28.

### M1.5 — The Run button tells the truth · **shipped 2026-10-16**

> Shipped in a broader shape than the sketch below: `run_all` became `start_pipeline`, and a single `_continue_pipeline` rule now crosses every group boundary (Run, the fast→deep handler, the deep→finalize handler). `/pipeline/all` and `/pipeline/rebuild` also report `PIPELINE_PAUSED` and 403 refusals. See `FINDING_pipeline-stops-at-group-boundaries.md` §8. The original sketch is kept for the record.

Evidence E27/E28. When fast_sync and deep are current, `run_all` returns False without trying finalize, so a stale or incomplete finalize (§2n, §2q RC#3) can never be repaired from the only Run button, and the user is told "Pipeline is already running" when nothing is.

**Change 1 — `src/prep/services/pipeline/orchestrator.py`, end of `run_all` (`:1503`):**

```python
        # Clean up the chain_deep flag since we're handling it directly
        self._chain_deep.pop(project_id, None)
        if self.run_deep_enrichment(project_id, force_from_start=force_from_start):
            return True
        # Deep is current too. Finalize may still be stale or incomplete
        # (Phase 145 E27): try it directly instead of reporting nothing to do.
        self._chain_finalize.pop(project_id, None)
        return self.run_finalize(project_id, force_from_start=force_from_start)
```

**Change 2 — `src/prep/api/routers/pipeline.py`, `pipeline_run_all` (`:524–:533`):**

```python
    if not started:
        if pipeline_orchestrator.has_active_run(project_id):
            raise ApiException(
                status_code=409,
                code="PIPELINE_ALREADY_RUNNING",
                message="Pipeline is already running for this project",
            )
        raise ApiException(
            status_code=409,
            code="PIPELINE_UP_TO_DATE",
            message="Everything is already up to date",
        )
```

**Tests — `tests/test_phase145_m15_run_all.py`:**

```python
"""Phase 145 M1.5 — run_all reaches finalize; /pipeline/all labels its 409s."""
from __future__ import annotations

from unittest.mock import patch

from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline_orchestrator import PipelineOrchestrator


def test_run_all_falls_through_to_finalize_when_fast_and_deep_are_current():
    po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
    with patch.object(po, "run_fast_sync", return_value=False), \
         patch.object(po, "run_deep_enrichment", return_value=False), \
         patch.object(po, "run_finalize", return_value=True) as fin:
        assert po.run_all("p") is True
    fin.assert_called_once_with("p", force_from_start=False)
    assert "p" not in po._chain_finalize


def test_run_all_returns_false_when_nothing_has_work():
    po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
    with patch.object(po, "run_fast_sync", return_value=False), \
         patch.object(po, "run_deep_enrichment", return_value=False), \
         patch.object(po, "run_finalize", return_value=False):
        assert po.run_all("p") is False


def test_pipeline_all_reports_up_to_date_when_nothing_is_running(monkeypatch):
    from fastapi.testclient import TestClient

    import prep.services.project_helpers as ph
    from prep.server import app
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    monkeypatch.setattr(ph, "require_project_writable", lambda pid: None)
    monkeypatch.setattr(pipeline_orchestrator, "run_all", lambda pid: False)
    monkeypatch.setattr(pipeline_orchestrator, "has_active_run", lambda pid: False)
    res = TestClient(app).post("/projects/p/pipeline/all")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PIPELINE_UP_TO_DATE"


def test_pipeline_all_reports_already_running_when_a_run_is_active(monkeypatch):
    from fastapi.testclient import TestClient

    import prep.services.project_helpers as ph
    from prep.server import app
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    monkeypatch.setattr(ph, "require_project_writable", lambda pid: None)
    monkeypatch.setattr(pipeline_orchestrator, "run_all", lambda pid: False)
    monkeypatch.setattr(pipeline_orchestrator, "has_active_run", lambda pid: True)
    res = TestClient(app).post("/projects/p/pipeline/all")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PIPELINE_ALREADY_RUNNING"
```

**Dry-run (2026-10-07):** both changes and the four tests applied verbatim from this section to a scratch export of `3596543a`: 43/43 pass with `tests/test_pipeline_orchestrator.py`. Against unmodified code the API test returns `PIPELINE_ALREADY_RUNNING` with nothing running (E28 observed, not just read).

Error bodies use the envelope `{"success": false, "data": null, "error": {"code", "message"}}` (`src/prep/api/envelope.py:103`), the same path `tests/test_api_envelope.py` asserts. The UAT harness is unaffected: it treats any 409 as a note, and its Op-4 fires during an active rebuild, so it still receives `PIPELINE_ALREADY_RUNNING`.

### M2 — Every `stage_results` change goes through the state machine · **needs a proposal**

Writer-side half of the contract. None of these change what the user sees; they make S1 actually own what its docstring claims. Line cites are at `7a8f6157`.

1. `Event.STAGE_SKIPPED` — `(RUNNING, STAGE_SKIPPED) → RUNNING`, writes `"skipped"`, advances the index, records `detail`. Replace the hand-written skip paths: freshness and disabled-by-config (`orchestrator.py:4808`, `:4746`; index advanced by hand at `:4840`, `:4778`) and, since M1 1c, the worker-reported skip (`:3300`), written after `STAGE_COMPLETED`, which advanced the index when accepted (RUNNING or QUEUED) and left it on the stage when rejected (PAUSING or PAUSED; REFERENCE §1.1). Fallback: if the transition is rejected (state not RUNNING), log a warning and advance by hand so the pipeline cannot stall.
2. `PipelineGroupStateMachine.mark_prior_stages_completed(n)` — used by the resume path (`_start_group`, `orchestrator.py:2589–2605`, the write at `:2601`, currently inside the journal `try`, so a journal failure — `start_run`, or a `stage_completed` part-way — silently skips the remaining marks; EVIDENCE §2) and by hydration (`recovery.py:1523–:1524`).
3. A method for `restored_from_backup` (`recovery.py:859`). The Recover restore already writes through one, `record_restored_from_backup` (M1 final review), which takes the lock but records no history; M2 gives both writers a history record.
4. **RECOVERING (DEC-6):** delete the state and the three events, or wire them to the journal crash path. Recommendation: delete — the crashed-runs banner and `recover_crashed_runs` are the real mechanism, and dead states mislead every reader (they misled the June corpus).
5. **"Active" vocabulary (E15):** document the four sets (S1 `ACTIVE_STATES`, dashboard `ACTIVE`, harness `ACTIVE_PIPELINE_PHASES`, resolver `POSITIONAL_PHASES`) side by side in REFERENCE; rename the dashboard's three local `ACTIVE` sets to say what they gate.
6. Remove the dead `atlasRunning` deep-group wiring (E16).

**Entry:** M1 merged (the resolver tolerates both old and new writer behavior, so order is safe either way, but M1 first gives the harness I16 as a regression net). **Exit:** grep finds no `stage_results[...] =` outside `state_machine.py`; history records every stage change.

### M3 — Upstream subsystem repairs · **existing proposals; each needs scrutiny, then execution**

| Sub | What | Owner doc | Notes |
|---|---|---|---|
| **M3a** | Barrier safety: clear on every failure path, acquire after registration, un-swallow launch errors, early registration | **Merge** Thread B (`PROPOSAL_threads-B-and-C-v2`) with A1/A4/A5 of `PROPOSAL_rebuild-pre-registration-hang-…` into one proposal | Both specify the failure-path clear (E23). Adds invariants I5/I6. |
| **M3b** | Resume detector rejects COMPLETE on empty output / stub manifests; hydration cross-checks S4 (OQ6) | Thread C | Needs DG2 evidence first. |
| **M3c** | **Soft-hold never hard-fails a run:** convert `HoldPausedError` at the `BuildOrchestrator` boundary into pause semantics | **needs a proposal** | E12. **Prerequisite for M4** — any S0 drain built on holds inherits this. |
| **M3d** | Watcher decisions on `/watch/status` (last N fire/refuse/coalesce with reasons) | REFERENCE §6.5 (T2.d) | Smaller since three-gates v2. Diagnostic invariant I9. |
| **M3e** | Concurrency undershoot + cross-project work loss (§2k) | Thread A | DG-A diagnostics first. Invariant I12 (pytest). |
| **M3f** | Progress honesty: monotonic progress, manifest `success_rate`, cache-hit accounting (§2j, §2o, §2t) | **needs a proposal** | No doc owns this today. |
| **M3g** | Worker wall-clock watchdog (§2s "T4", rebuild-safety A6) | rebuild-safety A6 | For workers that hang without failing. |

### M4 — Global layer: Phase 148 S0 v2 · **revise before external review**

S0 v1 (2026-09-08) predates the auto-run single-authority work and has a transition defect. Revise to v2 **before** sending it for review:

- **Drop §3 (Serve/Build split) and its Phase B** — delivered by the 2026-09-15 spec (E19). Keep resource toggles and pause-all.
- **Handle QUEUED runs** in `pause_all()`: there is no `(QUEUED, PAUSE)` transition (E20). Options: dequeue + hold, or `CANCEL`; PAUSED_ALL must be defined as "no run RUNNING or PAUSING".
- **Depend on M3c** if the drain uses holds.
- **Add S0's rows to REFERENCE §4** (system mode) — DEC-1.
- Then: external review → Phase A (state machine + toggles) → Phase C (UI, via Phase 150 chrome) → Phase D (LLM probe).

### M5 — UI shell: Phase 150 · **on Phase 150's own schedule**

Requirements this roadmap hands to Phase 150 (they do not change Phase 150's ownership of chrome/sidebar/Compact):

- The rebuilt queue surface must show every group whose S1 phase is `queued`, not only what the scheduler (S7) reports — closes §2f/§2p UI side; invariant I4.
- The global control bar reads S0 (M4).
- Compact's "running / fresh" vocabulary uses the resolver's states, so the Compact view and the full panel cannot disagree.
- The pipeline panel's stage-row logic is owned by Phase 145 (M1/M2); Phase 150 edits should leave `resolveRow` as the only path to a row state.

### M6 — Keep the contract enforced · **ongoing**

- **DEC-4:** list REFERENCE in `CLAUDE.md` as a must-update file for pipeline state changes (one line).
- A `prep` concept capturing "S1 is canonical for stage verdicts", anchored to `state_machine.py` and `stageResolver.ts`, with the assertion "`grep -n 'stage_results\\[.*\\] *=' src/` matches only `state_machine.py`" (true after M2).
- A fixture-based CI lane for the deterministic invariants (I1, I2, I3, I13–I16) — OQ8.
- Optional: per-field `_provenance` labels on `/pipeline/status` (OQ5 remainder).

---

## 5. Dependencies

```
M0 ──▶ M1 scrutiny ──▶ M1 ──▶ M2
                        │
M1.5 (independent) ─────┤
                        │
M3a ────────────────────┤         (M3a and M2 both edit orchestrator.py: sequence them, don't run in parallel)
M3c ──────────────▶ M4 (S0 v2) ──▶ M5 control bar
M3b, M3d, M3e, M3f, M3g (independent of each other; order by pain)
M5 queue requirement (I4) ── can land with Phase 150 scope S3/S9 any time after M1
M6 ── continuous; DEC-4 can land today
```

---

## 6. Recommended order

1. **M1.5** — tiny, user-visible, no dependencies. Ship it now.
2. **M1 scrutiny → M1** — the user-facing core of the original June intent.
3. **M3c and M3a** — the two backend safety fixes that M4 would otherwise inherit (hold escape, barrier leak).
4. **M4** — revise S0 to v2, send for review, then build.
5. **M2** — writer-side canonicalization (anytime after M1; not in parallel with M3a).
6. **M3b / M3d / M3e / M3f / M3g** — by observed pain in UAT campaigns.
7. **M5** — on Phase 150's schedule, carrying the requirements in §4.

---

## 7. Decisions needed (Eric)

| # | Decision | Recommendation |
|---|---|---|
| **DEC-1** | One ownership contract for S0 and S1, or two designs? | **One contract** (REFERENCE §4), separate PRs. S0 v2 adds its rows there. |
| **DEC-2** | Which stages treat an empty artifact as a defect? | Start with structural, catalogue, knowledge, enrichment, clustering, deep_knowledge. Revisit group_reasoning, deepening, concepts after a 3-repo UAT campaign. |
| **DEC-3** | Revise Phase 148 S0 to v2 before external review? | **Yes** (E19, E20, E12). |
| **DEC-4** | Make REFERENCE a `CLAUDE.md` must-update file? | **Yes.** |
| **DEC-5** | Who executes? Phase 145's rule is "document, don't fix; wait for Fable". | M1 is now specified task by task. Run its independent scrutiny now, then execute via subagent-driven development in a worktree — verifiers read-only on git. |
| **DEC-6** | RECOVERING: delete or wire? | **Delete** (M2). |
| **DEC-7** | Ship M1.5 ahead of M1? | **Yes.** |

---

## 8. Done means

- Every dashboard row resolves from S1 (live) or S10 (journal) before cold state. *(M1)*
- Every `stage_results` change goes through the state machine and its history. *(M2)*
- A soft-hold, a capacity change or a failed run can never leave work silently failed, stuck or barrier-blocked. *(M3)*
- System-wide pause is one store (S0) that composes with S1 instead of competing with it. *(M4)*
- Harness invariants I1–I3, I13–I16 plus I4, I5, I6, I9, I12 hold across a three-repo UAT campaign.
- Each Phase 145 §2 finding is closed with a commit cite or explicitly re-scoped.

---

## 9. Parking lot (not in any milestone)

| Item | Pointer |
|---|---|
| §2c dashboard sluggish | Phase 145 README §2c; Phase 150 performance research |
| §2e Process Logs hides the error | README §2e |
| §2h overlapping config endpoints | README §2h |
| §2m native/CoreML hangs | Phase 139 embedder hardening |
| §2u SSE burst back-pressure on Update | README §2u; revisit after M1 (fewer contradictory renders) and M1.5 |
| Four `tests/test_pipeline_journal.py` tests fail on `main` (`test_no_checkpoint_for_safe_stage`, `test_start_group_writes_journal`, `test_cancel_writes_journal`, `test_resume_crashed_run`) | Found during the M1 dry-run; unrelated to M1. Needs its own triage |
| A solo Regenerate's verdict is served only over a finalize run that is served (in memory, or finalize's latest journal row, finished and newer than its group wipe stamp): with none, a failed forced Regenerate's row falls back to cold state ("Not run" over the files U15 deleted) instead of `error`. The rest of this gap closed with the M1 review fix U1 (newest finished run per stage) | PROPOSAL v2 R8; found in the M1 Task 2 hardening review |

Pre-existing defects found during M1 (2026-10-17), recorded here and **not fixed** on `phase145-m1`. Two are fixed since, by P1 (2026-10-18), and marked so. The rows found in P1 and in its review (same day) follow them; the review fixed two of those and the P1 follow-up (same day) a third, also marked. The rows its second review found follow those, fixed the same day unless marked. The rows the review of the 3e5f6924 merge found (2026-10-21 to 2026-10-28) close the table: fixed 2026-10-28 where struck, open where plain; they name functions, not lines. Cites are at `7a8f6157`; `orchestrator.py` is `src/prep/services/pipeline/orchestrator.py`.

| Item | Pointer |
|---|---|
| **Drain-timeout cancels never happen.** The drain-timeout watchdog (`_start_drain_timer`) calls `strong_self.cancel(pid)` for each timed-out project (`orchestrator.py:400`), but `PipelineOrchestrator` has no `cancel` method, so each call raises `AttributeError`, which the surrounding `except` logs as "Failed to cancel drained project" (`:401–405`) | Phase 91 swarm drain; timer started from `_advance_pipeline` when a swarm window opens (`:3069–3074`) |
| ~~**The stuck-slot force reset is classified as a user stop.**~~ **Fixed 2026-10-18 (P1).** The reset now cancels with its own marker (`_SLOT_RESET_ERROR`, `BuildOrchestrator.cancel(reason=…)`), and `_on_build_transition` ignores a FAILED slot that carries it, before every other branch: no verdict, no journal row, and the retried stage keeps its scheduler slot and heartbeat timer. The stage re-dispatches, as the code intended. A retry that cannot start raises `RuntimeError` from `_advance_pipeline`: after a stage completion the advance-exception site fails the stage, but from Resume (`resume_paused`) or a group start (`_start_group`) it propagates to the caller (the resume route answers 500) and leaves the run RUNNING with no worker and no `STAGE_FAILED` (not fixed). `BuildOrchestrator._run_worker` also drops a superseded worker's progress and exit once `start()` has handed the slot to a newer thread, so a cancelled worker that returns, raises or reports a pause later cannot complete, fail or user-stop the retried stage. Was: When `_advance_pipeline` cannot start a stage's build slot it cancels the slot (`:3207–3214`), which `BuildOrchestrator.cancel` marks "Cancelled by user", and retries (`:3216`) while the run continues. `_on_build_transition`'s failure branch treats the marker as a user stop: S1 `user_stopped` (`:3410`) until the retried stage's verdict replaces it, journal `stage_stopped` (`:3450`), scheduler slot released (`:3419–3420`), heartbeat timer stopped (`:3453`). No `run_cancelled` or `run_paused` follows, so the retried stage runs without its scheduler slot or heartbeat timer; meanwhile the retried stage's row resolves to `idle` (REFERENCE §7.1 step 1) | REFERENCE §1.1, §6.2; PROPOSAL v2 R9; `test_phase145_p1_pausing_and_slot_reset.py` |
| **A write-guard failure marks the next stage failed.** `STAGE_COMPLETED` (`:3269`) advances `current_stage_index` before `_write_guard_check` (`:3336`) raises, so the `STAGE_FAILED` fired at `:3347–3348` writes `"failed"` and `stage_errors` on the next stage (on none after the group's last stage), and the guarded stage keeps `"completed"` in S1. The journal marks the guarded stage failed (`_journal_run_failed`, `:3356`), so S1 and S10 disagree | REFERENCE §6.2 |
| **A journal failure in `_start_group` drops a resumed start's prior-stage `"completed"` marks** (the S1 writes sit inside the journal `try`, `:2589–2605`) | M2 item 2 |
| **A post-structural sanity failure marks the next stage failed and leaves the journal run `running`.** When structural completes with 0 nodes over a repo that has code files, `_on_build_transition` fires `STAGE_FAILED` (`:3517`) after `STAGE_COMPLETED` (`:3269`) has advanced `current_stage_index`, so S1 records `inferred_edges` `"failed"` with the 0-nodes detail in `stage_errors`, and structural keeps `"completed"`. Nothing in the check (`:3463–3524`) writes the journal: S10 holds structural `completed` (`:3314`) and the run `running`, its journal heartbeat thread still beating (`_start_heartbeat`, `pipeline_journal.py:662`). Only the two startup sweeps mark it `crashed` (`_cleanup_zombies_on_init`, `pipeline_journal.py:159–174`; `recover_crashed_runs`, `pipeline_journal.py:524`), and only once its last beat is older than `HEARTBEAT_TIMEOUT_S` (60 s, `pipeline_journal.py:61`): a restart within 60 s of the last beat leaves it `running` until a later start | REFERENCE §6.2 |
| ~~**A worker that returns while its group is PAUSING is re-dispatched at once.**~~ **Fixed 2026-10-18 (P1).** (PAUSING, `STAGE_COMPLETED`) → PAUSING is a rule now: the completion writes `"completed"` (or the worker's `"skipped"`) and advances the index, and `_on_build_transition` advances a run only while RUNNING, so nothing is dispatched under PAUSING (or CANCELLING). `_pause_group`'s wait sees the slot idle and settles the run PAUSED at the next stage, writing the pause marker for that stage; Resume starts it. When it was the run's last stage, `_pause_group` completes the run (`_finish_completed_run(continue_pipeline=False)`: journal, run metadata, models, pause marker cleared) and chains nothing, the rule `reconcile_if_settled` already applied to a settled paused run (a system pause continues the pipeline instead, row below). Since the P1 review it settles straight from PAUSING (`(PAUSING, ALL_STAGES_DONE)` → COMPLETED): through PAUSED, a status read between the flush and the settle reconciled the run COMPLETED without that bookkeeping, and the pause branch then wrote the pause marker at the last stage and journaled `run_paused`, so a restart hydrated it PAUSED there. Inside a rebuild whose barrier clears past the group, the next group starts parked instead (row below). P1 reads a normal return under PAUSING as a finished stage, so a worker must not return a partial stage there: the batched epistemic path did when a pause landed in its last tier (its batch loop stops on the token and returns; the next check is at the next tier), and raises now (P1 review, `test_phase145_p1_epistemic_batched_pause.py`). Not changed: a worker that outlives the 30 s flush wait and completes under PAUSED is still rejected by the state machine (the stage re-runs on Resume, or the reset supersedes it). Was: (PAUSING, `STAGE_COMPLETED`) has no entry in `_TRANSITIONS` (`state_machine.py:179–241`), so the index stays, but `_on_build_transition` still calls `_advance_pipeline` whenever its `is_active` check (`:3538`; PAUSING is in `ACTIVE_STATES`) runs before PAUSED is set. The same stage restarts with a fresh, unpaused CancellationToken (`build_orchestrator.py:224`) and loops while each run returns quickly (journaling its start and end and writing its manifest each time, `:3187`, `:3311–3317`), until `_pause_group`'s wait (`:4163–4177`, polling every 0.5 s) sees the slot idle between a return and its re-dispatch, or gives up after 30 s, and sets PAUSED (`:4177`). Either way a re-dispatched worker, its token unpaused, can be left running under PAUSED: one already past the `:3538` check starts after PAUSED is set, and the timeout leaves a running one. Its return advances nothing (PAUSED is not active); a Resume before then re-dispatches onto the busy slot and hits the stuck-slot force reset (above), unless a skip on the run's last stage has settled the run (REFERENCE §1.1). A worker skip keeps `"skipped"` on the stage throughout (REFERENCE §1.1). Present at `4505e0b6` (`:3379`) | REFERENCE §1.1, §5.2; `test_phase145_p1_pausing_and_slot_reset.py` |
| ~~**A system pause-then-resume loses the chain when the flush finishes the run's last stage**~~ **Fixed 2026-10-18 (P1 follow-up).** `swap_model`, `hot_scope_reload` and the LLM mode switch pause with `system_pause` and resume with `system_resume`. `system_pause` is `_pause_group(resuming=True)`: when the flush finished the group's last stage, the run completes through `_finish_completed_run(continue_pipeline=True, park_next=True)`, so it continues as an uninterrupted last stage would (the chain with its budget, explicit-run, manifest-invalidation and force rules; the deepening and coverage re-triggers), except that the group the continuation starts is parked at its first stage (`_parked_starts` now follows `park_next`). None of that group's stages runs before the caller's change (the new LLM config, the rebuilt trace graph). `system_resume` resumes what the pause left paused, the parked run when the pause completed the run; since the review of the 3e5f6924 merge only the run that pause recorded (rows below). It resumed `pause_outcome`'s `paused_group` until then, on the reading that F-64 leaves no other group paused, which hydration breaks. A user's Pause is unchanged. Was (found in P1, 2026-10-18): `swap_model`, `hot_scope_reload` and the LLM mode switch (`api/routers/llm.py`) pause a group and resume it. If the paused stage was the group's last and its worker returns during the flush, `_pause_group` completes the run with nothing chained (right for a user's Pause outside a rebuild), so their `resume_paused` finds no paused run and the next group does not start until the next Run or auto trigger; inside a Rebuild All the next group is parked PAUSED instead (row below), and it waits for the user's Resume. Before P1 the stage was re-run on Resume and the chain followed. Candidate fix: those callers continue the pipeline when their pause settled the run COMPLETED (or resume `pause_outcome`'s `paused_group`), or `_pause_group` takes the caller's intent | REFERENCE §5.2, §6.1 PAUSING rows; `test_phase145_p1_pausing_and_slot_reset.py` (`test_model_swap_as_the_groups_last_stage_ends_continues_the_pipeline`, `test_hot_scope_reload_as_fast_syncs_last_stage_ends_rebuilds_the_trace_first`, `test_llm_mode_switch_as_fast_syncs_last_stage_ends_continues_the_pipeline`) |
| ~~**A Pause that settles a Rebuild All between groups orphans its barrier**~~ (found in the P1 review, 2026-10-18; introduced by P1) **Fixed the same day.** Pausing a forced Rebuild All while fast_sync's (or deep enrichment's) last stage returned completed that group with nothing chained, but the scope=`all` barrier clears only at finalize: it stayed up with no group running or paused. The panel kept the RebuildingRow and the rebuild bar with nothing running and no Resume button (Resume answered 409), and a later Run treated deep enrichment's old outputs as current. P1's test covered only finalize's last stage, where the barrier does clear, and the Op-5 harness scored the path a clean pass (a 200 counted as a pause; no paused window was checked). Now, when the barrier clears past the group (`_rebuild_continues_past`), the continuation starts the next group parked: PAUSED at its first stage with its pause marker and a journal row `paused` (`_parked_starts`, `_park_started_run`); Resume continues the rebuild and finalize clears the barrier. The harness notes a pause that left no group paused (`scheduled_pause_settled`), counts paused polls, flags a rebuild barrier with no group active (`rebuild_barrier_without_active_run`) and keeps such an iteration out of the Op-5 sample count | REFERENCE §6.1; `test_phase145_p1_pausing_and_slot_reset.py` (`test_rebuild_all_paused_as_fast_syncs_last_stage_ends_parks_deep_enrichment`); `TestPauseObservedP1Review` |
| ~~**A Cancel during the pause flush is overwritten by the pause**~~ **Fixed 2026-10-18 (P1 review; P1 follow-up).** A pause whose `STAGE_FLUSHED` is rejected (a cancel or a stage failure ended the run during the flush wait) clears the pause marker, journals nothing and returns False (the route answers 409). A Cancel accepted just after `STAGE_FLUSHED`, before the pause wrote its marker and journaled `run_paused`, overwrote it the same way; since the P1 follow-up those two writes happen under the lock `_cancel_group` transitions under, and only while the run is still PAUSED (and, since the review of the 3e5f6924 merge, still the registered run, row below), so either the cancel's writes follow them or the pause writes nothing and returns False. Was (found in P1, 2026-10-18; pre-existing): (PAUSING, `CANCEL`) → CANCELLING, and `_cancel_group` finishes CANCELLED, clears the pause marker and journals `run_cancelled`. `_pause_group`, still in its flush wait, then has `STAGE_FLUSHED` rejected but carries on: it writes the pause marker again and journals `run_paused` over `cancelled`, so a restart hydrates the cancelled run as paused (the marker, or the U23 journal backstop). Candidate fix: `_pause_group` returns once `STAGE_FLUSHED` is rejected | REFERENCE §5.2, §5.3; `test_phase145_p1_pausing_and_slot_reset.py` (`test_cancel_during_the_pause_flush_is_not_overwritten_by_the_pause`, `test_cancel_just_after_the_pause_lands_is_not_overwritten_by_the_pause`, `test_a_cancel_while_the_pause_records_itself_waits_for_the_record`) |
| ~~**A finalize parked by a Rebuild All pause is lost on restart**~~ (found in the second P1 review; the gap is older: a user Pause of finalize never survived a restart). `hydrate_paused_runs_from_disk` read only fast_sync and deep enrichment, and nothing read finalize's pause marker, so a restart after a Pause settled deep enrichment's last stage inside a Rebuild All left the scope=`all` barrier up with no group running or paused, the marker stale, the journal row `paused` and Resume answering 409. Finalize now hydrates on a recorded pause only (marker or U23 journal row), never on partial state, and not while an earlier group of the project hydrated | REFERENCE §6.6; `test_finalize_parked_by_a_rebuild_all_pause_survives_a_restart` |
| ~~**A start or park that another actor overtook dispatches stage 1 anyway**~~ (second P1 review). `_start_group` registers the run RUNNING and parks or dispatches it only after the journal row, run metadata and rules files; a pause or cancel in that window made PAUSE fail, and the park's fallback (and the plain start path) called `_advance_pipeline`, which checked no state: a worker ran under PAUSED (the P1 class) or after a cancel's F-84 revert, holding a scheduler slot no listener released. `_advance_pipeline` now dispatches only while RUNNING or QUEUED, and the overtaken start journals the other actor's outcome. **Not closed:** a pause that lands after that check but before `BuildOrchestrator.start` creates the slot's token signals no worker, and the worker then starts with an unpaused token (pre-existing; the window is the scheduler acquire and the stage-start bookkeeping) | REFERENCE §6.1; `test_a_park_overtaken_during_the_start_dispatches_nothing` |
| ~~**A rejected `ALL_STAGES_DONE` still ran the completion bookkeeping**~~ (second P1 review; pre-existing in P1). `_advance_pipeline` ignored the transition's result, and the pause settle checked PAUSING and no stage left without a lock, then did file I/O before completing: a cancel in that gap ended the run CANCELLED with its journal row `completed`, its metadata finalized, a scoped barrier cleared and, in a rebuild, the next group parked after the revert. The settle is one step now (`settle_pause`, which also waits briefly for a returned worker's listener), and `_advance_pipeline` completes only from RUNNING or QUEUED (`_finish_completed_run`) | REFERENCE §5.2, §6.1; `test_a_cancel_during_the_pause_settle_is_not_journaled_completed`, `test_the_pause_settle_waits_for_the_last_stages_completion` |
| ~~**A forced rebuild over a paused run left its pause behind**~~ (second P1 review; parking made it common). F-87b drops the run but left its pause marker and journal row `paused`, so a restart during the new rebuild's fast_sync hydrated both fast_sync and the stale group (F-64), and Resume on it would run the group over a half-rebuilt fast_sync. The drop now clears the marker and closes the row as cancelled | REFERENCE §5.4; `test_a_rebuild_over_a_parked_deep_leaves_no_pause_behind` |
| ~~**A pause in a concurrent epistemic tier ran the whole tier**~~ (second P1 review; pre-existing). With concurrency > 1 the cancel `break` closed the batch generator inside its `ThreadPoolExecutor`, whose `shutdown(wait=True)` ran every submitted batch and dropped the results, overrunning the 30 s flush window. The batch iterator now cancels queued batches and keeps the in-flight ones; a pause after the last tier finished no longer marks the stage paused | `test_phase145_p1_epistemic_batched_pause.py` |
| **`tests/test_pipeline_stage_endpoint.py::test_cancel_unknown_group_returns_400` fails on `main` (`4505e0b6`).** It expects 400 `INVALID_GROUP`, but `pipeline_cancel` treats any group outside the orchestrator set as a ProgressManager task type and answers 409 `NOT_RUNNING` when nothing was cancelled (`src/prep/api/routers/pipeline.py:1554–1566`). The test or the route's validation is stale | v2 Task 10 Step 1 baseline |
| **A stage that failed past its group's first stage reads as paused after a restart, not failed.** Hydration turns any partial fast_sync or deep_enrichment state with a resume index above 0 into a PAUSED run, not only a paused one (`recovery.py` `hydrate_paused_runs_from_disk`). F-67 renamed the failed stage's manifest when that stage started, so the resume detector stops on it and the hydrated run's current stage is the failed one. The hydrated run fills the group's slot, so `last_runs` serves nothing for the group (REFERENCE §6.6 rule 2) and the failed stage renders as the paused run's current stage with its cold state, never `error`. Reproduced on a scratch export (M1 final review): journal `{enrichment: completed, group_reasoning: failed}` with only the enrichment manifest on disk hydrates to `{phase: paused, current_stage: group_reasoning}` with `last_runs.deep_enrichment` null. Candidate fix: when hydrating, copy the group's latest journal `failed` verdict and error for the resume stage into the hydrated run's `stage_results` and `stage_errors` | REFERENCE §6.6; PROPOSAL v2 §2, R10 |
| **`run_single_stage` does not refuse while finalize is PAUSED (or active).** Its own guard checks only fast_sync and deep_enrichment (`orchestrator.py:1511–1520`), so it still runs the selfheal pre-flight or, with `force` (the Regenerate route's default, `src/prep/api/routers/pipeline.py:519`), adds the project to `_force_from_start_runs` (`:1532`) before `_start_group`'s cross-group guard (`:2534–2540`) refuses the start (409 `PIPELINE_GROUP_ACTIVE`). The refused forced call leaves the rebuild flag set; `_drop_leftover_rebuild_flag` keeps it while a group is paused (`:1205–1218`), so a later resume of that finalize run takes the rebuild paths (per-stage wipe `:3010–3026`, freshness bypass `:4796`), and a cancel of it takes the rebuild revert (F-84, `:3627–3629`) | REFERENCE §5.4 forced-rebuild rule (Regenerate is not covered by it) |
| ~~**The selected project's config never loaded in a production build**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** App passed the hydration controller's signal into `useProjectManager` before `useHydrationController` ran, and the controller aborts that signal during the switch render, so the self-hydrate effect read an aborted signal and dropped every `getProject` answer: `projectConfig` stayed `DEFAULT_CONFIG` for every project, the first selection included. StrictMode's dev double render re-read the ref after the swap and hid it; the daemon-served `/ui` and the Tauri app are production builds. Settings showed the default globs, trace and auto-run for every project, an edit saved `DEFAULT_CONFIG` plus the edit, and every Run click (`ensureTraceEnabled` read the placeholder's `trace.enabled=false`) marked the config dirty, so the autosave wrote `DEFAULT_CONFIG` over the project. Present since `6be624f8` (2026-04-02). The effect now owns its `AbortController`, and App passes no signal. The load also retries (2 s, then 4 s; before, one timeout left the selection unloaded for the visit) and, once every attempt failed, the project pages offer a Retry (`retryConfigLoad`) | REFERENCE §7.1 "Project switch"; `useProjectManagerConfig.test.tsx` (`loads the selected project's config, on the first selection and after a switch`, `App hands useProjectManager no hydration signal`, the retry tests), `projectPagesLoading.test.tsx` |
| ~~**A pending config edit followed the switch**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** App's autosave was keyed on `configDirty` and the selection, and `handleSaveConfig` wrote whatever config was loaded to whatever project was selected. A switch reset `projectConfig` to `DEFAULT_CONFIG` but left `configDirty` set until the next project's `getProject` landed, so an edit or a Run click followed by a switch inside the 500 ms debounce was lost when the next config loaded fast and saved `DEFAULT_CONFIG` (default globs, trace off, auto-run off) over the next project when it loaded slowly; the Settings project pages showed the placeholder as the next project's config, so an edit there saved the defaults plus the edit. Now `configLoadedFor` names the project whose server config is loaded; a pending edit is bound to its project (`pendingSaveRef`) and saved there, at once when leaving the project, never over the placeholder; edits are refused until the selection's config has loaded, the pages show a loading state meanwhile, and an edit made on an earlier selection's config is dropped (a Detect Stack answer after a switch put A's globs on screen as B's); a delete in flight holds its project's edit and saves it if the delete fails (`deletingRef`); a load waits for the project's own PUT in flight (`savesInFlightRef`), since a GET beside it could answer from before the edit; the debounce restarts on every edit (`configEditRev`), so a burst of edits saves once, after the last | REFERENCE §7.1 "Project switch"; `useProjectManagerConfig.test.tsx` (`useProjectManager — a pending autosave belongs to its project`), `saveConfigRefresh.test.tsx`, `projectPagesLoading.test.tsx` |
| ~~**The next project showed the previous project's deep-analysis schedule while its config loaded**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** On the switch render App's `projectConfig` is still the previous project's (`useProjectManager` resets it in its own effect), and since `00183d20` ran `useDeepAnalysis`'s reset ahead of its load, the load took the previous project's `deep_analysis_schedule` for the next one; once the placeholder arrived the global default stood in, which every schedule edit writes, so the last-edited project's schedule. The token-budget and Deep Analysis panels showed that mode, frequency, hour and budget under the next project, and an edit in that window saved those fields plus the edit to it. `useDeepAnalysis` now reads the schedule only from a config `configLoadedFor` names as the selected project's (a required option), the global only for a loaded config with no schedule, and refuses edits until then; App hands the Deep Analysis page a null schedule, and the page shows the loading state | REFERENCE §7.1 "Project switch"; `useDeepAnalysisAutosave.test.tsx`, `useProjectManagerConfig.test.tsx` (`the next project never shows the previous project's deep-analysis schedule`) |
| ~~**An in-flight flag read as set after returning to its project**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge; a P3 regression from `706c320e`).** `useStageRegenerate`'s `regenerating` and `useRoadmapSystem`'s `loadingSprint` are `useProjectBoundState` values set before an await and cleared afterwards with the setter bound to the project the run started on. A run that ended while another project was shown had that clear dropped like any late write, and nothing else reset the flag: back on the first project ConceptsPanel showed "Generating..." with its button disabled until a reload, `useAuditSystem`'s sync effect marked the audit running again (and the next audit there showed no running indicator), and Suggest Sprint stayed loading. The hook's third element, a reset, now puts the value back to initial while the entry is still that project's, and both `finally`s use it; the setter is unchanged | REFERENCE §7.1 "Project switch"; `useProjectBoundState.test.tsx`, `projectScopedHooks.test.tsx` (`P3 — an in-flight flag after returning to its project`) |
| ~~**Trace data leaked to the next project**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** `useTraceSystem`'s `traceStatus` and `traceCoverage` were plain `useState`. The SSE completion refreshes (fast_sync completed, structural finished, finalize completed, at +0/+1/+3 s from timeouts that are never cleared) and `fetchTraceCoverage` (1–45 s, the 8 s build poll's included) wrote project A's trace counts and coverage into B's panel after a switch, and since nothing refreshes an idle project, `GraphEnrichmentPipeline` then recorded A's stats for B. `crashedRuns` kept A's runs when both of B's status answers came back marked superseded, and `projectLoading` read A's false on the switch render, which drew the "Initialize Trace Graph" hero with its Build button (the first mount too). All four are held with `useProjectBoundState` now, `projectLoading` with an initial true | REFERENCE §7.1 "Project switch"; `projectScopedHooks.test.tsx` (`useTraceSystem — project switch`), `useTraceSystemRun.test.tsx` |
| ~~**A status body whose version moved while it was built emptied a slot**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** A `/pipeline/status` build that finished inside the request's 2 s wait was served as it came, even when `status_version` moved while it ran. The build takes its tag and S1 snapshot first and then reads files; if the next group STARTed in between (a dispatch, or a park by a system pause's settle inside the previous group's completion), the body showed that slot empty with no `snapshot_superseded` mark. The dashboard's run-order guard cannot see that an empty slot predates the run held there, so it applied the body over the slot SSE had filled: the running or parked group read idle and the hook fell back to the 10 s idle poll. The fallback compared with the version the request arrived with, so a transition during the wait left the same gap. `_cached_status` now compares every body it serves (its own build's, a joined build's and the fallback entry) with the version read as it is served | REFERENCE §7.1 "Stale bodies"; `test_pipeline_status_cache.py`, `test_phase145_p2_status_cache.py` (`test_a_body_read_before_the_next_group_started_says_it_is_superseded`) |
| ~~**The still-building stub wiped held data**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** With nothing cached for a project (its first poll since the daemon started) and the first build over the wait, `/pipeline/status` answered an unmarked stub: every group null, `any_running` true. A dashboard that held runs, journal last runs or zero-output flags applied it and lost them all until a poll answered in time; the reducer dropped a marked body only while it held a group run, and an idle dashboard after a restart holds only the other two. The stub is marked now, and `PIPELINE_SNAPSHOT` drops a marked body while the state holds any of the three (`holdsPipelineData`); a fresh mount still applies it | REFERENCE §7.1 "Stale bodies"; `test_phase145_p2_status_cache.py` (`test_the_still_building_stub_says_it_is_superseded`), `enrichmentReducer.staleSnapshot.test.ts` |
| ~~**The trace hydration applied superseded status bodies**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** `useTraceSystem`'s hydration read `/pipeline/status` for the fast_sync building flag and the crashed runs and applied whatever came back, a body marked `snapshot_superseded` included. On an idle project an old cached "fast_sync running" body set `traceStatus.building`, which nothing cleared (no SSE event comes for an idle project), so the 8 s `/trace/coverage` filesystem-scan poll ran indefinitely. A marked body now sets neither; the hydration asks once more after 2 s, under the same abort and unmount guards, and applies that answer only if it is unmarked | REFERENCE §7.1 "Stale bodies"; `useTraceSystemRun.test.tsx` (`useTraceSystem hydration — bodies the daemon marked superseded`) |
| ~~**A system resume resumed a hydrated group nobody had resumed**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** `system_resume` resumed `pause_outcome`'s `paused_group`, the project's first paused group, on the reasoning that no other group can be paused beside the one that ran (F-64). Hydration breaks that: after a restart over partial fast_sync and deep enrichment state, `hydrate_paused_runs_from_disk` brings both back PAUSED. The user resumes fast_sync; a system pause (`swap_model`, `hot_scope_reload`, the LLM mode switch) settles its last stage, whose worker never looks at the pause token; the continuation stops at the paused deep run (`_start_blocker`), so nothing is parked; and `system_resume` resumed the hydrated deep run, `swap_model` reporting `swapped=True`. A user who resumed and paused the run a system pause left (from another tab, during the mode switch's model unload) had that pause undone the same way. `_pause_group(resuming=True)` now records what it left paused per (project, group) (`_system_paused`): the run itself, written in its locked record block, or the run its continuation parked, written by `_park_started_run` in the hold that lands the park. `system_resume` resumes only that run, while it is still the registered PAUSED run of its group; any later pause of the run spends the record, and a later system pause of the group replaces it | REFERENCE §5.2; `test_phase145_p1_pausing_and_slot_reset.py` (`test_a_system_pause_resumes_no_hydrated_group_it_did_not_pause`, `test_a_system_resume_leaves_a_pause_the_user_made_since_alone`, `test_a_users_pause_of_the_run_a_system_pause_parked_is_the_users`, `test_a_system_resume_resumes_no_other_run_of_the_group`, `test_a_later_system_pause_of_the_group_replaces_the_record`), `test_pipeline_orchestrator.py` |
| ~~**The LLM mode switch resumed groups its pause had not taken**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** `mode_switch` listed each active group for the resume whether or not `system_pause` succeeded, and reported every listed group resumed whatever `system_resume` returned. A user's Pause in flight (the run PAUSING) during a Rebuild All refuses the switch's system pause, yet the group was listed; the user's pause then settled deep enrichment's last stage and parked finalize for the user's Resume, and the switch's resume loop resumed it, or at least reported a group resumed that nothing had resumed. A group is now listed only when `system_pause` returned True, and reported resumed only when `system_resume` did | REFERENCE §5.2; `test_phase145_p1_pausing_and_slot_reset.py` (`test_llm_mode_switch_resumes_nothing_its_refused_pause_did_not_pause`) |
| ~~**A pause or park recorded itself on a run a rebuild had dropped**~~ **Fixed 2026-10-28 (review of the 3e5f6924 merge).** `_pause_group`'s record block checked only `run.is_paused`. A forced rebuild drops a PAUSED run (F-87b, `_wipe_rebuild_caches`), and the F-84 revert every run of the project, a PAUSING one included, under the lock without moving it out of its state. A Rebuild All accepted between `STAGE_FLUSHED` and the record block (the scheduler release and `_resume_queued_pipeline` run there) dropped the run, its `_retire_dropped_run` cleared the marker and left the still-running journal row alone, and the pause then wrote the marker and journaled `run_paused` for the dropped run; after a revert the early U23 marker stayed as well, since the revert clears none. A restart hydrated the dropped run PAUSED, and a Resume would have run it over a half-rebuilt fast_sync or the reverted data. `_park_started_run` wrote its marker and `run_paused` after its lock hold, with no check. Now the record block also requires the registered run, under the lock the drop deletes under; a pause whose run was dropped closes the row cancelled only while the row reads running (`_close_unrecorded_pause_row`) and clears the group's marker unless a newer run of the group is PAUSING or PAUSED; a row that already reads `paused` stays so when the F-84 revert drops the run, and a restart can still hydrate it (open, below); the park records in the hold that lands it, on the registered run only, which also closes the window in which a cancel or a drop landed between the park and its record | REFERENCE §5.2, §5.4, §6.1; `test_phase145_p1_pausing_and_slot_reset.py` (`test_a_rebuild_that_drops_the_run_as_the_pause_lands_leaves_no_pause_behind`, `test_a_rebuild_revert_that_drops_the_run_during_the_pause_leaves_no_pause_behind`, `test_a_park_whose_run_was_dropped_during_the_start_records_nothing`) |
| ~~**A zombie-card cancel during a rebuild deadlocked the orchestrator**~~ **Fixed 2026-10-28 (found while fixing the review of the 3e5f6924 merge).** `_cancel_group` handles a Cancel for a group with no run while the project is mid-rebuild (the dashboard dismissing a zombie card) by reverting the rebuild. It called `_revert_rebuild_to_backup` while still holding `self._lock`, a plain `threading.Lock`, and the revert takes that lock to drop the project's runs whenever a backup source exists. The cancel never returned, and every later pipeline call, status reads included, hung on the lock. Present since the revert started dropping runs (2026-04-14). The run lookup and the `CANCEL` transition stay under the lock; the zombie case is handled after it is released | REFERENCE §5.3; `test_phase145_p1_pausing_and_slot_reset.py` (`test_cancelling_a_group_with_no_run_during_a_rebuild_reverts_without_deadlocking`) |
| **Two groups can hydrate PAUSED, and `resume_paused` does not check for it.** `hydrate_paused_runs_from_disk` brings back fast_sync and deep enrichment PAUSED whenever both have partial state on disk (only finalize waits for an earlier group, F-64), and `resume_paused` checks no other group, so a user's Resume of fast_sync runs it with deep enrichment PAUSED beside it; fast_sync's completion then stops at the paused deep run (`_start_blocker`). `system_resume` no longer resumes the other group (row above), but the user's Resume is unchanged | REFERENCE §5.2, §6.6 |
| **An `ALL_STAGES_DONE` settle of a run the F-84 revert dropped still runs the completion bookkeeping.** `_pause_group` checks that the run is still registered only on the PAUSED branch. When the flush finished the run's last stage and a cancel of another group (or of a zombie card) reverted the rebuild meanwhile (the revert drops the PAUSING run without moving it), `settle_pause` still completes the run and `_finish_completed_run` journals it completed and finalizes its run metadata over the reverted data; inside a Rebuild All, whose barrier the cancel leaves up, `_rebuild_continues_past` still reads the barrier as clearing past the group, so the continuation can park the next group (finalize, after deep enrichment) over the reverted data | REFERENCE §5.2, §6.1 |
| **The F-84 revert retires none of the runs it drops.** `_revert_rebuild_to_backup` deletes every run of the project under the lock and clears no pause marker and closes no journal row; `_cancel_group` retires only the cancelled group's own run, and a zombie-card Cancel has none, so the runs left unretired are other groups'. A run whose pause or park recorded itself before the revert keeps its marker and its `paused` row. A run paused and resumed earlier in the process keeps its row `paused` while it runs (`resume_paused` opens a row only for a run with none, and `stage_started` and `stage_completed` leave the status alone); when the revert drops it during a later pause's flush (a zombie-card Cancel during a Rebuild All, say), the pause clears the marker but leaves the row, since `_close_unrecorded_pause_row` closes only a row that reads running. On restart the marker, or the one the U23 backstop in `hydrate_paused_runs_from_disk` rebuilds from the `paused` row, can hydrate the dropped run PAUSED over the reverted data. Only F-87b's drop (`_retire_dropped_run`, which closes a paused row) closes the row in every ordering | REFERENCE §5.2, §5.3 |
| **`system_resume` checks its record under the lock, but `resume_paused` looks the run up again.** `system_resume` pops the record and checks, under `self._lock`, that the recorded run is still the registered PAUSED run of its group, then releases the lock and calls `resume_paused(project_id, run.group)`, which takes the group's registered run afresh: a new run registered and paused in between (the recorded one cancelled or dropped, and another parked) would be resumed in its place | REFERENCE §5.2 |
| **Project-config autosave leftovers.** A config load waits for its project's PUT in flight (`savesInFlightRef`) but not for a delete in flight (`deletingRef`). A second delete of a project whose first delete is still in flight resets the held edit to none (`handleDeleteProject`), so a failed delete then saves nothing. The deep-analysis schedule's own PUT when leaving a project (`persistSchedule`) is not tracked by the next load, so a quick return can load the project from before it. A Detect Stack answer that arrives after a switch is dropped (`handleProjectConfigChange` refuses an edit made on an earlier selection's config), not applied to the project it was asked for. For a project whose loaded config has no schedule, the global-schedule fetch merges the global over an edit made before it lands, and the autosave then saves that | REFERENCE §7.1 "Project switch" |
| **`useProjectBoundState` holds a single entry.** Start a run on A, switch to B and start B's run, then return to A while A's run is still going: the entry is B's, so A reads not running (`regenerating`, `loadingSprint` and the other bound flags), and neither run's reset writes A's value back | REFERENCE §7.1 "Project switch" |
| **`handleEnableTrace` still saves the whole config after its diff write.** It sends `{trace: {enabled: true}}` and then marks the config dirty (`setConfigDirty(true)`, `markConfigDirty`), which arms App's whole-config autosave: a second config PUT, of every field `saveConfig` sends (each config PUT drops the project's cached indexes). `ensureTraceEnabled`, the Run and Update path, stopped marking it dirty in this round | REFERENCE §7.1 "Project switch" |

---

## 10. Cross-references

- Phase 145: [`README.md`](README.md), [`SYNTHESIS_2026-06-18_did-the-state-machine-drift.md`](SYNTHESIS_2026-06-18_did-the-state-machine-drift.md), [`EVIDENCE_2026-10-06_code-reverification.md`](EVIDENCE_2026-10-06_code-reverification.md), [`REFERENCE_canonical-pipeline-behavior.md`](REFERENCE_canonical-pipeline-behavior.md), [`PROPOSAL_state-machine-re-centering-v2.md`](PROPOSAL_state-machine-re-centering-v2.md).
- Phase 148: `docs/Phase148_Global-LLM-Pause/README.md`, `PROPOSAL_global-orchestrator-state-machine.md`.
- Phase 150: `docs/Phase150_Dashboard-IA-Redesign/01_REORIENTATION_2026-09-08.md`, `TODO.md`.
- Automation authority: `docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md`.
