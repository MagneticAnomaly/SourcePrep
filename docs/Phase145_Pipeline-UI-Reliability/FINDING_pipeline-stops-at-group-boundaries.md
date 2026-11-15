# Phase 145 Finding: the pipeline stops after stage 5 and stage 10

**Status:** Fixed 2026-10-16. The daemon was restarted (pid 9413) and §5.1–5.3 shipped (see §8). §5.4, the stale-daemon guard, shipped 2026-10-17 (§10).
**Found:** 2026-10-16, reported by Eric. Observed on Applifier (`7cdea5e4`) on 2026-10-15 and on Halbert (`aaa78a44`) on 2026-10-04.
**Severity:** High. Every project stops at a group boundary, and once stopped at stage 10 the Run button cannot finish stages 11–15.

---

## 1. Symptom

Since the per-group Auto pills were removed (auto-run single authority, 2026-09-16), a run stops at the end of stage 5 and at the end of stage 10 instead of running 1→15. Afterwards there is no ordinary way to continue. The Deep Enrichment and Finalize headers now show only a Resume button (when paused). The only start controls left are the Run button in the Fast Sync header and the Danger Zone rebuilds.

## 2. Root cause 1: the running daemon predates the chain fix

The fix that makes the chains unconditional, `3596543a` ("chain fast→deep→finalize unconditionally on group completion"), was committed on **2026-10-05 11:45**. The daemon on :8400 (pid 82838, run by `scripts/daemon_watchdog.sh`) was started on **2026-10-04 12:43** and has not been restarted since. `prep serve` has no hot reload, so the daemon is still running the old code.

In the old code, the 5→6 and 10→11 chains fire only for `run_all()` or when `is_auto_run_enabled()` is true. **All 23 registered projects have `auto_rebuild.enabled = false`.** Before 2026-09-16 the per-group Auto pills were a second way to turn the chains on. Removing them left `/pipeline/all` as the only path that chains.

Evidence from the live daemon log (`/tmp/prep_daemon_logs/daemon_20261004_164313.log`, Applifier, 2026-10-15):

```
17:11  POST /projects/7cdea5e4…/pipeline/fast            ← "Update" pill (434 untraced files)
17:15  Pipeline 7cdea5e4…/fast_sync completed in 256.0s
       Auto-chain check for 7cdea5e4…: _is_deep_enrichment_auto=False
       NOT chaining deep enrichment for 7cdea5e4… (reason=none)
18:09  POST /projects/7cdea5e4…/pipeline/deep            ← Danger Zone "Rebuild enrichment" (force_from_start)
18:58  Pipeline 7cdea5e4…/deep_enrichment completed in 2895.8s
       (no finalize chain attempted)
09:39  POST /projects/7cdea5e4…/pipeline/stages/atlas/run?force=true   ← solo stage regenerate
```

Both `Auto-chain check …` log lines exist only in the pre-fix code; `3596543a` removed them. That proves the daemon is running pre-fix code. In this daemon session `/pipeline/all` was never called. The journal shows the same pattern: Halbert's fast_sync completed at 2026-10-04 23:34 and no deep run followed.

Current state on Applifier: finalize never ran after the Oct 15 deep run. Concepts show 0, antibodies 0, and audit was built with the previous model (`drift`).

## 3. Root cause 2: two paths still stop the pipeline after a restart

These are in current `main` code. Both reproduce in scratch tests that assert 1→15 continuity (both fail today).

**Gap A: the 5→6 chain never falls through to finalize.** In the fast_sync completion handler (`orchestrator.py` `_advance_pipeline`, the `run.group == "fast_sync"` branch), the chain calls `run_deep_enrichment()`. If deep is already current and the preceding fast_sync was not incremental, it returns False ("nothing to do") before `_chain_finalize` is set, and nothing tries finalize. A stale finalize stays stale.

**Gap B: Run cannot finish stages 11–15 (roadmap M1.5, evidence E27/E28).** `run_all()` returns `run_deep_enrichment(...)` when fast is current and never calls `run_finalize()`. After a stop at 10, fast and deep are both current, so Run returns False. `/pipeline/all` then answers `409 PIPELINE_ALREADY_RUNNING` even though nothing is running. This is the "not possible to start it again" symptom. A restart does not fix it: Applifier's stale finalize cannot be finished from Run today.

## 4. Why this keeps recurring

There are three bespoke ways to cross a boundary: the fast completion handler, the deep completion handler, and `run_all`'s Phase 61B direct call. Each is coordinated through side-channel dicts (`_chain_deep`, `_chain_finalize`) with its own up-to-date and refusal handling. A fix to one path (for example `3596543a`) leaves the others with different behavior. Nothing in the dashboard shows that the daemon is running old code, which is how an 11-day-old process went unnoticed.

## 5. Recommended fix (simplify, keep groups for the Danger Zone)

1. **One continuation rule.** Add a single `_continue_pipeline(project_id, after_group, reason)` helper that tries each remaining group in order. When a group no-ops because it is up to date, the helper moves on to the next one. It stops only on a real refusal: active or paused run, locked project, locality gate, exhausted budget, or failure. Both completion handlers and `run_all` call it. `_chain_deep` and `_chain_finalize` go away; the explicit-run budget bypass becomes the `reason` argument.
2. **Honest `/pipeline/all` result.** Return started / up to date / already running / refused (with reason) as distinct outcomes, so the UI can say "Everything is up to date" instead of "already running". This covers M1.5.
3. **One start path in the UI.** The "Update" pill calls `/pipeline/all`, the same as Run. `/pipeline/fast` and `/pipeline/deep` remain only for the Danger Zone's force-from-start rebuilds, which is the one place groups matter to the user.
4. **Stale-daemon guard (dev and dogfooding).** Record the git SHA at daemon start, report it in `/health`, and have the dashboard warn when it differs from the checkout's HEAD.

Tests: promote the two scratch reproductions (`run_all` reaches finalize when 1–10 are current; the fast chain falls through to finalize when deep no-ops) into `tests/test_pipeline_orchestrator.py`. Add one `/pipeline/all` envelope test per outcome.

## 6. Immediate action

Restart the daemon so `3596543a` takes effect: SIGKILL pid 82838, and the watchdog respawns it. SIGKILL is required while mcp-remote SSE clients are attached. After the restart, 5→6 and 10→11 chain for every project. Gaps A and B remain until §5 lands. Until then, finishing a stale finalize (Applifier now) needs the Danger Zone finalize rebuild.

## 7. Relation to the state-ownership roadmap

§5.1–5.2 are M1.5 plus its chain-handler twin (Gap A). They are independent of M1, the dashboard re-sourcing, and can ship first, as DEC-7 already recommends. This finding does not change M1's scope.

## 8. What shipped (2026-10-16)

- **Daemon restarted** at 11:58 by SIGKILL of pid 82838; the watchdog respawned it as pid 9413 on current code.
- **`PipelineOrchestrator._continue_pipeline`** is the one rule for crossing a group boundary. It checks `_start_blocker` before each group (active or paused run, archived project) so no starter's selfheal pre-flight runs against files another run owns. It passes over groups with nothing to do, and stops on a locality refusal, carrying the reason. Both completion handlers and `start_pipeline` use it.
- **`run_all` → `start_pipeline`** returns a `PipelineStart(outcome, group, detail)`; `run_all` is kept as a bool wrapper. `_chain_deep` and `_chain_finalize` are gone. The one remaining flag, `_explicit_runs`, only exempts an explicit Run from the Phase 26 budget throttle.
- **`/pipeline/all` and `/pipeline/rebuild`** now map outcomes to: 200 with `first_group`; 409 `PIPELINE_ALREADY_RUNNING` / `PIPELINE_PAUSED` / `PIPELINE_UP_TO_DATE`; 403 `MODEL_LOCALITY_BLOCKED` / `PROJECT_LOCKED`.
- **Dashboard:** the Update pill (`handleTraceAll` / `handleRetraceStale`) calls `/pipeline/all`. Run also enables trace in project config, as the pill did. An up-to-date answer shows as info, not a warning.
- **Tests:** `TestPipelineContinuation` (6) in `tests/test_pipeline_orchestrator.py`, `tests/test_phase145_m15_run_all.py` (6), and `src/prep/dashboard/src/hooks/__tests__/useTraceSystemRun.test.tsx` (2). The orchestrator and UI tests were seen failing on the pre-fix code.

Not changed: `/pipeline/rebuild` still leaves its reset barrier in place when the start is refused. Clearing it there could remove a barrier owned by a rebuild that is already running, so it needs its own fix (Threads B/C).

**Live verification (smoke-test, daemon pid 99570):** Run with stages 1–5 current reported `first_group: deep_enrichment`, then logged `Pipeline continues with finalize (reason=deep_completed)`. A forced Fast Sync, with auto-run off, chained `Pipeline continues with deep_enrichment (reason=chain)` → deep → finalize, completing all 15 stages.

**New defect found during verification (pre-existing, fixed the same day):** `run_fast_sync(force_from_start=True)` calls `_wipe_rebuild_caches`. Its F-87b block (`orchestrator.py`, "Drop deep_enrichment + finalize runs from a prior paused/cancelled state") deleted **every** other-group run for the project, including an *active* one. It also cleared the BuildOrchestrator slots and the concept and antibody stores. All of this happened before `_start_group`'s cross-group guard ran, so a Danger Zone "Rebuild sync" issued while finalize ran orphaned the finalize and ran alongside it. Observed live: finalize `run-3f93cfda0a45` was left `running` in the journal at `concepts` (hand-marked `cancelled` afterwards). `run_deep_enrichment(force_from_start=True)` had the same hole for a running finalize or solo finalize stage.

The fix:

- **`PipelineOrchestrator.rebuild_blocker(project_id, group)`** says why a forced rebuild cannot start. It reuses `_start_blocker`, so an active run of any group blocks it, solo finalize stages included. Active means queued, running, pausing, cancelling or recovering. The force paths of `run_fast_sync` and `run_deep_enrichment` call it first, before the force flag is set and before the wipe, the store clears or the slot clear. A refused rebuild therefore leaves the live run as it was, and does not mark it as a rebuild. That mark would have made a later cancel revert it to backup.
- **PAUSED, decided:** a forced rebuild drops a paused run of a group it will redo, which is what F-87b was for. A rebuild runs on to stage 15, so a paused deep, finalize or solo-stage card is stale, not a claim on the files. The exception is a paused `fast_sync`, which still blocks every forced rebuild. `_start_group` will not replace it, and a Deep rebuild does not redo stages 1–5 (F-64). It used to refuse only *after* the wipe and report "up to date"; now it refuses first, as 409 `PIPELINE_PAUSED` ("cancel it to start over"). A hydration snapshot of fast_sync (Phase 118 G3) still does not block a Deep rebuild.
- **F-87b** now skips active runs too. A run that starts between the check and the wipe keeps its state machine, so `_start_group`'s guard still sees it.
- **`/pipeline/fast` and `/pipeline/deep`** check `rebuild_blocker` before writing their barrier. They answer 409 `PIPELINE_ALREADY_RUNNING` naming the group (e.g. "Finalize is already running for this project.") or 409 `PIPELINE_PAUSED`, and leave the barrier untouched. Before, a refused forced start overwrote the running rebuild's barrier scope and then cleared it. If the orchestrator refuses because a run started after that check, the route reports it the same way and does not clear the barrier.
- **Tests:** `TestForcedRebuildOverLiveRun` in `tests/test_pipeline_orchestrator.py` and three router tests in `tests/api/routers/test_pipeline_scoped_rebuild.py`. The router tests use a real orchestrator with a running finalize. They were seen failing on the pre-fix code; the F-87b filter test was seen failing with the filter removed.

## 9. Follow-up (2026-10-17): the rebuild fixes land on main, and Rebuild all joins them

- **On main:** the side-session fixes were cherry-picked as `e01953a5` (forced rebuild refuses over a live run) and `4866c0bf` (a watcher save during a rebuild keeps its flag).
- **Rebuild all (`/pipeline/rebuild`) now follows the same rule.** It wrote its barrier before checking anything. `start_pipeline` (`357f9123`) also refused a paused deep or finalize run, although F-87b drops those on the other two rebuild paths. Now `_continue_pipeline` applies `rebuild_blocker` on a forced continuation and `_start_blocker` otherwise. The route checks `rebuild_blocker` before writing its barrier, and clears the barrier it wrote when the start is refused and nothing live owns it.
- **Live check (smoke-test, daemon pid 11378):** with a forced Deep rebuild running, `POST /pipeline/fast {"force_from_start": true}` and `POST /pipeline/rebuild` both answered 409 `PIPELINE_ALREADY_RUNNING` ("Deep Enrichment is already running for this project."). The `.reset_barrier` file was unchanged. Deep then completed and continued to finalize, the barrier cleared at the deep boundary, and the journal held no orphaned rows.
- **Contract:** REFERENCE §4, §5.1, §5.4, §5.5 and §6.1 are updated to match.

## 10. Stale-daemon guard (§5.4, 2026-10-17)

`prep.services.code_freshness` records the mtime and content hash of every loaded `prep` source the first time it sees it. A daemon thread rechecks every `PREP_CODE_FRESHNESS_POLL_SEC` (default 30 s). `GET /health` carries the cached result as `code: {stale, changed_count, changed[≤5], started_at, checked_at}`. A bare mtime change does not count, a deleted source does, and modules loaded lazily are baselined when first seen. Cost: 153 files, about 20 ms for the first check and 1 ms per recheck. The dashboard's 5 s health poll shows a dismissible amber banner while the daemon is stale.

Verified live: appending a line to a loaded module turned `/health` stale within one poll and showed the banner; restoring the file cleared both.

**The same failure in the dashboard:** both dashboard Vite dev servers (:5274 started 2026-10-04 by `scripts/dev.sh`, :5275 started 2026-10-02) were serving modules cached around 2026-10-09; their file watchers had stopped, so even `touch` was not picked up. The :5274 server was restarted through `.claude/launch.json` (config `dashboard`). The :5275 server was left alone. The daemon-side guard cannot see this case; a stale dev bundle needs its own check if it recurs.

