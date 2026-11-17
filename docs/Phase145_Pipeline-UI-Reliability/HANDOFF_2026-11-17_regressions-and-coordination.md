# Handoff: regressions in the 2026-11-15 work, and who touches what

Written 2026-11-17 for Eric and for the agent working on the pipeline state machine in the main checkout. Read this before committing or pushing anything in Phase 145.

## Read this first

* **Update, later on 2026-11-17: Eric handed the held work to this session.** The M2 double advance (`d92f2e91`), the write-guard ordering bug (`eb5580fb`) and the rest of M2 (`b1854535`, `ad34996c`) are on local `main`; the full suite is 52 failed, none new against the 53-failure baseline. The push blocker is gone; push only on Eric's word.
* **DEC-8 moved out of the main checkout.** The draft is committed as found on branch `feat/p145-dec8-rollback` (`132ebd1d`) and continued on `feat/p145-dec8-rollback-r2`, where its four review findings and eleven more defects are fixed. An independent review of that work found five more important defects (no exit when a rollback cannot complete, manifests restored over cleared stores, no fence during restore, leftover attempts blocking barriers, non-atomic copy); they were fixed in two more rounds, and the final review's verdict was ready to merge with minor follow-ups. **DEC-8 is merged to local `main` (`7de832a8`)**; contract in REFERENCE §5.3a, follow-ups in the roadmap's §9. Not live-verified.
* ~~**Do not push local `main` yet.**~~ (Resolved above.) `7198b96e` (M2, local only) had a bug that silently skipped a stage.
* **The live daemon on :8400 carries a production regression.** Since `8d67ff94` (2026-11-15, already on `origin/main`), every swarm coordinator and synthesis call fails with `NameError` and silently falls back. The fix is `c3f74e66`, merged to local `main` the same day after a full-suite run (17 fixed, none newly failing); the daemon needs a restart on that code to pick it up.
* **The live daemon still runs the DEC-8 draft until it restarts.** (It is no longer in the main checkout; a restart loads `main` without DEC-8.) The daemon started 2026-11-17 08:33, after `rebuild_attempt.py`, `orchestrator.py` and `recovery.py` were last written, and `/health` reports only the cloud-retry files as changed since. Its four review findings ([repair plan](../handoffs/2026-11-16-phase145-review-and-repair-plan.md)) are unfixed, so do not confirm a Stop rollback on a real project.

## How the regressions were found

The full Python suite on a clean export of `24e7bac9` showed 74 failures against the 56 recorded at `961c096a` ([handoff of 2026-11-14](HANDOFF_2026-11-14_after-3e5f6924-review.md), appendix). Each suspect was rerun in clean `git archive` exports of every first-parent commit since `46ad74e9`, in the same environment.

| Introduced by | Tests | Cause | Status |
|---|---|---|---|
| `8d67ff94` | 9 in `test_swarm_orchestrator.py`, `test_swarm_orchestrator_timeout.py`, `test_swarm_stress.py::TestZombieSessionCleanup` | `swarm_orchestrator.py` calls `hold_paused_for_llm` and `raise_hold_paused_for_llm` without importing them (the only two new F821 findings repo-wide) | **Fixed** in `2fcdecb7` |
| `8d67ff94` | 6 in `test_llm_direct_sites_hold_guarded.py` | F2 catalog line anchors went stale (+8 in `atlas/generator.py`, +3 in `concept_seeder.py`); the sites are still hold-guarded | **Fixed** in `2fcdecb7` (re-anchored one to one by the test's own detector) |
| `8d67ff94` | `test_phase135_injection_nameerror_fixed.py::test_deepening_worker_no_nameerror` | Test mocked `convergence=True`; the worker now reads `.get("paused")`. Production always sets a dict | **Fixed** in `2fcdecb7` (realistic mock) |
| `8d67ff94` | `test_phase145_m1_rebuild_wipe_marker.py::test_rebuild_stopped_before_finalize_hides_the_pre_wipe_finalize_run` | Test assumed the barrier clears after a failed forced rebuild; since M3a it stays until Stop or Clear | **Fixed** in `2fcdecb7` (asserts the barrier, clears it, then checks the wipe marker). M3a's owner should confirm the retained barrier is intended |
| `7198b96e` | `test_disabled_stages.py::TestDisabledStages::test_disabled_stage_is_skipped_not_dispatched` (fails 3 of 3) | `_skip_stage_disabled_by_config` now calls `run.mark_stage_skipped(stage.value, advance=True)` but kept the old `run.current_stage_index += 1` below it, so the index advances twice and the next stage never runs (with `concepts` disabled, `audit` is skipped) | **Open — held for the owner of `orchestrator.py`** |

The remaining failures fail identically at `46ad74e9` in the same environment: walker parity ×3, `test_swarm_stress.py::TestLiveCloud`, `test_soft_hold_primitive.py::test_exclusive_sets_holds_on_other_active_projects` and the baseline list.

## The held fix (applied 2026-11-17, `d92f2e91`)

In `src/prep/services/pipeline/orchestrator.py`, `_skip_stage_disabled_by_config`, delete the line `run.current_stage_index += 1` that follows `self._update_run_metadata_for_skip(run, stage, reason)`. `mark_stage_skipped(..., advance=True)` already advances. The freshness-skip path was converted correctly in the same commit. Then run:

```bash
.venv/bin/pytest tests/test_disabled_stages.py tests/test_freshness_skip_metadata.py tests/test_pipeline_orchestrator.py -q
```

It was not applied by the 2026-11-17 session because `orchestrator.py` has uncommitted edits from another agent in the main checkout, and a path-limited commit of that file would have taken them too.

## Who touches what

Uncommitted work in the main checkout on 2026-11-17, by an agent whose sessions are not visible to the desktop app's session list:

* DEC-8 rollback draft (2026-11-15 23:30 to 2026-11-17 00:51): `rebuild_attempt.py`, `RebuildRollbackConfirmation.tsx`, `orchestrator.py`, `recovery.py`, `state_machine.py`, `pipeline_checkpoint.py`, `cancellation.py`, `GraphEnrichmentPipeline.tsx`, related tests.
* Cloud retry and BYOK concurrency (2026-11-17 09:59 to 10:11): `cloud_retry.py`, `llm_client.py`, `scheduler.py`, `discovery/*`, `system.py`, `workers/__init__.py`, `concurrency_limits.json`, related tests.

The 2026-11-17 session did not edit, commit, branch or restore any of these files. Work it held because it needs those files:

* the M2 double-advance fix (above);
* the rest of M2: deleting RECOVERING (DEC-6, now decided), the active-vocabulary rename, the dead `atlasRunning` wiring;
* the write-guard ordering bug (ROADMAP §9: `STAGE_COMPLETED` still fires before `_write_guard_check`, so the failure lands on the next stage);
* the DEC-8 repair (Phases 1 to 3 of the repair plan);
* the rest of M3a and M3c Gate 2.

Whoever owns the main checkout's pipeline edits should take these, or commit their work so the files are free.

**Resolved 2026-11-17:** Eric gave these items to this session. Done: the double advance, the write guard (with the post-structural 0-nodes check, which had the same bug), and all of M2. DEC-8 is on `feat/p145-dec8-rollback-r2`. M3a's early registration and M3c Gate 2 stay design-gated by their own proposals ("a separate implementation review" first) and were not started. The cloud-retry and BYOK edits were not part of the hand-over and are still uncommitted in the main checkout.

## Before pushing

1. ~~Merge `fix/p145-nov15-regressions` into `main`.~~ Done 2026-11-17 (`c3f74e66`). M3d followed (`8c6dcd33`).
2. ~~Apply the held one-line fix and run the tests above.~~ Done (`d92f2e91`).
3. ~~Run the full suite and compare by test id with the baseline.~~ Done: 52 failed, none new.
4. Push only on Eric's word.
