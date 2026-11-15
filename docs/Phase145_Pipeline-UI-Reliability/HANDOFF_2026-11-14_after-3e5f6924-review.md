# Handoff: Phase 145 after the review of the 3e5f6924 merge

Written 2026-11-14 for the next session that picks up the pipeline state-machine work. The work it hands off ended on 2026-10-29; nothing in this area has been committed since.

## Where things stand

Local `main` is at `a060b6a4`. It is 196 commits ahead of `origin/main` (`3596543a`), and none of the Phase 145 work since 2026-10-05 is pushed. Pushing is Eric's call: each push to main triggers website builds, and the deploy gating is not in place (see the memory notes on push and deploy gating). Do not push without an explicit "push" from him.

What landed between 2026-10-16 and 2026-10-29, all on local `main`:

* The single boundary rule `_continue_pipeline` and an honest Run button (M1.5), so the pipeline runs stages 1 to 15 without stopping at group boundaries. The F-87b forced-rebuild fix, the stale-daemon guard (`/health` reports `code.stale`), and finalize running once per changeset.
* M1: dashboard rows resolve from the state machine (S1) and the journal (S10) before cold state, plus the follow-ups P1 (no dispatch under PAUSING, stuck-slot marker), P2 (status cache keyed by `status_version`, stale bodies dropped), P3 (project-switch scoping) and the harness fixes H1 to H6.
* The merge of `3e5f6924` ("system pauses keep the chain; a late cancel beats the pause") as `09fadc9f`.
* Three review rounds on top of that merge, each finding checked by three refuting reviewers, then fixed with regression tests on branches that are merged and kept as refs: `fix/p145-review-{pause,status,flags,config}`, `fix/p145-integ-{back,dash}`, `docs/p145-review-fixes`.

The review found several bugs that were older than the merge. They are fixed on `main`:

* Production dashboard builds (the daemon-served `/ui` and the Tauri app) never loaded a project's config, since 6be624f8 (2026-04-02). Settings showed defaults, and an edit or a Run click could save default globs and auto-run off over the project. React StrictMode hid this in dev.
* A cancel for a group with no run during a rebuild deadlocked the orchestrator lock (since 2026-04-14). Fixing it exposed F-84 reverts that ran when they should not, because the rebuild flag outlived its forced work. Both are fixed: the no-run revert runs only for a runless rebuild, maintenance cancels never revert, and the flag is dropped when the forced work ends.
* The auto-run toggle's stale closure let the next settings save revert it (since 50e4a85c).
* Cross-project leaks after a switch (trace stats, file tree, Knowledge Scope paths), stale status bodies, and in-progress flags stuck after returning to a project.

Verification at the end of that work:

* Python suite on `961c096a`: the baseline's 56 failures (listed in the appendix) and no new ones. Intermittent flakes seen once each: `test_dashboard_e2e_flow.py::test_dashboard_trust_loop`, `test_phase145_p2_status_cache.py::test_a_fallback_body_from_before_a_transition_says_it_is_superseded`, `test_disabled_stages.py::TestDisabledStages::test_unknown_stage_name_ignored_with_warning`, `test_soft_hold_primitive.py::test_exclusive_sets_holds_on_other_active_projects`.
* Dashboard vitest 242 passed, packages/ui vitest 563 passed, both `tsc --noEmit` clean.
* Live UAT on PowerMateReborn, 8/8 pass with I1 to I15 clean and every Op-5 pause and resume fired: [`SCORECARD_uat_review-fixes_2026-10-29.md`](SCORECARD_uat_review-fixes_2026-10-29.md) and its `_op5` companion. The run logged five one-poll I3/I13 hits at group handoffs, below the two-poll failure rule; they are a watch item in ROADMAP §9. The harness drives the StrictMode dev build, so the production config-load fix rests on its unit tests.

## Read these first

* [`REFERENCE_canonical-pipeline-behavior.md`](REFERENCE_canonical-pipeline-behavior.md): the contract. Which store owns which question, what each action does (§5), what each event does (§6), what the dashboard shows (§7). The changelog at the top lists every change with its tests.
* [`ROADMAP_state-ownership_2026-10-06.md`](ROADMAP_state-ownership_2026-10-06.md): milestones (§4), recommended order (§6), decisions waiting on Eric (§7), and the parking lot of known open defects (§9).
* The two 2026-10-29 scorecards above, and [`SCORECARD_uat_followups_2026-10-19.md`](SCORECARD_uat_followups_2026-10-19.md) for the previous baseline.

## What to do next

**2026-11-15 implementation update:** M3c Gate 1 is implemented in the build boundary, hold-aware scheduler acquisition, pause-marker hydration, worker hold-result conversions and same-stage retry preservation. Gate 2 automatic retry remains deferred. M3a has bounded terminal-failure and barrier-ownership fixes; early-registration setup continuation, attempt-scoped rollback and Stop outcome reporting remain deferred. Drain timeout cancellation now uses `cancel_live_runs(..., revert=False)`, U22 restores only rebuild barriers, and solo Regenerate cancel no longer takes the group rebuild rollback. Focused verification includes 183 M3a/P1/orchestrator tests and the hold/pause suite; no live daemon run has been performed.

Decisions for Eric (ROADMAP §7). **DEC-8 decided 2026-11-14:** explicit Stop after a failed Rebuild All rolls back only files owned by that attempt, never automatically on a stage failure, and never by blindly overlaying the whole index. Preserve/report externally changed or uncertain files; require the actual pre-rebuild checkpoint and explicit Stop confirmation. DEC-1, DEC-2, DEC-3, DEC-4 and DEC-6 are also still open; DEC-5 and DEC-7 were acted on (M1 and M1.5 shipped). DEC-4 is a one-line change to `CLAUDE.md` (list REFERENCE as a must-update file for pipeline state changes) and is not done.

Milestones, in the roadmap's order (§6):

1. M3c: a soft-hold must never hard-fail a run (convert `HoldPausedError` at the `BuildOrchestrator` boundary into pause semantics). Needs a proposal. It is a prerequisite for M4.
2. M3a: barrier safety (clear on every failure path, acquire after registration, surface launch errors). Merge Thread B of `PROPOSAL_threads-B-and-C-v2` with A1/A4/A5 of the rebuild pre-registration hang proposal into one proposal.
3. M4: revise Phase 148 S0 to v2 before external review (drop its §3, handle QUEUED runs in `pause_all()`, depend on M3c).
4. M2: every `stage_results` write goes through the state machine (`STAGE_SKIPPED` event, `mark_prior_stages_completed`, delete RECOVERING per DEC-6). Needs a proposal.

Phase 145's standing rule is "document, don't fix" for UAT campaigns: product fixes need a scrutinized proposal and Eric's go-ahead. The fixes above were made on his explicit requests in the session. Ask before starting product changes.

Smaller open defects in ROADMAP §9 with clear fixes, good candidates once Eric agrees:

* The drain-timeout watchdog calls `strong_self.cancel(pid)`, but `PipelineOrchestrator` has no `cancel` method, so every drain-timeout cancel raises and is logged instead of cancelling.
* F-87c's `pre_rebuild_*` checkpoint is never written: `create_checkpoint` rejects the stage name `pre_rebuild`, so the F-84 revert falls back to `_golden`, `run-*` or the branch snapshot.
* Cancelling a forced Regenerate takes the project-wide F-84 revert and overlays the newest backup on the whole index.
* U22 re-marks the rebuild flag at startup for any barrier scope and reason, and the main-path revert is not gated on a rebuild barrier.
* The four failing `tests/test_pipeline_journal.py` tests and `test_pipeline_stage_endpoint.py::test_cancel_unknown_group_returns_400` need triage (stale test or stale route).

The rest of §9 (two groups hydrating PAUSED, the `ALL_STAGES_DONE` settle of a dropped run, the narrow config-autosave races, `useProjectBoundState`'s single entry, the A to B to A hydration debounce, Tauri attaching to an older daemon) is documented with candidate fixes.

Housekeeping, when convenient: the side-session worktrees `.claude/worktrees/confident-neumann-178f4b` and `.claude/worktrees/wonderful-pascal-4f653d` are fully merged into `main` and can go once those sessions are archived. The `fix/p145-*` and `docs/p145-review-fixes` branch refs were kept on purpose.

## Operating notes

Daemon. There is no hot reload; restart after every backend change before any live check. The watchdog respawns it: `PROJECT_ROOT=/Volumes/4TB-BAD/HumanAI/CoDRAG DAEMON_PORT=8400 nohup scripts/daemon_watchdog.sh >/dev/null 2>&1 &`. Pass `PROJECT_ROOT` explicitly: the script's default points at `/Volumes/4TB-BAD/HumanAI/Prep`, which does not exist. Logs go to `/tmp/prep_daemon_logs/` (a reboot clears them). To restart, `kill -9` the pid listening on :8400 and let the watchdog respawn it. Before any restart, check `GET /system/pipeline-queue`: never restart over a paused group, and do not restart over another session's active run. On 2026-11-14 at 15:54 local, Applifier's deep_enrichment was running. `GET /health` reports `code.stale` when the daemon predates the code on disk.

Dashboards. :5274 belongs to another session (`.claude/launch.json` entry `sourceprep-dashboard`); leave it alone. For UAT, start the `dashboard-uat` launch entry (vite on :5276) with `preview_start`, then confirm it serves current code, for example `curl -s localhost:5276/src/hooks/useProjectManager.ts | grep -c configLoadedFor`. Long-running vite servers have served stale modules before. `.claude/launch.json` has uncommitted entries from several sessions; add to it, do not rewrite it.

UAT, using PowerMateReborn (`6955793f-d824-4e1c-8cb6-417a08bd6669`) only. Never target SourcePrep itself. Follow the `uat-orchestrator` skill's pre-flight first.

```bash
.venv/bin/python -m tools.phase145_uat.run_session --project-id 6955793f-d824-4e1c-8cb6-417a08bd6669 --iterations 1 --operations Op-1,Op-2,Op-3,Op-4,Op-5 --dashboard-url http://localhost:5276 --per-iter-timeout 1200 --output docs/Phase145_Pipeline-UI-Reliability/SCORECARD_uat_<context>_<date>.md
```

```bash
.venv/bin/python -m tools.phase145_uat.run_session --project-id 6955793f-d824-4e1c-8cb6-417a08bd6669 --iterations 3 --operations Op-5 --dashboard-url http://localhost:5276 --per-iter-timeout 1200 --output docs/Phase145_Pipeline-UI-Reliability/SCORECARD_uat_<context>_<date>_op5.md
```

An Op-5 iteration counts as pause coverage only if it observed a paused window (the scorecard notes say so otherwise); `scheduled_pause_fired` then `scheduled_resume_fired` in the run's `events.jsonl` confirms the pause and resume happened.

Workflows and worktrees. The Workflow tool's `isolation: 'worktree'` cuts its worktrees from `origin/main` (`3596543a`), not from local HEAD, so isolated agents see code three weeks old. For implementers, create the worktree yourself from local HEAD (`git worktree add -b <branch> .claude/worktrees/<name> <sha>`) and give the agent its absolute path. A fresh worktree has no `node_modules`; symlink all three from the main checkout (repo root, `src/prep/dashboard`, `packages/ui`). Python tests in a worktree must run as `PYTHONPATH="$PWD/src:$PWD" /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest ...`, because the venv's editable install points at the main checkout.

Git. Never `git stash` in any form: the stash is shared across worktrees and holds Eric's long-lived WIP. Never amend on `main`; other sessions commit to it concurrently (`edba6dbd` landed in the middle of this work). Commit locally per logical unit, with a subject and body only and no co-author or "generated with" lines.

Tests. Use `.venv/bin/pytest`. Compare the full suite against the appendix by test id, not by count, and rerun any new failure alone before calling it a regression.

Review evidence. The review and fix workflows' full results (findings, refuter verdicts, fix reports, suite outputs) are in `/Users/ericbintner/.claude/projects/-Volumes-4TB-BAD-HumanAI-CoDRAG/4de8def1-3da8-4c3b-bba1-d2a737321c2c/durable/`: `review_findings_wf_a9d1f0fd.json`, `integ_wf_e878fd63.json`, `fix_wf_67d31e18.json`, `fix2_wf_46f5df1c.json`, `fix3_wf_d15a5390.json`, and the suite result files.

## Appendix: baseline test failures

These 56 tests failed at `09d9e4cc`, before the review fixes, and still fail on `main`. None is in the pause, cancel, status or dashboard code the review touched, except the two pipeline items listed under next steps. Counts by file:

* `tests/test_phase145_run_session.py` (6), `tests/test_mcp_server.py` (6)
* `tests/test_primer.py` (4), `tests/test_pipeline_journal.py` (4), `tests/test_llm_client_request_gate.py` (4)
* `tests/test_llm_task_resolver.py` (3)
* `tests/test_temporal_validity.py`, `tests/test_scheduler_request_gate.py`, `tests/test_pipeline_scheduler.py`, `tests/test_pipeline_budget.py`, `tests/test_phase128_phase61b_respects_marker.py`, `tests/test_feature_gate.py`, `tests/test_concept_seeder_swarm.py` (2 each)
* One each in `tests/test_swarm_stress.py` (live cloud), `tests/test_scheduler_soft_cap_clamp.py`, `tests/test_scheduler_saturation_hint.py`, `tests/test_recovery_manager.py`, `tests/test_pipeline_stage_endpoint.py`, `tests/test_phase128_phase61b_journal_authority.py`, `tests/test_mcp_direct_smoke.py`, `tests/test_manifest_store.py`, `tests/test_index_recovery.py`, `tests/test_batch_profiles_no_plan_tier.py`, `tests/test_augmenter.py`, `tests/test_atomic_build.py`, `tests/test_api_envelope.py`, `tests/test_agent_prep_data.py`, `tests/test_agent_core.py`

To get the exact ids, run the suite on `main` with `-rfE` and diff the `FAILED` lines against a run on your branch.
