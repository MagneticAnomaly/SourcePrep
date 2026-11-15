# Pipeline State Re-centering (M1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **STATUS: EXECUTED — merged to `main` 2026-10-18 (fast-forward to `88404699`, local, not pushed); Task 10 live verification done 2026-10-18 — [`SCORECARD_uat_m1_2026-10-18.md`](SCORECARD_uat_m1_2026-10-18.md).** Before that: v2.1, executed on branch `phase145-m1` from `4505e0b6` (Tasks 1–9 with amendments A1–A13, the review fixes and the docs step).

**Goal:** Every dashboard pipeline row resolves its state from the state machine's verdict for that stage (live, or from the journal after a restart) before falling back to artifact-derived cold state, so a stage that ran never reads "Not run", a failed stage renders as failed, a stage that ran and produced nothing where something was required shows a warning, and no group shows two spinners.

**Architecture:** Two small backend changes make the data honest and durable: S1 keeps `"failed"` canonical with the detail in a new `stage_errors` map, and `/pipeline/status` gains `last_runs` (journal, store S10) and `zero_output_stages` (computed from verdict + artifact count in one snapshot). On the UI side, one pure resolver (`stageResolver.ts`) replaces `i3SafeStageState(promoteForRebuild(…))` at all 30 call sites through a verified codemod, fed by one new data path from the dashboard reducer. A new harness invariant (I16) pins the result against the live daemon.

**Tech Stack:** Python 3.11 / FastAPI / pytest (backend); TypeScript / React / vitest + happy-dom + RTL (`packages/ui`, `src/prep/dashboard`); Playwright via `tools/phase145_uat` (harness).

---

## v2.1 — Amendments after the independent scrutiny (2026-10-17)

Where an amendment and a task below disagree, the amendment wins. Line numbers are at `4505e0b6`. S-numbers refer to the scrutiny findings.

- **A1 (S1) · Task 1 Step 2.** In the fixture teardown, replace `po._chain_deep.clear()` with `po._explicit_runs.clear()`. The Step 5 else-block is now near `orchestrator.py:3258–3264`; the text is unchanged.

- **A2 (S2) · new Task 1b — the journal mirrors user stops.**
  - Add `PipelineJournal.stage_stopped(run_id, stage)`. It sets `stage_results[stage] = "user_stopped"` and leaves status, error, `finished_at` and the heartbeat alone; `run_cancelled` owns those, and a user cancel calls it next in `_cancel_group`. (`run_paused` never follows `stage_stopped`: a pause's "Paused by user" failure arrives while the run is PAUSING or PAUSED and is ignored. The stuck-slot reset calls neither, ROADMAP §9.)
  - In `_on_build_transition`'s failure branch, when `user_initiated`, call a new `_journal_stage_stopped(run, stage)` instead of `_journal_stage_failed(...)`. Real failures keep `_journal_stage_failed`. The live `user_stopped` direct write stays (M2).
  - Tests:
    - Journal unit: start → `stage_completed` → `stage_stopped` → `run_cancelled` gives status `cancelled` and the stage `user_stopped`.
    - Integration through the real `_cancel_group` mid-stage (a worker blocked on a barrier): live and journal both say `user_stopped`.
  - Task 2's `_journal_last_runs` also maps **legacy** rows: for `status == "cancelled"`, `failed` → `user_stopped`. This is safe because FAILED + CANCEL has no transition. Add a test.
  - Docs: the REFERENCE §1.1 durable-mirror sentence; an EVIDENCE E10 note (the run is CANCELLING when the stage verdict is written).

- **A3 (S3, decision) · new Task 1c — a worker-reported skip is a `skipped` verdict, not a completion.**
  - In `_on_build_transition`'s COMPLETED branch, when `slot.result` is a dict whose `skipped` is `True`:
    - after the STAGE_COMPLETED transition, set `stage_results[stage] = "skipped"`. This is a direct write, like the freshness and disabled skip paths; M2 routes all three through `Event.STAGE_SKIPPED`.
    - journal `skipped` instead of `completed`.
    - make S3 run metadata end as `skipped` with `reason = str(result.get("reason") or "skipped by worker")`, using `_update_run_metadata_for_skip` after `_write_stage_manifest_and_update_run`, or by making that helper honor the flag.
    - The run still advances and chains as before.
  - Add `PipelineJournal.stage_skipped(run_id, stage)` (no status change) and `_journal_stage_skipped`. Call it from the freshness-skip and disabled-skip paths too, so S10 mirrors S1 for every skip (S12).
  - Check the readers that compare verdicts to `"completed"` (`tools/playwright_smoke.py` ~:666; `tools/phase145_uat/invariants.py` I14). Treat `skipped` as finished where they mean "the stage finished", and report what changed.
  - Tests: a worker returning `{"skipped": True, "reason": "no_llm"}` gives live `skipped`, journal `skipped`, and the group completes and chains. `_zero_output_stages` ignores it. The DEC-2 key set is unchanged.

- **A4 (S4) · Task 2 `_journal_last_runs`.** Return all-`None` while any group is active (`pipeline_state.get("any_running")`) as well as under a barrier: journal verdicts are served only while no group runs.
  - Update the docstring, R2 and REFERENCE §6.6.
  - Add a test.
  - This also removes three SQLite reads per poll during runs.
  - Task 4's `groupRunViewsFrom` applies the same rule on the client: no journal view while any live run is in an S1 active phase. Live runs arrive by SSE and `last_runs` only by poll, so without it a run that just started pairs with the previous poll's journal verdicts until the next poll.

- **A5 (S5) · Task 2 Step 4.** Move `pipeline_state = pipeline_orchestrator.status(project_id)` to directly after `idx_dir = project_index_dir(proj)` at the top of `_build_status`.
  - Reword "Why same-snapshot matters": reading verdicts **before** counts is what guarantees a fresh `completed` is never paired with a pre-run count. The worst case is an older verdict with a newer count.
  - Run the status-endpoint tests.

- **A6 (S6) · Task 4 `groupRunViewsFrom`.** A run whose `group` differs from its slot key (a solo finalize-stage run surfaced through the `finalize` slot) contributes **verdicts only**: no positional rules. While it is active or paused `status()` puts only that run in the slot, so the other finalize rows get no verdict from it and resolve from cold state.
  - Update the resolver test "solo finalize runs anchor by stage name" to match.
  - Rewrite R8: solo verdicts are served only while the solo run is active or paused, so a failed solo Regenerate disappears once it ends. Accepted for M1. (Superseded by the M1 review fix U1: a finished solo run's verdict is served when it is newer than finalize's; see R8.)
  - Harness I3 anchors on the same slot, so it must skip a slot whose `group` differs from its key, or it reports as violations the rows A6 leaves to cold state during a solo Regenerate (Task 8 Step 3b).

- **A7 (S7) · §2 and risk register.** A PAUSED live run anchors positional rules, and restart hydration pauses by default, so rows downstream of the paused stage render `not_built` even with prior data. This is consistent with harness I3 (paused counts as active).
  - Add a §2 row and risk **R10**.
  - Task 7 adds behavioral test **R6**, which pins this through `pipelineGroups`.

- **A8 (S8) · Task 7.** Accept that a failed verdict under an active rebuild barrier renders StageRow's `error && isRebuilding` branch (rebuild bar, failed overlay, current-stage indicator). Pin it with a test.

- **A9 (S9) · Task 2 `_journal_last_runs`.** Under a barrier, with nothing running, keep only `failed` verdicts in each entry (drop the rest), so a stuck barrier still shows the failure that explains it.

- **A10 (S10) · stale base.**
  - §1: M1.5 has shipped (`357f9123`).
  - Lint and mypy diffs are taken against the execution base `4505e0b6`, not `3596543a`.
  - The dry-run record's test counts have moved; re-count at execution.

- **A11 (S11) · REFERENCE §7.5 #7.** Drop `skipped → complete` so it matches Task 8: `skipped` is absent from I16 by design.

- **A12 (S12) · Task 2 docstring.** "The latest journal run per group, if that run finished": a newer paused, crashed or running row hides older finished ones. Accepted. `restored_from_backup` is still not journaled. (Final review: a Recover restore is now journaled, `stage_restored`, recovery's restore during a run still is not; and a run that is not journaled at all, a hydrated run that was then resumed, could leave an older finished row served, which `resume_paused` now closes by opening its row.)

- **A13 (S13) · Task 9 and Task 6 Step 5.**
  - Task 9's known-gaps list adds the direct writes for `user_stopped` (journaled since A2), `restored_from_backup` (`recovery.py` ~:859) and worker skips (A3).
  - Task 6 Step 5 rationale: "any verdict present is from the current run *of that group*". A scoped Deep rebuild leaves fast's earlier live verdicts in place, which is harmless for freeze-green. A stale failed verdict in a group outside the rebuild's scope (fast under a Deep rebuild, deep under a stuck Fast barrier, finalize under any barrier but a full rebuild's) would take StageRow's `error && isRebuilding` branch, so each group's rows get the rebuild flag only when that group is in scope (M1 review fix U3).

- **Final review (2026-10-17) · fixes on `phase145-m1` after Tasks 1–9.**
  - A Recover restore records `restored_from_backup` in the ended in-memory run that covers the stage and in the journal row `last_runs` serves (`record_stage_restored`, `stage_restored`). Before, a failed verdict kept the restored row `error`, with Recover still offered, until the group ran again.
  - `resume_paused` opens a journal row for a run that has none (a run hydrated at startup), so its verdicts survive the next restart.
  - An empty knowledge build (no LLM outputs to embed) is a worker skip (`no_documents`), so no-LLM projects no longer flag knowledge and deep_knowledge as zero output on every run.
  - A failure that lands while CANCELLING is the user stop, live and in the journal.
  - `last_runs` serves a pre-A3 `completed` verdict as `skipped` when the stage still carries the worker-skip signature on disk, and a pre-review empty knowledge build's when nothing on disk is left to embed (neither knowledge stage has an output file); deep_knowledge's live verdict is not judged for zero output until its manifest lands.
  - UI: collapsed rollups take the per-group rebuild flag (U3); a live paused run's paused stage is painted paused even when complete; a failed structural verdict with no graph reads 'Failed'. Dashboard: a slot going from an active run to null refreshes `last_runs`.
  - Not fixed, documented: a stage that failed past its group's first stage reads as the paused run's current stage after a restart (§2, R10, ROADMAP §9).

**Execution order:** 1 (+A1) → 1b (A2) → 1c (A3) → 2 (+A2 map, A4, A5, A9, A12) → 3 → 4 (+A6) → 5 → 6 (+A13) → 7 (+A7, A8) → 8 → 9 (+A13) → docs (A2, A4, A9, A11, Task 2 wipe marker; R2 and REFERENCE §6.6 were updated with the Task 2 review fixes) → 10.

## 0. What changed from v1, and why

| v1 | v2 | Why (evidence) |
|---|---|---|
| Edit ten `compute*State` signatures | Upgrade the one resolver every row already uses; 30 mechanical call-site swaps via a codemod verified on a scratch copy | E5, E6 |
| Helper returns `failed`/`skipped`/`paused`/`recovering`/`not_yet_reached` | Maps onto the real `StageState` union (`failed → error`, etc.) | E4 (D12) |
| Exact match on `"failed"` | Backend keeps `"failed"` canonical; UI also tolerates the `"failed: …"` prefix for older daemons | E11 (D3) |
| `user_stopped → paused` | `user_stopped` → `idle` when the cold state claims activity, else cold | E10 (D16) |
| Uses `current_stage_index` | Uses the `current_stage` name against static group order | E14 (D15) |
| Reads S1 only | Falls back to the journal's last finished run when no live run exists | E8 (D14) |
| "T1 + T2.a must co-deploy" (scrutiny R13) | Zero-output honesty is computed backend-side in the same snapshot as the verdict, so there is no race and no separate T2.a | E7, E17, E18 |
| "Closes 6 findings" | Closes or narrows 5 (see §2); does not touch progress (§2j, §2o), the scheduler, the barrier or the watcher | SCRUTINY D2/D6 |
| OQ1 open | Closed by code: `"skipped"` is already an S1 value | E2 |

## 1. Scope

**In scope (this plan):** Tasks 1–9 below.

**Out of scope (owned elsewhere, see the roadmap):** routing skips/resume writes through `Event` (M2); deleting or wiring RECOVERING (M2); the Run-button fall-through and 409 label (M1.5, **shipped** `357f9123` before execution began, A10); barrier failure-path clear, resume detector, hydration cross-check, watcher decisions, concurrency, hold→pause boundary (M3); Phase 148 S0 (M4); queue visibility in the sidebar (M5, Phase 150).

## 2. What this closes

| Finding | Before | After M1 |
|---|---|---|
| §2a stage finished, row says running | Sometimes stuck spinner after a skip | `skipped` verdict ends any running/pending cold state |
| §2n antibodies never complete | "Not run" when 0 antibodies derived; ✓ only while the group's in-memory run exists | ✓ Complete whenever the verdict is `completed` (live or journal), including after restart |
| §2l Thread A rows "Not run" vs backend match | "Not run" after restart; ✓ (masked) while live | `warning` when enrichment completed with an empty artifact; ✓ when it has output; same answer before and after restart |
| §2r multiple rows running | Upstream/downstream rows can spin with stale flags | Only the current stage can render RUNNING (I1 enforced by the resolver, not just measured) |
| §9.3 #30 class (badge/stats disagree with S1) | Fixed by coercion only while phase is `completed` | Fixed for every terminal verdict; pinned by I16 |
| Failed stage invisible after restart | Cold state | `error` from the journal verdict, for a finalize failure or a failure at a group's first stage. Not for a fast_sync or deep_enrichment run that failed past its first stage: restart hydration turns that partial state into a PAUSED run at the failed stage, which hides the journal row, so the failed stage renders as the paused run's current stage with its cold state (R10, ROADMAP §9) |
| Paused run, including after a restart (hydration pauses by default) (A7) | Rows downstream of the paused stage keep their prior-run ✓: the dashboard passes no current stage for a paused run | `not_built` downstream of the paused stage, upstream rows keep their verdicts, the paused stage keeps its cold state; same rule as harness I3 (paused counts as active); pinned by Task 7 R6 (risk R10) |

Not closed: §2b (S5 vocabulary), §2j/§2o (progress), §2k (Thread A), §2l Thread B (barrier), §2p/§2f (sidebar queue — M5), §2q residue (watcher visibility — M3).

## 3. File structure

| File | Change | Responsibility |
|---|---|---|
| `src/prep/services/pipeline/state_machine.py` | Modify | `stage_errors` field; ownership docstring |
| `src/prep/services/pipeline/orchestrator.py:3069` | Modify (1 line) | Stop overwriting `"failed"` |
| `src/prep/api/routers/pipeline.py` | Modify | `last_runs` + `zero_output_stages` in `/pipeline/status` |
| `packages/ui/src/types.ts`, `packages/ui/src/index.ts` | Modify | Types for the new payload fields |
| `packages/ui/src/components/trace/stageResolver.ts` | **Create** | The single row resolver (pure) |
| `packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx` | Modify | Three props; `resolveRow`; codemod; freeze-green guard |
| `packages/ui/src/components/trace/freezeGreen.ts` | Modify | Delete `i3SafeStageState` (contract moves to the resolver) |
| `src/prep/dashboard/src/state/enrichmentReducer.ts` | Modify | Hold raw group runs, last runs, zero-output list |
| `src/prep/dashboard/src/hooks/useEnrichment.ts` | Modify | Dispatch them from hydrate, poll and SSE |
| `src/prep/dashboard/src/App.tsx`, `src/prep/dashboard/src/hooks/useDashboardPanels.tsx` | Modify | Pass-through |
| `tools/phase145_uat/invariants.py` | Modify | I16 |
| Tests | Create/modify | Listed per task |

Recommended PR boundaries (scrutiny R9): **PR-1** Tasks 1–2 (backend). **PR-2** Tasks 3–7 (UI; depends on PR-1 for live data but is safe without it — every new field is optional). **PR-3** Task 8 (harness). **PR-4** Task 9 docstring. Task 10 is verification, not code.

---

## Task 1: S1 keeps `"failed"` canonical; detail moves to `stage_errors`

**Files:**
- Modify: `src/prep/services/pipeline/state_machine.py` (dataclass fields after `stage_results`; `transition()` START / STAGE_FAILED / RESET branches; `to_dict()`)
- Modify: `src/prep/services/pipeline/orchestrator.py:3069`
- Test: `tests/test_pipeline_state_machine.py` (append a class), `tests/test_phase145_m1_stage_errors.py` (create)

- [ ] **Step 1: Write the failing unit tests**

Append to `tests/test_pipeline_state_machine.py`:

```python
# ── Phase 145 v2 M1 Task 1: stage_errors ─────────────────────────

class TestStageErrors:
    """stage_results keeps the canonical "failed"; the detail lives in
    stage_errors (REFERENCE §1.1, EVIDENCE E11)."""

    def test_stage_failed_records_detail_separately(self):
        sm = make_sm()
        sm.transition(Event.START)
        sm.transition(Event.STAGE_FAILED, detail="Stage structural failed: boom")
        assert sm.stage_results["structural"] == "failed"
        assert sm.stage_errors["structural"] == "Stage structural failed: boom"

    def test_stage_failed_without_detail_records_default(self):
        sm = make_sm()
        sm.transition(Event.START)
        sm.transition(Event.STAGE_FAILED)
        assert sm.stage_errors["structural"] == "Stage structural failed"

    def test_start_and_reset_clear_stage_errors(self):
        sm = make_sm()
        sm.transition(Event.START)
        sm.transition(Event.STAGE_FAILED, detail="x")
        sm.transition(Event.RESET)
        assert sm.stage_errors == {}
        sm.transition(Event.START)
        sm.transition(Event.STAGE_FAILED, detail="y")
        sm.transition(Event.RESET)
        sm.transition(Event.START)
        assert sm.stage_errors == {}

    def test_to_dict_exposes_stage_errors(self):
        sm = make_sm()
        sm.transition(Event.START)
        sm.transition(Event.STAGE_FAILED, detail="x")
        d = sm.to_dict()
        assert d["stage_results"] == {"structural": "failed"}
        assert d["stage_errors"] == {"structural": "x"}
```

- [ ] **Step 2: Write the failing integration test (real orchestrator, no seam mocked)**

Create `tests/test_phase145_m1_stage_errors.py`. It drives the real `_on_build_transition` failure branch through a real `BuildOrchestrator`, following the `tests/test_disabled_stages.py` fixture (per the "test the full import chain" rule):

```python
"""Phase 145 v2 M1 Task 1 — a worker failure leaves stage_results canonical.

Before: orchestrator.py:3069 overwrote stage_results[stage] with
f"failed: {slot.error}", so live S1 and the journal disagreed on
vocabulary (EVIDENCE E11). After: the value stays "failed" and the
detail is in stage_errors.
"""
from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from prep.services.build_orchestrator import BuildOrchestrator
from prep.services.pipeline_orchestrator import PipelineOrchestrator


@pytest.fixture
def pipeline(tmp_path: Path):
    from prep.services.pipeline.scheduler import pipeline_scheduler
    pipeline_scheduler._slots.clear()
    pipeline_scheduler._queues.clear()
    pipeline_scheduler._priority_projects.clear()
    pipeline_scheduler._swarm_window = None
    pipeline_scheduler._capacity_listeners.clear()
    pipeline_scheduler._last_broadcast_times.clear()
    pipeline_scheduler._init_embedding_slot()
    project = SimpleNamespace(id="proj-m1-errors", path=str(tmp_path), mode="embedded", config={})
    with patch(
        "prep.services.project_helpers.get_project_activity_status", return_value="active",
    ), patch(
        "prep.services.project_helpers.require_project", return_value=project,
    ):
        po = PipelineOrchestrator(orchestrator=BuildOrchestrator())
        yield po, project
        po._runs.clear()
        po._incremental_runs.clear()
        po._chain_deep.clear()
        po._force_from_start_runs.clear()
        pipeline_scheduler._slots.clear()
        pipeline_scheduler._queues.clear()
        pipeline_scheduler._priority_projects.clear()


def _failing_on(stage_value: str):
    def worker_factory(project_id, stage):
        def worker(slot, progress_cb):
            if stage.value == stage_value:
                raise RuntimeError("boom")
            return {"ok": True}
        return worker
    return worker_factory


def _wait_settled(po, pid, group, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        g = po.status(pid).get(group)
        if g and g["phase"] in ("completed", "failed"):
            return g
        time.sleep(0.05)
    raise AssertionError(f"{group} never settled: {po.status(pid)}")


def test_worker_failure_keeps_failed_canonical_and_records_detail(pipeline):
    po, project = pipeline
    with patch(
        "prep.services.pipeline.orchestrator.WorkerFactory.create_worker",
        side_effect=_failing_on("rules"),
    ), patch(
        "prep.services.pipeline.orchestrator.ResumeStrategy.should_skip_stage_freshness",
        return_value=(False, ""),
    ):
        po.run_finalize(project.id)
        fin = _wait_settled(po, project.id, "finalize")

    assert fin["phase"] == "failed"
    assert fin["stage_results"]["atlas"] == "completed"
    assert fin["stage_results"]["rules"] == "failed"
    assert "boom" in fin["stage_errors"]["rules"]
```

- [ ] **Step 3: Run both and verify they fail**

Run: `.venv/bin/pytest tests/test_pipeline_state_machine.py::TestStageErrors tests/test_phase145_m1_stage_errors.py -v`
Expected: FAIL — `AttributeError: 'PipelineGroupStateMachine' object has no attribute 'stage_errors'` (unit) and `assert 'failed: boom' == 'failed'` (integration).

- [ ] **Step 4: Implement in `state_machine.py`**

Add the field directly after `stage_results`:

```python
    stage_results: Dict[str, str] = field(default_factory=dict)
    # Phase 145 v2 (M1): failure detail per stage. stage_results keeps the
    # canonical "failed" so live S1 and the journal share one vocabulary.
    stage_errors: Dict[str, str] = field(default_factory=dict)
```

In `transition()`, the START branch becomes:

```python
            if event == Event.START:
                self.started_at = now
                self.finished_at = None
                self.error = None
                self.stage_results = {}
                self.stage_errors = {}
```

The STAGE_FAILED branch becomes:

```python
            elif event == Event.STAGE_FAILED:
                stage = self.current_stage
                if stage:
                    self.stage_results[stage] = "failed"
                    self.stage_errors[stage] = detail or f"Stage {stage} failed"
                self.error = detail or f"Stage {stage} failed"
                self.finished_at = now
```

The RESET branch gains one line:

```python
            elif event == Event.RESET:
                self.current_stage_index = 0
                self.started_at = None
                self.finished_at = None
                self.error = None
                self.stage_results = {}
                self.stage_errors = {}
                self.journal_run_id = None
```

In `to_dict()`, directly after the `"stage_results"` entry:

```python
                "stage_results": dict(self.stage_results),
                "stage_errors": dict(self.stage_errors),
```

- [ ] **Step 5: Delete the overwrite in `orchestrator.py`**

In `_on_build_transition`'s FAILED branch (`orchestrator.py:3064–3069`), the `else:` block becomes:

```python
            else:
                matching_run.transition(Event.STAGE_FAILED, detail=error_msg)
                logger.error(
                    "Pipeline %s/%s — stage %s failed: %s",
                    project_id, matching_run.group, stage.value, slot.error,
                )
```

(The removed line was `matching_run.stage_results[stage.value] = f"failed: {slot.error}"`. No reader depends on the prefix — verified by grep across `src/`, `packages/ui/src`, `src/prep/dashboard/src`, `tools/`.)

- [ ] **Step 6: Run the tests and the neighbors**

Run: `.venv/bin/pytest tests/test_pipeline_state_machine.py tests/test_phase145_m1_stage_errors.py tests/test_disabled_stages.py tests/test_freshness_skip_metadata.py tests/test_pipeline_orchestrator.py -v`
Expected: all PASS.

- [ ] **Step 7: Lint, type-check, commit**

Run: `.venv/bin/ruff check --output-format concise src/prep/services/pipeline/state_machine.py src/prep/services/pipeline/orchestrator.py | sort > /tmp/ruff_after.txt` and the same against a pre-change checkout (avoid `git stash` here — a pending stash must not be disturbed — and use `git show 3596543a:<path>` into a temp dir instead), then diff.
Expected: one new finding, `UP006` on the `stage_errors: Dict[str, str]` line — deliberate: the file uses `Dict` throughout and ruff already flags every existing use, so the new field matches the surrounding style. `mypy src/prep/services/pipeline/state_machine.py` reports no new errors (the file and `pipeline.py` carry 7 pre-existing mypy errors between them at `3596543a`).

```bash
git add src/prep/services/pipeline/state_machine.py src/prep/services/pipeline/orchestrator.py tests/test_pipeline_state_machine.py tests/test_phase145_m1_stage_errors.py
git commit -m "fix(pipeline): keep stage_results \"failed\" canonical, detail in stage_errors

Phase 145 v2 M1 Task 1. orchestrator.py overwrote the state machine's
\"failed\" with \"failed: <error>\", so live S1 and the journal used
different vocabularies. The detail now lives in stage_errors, cleared
on START and RESET and exposed by to_dict()."
```

---

## Task 2: `/pipeline/status` gains `last_runs` and `zero_output_stages`

**Files:**
- Modify: `src/prep/api/routers/pipeline.py` (module-level helpers above `pipeline_status`; inside `_build_status` after the `barrier_payload` dict; the returned `ok({...})`)
- Test: `tests/test_phase145_m1_status_last_runs.py` (create)

**Why same-snapshot matters:** SSE delivers group dicts (with `stage_results`) faster than the poll delivers artifact counts. If the UI paired a fresh `completed` with a pre-run count of 0 it would flash a warning on every first build — the flicker class the §9.3 #30 behavioral fixtures pin. Computing the flag server-side from one `_build_status` pass means a stage only appears in `zero_output_stages` when, in that same snapshot, it was completed *and* empty.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_phase145_m1_status_last_runs.py`:

```python
"""Phase 145 v2 M1 Task 2 — durable verdicts and same-snapshot zero output.

last_runs: after a daemon restart the orchestrator holds no run for most
groups, so the dashboard lost every stage verdict (EVIDENCE E8). The
journal keeps them; /pipeline/status now returns the latest finished
journal run for each group with no live run.

zero_output_stages: completed stages whose artifact is empty, for the
stages where empty means a silent failure (REFERENCE §7.3).
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.api.routers.pipeline import _zero_output_stages
from prep.core.project_registry import ProjectRegistry
from prep.server import app
from prep.services import pipeline_journal as pj_mod
from prep.services.pipeline_journal import PipelineJournal


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    server._project_trace_indexes.clear()
    j = PipelineJournal()
    j.init(tmp_path / "journal.db")
    monkeypatch.setattr(pj_mod, "journal", j)
    yield TestClient(app), j, tmp_path
    j.close()


def _add_project(c: TestClient, root: Path) -> str:
    res = c.post("/projects", json={"path": str(root), "name": "t", "mode": "embedded"})
    assert res.status_code == 200
    return str(res.json()["data"]["project"]["id"])


def _status(c: TestClient, pid: str) -> dict:
    from prep.api.routers.pipeline import _status_cache, _status_cache_lock
    with _status_cache_lock:
        _status_cache.pop(pid, None)
    res = c.get(f"/projects/{pid}/pipeline/status")
    assert res.status_code == 200
    return res.json()["data"]


def _finish(j: PipelineJournal, pid: str, group: str, stages: list[str], completed: list[str]) -> str:
    run_id = j.start_run(pid, group, stages)
    for s in completed:
        j.stage_completed(run_id, s)
    j.run_completed(run_id)
    return run_id


FIN = ["atlas", "rules", "concepts", "audit", "antibodies"]
DEEP = ["enrichment", "group_reasoning", "clustering", "deepening", "deep_knowledge"]


def test_no_journal_rows_gives_null_last_runs(client):
    c, _, root = client
    pid = _add_project(c, root)
    data = _status(c, pid)
    assert data["last_runs"] == {"fast_sync": None, "deep_enrichment": None, "finalize": None}
    assert data["zero_output_stages"] == []


def test_latest_finished_run_is_reported_with_its_verdicts(client):
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "finalize", FIN, FIN)
    last = _status(c, pid)["last_runs"]["finalize"]
    assert last["source"] == "journal"
    assert last["status"] == "completed"
    assert last["stage_results"]["antibodies"] == "completed"


def test_running_journal_rows_are_ignored(client):
    c, j, root = client
    pid = _add_project(c, root)
    j.start_run(pid, "finalize", FIN)  # never finished
    assert _status(c, pid)["last_runs"]["finalize"] is None


def test_last_runs_suppressed_while_reset_barrier_active(client):
    from prep.services.pipeline.recovery import write_reset_barrier
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "finalize", FIN, FIN)
    assert write_reset_barrier(pid, "m1_test")
    assert _status(c, pid)["last_runs"]["finalize"] is None


def test_completed_enrichment_with_empty_artifact_is_flagged(client):
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "deep_enrichment", DEEP, DEEP)  # no trace_epistemic.jsonl on disk
    assert "enrichment" in _status(c, pid)["zero_output_stages"]


def test_empty_antibodies_are_never_flagged(client):
    c, j, root = client
    pid = _add_project(c, root)
    _finish(j, pid, "finalize", FIN, FIN)  # no antibodies on disk
    assert "antibodies" not in _status(c, pid)["zero_output_stages"]


# ── _zero_output_stages is pure: pin the same-snapshot contract ──

def test_zero_output_requires_completed_verdict():
    state = {"deep_enrichment": {"stage_results": {}}}
    assert _zero_output_stages(state, {}, {"enrichment": {"enriched_nodes": 0}}) == []


def test_zero_output_prefers_live_verdicts_over_journal():
    state = {"deep_enrichment": {"stage_results": {"enrichment": "failed"}}}
    last = {"deep_enrichment": {"stage_results": {"enrichment": "completed"}}}
    assert _zero_output_stages(state, last, {"enrichment": {"enriched_nodes": 0}}) == []


def test_zero_output_ignores_nonzero_and_missing_counts():
    state = {"deep_enrichment": {"stage_results": {"enrichment": "completed", "clustering": "completed"}}}
    data = {"enrichment": {"enriched_nodes": 12}, "clustering": {}}
    assert _zero_output_stages(state, {}, data) == []
```

- [ ] **Step 2: Run them and verify they fail**

Run: `.venv/bin/pytest tests/test_phase145_m1_status_last_runs.py -v`
Expected: FAIL at collection — `ImportError: cannot import name '_zero_output_stages'`.

- [ ] **Step 3: Implement the helpers**

In `src/prep/api/routers/pipeline.py`, directly above `@router.get("/projects/{project_id}/pipeline/status")`, add:

```python
# ── Phase 145 v2 M1 Task 2: durable verdicts + same-snapshot zero output ──

_LAST_RUN_GROUPS: tuple[str, ...] = ("fast_sync", "deep_enrichment", "finalize")

# Stages where an empty artifact after a completed run means the stage
# failed silently, mapped to the stage_data key that holds the artifact
# count. Every other stage may legitimately produce nothing (0 inferred
# edges, 0 audit findings, 0 derivable antibodies). REFERENCE §7.3;
# membership is ROADMAP DEC-2.
_ZERO_OUTPUT_DEFECT_COUNT_KEYS: dict[str, str] = {
    "structural": "stats",
    "catalogue": "augmented_nodes",
    "knowledge": "chunks_embedded",
    "enrichment": "enriched_nodes",
    "clustering": "module_count",
    "deep_knowledge": "deep_chunks_embedded",
}


def _journal_last_runs(
    project_id: str,
    pipeline_state: dict[str, Any],
    barrier_active: bool,
) -> dict[str, Any]:
    """Latest finished journal run for each group with no in-memory run.

    Suppressed while a reset barrier is active: the barrier means outputs
    were wiped, so the old verdicts no longer describe what is on disk.
    """
    out: dict[str, Any] = dict.fromkeys(_LAST_RUN_GROUPS)
    if barrier_active:
        return out
    try:
        from prep.services import pipeline_journal as _pj

        for group in _LAST_RUN_GROUPS:
            if pipeline_state.get(group) is not None:
                continue
            entry = _pj.journal.get_latest_run(project_id, group)
            if entry is None or entry.status not in ("completed", "failed", "cancelled"):
                continue
            out[group] = {
                "source": "journal",
                "run_id": entry.run_id,
                "status": entry.status,
                "finished_at": entry.finished_at,
                "stage_results": dict(entry.stage_results),
                "error": entry.error,
            }
    except Exception:
        logger.debug("journal last-run lookup failed for %s", project_id, exc_info=True)
    return out


def _zero_output_stages(
    pipeline_state: dict[str, Any],
    last_runs: dict[str, Any],
    stage_data: dict[str, Any],
) -> list[str]:
    """Completed stages whose artifact is empty, where empty is a defect.

    Verdicts (live run first, else journal) and counts come from the same
    status build, so a fresh verdict is never paired with a stale count.
    """
    verdicts: dict[str, str] = {}
    for group in _LAST_RUN_GROUPS:
        src = pipeline_state.get(group) or last_runs.get(group) or {}
        for sid, val in (src.get("stage_results") or {}).items():
            if isinstance(val, str):
                verdicts[sid] = val
    out: list[str] = []
    for sid, key in _ZERO_OUTPUT_DEFECT_COUNT_KEYS.items():
        if verdicts.get(sid) not in ("completed", "restored_from_backup"):
            continue
        info = stage_data.get(sid)
        if not isinstance(info, dict) or key not in info:
            continue
        try:
            if int(info[key] or 0) == 0:
                out.append(sid)
        except (TypeError, ValueError):
            continue
    return out
```

The module already has `import logging` (`:27`), `from typing import Any` (`:30`) and `logger = logging.getLogger(__name__)` (`:38`).

- [ ] **Step 4: Wire them into `_build_status`**

Directly after the `barrier_payload = {...}` dict inside `_build_status`:

```python
        last_runs = _journal_last_runs(
            project_id, pipeline_state, barrier_active=barrier_info is not None,
        )
        zero_output_stages = _zero_output_stages(pipeline_state, last_runs, stage_data)
```

And in the returned `ok({...})`, after `"barrier": barrier_payload,`:

```python
            "last_runs": last_runs,
            "zero_output_stages": zero_output_stages,
```

- [ ] **Step 5: Run the tests and the existing status tests**

Run: `.venv/bin/pytest tests/test_phase145_m1_status_last_runs.py tests/test_pipeline_barrier_status.py tests/test_pipeline_status_audit.py tests/test_pipeline_journal.py -v`
Expected: all PASS except four **pre-existing** failures in `tests/test_pipeline_journal.py` that also fail on `3596543a` before any M1 change (verified 2026-10-06): `TestPipelineCheckpoint::test_no_checkpoint_for_safe_stage`, `TestOrchestratorJournalIntegration::test_start_group_writes_journal`, `::test_cancel_writes_journal`, `::test_resume_crashed_run`. They are outside M1's scope; see the roadmap parking lot.

- [ ] **Step 6: Lint, type-check, commit**

Run: `.venv/bin/ruff check src/prep/api/routers/pipeline.py tests/test_phase145_m1_status_last_runs.py && .venv/bin/mypy src/prep/api/routers/pipeline.py`
Expected: the new test file passes ruff; `pipeline.py` shows no findings beyond those already present at `3596543a` (compare as in Task 1 Step 7); mypy shows no new errors.

```bash
git add src/prep/api/routers/pipeline.py tests/test_phase145_m1_status_last_runs.py
git commit -m "feat(pipeline): status carries journal last runs and zero-output stages

Phase 145 v2 M1 Task 2. After a daemon restart the orchestrator holds
no run for most groups and the dashboard lost every stage verdict; the
journal keeps them, so /pipeline/status now returns the latest finished
run per group with no live run (suppressed under a reset barrier).
zero_output_stages lists completed stages with an empty artifact where
empty is a defect, computed from one snapshot so a fresh verdict is
never paired with a pre-run count."
```

---

## Task 3: Types for the new payload fields

**Files:**
- Modify: `packages/ui/src/types.ts` (`PipelineGroupRun` at `:1135`; new interfaces after it; `PipelineStatus` at `:1343`)
- Modify: `packages/ui/src/index.ts` (named type exports, next to `PipelineGroupRun` at `:77`)

- [ ] **Step 1: Extend `PipelineGroupRun`**

Add after `stage_results: Record<string, string>;`:

```ts
  /** Phase 145 v2 (M1): failure detail per stage (stage_results keeps "failed"). Absent on older daemons. */
  stage_errors?: Record<string, string>;
```

- [ ] **Step 2: Add the new interfaces directly after `PipelineGroupRun`**

```ts
/** Phase 145 v2 (M1): the three live S1 group runs from /pipeline/status or SSE. */
export type PipelineGroupRuns = {
  fast_sync: PipelineGroupRun | null;
  deep_enrichment: PipelineGroupRun | null;
  finalize: PipelineGroupRun | null;
};

/** Phase 145 v2 (M1): latest finished journal run (store S10) for a group with no live run. */
export interface PipelineLastRun {
  source: 'journal';
  run_id: string;
  status: 'completed' | 'failed' | 'cancelled';
  finished_at: number | null;
  stage_results: Record<string, string>;
  error: string | null;
}

export interface PipelineLastRuns {
  fast_sync: PipelineLastRun | null;
  deep_enrichment: PipelineLastRun | null;
  finalize: PipelineLastRun | null;
}
```

- [ ] **Step 3: Extend `PipelineStatus`**

Add after `barrier?: BarrierStatus;`:

```ts
  /** Phase 145 v2 (M1): journal verdicts for groups with no live run. Absent on older daemons. */
  last_runs?: PipelineLastRuns;
  /** Phase 145 v2 (M1): completed stages whose artifact is empty where empty is a defect. */
  zero_output_stages?: string[];
```

- [ ] **Step 4: Export the types**

In `packages/ui/src/index.ts`, in the `export type { … } from './types'` list, directly after `PipelineGroupRun,`:

```ts
  PipelineGroupRuns,
  PipelineLastRun,
  PipelineLastRuns,
```

- [ ] **Step 5: Typecheck and commit**

Run: `cd packages/ui && npm run typecheck`
Expected: no errors.

```bash
git add packages/ui/src/types.ts packages/ui/src/index.ts
git commit -m "feat(ui): types for status last_runs, zero_output_stages, stage_errors"
```

---

## Task 4: The resolver (`stageResolver.ts`)

> **Reference: the committed code.** Where the code blocks below differ from `packages/ui/src/components/trace/stageResolver.ts` and `__tests__/stageResolver.test.ts` as committed on `phase145-m1` (`465797a1`; review fixes `f0faf413`, `de6166c4`, `0e45d909`; hardening `99bdd955`, `980ce088`; and any later commit on the branch), the committed code at the branch head is the reference. It adds A6 (a run whose `group` differs from its slot key contributes verdicts only), A4's client half (`ACTIVE_PHASES`: no journal view while any live run is in an S1 active phase), `positionalAnchor` (A7, shared with the panel's freeze-green guard), and an exact match for `restored_from_backup` in `normalizeVerdict`. REFERENCE §7.1 describes the committed behavior.

**Files:**
- Create: `packages/ui/src/components/trace/stageResolver.ts`
- Test: `packages/ui/src/components/trace/__tests__/stageResolver.test.ts` (create)

The test file ports every `i3SafeStageState` case from `freezeGreen.test.ts` (that function is deleted in Task 6) and adds the S1 cases. Two ported assertions change on purpose, each labeled in its test name: a **downstream** row whose cold state is `running` now resolves to `not_built` (I1 enforced, not just measured).

- [ ] **Step 1: Write the failing tests**

Create `packages/ui/src/components/trace/__tests__/stageResolver.test.ts`:

```ts
/**
 * Phase 145 v2 (M1) — contract for the single row resolver.
 *
 * Ports every i3SafeStageState case (deleted in Task 6) and adds the S1
 * verdict, journal, zero-output and §2r cases. REFERENCE §7.1 is the
 * spec; EVIDENCE_2026-10-06 E-numbers justify each rule.
 */
import { describe, it, expect } from 'vitest';
import {
  groupKeyForStage,
  groupRunViewsFrom,
  hasTerminalVerdict,
  normalizeVerdict,
  resolveStageState,
  type GroupRunView,
  type ResolveContext,
} from '../stageResolver';
import type { StageState } from '../GraphEnrichmentPipeline';
import type { PipelineGroupRun, PipelineLastRun } from '../../../types';

const live = (
  phase: string,
  currentStage?: string,
  stageResults: Record<string, string> = {},
): GroupRunView => ({ phase, currentStage, stageResults, source: 'live' });

const journal = (stageResults: Record<string, string>): GroupRunView => ({
  stageResults,
  source: 'journal',
});

const r = (
  cold: StageState,
  stageId: string,
  group: GroupRunView,
  opts: Partial<Omit<ResolveContext, 'group'>> = {},
): StageState =>
  resolveStageState(cold, stageId, { group, isRebuilding: false, zeroOutput: false, ...opts });

const run = (
  group: string,
  phase: PipelineGroupRun['phase'],
  currentStage: string | null,
  stageResults: Record<string, string>,
): PipelineGroupRun => ({
  project_id: 'p',
  group,
  phase,
  current_stage: currentStage,
  current_stage_index: 0,
  total_stages: 5,
  started_at: null,
  finished_at: null,
  error: null,
  stage_results: stageResults,
});

const noLegacy = {
  fast_sync: {},
  deep_enrichment: {},
  finalize: {},
};

describe('normalizeVerdict', () => {
  it('maps the S1 vocabulary and the "failed: <detail>" prefix', () => {
    expect(normalizeVerdict('completed')).toBe('completed');
    expect(normalizeVerdict('skipped')).toBe('skipped');
    expect(normalizeVerdict('failed')).toBe('failed');
    expect(normalizeVerdict('failed: Dispatch paused on soft-hold (project=x)')).toBe('failed');
    expect(normalizeVerdict('user_stopped')).toBe('user_stopped');
    expect(normalizeVerdict('restored_from_backup')).toBe('restored_from_backup');
  });

  it('has no opinion on absent or unknown values', () => {
    expect(normalizeVerdict(undefined)).toBeUndefined();
    expect(normalizeVerdict('')).toBeUndefined();
    expect(normalizeVerdict('mystery')).toBeUndefined();
  });
});

describe('step 1 — terminal verdicts win', () => {
  it('failed (plain or prefixed) renders error whatever the cold state', () => {
    expect(r('complete', 'rules', live('failed', undefined, { rules: 'failed' }))).toBe('error');
    expect(r('not_built', 'rules', live('failed', undefined, { rules: 'failed: boom' }))).toBe('error');
  });

  it('completed renders complete even when cold state says not_built (§2n, §9.3 #30)', () => {
    // Upstream stage finished this run but its cold derivation lags (positional rules alone would keep not_built).
    expect(r('not_built', 'atlas', live('running', 'concepts', { atlas: 'completed' }))).toBe('complete');
    expect(r('disabled', 'clustering', live('completed', undefined, { clustering: 'completed' }))).toBe('complete');
  });

  it('completed + zeroOutput renders warning (§2l Thread A)', () => {
    expect(r('not_built', 'enrichment', live('completed', undefined, { enrichment: 'completed' }), { zeroOutput: true })).toBe('warning');
  });

  it('completed keeps cold quality signals (low confidence, partial coverage)', () => {
    expect(r('warning', 'enrichment', live('completed', undefined, { enrichment: 'completed' }))).toBe('warning');
    expect(r('stale', 'catalogue', live('completed', undefined, { catalogue: 'completed' }))).toBe('stale');
  });

  it('restored_from_backup behaves like completed', () => {
    expect(r('not_built', 'clustering', live('running', 'deepening', { clustering: 'restored_from_backup' }))).toBe('complete');
  });

  it('skipped ends any running/pending cold state, else keeps cold (§2a)', () => {
    const g = live('running', 'validation', { catalogue: 'skipped' });
    expect(r('running', 'catalogue', g)).toBe('complete');
    expect(r('queued', 'catalogue', g)).toBe('complete');
    expect(r('not_built', 'catalogue', g)).toBe('not_built');
    expect(r('disabled', 'catalogue', g)).toBe('disabled');
  });

  it('user_stopped (a cancel, EVIDENCE E10) shows idle instead of activity, else cold', () => {
    const g = live('cancelled', undefined, { enrichment: 'user_stopped' });
    expect(r('running', 'enrichment', g)).toBe('idle');
    expect(r('complete', 'enrichment', g)).toBe('complete');
  });

  it('journal verdicts apply after a restart (EVIDENCE E8)', () => {
    expect(r('not_built', 'antibodies', journal({ antibodies: 'completed' }))).toBe('complete');
    expect(r('complete', 'rules', journal({ rules: 'failed' }))).toBe('error');
  });

  it('an unknown verdict value falls through to positional/cold rules', () => {
    expect(r('complete', 'rules', live('running', 'atlas', { rules: 'mystery' }))).toBe('not_built');
  });
});

describe('step 2 — positional rules (live runs only)', () => {
  // Ported from freezeGreen.test.ts › i3SafeStageState — I3 contract.
  it('overrides downstream complete → not_built when group is active', () => {
    for (const stageId of ['rules', 'concepts', 'audit', 'antibodies']) {
      expect(r('complete', stageId, live('running', 'atlas'))).toBe('not_built');
    }
  });

  it('overrides downstream stale and warning the same as complete', () => {
    expect(r('stale', 'rules', live('running', 'atlas'))).toBe('not_built');
    expect(r('warning', 'rules', live('running', 'atlas'))).toBe('not_built');
  });

  it('preserves complete for stages at or before current_stage', () => {
    for (const stageId of ['atlas', 'rules', 'concepts']) {
      expect(r('complete', stageId, live('running', 'concepts'))).toBe('complete');
    }
  });

  it('returns cold when the live group has no current_stage', () => {
    expect(r('complete', 'rules', live('running'))).toBe('complete');
  });

  it('CHANGED (I1): downstream running → not_built; queued/not_built/error unchanged', () => {
    expect(r('running', 'rules', live('running', 'atlas'))).toBe('not_built');
    expect(r('queued', 'rules', live('running', 'atlas'))).toBe('queued');
    expect(r('not_built', 'rules', live('running', 'atlas'))).toBe('not_built');
    expect(r('error', 'rules', live('running', 'atlas'))).toBe('error');
  });

  it('fail-opens when stage id or current_stage is unknown', () => {
    expect(r('complete', 'mystery', live('running', 'atlas'))).toBe('complete');
    expect(r('complete', 'rules', live('running', 'mystery'))).toBe('complete');
  });

  it('normalizes the augment alias for fast_sync current_stage', () => {
    expect(r('complete', 'catalogue', live('running', 'augment'))).toBe('complete');
    expect(r('complete', 'validation', live('running', 'augment'))).toBe('not_built');
    expect(r('complete', 'knowledge', live('running', 'augment'))).toBe('not_built');
  });

  it('group isolation: a current stage from another group never anchors this row', () => {
    expect(r('complete', 'group_reasoning', live('running', 'inferred_edges'))).toBe('complete');
  });

  it('deep_enrichment downstream override — T4 baseline scenario', () => {
    const g = live('running', 'enrichment');
    expect(r('complete', 'enrichment', g)).toBe('complete');
    for (const s of ['group_reasoning', 'clustering', 'deepening', 'deep_knowledge']) {
      expect(r('complete', s, g)).toBe('not_built');
    }
  });

  it('§9.3 #28/#29: a completed group coerces rows with no verdict to complete', () => {
    expect(r('running', 'enrichment', live('completed'))).toBe('complete');
    expect(r('idle', 'group_reasoning', live('completed'))).toBe('complete');
    expect(r('not_built', 'clustering', live('completed'))).toBe('complete');
    expect(r('queued', 'deepening', live('completed'))).toBe('complete');
  });

  it('does NOT coerce when the group is cancelled or failed', () => {
    expect(r('running', 'enrichment', live('cancelled', 'enrichment'))).toBe('running');
    expect(r('not_built', 'clustering', live('failed', 'enrichment'))).toBe('not_built');
  });

  it('running and paused groups both apply the downstream rule', () => {
    expect(r('not_built', 'clustering', live('running', 'enrichment'))).toBe('not_built');
    expect(r('complete', 'clustering', live('paused', 'enrichment'))).toBe('not_built');
  });

  it('the current stage keeps its cold state, except a queued group shows queued', () => {
    expect(r('not_built', 'catalogue', live('running', 'catalogue'))).toBe('not_built');
    expect(r('rerunning', 'catalogue', live('running', 'catalogue'))).toBe('rerunning');
    expect(r('complete', 'catalogue', live('queued', 'catalogue'))).toBe('queued');
    expect(r('running', 'catalogue', live('pausing', 'catalogue'))).toBe('running');
  });

  it('§2r: an upstream row with no verdict cannot still be running', () => {
    expect(r('running', 'inferred_edges', live('running', 'catalogue'))).toBe('complete');
    expect(r('not_built', 'inferred_edges', live('running', 'catalogue'))).toBe('not_built');
  });

  it('solo finalize runs anchor by stage name (EVIDENCE E14)', () => {
    const solo = live('running', 'concepts');
    expect(r('running', 'rules', solo)).toBe('complete');
    expect(r('complete', 'audit', solo)).toBe('not_built');
  });

  it('journal views never trigger positional rules', () => {
    expect(r('complete', 'rules', { ...journal({}), currentStage: 'atlas', phase: 'running' })).toBe('complete');
  });

  it('a view with no source returns cold', () => {
    expect(r('complete', 'rules', {})).toBe('complete');
  });
});

describe('rebuild promotion', () => {
  it('promotes running and queued to rebuilding during a rebuild', () => {
    expect(r('running', 'catalogue', live('running', 'catalogue'), { isRebuilding: true })).toBe('rebuilding');
    expect(r('complete', 'catalogue', live('queued', 'catalogue'), { isRebuilding: true })).toBe('rebuilding');
  });

  it('leaves terminal states alone during a rebuild', () => {
    expect(r('complete', 'structural', live('running', 'catalogue', { structural: 'completed' }), { isRebuilding: true })).toBe('complete');
  });
});

describe('groupRunViewsFrom', () => {
  const last = (stage_results: Record<string, string>): PipelineLastRun => ({
    source: 'journal', run_id: 'r', status: 'completed', finished_at: 1, stage_results, error: null,
  });

  it('a live run wins over the journal', () => {
    const v = groupRunViewsFrom(
      { fast_sync: null, deep_enrichment: null, finalize: run('finalize', 'running', 'atlas', {}) },
      { fast_sync: null, deep_enrichment: null, finalize: last({ antibodies: 'completed' }) },
      noLegacy,
    );
    expect(v.finalize).toEqual({ phase: 'running', currentStage: 'atlas', stageResults: {}, source: 'live' });
  });

  it('the journal is used when the group has no live run', () => {
    const v = groupRunViewsFrom(
      { fast_sync: null, deep_enrichment: null, finalize: null },
      { fast_sync: null, deep_enrichment: null, finalize: last({ antibodies: 'completed' }) },
      noLegacy,
    );
    expect(v.finalize).toEqual({ stageResults: { antibodies: 'completed' }, source: 'journal' });
    expect(v.fast_sync).toEqual({});
  });

  it('legacy props are used only when pipelineGroups is not passed at all', () => {
    const legacy = { fast_sync: { phase: 'completed' }, deep_enrichment: { currentStage: 'enrichment' }, finalize: {} };
    const v = groupRunViewsFrom(undefined, undefined, legacy);
    expect(v.fast_sync).toEqual({ phase: 'completed', currentStage: undefined, source: 'live' });
    expect(v.deep_enrichment).toEqual({ phase: 'running', currentStage: 'enrichment', source: 'live' });
    expect(v.finalize).toEqual({});
    const ignored = groupRunViewsFrom({ fast_sync: null, deep_enrichment: null, finalize: null }, undefined, legacy);
    expect(ignored.fast_sync).toEqual({});
  });
});

describe('helpers', () => {
  it('groupKeyForStage maps the 15 stages and rejects unknowns', () => {
    expect(groupKeyForStage('knowledge')).toBe('fast_sync');
    expect(groupKeyForStage('deep_knowledge')).toBe('deep_enrichment');
    expect(groupKeyForStage('antibodies')).toBe('finalize');
    expect(groupKeyForStage('mystery')).toBeNull();
  });

  it('hasTerminalVerdict reads the stage group view', () => {
    const views = { fast_sync: {}, deep_enrichment: live('running', 'clustering', { enrichment: 'completed' }), finalize: {} };
    expect(hasTerminalVerdict('enrichment', views)).toBe(true);
    expect(hasTerminalVerdict('clustering', views)).toBe(false);
    expect(hasTerminalVerdict('mystery', views)).toBe(false);
  });
});
```

- [ ] **Step 2: Run and verify failure**

Run: `cd packages/ui && npx vitest run src/components/trace/__tests__/stageResolver.test.ts`
Expected: FAIL — `Failed to resolve import "../stageResolver"`.

- [ ] **Step 3: Implement the resolver**

Create `packages/ui/src/components/trace/stageResolver.ts`:

```ts
/**
 * Phase 145 v2 (M1) — the single pipeline row resolver.
 *
 * Every row's state and stats line goes through resolveStageState. It
 * consults, in order: the state machine's terminal verdict for the stage
 * (store S1, or the journal S10 when no live run exists), the live run's
 * positional facts, then the row's cold-state value from its
 * compute*State function. Contract: §7.1 of
 * docs/Phase145_Pipeline-UI-Reliability/REFERENCE_canonical-pipeline-behavior.md.
 *
 * Replaces i3SafeStageState + promoteForRebuild. Pure — no React — so the
 * whole contract is pinned by __tests__/stageResolver.test.ts.
 */

// StageState lives in GraphEnrichmentPipeline.tsx; a type-only import
// avoids a runtime cycle (same pattern as freezeGreen.ts).
import type { StageState } from './GraphEnrichmentPipeline';
import type { PipelineGroupRuns, PipelineLastRuns } from '../../types';
import { groupForStage, normalizeFastStage, stagePositionInGroup } from './freezeGreen';

/** S1 stage_results values (REFERENCE §1.1), after normalization. */
export type StageVerdict = 'completed' | 'skipped' | 'failed' | 'user_stopped' | 'restored_from_backup';

export type GroupKey = 'fast_sync' | 'deep_enrichment' | 'finalize';

export interface GroupRunView {
  /** S1 phase. Absent for journal views and when nothing is known. */
  phase?: string;
  /** S1 current_stage by NAME — solo finalize runs re-index from 0. */
  currentStage?: string;
  stageResults?: Record<string, string>;
  /** 'live' = in-memory S1 (positional rules apply); 'journal' = last finished run (verdicts only). */
  source?: 'live' | 'journal';
}

export type GroupRunViews = Record<GroupKey, GroupRunView>;

export interface ResolveContext {
  group: GroupRunView;
  isRebuilding: boolean;
  /** From /pipeline/status zero_output_stages: verdict completed, artifact empty, empty is a defect. */
  zeroOutput: boolean;
}

export interface LegacyGroupProps {
  phase?: string;
  currentStage?: string;
}

const RUNNING: ReadonlySet<StageState> = new Set<StageState>(['running', 'rerunning', 'rebuilding']);
const PENDING: ReadonlySet<StageState> = new Set<StageState>(['queued', 'waiting']);
const COMPLETE: ReadonlySet<StageState> = new Set<StageState>(['complete', 'stale', 'warning']);

/**
 * Phases in which a live run's current_stage anchors positional rules:
 * S1 ACTIVE_STATES plus PAUSED (a paused run has not reached its
 * downstream stages either). RECOVERING is omitted — nothing fires
 * CRASH_DETECTED.
 */
export const POSITIONAL_PHASES: ReadonlySet<string> = new Set([
  'queued', 'running', 'pausing', 'paused', 'cancelling',
]);

export function normalizeVerdict(raw: string | undefined): StageVerdict | undefined {
  if (!raw) return undefined;
  if (raw === 'failed' || raw.startsWith('failed:')) return 'failed';
  if (raw === 'completed' || raw === 'skipped' || raw === 'user_stopped') return raw;
  if (raw.startsWith('restored_from_backup')) return 'restored_from_backup';
  return undefined;
}

export function groupKeyForStage(stageId: string): GroupKey | null {
  const g = groupForStage(stageId);
  if (g === 'fast') return 'fast_sync';
  if (g === 'deep') return 'deep_enrichment';
  if (g === 'finalize') return 'finalize';
  return null;
}

export function hasTerminalVerdict(stageId: string, views: GroupRunViews): boolean {
  const key = groupKeyForStage(stageId);
  if (!key) return false;
  return normalizeVerdict(views[key].stageResults?.[stageId]) !== undefined;
}

export function groupRunViewsFrom(
  live: PipelineGroupRuns | undefined,
  lastRuns: PipelineLastRuns | undefined,
  legacy: Record<GroupKey, LegacyGroupProps>,
): GroupRunViews {
  const one = (key: GroupKey): GroupRunView => {
    const run = live?.[key];
    if (run) {
      return {
        phase: run.phase,
        currentStage: run.current_stage ?? undefined,
        stageResults: run.stage_results ?? {},
        source: 'live',
      };
    }
    const last = lastRuns?.[key];
    if (last) return { stageResults: last.stage_results ?? {}, source: 'journal' };
    if (live === undefined) {
      // Callers that predate pipelineGroups (Storybook, older tests) pass
      // only phase + current stage. A current stage implies an active run.
      const { phase, currentStage } = legacy[key];
      if (phase || currentStage) {
        return { phase: phase ?? 'running', currentStage, source: 'live' };
      }
    }
    return {};
  };
  return {
    fast_sync: one('fast_sync'),
    deep_enrichment: one('deep_enrichment'),
    finalize: one('finalize'),
  };
}

function verdictState(verdict: StageVerdict, cold: StageState, zeroOutput: boolean): StageState {
  switch (verdict) {
    case 'failed':
      return 'error';
    case 'completed':
    case 'restored_from_backup':
      if (zeroOutput) return 'warning';
      // Quality signals from cold state survive a completed verdict:
      // low confidence ('warning') and partial coverage ('stale').
      return cold === 'warning' || cold === 'stale' ? cold : 'complete';
    case 'skipped':
      return RUNNING.has(cold) || PENDING.has(cold) ? 'complete' : cold;
    case 'user_stopped':
      return RUNNING.has(cold) || PENDING.has(cold) ? 'idle' : cold;
  }
}

function baseResolve(cold: StageState, stageId: string, ctx: ResolveContext): StageState {
  const { group } = ctx;

  // 1. A terminal verdict for this stage wins (live S1 or journal S10).
  const verdict = normalizeVerdict(group.stageResults?.[stageId]);
  if (verdict) return verdictState(verdict, cold, ctx.zeroOutput);

  // 2. Positional rules — live runs only, never journal data.
  if (group.source !== 'live' || !group.phase) return cold;
  // §9.3 #28/#29: a completed group has finished every stage.
  if (group.phase === 'completed') return 'complete';
  if (!POSITIONAL_PHASES.has(group.phase) || !group.currentStage) return cold;

  const stageGroup = groupForStage(stageId);
  const current = stageGroup === 'fast' ? normalizeFastStage(group.currentStage) : group.currentStage;
  if (!current || stageGroup === null || groupForStage(current) !== stageGroup) return cold;
  const pos = stagePositionInGroup(stageId);
  const cur = stagePositionInGroup(current);
  if (pos < 0 || cur < 0) return cold;

  if (pos === cur) return group.phase === 'queued' ? 'queued' : cold;
  // Downstream of the current stage: not reached in this run (I3, I1).
  if (pos > cur) return COMPLETE.has(cold) || RUNNING.has(cold) ? 'not_built' : cold;
  // Upstream: finished in this run, so it cannot still be running (§2r).
  return RUNNING.has(cold) ? 'complete' : cold;
}

export function resolveStageState(cold: StageState, stageId: string, ctx: ResolveContext): StageState {
  const s = baseResolve(cold, stageId, ctx);
  return ctx.isRebuilding && (s === 'running' || s === 'queued') ? 'rebuilding' : s;
}
```

- [ ] **Step 4: Run the tests**

Run: `cd packages/ui && npx vitest run src/components/trace/__tests__/stageResolver.test.ts && npm run typecheck`
Expected: all PASS; typecheck clean.

- [ ] **Step 5: Commit**

```bash
git add packages/ui/src/components/trace/stageResolver.ts packages/ui/src/components/trace/__tests__/stageResolver.test.ts
git commit -m "feat(ui): stageResolver — one row resolver that consults S1 first

Phase 145 v2 M1 Task 4. Pure resolver: terminal verdict (live S1 or
journal) first, then live positional rules, then the cold state.
Ports every i3SafeStageState case; downstream running rows now
resolve to not_built (I1 enforced)."
```

---

## Task 5: Dashboard data path

> **Reference: the committed code.** Where the code blocks below differ from the committed dashboard files (`247ab2fe`; review fixes `b6f17f22`, `2cecf145`; Task 6's `1f0541ec` (`useDashboardPanels.tsx`) and `de6166c4` (`useEnrichment.ts`, `useDashboardPanels.tsx`); and any later commit on the branch), the committed code at the branch head is the reference. In particular `PIPELINE_GROUPS` does more than store the runs (Task 5 review): it drops each zero-output flag whose verdict, or the run carrying it, has changed (`verdictKey`, `enrichmentReducer.ts`), so hydrate and poll dispatch `PIPELINE_GROUPS` before `PIPELINE_DURABLE`; and the rehydrate and tab-focus paths drop a response that lands after a project switch. REFERENCE §7.1 and §7.3 describe the committed behavior.

**Files:**
- Modify: `src/prep/dashboard/src/state/enrichmentReducer.ts`
- Modify: `src/prep/dashboard/src/hooks/useEnrichment.ts`
- Modify: `src/prep/dashboard/src/App.tsx` (`:465`, `:1025`)
- Modify: `src/prep/dashboard/src/hooks/useDashboardPanels.tsx` (`:63`, `:223`, `:1136`)
- Test: `src/prep/dashboard/src/state/__tests__/enrichmentReducer.pipelineGroups.test.ts` (create)

The same five-file path that §9.3 #28/#29 used to plumb `fastSyncPhase`. SSE carries the group runs but not `last_runs`/`zero_output_stages`, so those use a separate action that only hydrate and poll dispatch — an SSE event must not wipe them.

- [ ] **Step 1: Write the failing reducer test**

Create `src/prep/dashboard/src/state/__tests__/enrichmentReducer.pipelineGroups.test.ts`:

```ts
import { describe, it, expect } from 'vitest'
import type { PipelineGroupRun, PipelineLastRuns } from '@prep/ui'
import { enrichmentReducer, initialEnrichmentState } from '../enrichmentReducer'

const finalizeRun: PipelineGroupRun = {
  project_id: 'p', group: 'finalize', phase: 'running', current_stage: 'rules',
  current_stage_index: 1, total_stages: 5, started_at: 1, finished_at: null,
  error: null, stage_results: { atlas: 'completed' },
}

const lastRuns: PipelineLastRuns = {
  fast_sync: null,
  deep_enrichment: null,
  finalize: {
    source: 'journal', run_id: 'r1', status: 'completed', finished_at: 2,
    stage_results: { antibodies: 'completed' }, error: null,
  },
}

describe('enrichmentReducer — Phase 145 v2 M1 group runs', () => {
  it('starts empty', () => {
    expect(initialEnrichmentState.pipelineGroups).toEqual({ fast_sync: null, deep_enrichment: null, finalize: null })
    expect(initialEnrichmentState.pipelineLastRuns).toBeUndefined()
    expect(initialEnrichmentState.zeroOutputStages).toEqual([])
  })

  it('PIPELINE_GROUPS replaces the live group runs', () => {
    const s = enrichmentReducer(initialEnrichmentState, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: null, deep_enrichment: null, finalize: finalizeRun },
    })
    expect(s.pipelineGroups.finalize?.stage_results).toEqual({ atlas: 'completed' })
  })

  it('PIPELINE_DURABLE sets last runs and zero-output stages', () => {
    const s = enrichmentReducer(initialEnrichmentState, {
      type: 'PIPELINE_DURABLE', lastRuns, zeroOutputStages: ['enrichment'],
    })
    expect(s.pipelineLastRuns?.finalize?.stage_results.antibodies).toBe('completed')
    expect(s.zeroOutputStages).toEqual(['enrichment'])
  })

  it('an SSE-driven PIPELINE_GROUPS does not clear the durable fields', () => {
    const withDurable = enrichmentReducer(initialEnrichmentState, {
      type: 'PIPELINE_DURABLE', lastRuns, zeroOutputStages: ['enrichment'],
    })
    const s = enrichmentReducer(withDurable, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: null, deep_enrichment: null, finalize: finalizeRun },
    })
    expect(s.pipelineLastRuns).toBe(lastRuns)
    expect(s.zeroOutputStages).toEqual(['enrichment'])
  })
})
```

- [ ] **Step 2: Run and verify failure**

Run: `cd src/prep/dashboard && npx vitest run src/state/__tests__/enrichmentReducer.pipelineGroups.test.ts`
Expected: FAIL — `pipelineGroups` is undefined on the initial state.

- [ ] **Step 3: Extend the reducer**

In the `import type { … } from '@prep/ui'` block at the top, add `PipelineGroupRuns,` and `PipelineLastRuns,`.

In `EnrichmentState`, after `finalizePhase: string | undefined`:

```ts
  // Phase 145 v2 (M1): raw S1 group runs (hydrate, poll and SSE), the
  // journal's last finished run per group and the backend zero-output
  // list (hydrate and poll only — SSE carries neither). The pipeline
  // panel resolves every row from these (packages/ui stageResolver.ts).
  pipelineGroups: PipelineGroupRuns
  pipelineLastRuns: PipelineLastRuns | undefined
  zeroOutputStages: string[]
```

In `initialEnrichmentState`, after `finalizePhase: undefined,`:

```ts
  pipelineGroups: { fast_sync: null, deep_enrichment: null, finalize: null },
  pipelineLastRuns: undefined,
  zeroOutputStages: [],
```

In `EnrichmentAction`, add two members:

```ts
  | { type: 'PIPELINE_GROUPS'; payload: PipelineGroupRuns }
  | { type: 'PIPELINE_DURABLE'; lastRuns: PipelineLastRuns | undefined; zeroOutputStages: string[] }
```

In `enrichmentReducer`, directly after the `case 'SYNC_RUNNING':` block:

```ts
    case 'PIPELINE_GROUPS':
      return { ...state, pipelineGroups: action.payload }

    case 'PIPELINE_DURABLE':
      return { ...state, pipelineLastRuns: action.lastRuns, zeroOutputStages: action.zeroOutputStages }
```

The project-switch reset (`return { ...initialEnrichmentState }`, `:311`) clears the new fields with no further change.

- [ ] **Step 4: Run the reducer test**

Run: `cd src/prep/dashboard && npx vitest run src/state/__tests__/enrichmentReducer.pipelineGroups.test.ts`
Expected: PASS.

- [ ] **Step 5: Dispatch from `useEnrichment.ts`**

Change line 2 to also import the type:

```ts
import { useApiClient, type PipelineStatus, type PipelineGroupRuns, type KnowledgeEmbeddingStatus, type RebuildScope } from '@prep/ui'
```

Add a module-level helper directly above the `/**` doc comment that introduces `_hydratePipelineStatus` ("Pure helper that dispatches every slice…"), so the comment stays attached to its function:

```ts
/** Phase 145 v2 (M1): the three S1 group runs from a status or SSE payload. */
function _groupRuns(ps: Pick<PipelineStatus, 'fast_sync' | 'deep_enrichment' | 'finalize'>): PipelineGroupRuns {
  return {
    fast_sync: ps.fast_sync ?? null,
    deep_enrichment: ps.deep_enrichment ?? null,
    finalize: ps.finalize ?? null,
  }
}
```

In `_hydratePipelineStatus`, directly after its `SYNC_RUNNING` dispatch (the one ending `finalizePhase: ps.finalize?.phase ?? undefined,\n  })`):

```ts
  // Phase 145 v2 (M1): raw group runs + durable fields for the row resolver.
  dispatch({ type: 'PIPELINE_GROUPS', payload: _groupRuns(ps) })
  dispatch({ type: 'PIPELINE_DURABLE', lastRuns: ps.last_runs, zeroOutputStages: ps.zero_output_stages ?? [] })
```

In `refreshStageDataFromPipeline` (the poll path), directly after its `SYNC_RUNNING` dispatch and before the `// Finalize group running — poll path…` comment, add the same two dispatches.

In the SSE effect, directly after its `SYNC_RUNNING` dispatch (the one with `finalizePhase: pipelineEvent.finalize?.phase ?? undefined,`):

```ts
    // Phase 145 v2 (M1): live group runs only — SSE carries no last_runs.
    dispatch({ type: 'PIPELINE_GROUPS', payload: _groupRuns(pipelineEvent) })
```

- [x] **Step 5b: Pre-existing `current_stage` type errors — already landed in `014bd021`, skip**

Fixed ahead of M1 in `014bd021` (2026-10-09); do not re-apply. The dashboard's `tsc` had failed since `4ac5bc2f` (2026-06-22, the Phase 145 I3 fix): `PipelineGroupRun.current_stage` is `string | null`, but the reducer's `fastCurrentStage` / `deepCurrentStage` are `string | undefined` — six TS2322 errors, and `npm run build` (`tsc && vite build`) stopped at the typecheck. `014bd021` added `?? undefined` at all six sites in `useEnrichment.ts` (two each in `_hydratePipelineStatus`, `refreshStageDataFromPipeline` and the SSE effect). Step 5's anchors are the `SYNC_RUNNING` dispatches, not these lines, so Step 5 applies unchanged on top of it.

Check before starting this task: `git merge-base --is-ancestor 014bd021 HEAD` exits 0, and `cd src/prep/dashboard && npx tsc --noEmit` exits 0 on the base.

- [ ] **Step 6: Pass through `App.tsx` and `useDashboardPanels.tsx`**

`App.tsx`: after `finalizePhase,` at `:465` (the `useEnrichment` destructure) **and** after `finalizePhase,` at `:1025` (the panel props object), add, matching each block's indentation:

```ts
    pipelineGroups,
    pipelineLastRuns,
    zeroOutputStages,
```

`useDashboardPanels.tsx`: in the `@prep/ui` type import (next to `type RulesStatus,` at `:63`) add `type PipelineGroupRuns,` and `type PipelineLastRuns,`. In the props interface after `finalizePhase?: string` (`:223`):

```ts
  /** Phase 145 v2 (M1): see enrichmentReducer. */
  pipelineGroups?: PipelineGroupRuns
  pipelineLastRuns?: PipelineLastRuns
  zeroOutputStages?: string[]
```

In the `<GraphEnrichmentPipeline` JSX after `finalizePhase={p.finalizePhase}` (`:1136`):

```tsx
          pipelineGroups={p.pipelineGroups}
          pipelineLastRuns={p.pipelineLastRuns}
          zeroOutputStages={p.zeroOutputStages}
```

(These props do not exist on the component until Task 6; do Steps 6–7 of this task after Task 6 Step 2, or expect the dashboard typecheck to fail until then.) As executed, Task 5 landed the `App.tsx` and props-interface parts; the three JSX attributes are finished in Task 6 Step 8, and `src/prep/dashboard/src/hooks/__tests__/useDashboardPanels.pipelineSlices.test.ts` fails once the component declares a prop the panel does not forward.

- [ ] **Step 7: Test and typecheck the dashboard**

Run: `cd src/prep/dashboard && npx vitest run && npx tsc --noEmit`
Expected: all PASS; `tsc` exits 0 (after Task 6 Step 2).

- [ ] **Step 8: Commit**

```bash
git add src/prep/dashboard/src/state/enrichmentReducer.ts src/prep/dashboard/src/state/__tests__/enrichmentReducer.pipelineGroups.test.ts src/prep/dashboard/src/hooks/useEnrichment.ts src/prep/dashboard/src/App.tsx src/prep/dashboard/src/hooks/useDashboardPanels.tsx
git commit -m "feat(dashboard): carry raw group runs, journal last runs and zero-output list to the pipeline panel"
```

---

## Task 6: Wire the resolver into `GraphEnrichmentPipeline`

**Files:** (Step 8 also modifies `src/prep/dashboard/src/hooks/useDashboardPanels.tsx`: the three `<GraphEnrichmentPipeline>` attributes deferred from Task 5 Step 6)
- Modify: `packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx` (imports `:16`, `:19`; props interface; destructure; the `promoteForRebuild` const at `:1088–:1089`; 30 call sites; freeze-green loop at `:1776`)
- Modify: `packages/ui/src/components/trace/freezeGreen.ts` (delete `i3SafeStageState`, `:136–:203`)
- Modify: `packages/ui/src/components/trace/__tests__/freezeGreen.test.ts` (delete the ported `i3SafeStageState` block, `:274–end`)
- Modify: `packages/ui/src/components/trace/__tests__/statsSafeState.test.ts` (source pin follows the rename)

- [ ] **Step 1: Point the source pins at the new call and watch them fail**

`statsSafeState.test.ts` source-pins two things that M1 changes:

- **§9.3 #30/#33** — every stage id appears in at least two resolver calls (badge + stats).
- **§9.3 #34 PR-G** — every stats line computes `safeState` through the same rebuild promotion as its badge (today: `i3SafeStageState(promoteForRebuild(…))`). After M1 both badge and stats call `resolveRow`, which applies the promotion itself, so the invariant becomes "every stats line computes `safeState` with `resolveRow`" — the badge/stats divergence PR-G fixed becomes structurally impossible rather than pinned by convention.

Apply both edits with:

```bash
python3 - <<'PY'
from pathlib import Path
t = Path("packages/ui/src/components/trace/__tests__/statsSafeState.test.ts")
s = t.read_text()

# §9.3 #30/#33 pin: follow the rename.
s = s.replace("findI3SafeStageStateArgs", "findResolveRowArgs")
s = s.replace("I3_SAFE_STAGE_STATE_CALLS", "RESOLVE_ROW_CALLS")
s = s.replace(r"const opener = /\bi3SafeStageState\s*\(/g;", r"const opener = /\bresolveRow\s*\(/g;")
s = s.replace("'%s — appears in ≥ 2 i3SafeStageState callsites (badge + stats safeState)'",
              "'%s — appears in ≥ 2 resolveRow callsites (badge + stats safeState)'")

# §9.3 #34 PR-G pin: same promotion path as the badge = same resolver call.
start = s.index("  it.each(STAGE_IDS)(\n    '%s — stats safeState computation wraps raw state in promoteForRebuild',")
end = s.index("  it('every IIFE body with a safeState running/rebuilding branch has BOTH literals'")
s = s[:start] + """  it.each(STAGE_IDS)(
    '%s — stats safeState is computed by resolveRow (same promotion path as the badge)',
    (stageId) => {
      // Phase 145 v2 (M1): the badge and the stats line both call
      // resolveRow, which applies the rebuild promotion itself, so they
      // cannot diverge the way the PR-G bug did.
      const re = new RegExp(`const safeState\\\\s*=\\\\s*resolveRow\\\\(\\\\s*'${stageId}'`);
      expect(SRC).toMatch(re);
    },
  );

""" + s[end:]
s = s.replace("describe('Stats IIFE promoteForRebuild wrap (§9.3 #34 PR-G)'",
              "describe('Stats IIFE uses the badge resolver (§9.3 #34 PR-G, Phase 145 v2 M1)'")

# PRG-TQ-3 naming convention: follow the rename.
s = s.replace(r"const re = /const\s+(\w+)\s*=\s*i3SafeStageState\s*\(/g;",
              r"const re = /const\s+(\w+)\s*=\s*resolveRow\s*\(/g;")
s = s.replace("violations.push(`Found 'const ${m[1]} = i3SafeStageState(' — expected 'safeState'`);",
              "violations.push(`Found 'const ${m[1]} = resolveRow(' — expected 'safeState'`);")
t.write_text(s)
PY
```

Run: `cd packages/ui && npx vitest run src/components/trace/__tests__/statsSafeState.test.ts`
Expected: FAIL — the 15 "≥ 2 resolveRow callsites" cases and the 15 "computed by resolveRow" cases, because the component still calls `i3SafeStageState`.

- [ ] **Step 2: Props, destructure, imports**

Imports — replace line 16 and add the resolver import below it:

```ts
import { shouldApplyFreezeGreen } from './freezeGreen';
import { groupKeyForStage, groupRunViewsFrom, hasTerminalVerdict, resolveStageState } from './stageResolver';
```

Add `PipelineGroupRuns, PipelineLastRuns` to the `import type { … } from '../../types';` list on line 19.

In `GraphEnrichmentPipelineProps`, after `finalizePhase?: string;`:

```ts
  /** Phase 145 v2 (M1): live S1 group runs (/pipeline/status + SSE). When
   *  passed, every row resolves from these; the phase/current-stage props
   *  above are only a fallback for callers that don't pass it. */
  pipelineGroups?: PipelineGroupRuns;
  /** Phase 145 v2 (M1): journal's last finished run per group with no live run. */
  pipelineLastRuns?: PipelineLastRuns;
  /** Phase 145 v2 (M1): completed stages whose artifact is empty where empty is a defect. */
  zeroOutputStages?: string[];
```

In the component's destructure, after `finalizePhase,`:

```ts
  pipelineGroups,
  pipelineLastRuns,
  zeroOutputStages,
```

- [ ] **Step 3: Replace `promoteForRebuild` with `resolveRow`**

Replace these two lines (`:1088–:1089`):

```ts
  const promoteForRebuild = (s: StageState): StageState =>
    isRebuilding && (s === 'running' || s === 'queued') ? 'rebuilding' : s;
```

with:

```ts
  // ── Phase 145 v2 (M1): one resolver for every row ─────────
  // Every row's state and stats line resolve through resolveRow, which
  // consults the state machine's verdict (live, or the journal after a
  // restart), then the live run's position, then the cold state, and
  // applies the rebuild promotion described above. Replaces the
  // i3SafeStageState + promoteForRebuild pair (both deleted in M1).
  const groupViews = groupRunViewsFrom(pipelineGroups, pipelineLastRuns, {
    fast_sync: { phase: fastSyncPhase, currentStage: fastCurrentStage },
    deep_enrichment: { phase: deepEnrichmentPhase, currentStage: deepCurrentStage },
    finalize: { phase: finalizePhase, currentStage: finalizeCurrentStageId },
  });
  const zeroOutputSet = new Set(zeroOutputStages ?? []);
  const resolveRow = (stageId: EnrichmentStageId, cold: StageState): StageState => {
    const key = groupKeyForStage(stageId);
    if (!key) return cold;
    return resolveStageState(cold, stageId, {
      group: groupViews[key],
      isRebuilding,
      zeroOutput: zeroOutputSet.has(stageId),
    });
  };
```

- [ ] **Step 4: Run the codemod over the 30 call sites**

Every site has the shape `i3SafeStageState(promoteForRebuild(<expr>), '<stage_id>', <anchor>, <phase>)`, where `<expr>` may itself contain balanced parentheses (the group-reasoning IIFE, `finStageState(…)`). This rewrite was dry-run on a copy of the file at `3596543a`: 30 matches, 0 left over, nested IIFE intact.

```bash
perl -0pi -e 's/i3SafeStageState\(promoteForRebuild(\((?:[^()]++|(?1))*\)), \x27([a-z_]+)\x27, [A-Za-z]+, [A-Za-z]+\)/"resolveRow(\x27$2\x27, " . substr($1,1,-1) . ")"/ge' packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx
```

Verify:

```bash
grep -c "i3SafeStageState(" packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx   # expect 0
grep -c "resolveRow('" packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx        # expect 30
grep -n "promoteForRebuild(" packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx  # expect no output
```

Example of the result: `state: i3SafeStageState(promoteForRebuild(structuralState), 'structural', fastCurrentStage, fastSyncPhase)` becomes `state: resolveRow('structural', structuralState)`, and `const safeState = i3SafeStageState(promoteForRebuild(finStageState('rules', false)), 'rules', finalizeCurrentStageId, finalizePhase);` becomes `const safeState = resolveRow('rules', finStageState('rules', false));`. The `safeState` names are kept, so the two "Not run is guarded" source pins in `statsSafeState.test.ts` keep holding.

- [ ] **Step 5: Freeze-green must not repaint a verdict**

During a rebuild, `START` has cleared `stage_results`, so any verdict present is from the current run. In the freeze-green loop, change:

```ts
      if (shouldApplyFreezeGreen({
```

to:

```ts
      // Phase 145 v2 (M1): never repaint a row the state machine has a
      // verdict for — during a rebuild that verdict is from this run.
      if (!hasTerminalVerdict(stage.id, groupViews) && shouldApplyFreezeGreen({
```

- [ ] **Step 6: Delete `i3SafeStageState` and its ported tests**

```bash
python3 - <<'PY'
from pathlib import Path
fg = Path("packages/ui/src/components/trace/freezeGreen.ts")
s = fg.read_text()
start = s.index("/**\n * Phase 145 I3 — second leak path.")
end = s.index("export function shouldApplyFreezeGreen")
fg.write_text(s[:start] + s[end:])

t = Path("packages/ui/src/components/trace/__tests__/freezeGreen.test.ts")
s = t.read_text()
start = s.index("  // ── i3SafeStageState — second leak path")
t.write_text(s[:start].rstrip("\n") + "\n});\n")
s = t.read_text().replace("  i3SafeStageState,\n", "")
t.write_text(s)
PY
grep -rn "i3SafeStageState" packages/ui/src src/prep/dashboard/src --include=*.ts --include=*.tsx
```

Expected from the grep: matches only inside comments (prose in `GraphEnrichmentPipeline.behavioral.test.tsx`, `useEnrichment.ts`, `useDashboardPanels.tsx` describing the history) — no import, no call. `npm run typecheck` in Step 7 is the hard check: any surviving import of the deleted symbol fails it. The deleted cases now live in `stageResolver.test.ts` (Task 4).

- [ ] **Step 7: Run every UI test, typecheck and lint**

Run: `cd packages/ui && npx vitest run && npm run typecheck && npm run lint`
Expected: vitest and typecheck PASS. `npm run lint` reports the same 3 errors and 4 warnings as before M1 — all pre-existing, none in files this plan touches (`FolderTree.tsx` irregular whitespace ×3; exhaustive-deps warnings in `ArchitectureDiagramDetail.tsx`, `Toast.tsx`, `useCancelToast.ts`). Vitest passes in full, including the untouched `GraphEnrichmentPipeline.behavioral.test.tsx` (legacy-prop path: every fixture keeps its expected `data-stage-state`; checked fixture-by-fixture during planning — CA5, CG, V3, V4, Fixture C/E/F/G and the phase-completed loops all resolve as before).

- [ ] **Step 8: Finish Task 5 Steps 6–7 now, then commit** — add `pipelineGroups={p.pipelineGroups}`, `pipelineLastRuns={p.pipelineLastRuns}` and `zeroOutputStages={p.zeroOutputStages}` right after `finalizePhase={p.finalizePhase}` in `useDashboardPanels.tsx`, replacing the Task 5 marker comment there; check with `grep -n 'pipelineGroups={p.pipelineGroups}' src/prep/dashboard/src/hooks/useDashboardPanels.tsx`, then run Task 5 Step 7 (its `useDashboardPanels.pipelineSlices.test.ts` forwarding pins stop being skipped once the props exist).

```bash
git add packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx packages/ui/src/components/trace/freezeGreen.ts packages/ui/src/components/trace/__tests__/freezeGreen.test.ts packages/ui/src/components/trace/__tests__/statsSafeState.test.ts src/prep/dashboard/src/hooks/useDashboardPanels.tsx
git commit -m "refactor(ui): every pipeline row resolves through stageResolver

Phase 145 v2 M1 Task 6. The 30 i3SafeStageState(promoteForRebuild(x))
call sites become resolveRow(id, x) via a verified codemod; rows now
consult the state machine's verdict (live or journal) before cold
state. Freeze-green no longer repaints a row with a verdict.
i3SafeStageState is deleted; its contract moved to stageResolver."
```

---

## Task 7: Behavioral tests for the new paths

**Files:**
- Test: `packages/ui/src/components/trace/__tests__/GraphEnrichmentPipeline.resolver.test.tsx` (create)

These render the real component (no resolver mock), so they pin the wiring as well as the resolver.

- [ ] **Step 1: Write the tests**

```tsx
/**
 * Phase 145 v2 (M1) — the pipeline panel resolves rows from S1.
 *
 * R1 §2n after a restart (journal verdict, 0 antibodies) → complete.
 * R2 §2l Thread A (completed + empty artifact) → warning.
 * R3 failed verdict from an older daemon ("failed: …") → error.
 * R4 §2r stale running flags → exactly one running row per group.
 * R5 freeze-green does not repaint a verdict during a rebuild.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { GraphEnrichmentPipeline } from '../GraphEnrichmentPipeline';
import type { GraphEnrichmentPipelineProps } from '../GraphEnrichmentPipeline';
import type { PipelineGroupRun, PipelineLastRuns } from '../../../types';

afterEach(() => cleanup());

const FAST = ['structural', 'inferred_edges', 'catalogue', 'validation', 'knowledge'];
const DEEP = ['enrichment', 'group_reasoning', 'clustering', 'deepening', 'deep_knowledge'];
const FIN = ['atlas', 'rules', 'concepts', 'audit', 'antibodies'];
const allCompleted = (ids: string[]) => Object.fromEntries(ids.map((i) => [i, 'completed']));

const run = (
  group: string,
  phase: PipelineGroupRun['phase'],
  current: string | null,
  results: Record<string, string>,
): PipelineGroupRun => ({
  project_id: 'p', group, phase, current_stage: current, current_stage_index: 0,
  total_stages: 5, started_at: 1, finished_at: null, error: null, stage_results: results,
});

const noGroups = { fast_sync: null, deep_enrichment: null, finalize: null };

const base: GraphEnrichmentPipelineProps = {
  trace: { enabled: true, exists: true, building: false, counts: { nodes: 120, edges: 340 }, last_build_at: null },
  onStopRebuild: () => {},
  fastCollapsed: false,
  deepCollapsed: false,
  finalizeCollapsed: false,
  pipelineGroups: noGroups,
};

const stateOf = (id: string) =>
  screen.getByTestId(`pipeline-stage-row-${id}`).getAttribute('data-stage-state');

describe('GraphEnrichmentPipeline — rows resolve from S1 (Phase 145 v2 M1)', () => {
  it('R1: after a restart, a journal-completed stage with 0 antibodies renders complete, not "Not run"', () => {
    const lastRuns: PipelineLastRuns = {
      fast_sync: null,
      deep_enrichment: null,
      finalize: {
        source: 'journal', run_id: 'r1', status: 'completed', finished_at: 2,
        stage_results: allCompleted(FIN), error: null,
      },
    };
    render(<GraphEnrichmentPipeline {...base} pipelineLastRuns={lastRuns} antibodiesStatus={{ count: 0 }} />);
    expect(stateOf('antibodies')).toBe('complete');
    expect(screen.getByTestId('pipeline-stage-row-antibodies')).not.toHaveTextContent('Not run');
  });

  it('R2: completed enrichment with an empty artifact renders warning', () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        pipelineGroups={{ ...noGroups, deep_enrichment: run('deep_enrichment', 'completed', null, allCompleted(DEEP)) }}
        zeroOutputStages={['enrichment']}
        epistemic={{ enabled: true, enriched_nodes: 0, avg_confidence: 0, running: false }}
      />,
    );
    expect(stateOf('enrichment')).toBe('warning');
    expect(stateOf('clustering')).toBe('complete');
  });

  it('R3: a "failed: <detail>" verdict renders error', () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        pipelineGroups={{ ...noGroups, finalize: run('finalize', 'failed', 'rules', { atlas: 'completed', rules: 'failed: boom' }) }}
      />,
    );
    expect(stateOf('rules')).toBe('error');
  });

  it('R4: stale running flags cannot put two rows of a group in a running state', () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        pipelineGroups={{ ...noGroups, fast_sync: run('fast_sync', 'running', 'catalogue', { structural: 'completed', inferred_edges: 'completed' }) }}
        inferredEdgesRunning
        augmenting
        fastKnowledgeBuilding
      />,
    );
    const running = FAST.filter((id) => ['running', 'rerunning', 'rebuilding'].includes(stateOf(id) ?? ''));
    expect(running).toEqual(['catalogue']);
    expect(stateOf('inferred_edges')).toBe('complete');
    expect(stateOf('knowledge')).toBe('not_built');
  });

  it('R5: during a rebuild, freeze-green does not repaint a zero-output warning green', () => {
    const deepDone = { ...noGroups, deep_enrichment: run('deep_enrichment', 'completed', null, allCompleted(DEEP)) };
    const epistemic = { enabled: true, enriched_nodes: 0, avg_confidence: 0, running: false };
    const { rerender } = render(<GraphEnrichmentPipeline {...base} pipelineGroups={deepDone} epistemic={epistemic} />);
    expect(stateOf('enrichment')).toBe('complete'); // remembered by wasCompleteRef
    rerender(
      <GraphEnrichmentPipeline
        {...base}
        pipelineGroups={deepDone}
        epistemic={epistemic}
        zeroOutputStages={['enrichment']}
        barrier={{ active: true, reason: 'rebuild' }}
      />,
    );
    expect(stateOf('enrichment')).toBe('warning');
  });
});
```

- [ ] **Step 2: Run them**

Run: `cd packages/ui && npx vitest run src/components/trace/__tests__/GraphEnrichmentPipeline.resolver.test.tsx`
Expected: PASS (Tasks 4 and 6 are in place). If a case fails, run it against `git stash` of Task 6 to confirm it fails *without* the wiring — each of R1–R5 should fail on the pre-M1 component; if one passes there it is not pinning anything and must be tightened.

- [ ] **Step 3: Commit**

```bash
git add packages/ui/src/components/trace/__tests__/GraphEnrichmentPipeline.resolver.test.tsx
git commit -m "test(ui): pin the S1-first row resolution in the rendered panel"
```

---

## Task 8: Harness invariant I16 — row state agrees with terminal verdicts

**Files:**
- Modify: `tools/phase145_uat/invariants.py` (new function before `ALL_INVARIANTS` at `:538`; register it; I3 skips solo finalize-stage runs, Step 3b)
- Test: `tests/test_phase145_invariants.py` (new cases; update the two id-set assertions at `:661` and `:691`)

I14 reads a row's **text**; nothing reads its **state** against `stage_results` (EVIDENCE E25).

- [ ] **Step 1: Write the failing tests**

In `tests/test_phase145_invariants.py`, add `I16_row_state_matches_terminal_verdict,` to the import list, then append:

```python
# ── I16: row state agrees with terminal verdicts (Phase 145 v2 M1) ──


def test_I16_fires_when_completed_verdict_row_is_not_built(page: Page) -> None:
    page.set_content(_html(_row("antibodies", "not_built")))
    api = {"finalize": {"phase": "completed", "stage_results": {"antibodies": "completed"}}}
    r = I16_row_state_matches_terminal_verdict(page, api)
    assert not r.passed
    assert r.evidence["failures"][0]["stage_id"] == "antibodies"
    assert r.evidence["failures"][0]["expected_canon"] == "complete"


def test_I16_fires_when_prefixed_failed_verdict_row_is_complete(page: Page) -> None:
    page.set_content(_html(_row("rules", "complete")))
    api = {"finalize": {"phase": "failed", "stage_results": {"rules": "failed: boom"}}}
    r = I16_row_state_matches_terminal_verdict(page, api)
    assert not r.passed
    assert r.evidence["failures"][0]["expected_canon"] == "failed"


def test_I16_passes_for_warning_and_error_rows(page: Page) -> None:
    page.set_content(_html(_row("enrichment", "warning"), _row("clustering", "error")))
    api = {"deep_enrichment": {"phase": "failed", "stage_results": {
        "enrichment": "completed", "clustering": "failed"}}}
    assert I16_row_state_matches_terminal_verdict(page, api).passed


def test_I16_quiet_for_skipped_and_user_stopped(page: Page) -> None:
    page.set_content(_html(_row("concepts", "not_built"), _row("audit", "idle")))
    api = {"finalize": {"phase": "cancelled", "stage_results": {
        "concepts": "skipped", "audit": "user_stopped"}}}
    assert I16_row_state_matches_terminal_verdict(page, api).passed


def test_I16_quiet_for_rows_in_a_paused_group(page: Page) -> None:
    page.set_content(_html(_row("enrichment", "paused")))
    api = {"deep_enrichment": {"phase": "paused", "stage_results": {"enrichment": "completed"}}}
    assert I16_row_state_matches_terminal_verdict(page, api).passed


def test_I16_passes_without_stage_results(page: Page) -> None:
    page.set_content(_html(_row("structural", "complete")))
    assert I16_row_state_matches_terminal_verdict(page, _idle_api()).passed
```

Update the three registry pins in the same file:

- both id-set assertions (`:661`, `:691`): `{"I1", "I2", "I3", "I13", "I14", "I15"}` → `{"I1", "I2", "I3", "I13", "I14", "I15", "I16"}`;
- in `test_run_all_returns_partial_failures`, add `assert results["I16"].passed` after the I15 assertion;
- in `test_all_invariants_registry_includes_i14_and_i15` (`:1091`), add `assert "I16_row_state_matches_terminal_verdict" in names` and change `assert len(ALL_INVARIANTS) == 6  # I1, I2, I3, I13, I14, I15` to `assert len(ALL_INVARIANTS) == 7  # I1, I2, I3, I13, I14, I15, I16`.

- [ ] **Step 2: Run and verify failure**

Run: `.venv/bin/pytest tests/test_phase145_invariants.py -v -k "I16 or run_all"`
Expected: FAIL — `ImportError: cannot import name 'I16_row_state_matches_terminal_verdict'`.

- [ ] **Step 3: Implement**

In `tools/phase145_uat/invariants.py`, directly before `ALL_INVARIANTS = (`:

```python
# ── I16 ───────────────────────────────────────────────────────────


# Terminal verdicts with exactly one acceptable canon row state. "skipped"
# and "user_stopped" are absent on purpose: their row depends on cold
# state by design (REFERENCE §7.1).
_VERDICT_TO_CANON: dict[str, str] = {
    "completed": "complete",
    "restored_from_backup": "complete",
    "failed": "failed",
}


def I16_row_state_matches_terminal_verdict(
    page: Page, api: dict[str, Any]
) -> InvariantResult:
    """A row whose live stage_results verdict is terminal renders the
    matching canon state: completed / restored_from_backup → complete
    (incl. stale/warning), failed or "failed: <detail>" → failed.

    Complements I14, which reads the row's text: I16 reads
    data-stage-state, so a badge that disagrees with S1 fires even when
    the text is fine (REFERENCE §7.5 #7, Phase 145 v2 M1).

    Quiet on rows with no verdict, on "skipped"/"user_stopped", and on
    rows of a paused/pausing group (the row renders "paused"). Reads
    live group stage_results only — never last_runs.
    """
    label = "row state agrees with the stage's terminal verdict"
    verdicts = _flat_stage_results(api)
    if not verdicts:
        return InvariantResult("I16", label, True, {})
    paused_groups = {
        g for g in GROUPS if (api.get(g) or {}).get("phase") in ("paused", "pausing")
    }
    failures = []
    for row in _scrape_rows(page):
        sid = row["stage_id"]
        if STAGE_TO_GROUP.get(sid) in paused_groups:
            continue
        raw = verdicts.get(sid)
        if raw is None:
            continue
        verdict = "failed" if raw.startswith("failed:") else raw
        expected = _VERDICT_TO_CANON.get(verdict)
        if expected is None:
            continue
        actual = DOM_STATE_TO_CANON.get(row["state"], "unknown")
        if actual != expected:
            failures.append({
                "stage_id": sid,
                "api_verdict": raw,
                "row_state": row["state"],
                "expected_canon": expected,
                "actual_canon": actual,
            })
    return InvariantResult(
        "I16", label, not failures, {"failures": failures} if failures else {}
    )
```

Register it — `ALL_INVARIANTS` gains a last entry:

```python
    I15_no_percent_chip_exceeds_100,
    I16_row_state_matches_terminal_verdict,
)
```

Update the module docstring's invariant map (it lists I13–I15 near `:46`) with: `I16 → Phase 145 v2 M1 (row state disagrees with a terminal stage_results verdict)`.

- [ ] **Step 3b: I3 skips a solo finalize-stage run (A6)**

`status()` surfaces a solo Regenerate through the `finalize` slot with `group` set to its stage id. The resolver gives such a run verdicts only (A6), so no positional rule reaches the rows after the solo stage; before M1, `i3SafeStageState` anchored on the solo stage and I3 agreed. In `I3_downstream_not_complete`'s loop, directly after the `ACTIVE_PIPELINE_PHASES` check:

```python
        # Phase 145 M1 (A6): a solo finalize-stage run (group = its stage
        # id) anchors no positional rule: its downstream rows resolve from cold state.
        if slot.get("group") not in (None, group):
            continue
```

Append to `tests/test_phase145_invariants.py`, after the I3 cases:

```python
def test_I3_skips_a_solo_finalize_stage_run(page: Page) -> None:
    # A6: rows after a solo Regenerate's stage resolve from cold state.
    page.set_content(
        _html(
            _row("atlas", "complete"),
            _row("rules", "complete"),
            _row("concepts", "running", current=True),
            _row("audit", "complete"),
            _row("antibodies", "complete"),
        )
    )
    api = {"finalize": {"group": "concepts", "phase": "running", "current_stage": "concepts"}}
    assert I3_downstream_not_complete(page, api).passed
    # The finalize group run itself still anchors.
    api["finalize"]["group"] = "finalize"
    assert not I3_downstream_not_complete(page, api).passed
```

- [ ] **Step 4: Run the whole invariant suite**

Run: `.venv/bin/pytest tests/test_phase145_invariants.py tests/test_phase145_run_session.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add tools/phase145_uat/invariants.py tests/test_phase145_invariants.py
git commit -m "feat(uat): I16 — row state agrees with terminal stage_results verdicts"
```

---

## Task 9: Put the ownership contract in the code

**Files:**
- Modify: `src/prep/services/pipeline/state_machine.py` (module docstring; the `group` field comment)

- [ ] **Step 1: Extend the module docstring**

Append inside the module docstring, after the transition diagram:

```
Ownership (Phase 145, 2026-10-06):
    This machine is the canonical store for "is the group's run active",
    "which stage is current" and "how did each stage end in this run"
    (``stage_results``; failure detail in ``stage_errors``). The journal
    (pipeline_journal) mirrors verdicts durably; /pipeline/status serves
    both; the dashboard resolves rows from them
    (packages/ui/src/components/trace/stageResolver.ts).

    The ownership table and behavior matrix are in
    docs/Phase145_Pipeline-UI-Reliability/REFERENCE_canonical-pipeline-behavior.md.
    Update it when you add a state, an event or a stage_results value.

    Known gaps (ROADMAP M2): the skip, resume and hydration paths write
    stage_results and current_stage_index directly instead of through an
    Event; RECOVERING and CRASH_DETECTED / RECOVERY_* have no callers.
```

- [ ] **Step 2: Fix the stale field comment**

```python
    group: str  # "fast_sync" | "deep_enrichment" | "finalize", or a stage id for solo runs
```

- [ ] **Step 3: Verify and commit**

Run: `.venv/bin/pytest tests/test_pipeline_state_machine.py -q && .venv/bin/ruff check src/prep/services/pipeline/state_machine.py`
Expected: PASS, clean.

```bash
git add src/prep/services/pipeline/state_machine.py
git commit -m "docs(pipeline): state the state machine's ownership contract in code"
```

---

## Task 10: Verify end to end, then live

> **Executed 2026-10-18.** All six steps were run; the record is in [`SCORECARD_uat_m1_2026-10-18.md`](SCORECARD_uat_m1_2026-10-18.md).
> - **Steps 1–3:** 0 new suite failures; payload smoke passed.
> - **Step 4:** I1/I2/I3/I13/I14/I15 held in all five ops. I16 had 0 failures over 199 evaluated polls; this is reconstructed, because passes are not recorded (harness H4). The three 2026-07-22 desyncs are explained, and no unintended M1 regression was found.
> - **Step 5:** the restart check passed on three projects.
> - **Follow-ups** (scorecard §Follow-ups):
>   - **P1:** D7 is M1 rendering the pre-existing ROADMAP §9 backend pair (re-dispatch under PAUSING; the stuck-slot reset recorded as a user stop). The row reads idle while a worker runs after Resume.
>   - **P2:** a post-completion flicker from a cached pre-completion status snapshot.
>   - **H1–H6:** harness hardening.

No code. Each step records its output in the PR description.

- [ ] **Step 1: Full suites**

```bash
.venv/bin/pytest tests/ -q -p no:cacheprovider
cd packages/ui && npx vitest run && npm run typecheck && npm run lint && cd ../..
cd src/prep/dashboard && npx vitest run && npx tsc --noEmit && cd ../../..
.venv/bin/ruff check src/ tools/ && .venv/bin/mypy src/
```

Ruff and mypy are not clean on `main` (at `3596543a`: 62 ruff findings in the four backend files this plan touches; 7 mypy errors in `state_machine.py` + `pipeline.py`), so judge them by diff against the execution base `4505e0b6` (A10): M1 adds exactly one ruff finding (the deliberate `UP006`, Task 1) and no mypy errors. Tests: judge by diff against a full-suite run on `4505e0b6`, which already fails more than the four `tests/test_pipeline_journal.py` tests Task 2 Step 5 lists (among them `tests/test_pipeline_stage_endpoint.py::test_cancel_unknown_group_returns_400`, ROADMAP §9); lint keeps the 3 `FolderTree.tsx` errors (Task 6 Step 7). A failure not in that baseline is a regression.

- [ ] **Step 2: Restart the daemon before any live check**

There is no hot reload: the old `stage_results` / status code stays in memory and will silently pass checks it should fail. Restart with `scripts/dev.sh --kill` then `scripts/dev.sh`. If a Code-tab session has `mcp-remote` attached to the daemon's SSE, the daemon may need `kill -9` to exit.

- [ ] **Step 3: Payload smoke**

```bash
curl -s localhost:8400/projects/<project_id>/pipeline/status | python3 -c "import sys,json; d=json.load(sys.stdin)['data']; print(sorted(d), d['last_runs'], d['zero_output_stages'])"
```

Expected: keys include `last_runs` and `zero_output_stages`. `last_runs` has an entry for each group with no in-memory run whose latest journal run finished (A12), provided no group is running (A4), there is no reset barrier or the entry keeps only `failed` verdicts under one (A9), and the group has no newer wipe stamp: its `rebuild_wiped_at.json` stamp, if any, is older than that run's finish (a `finalize.<stage>` stamp drops only that stage's verdict). Every other group is `null`; REFERENCE §6.6 lists the rules.

- [ ] **Step 4: Live UAT session**

PowerMateReborn is the baseline subject (HomeColab is too slow for iteration). Project id: `6955793f-d824-4e1c-8cb6-417a08bd6669`.

```bash
.venv/bin/python -m tools.phase145_uat.run_session \
  --project-id 6955793f-d824-4e1c-8cb6-417a08bd6669 \
  --iterations 1 \
  --output docs/Phase145_Pipeline-UI-Reliability/SCORECARD_uat_m1_$(date +%F).md
```

Expected against `SCORECARD_uat_revalidation_2026-07-22.md`: I16 zero failures; I1/I3 no worse; the three desyncs recorded there (`group_reasoning` stale spinner, `clustering` api_running_dom_not_running, `atlas` dom-running-while-api-idle) gone or explained.

- [ ] **Step 5: Restart check (the §2n/§2l regression the journal fixes)**

With the dashboard open on a project whose finalize group has finished, restart the daemon. After reload: antibodies (and any other finished finalize stage) still render complete, not "Not run"; a stage in `zero_output_stages` renders warning both before and after the restart.

- [ ] **Step 6: Update the corpus**

Mark this proposal **executed** (with commit SHAs), update README §2a/§2n/§2r/§2l status lines, add the M1 SCORECARD row to the README index, and tick M1 in the roadmap.

---

## Self-review (run before handing off)

**Spec coverage** — goal clause → task: verdict before cold state → Tasks 4, 6; journal after restart → Tasks 2, 5, 6; "failed" renders failed → Tasks 1, 4; zero output where required → Tasks 2, 4, 6; no two spinners → Task 4 (positional rules), Task 7 R4, Task 8 harness; contract in code → Task 9.

**Placeholder scan** — no TBD/TODO; every code step carries code; every run step has the command and the expected result. Task 10 Step 3's `<project_id>` is an operator input, not a placeholder in the change.

**Type consistency** — `GroupRunView`, `GroupRunViews`, `ResolveContext`, `PipelineGroupRuns`, `PipelineLastRuns`, `resolveStageState`, `resolveRow`, `groupRunViewsFrom`, `groupKeyForStage`, `hasTerminalVerdict`, `normalizeVerdict` are defined in Tasks 3–4 and used with the same names and signatures in Tasks 5–7. Reducer actions `PIPELINE_GROUPS` / `PIPELINE_DURABLE` match between Task 5's test and implementation. Python: `_journal_last_runs`, `_zero_output_stages`, `_ZERO_OUTPUT_DEFECT_COUNT_KEYS`, `I16_row_state_matches_terminal_verdict` match their tests.

---

## Risk register

| # | Risk | Mitigation |
|---|---|---|
| R1 | A zero-output `warning` makes its group rollup "mixed" (REFERENCE §7.4). Visible change. | Intended: the header stops claiming complete. Called out in the PR. |
| R2 | Journal verdicts describe a run whose outputs were later changed by a reset. | `last_runs` is all null while any group runs (A4). Under a reset barrier only `failed` verdicts are kept, and an entry with none left is null (A9). A journal run that finished at or before its group's `rebuild_wiped_at.json` stamp is not served (the stamp is written before the wipe, so a tie counts as before it); the group stamp is written by `_wipe_rebuild_caches` on forced Fast and Deep rebuilds (Task 2 follow-up). A forced solo finalize-stage run stamps only its own stage (`finalize.<stage>`), and a verdict that finished at or before its stage's stamp is dropped, so a Regenerate of one stage never hides another stage's verdict, an unrelated failure included; an entry that drop leaves empty is null (M1 Task 2 hardening). The journal is also cleared by `index_destroy_project` on full reset. |
| R3 | Downstream `running` → `not_built` (I1) hides a genuinely running downstream worker. | Dispatch is strictly sequential (E13); a running downstream worker would itself be the bug. I1 has never been observed failing in the other direction. |
| R4 | Verdict `completed` overrides a cold `not_built` that was honestly "artifact missing". | That case is exactly what `zero_output_stages` reports for the defect stages; for the others an empty artifact is a valid result. |
| R5 | Old daemons send neither `last_runs` nor `zero_output_stages` nor `stage_errors`. | All three are optional end to end; the UI falls back to today's behavior. |
| R6 | SSE replaces `pipelineGroups` more often than before → extra renders. | Same cadence as the existing `SYNC_RUNNING` dispatch from the same handler. |
| R7 | The codemod regex misses a future call-site shape. | Verification greps in Task 6 Step 4 fail loudly (expect 0 / 30). |
| R8 | Solo finalize-stage runs are keyed by stage id. `status()` surfaces one through the `finalize` slot only while it is active or paused, and it is journaled under that id, so `get_latest_run(pid, "finalize")` does not see it. | A finalize stage's verdict is the newest finished run's that covered it: the finalize group run's or a solo Regenerate's (M1 review fix U1). While the solo run is active or paused it alone fills the slot and contributes verdicts only, with no positional rules, so the other finalize rows get no verdict from the slot and resolve from cold state (A6); harness I3 skips such a slot to match (Task 8 Step 3b). Once it ends, `status()` overlays its verdict onto a copy of a terminal finalize group run's `stage_results` when it finished after that run, newest per stage; a failed verdict brings its `stage_errors` detail and any other verdict drops the old one. The group run's record and phase are unchanged. With no finalize run in memory, `last_runs.finalize` applies the same rule to the journal: each finalize stage's own latest row (`get_latest_run(pid, stage)`) that finished after the finalize entry replaces that stage's verdict, under the same wipe-stamp and legacy-cancel rules (R2). So a retry that fixes a failed stage renders `complete`, and a failed forced Regenerate (whose files U15 deleted) renders `error`, before and after a restart alike. Not covered: with no finalize run served (none in memory, and finalize's latest journal row missing, unfinished or finished at or before its group wipe stamp), solo rows are not served and the row falls back to its cold state (ROADMAP §9). |
| R9 | `user_stopped` → `idle` could hide a stage that is genuinely running after a cancel. | A user cancel reaches CANCELLED in the same `_cancel_group` call (EVIDENCE §1a, E10 note), so nothing runs in that group afterwards. Exception: `_advance_pipeline`'s stuck-slot reset (ROADMAP §9) writes `user_stopped` while the run carries on, so the retried stage's row renders `idle` while it runs, until its own verdict replaces it. The write is a pre-existing defect and is not fixed in M1; the `idle` row is the resolver reading it (REFERENCE §1.1). **Fixed 2026-10-18 (P1, SCORECARD D7):** the reset carries its own marker and writes no verdict, so the exception is gone. |
| R10 | A paused live run anchors positional rules and restart hydration pauses by default, so after a restart the rows downstream of the paused stage render `not_built` although their prior-run artifacts are on disk (A7). Hydration also pauses a run that failed past its group's first stage (any partial state hydrates), and the hydrated run hides the group's journal row, so the failed stage renders as the paused run's current stage, not `error` (final review). | Accepted for M1: those stages have not run in the paused run, and harness I3 counts paused as active, so the panel and the harness agree. Pinned through `pipelineGroups` by Task 7 R6. The hidden failure is not fixed in M1: ROADMAP §9 records it with a candidate fix (carry the journal's `failed` verdict for the resume stage into the hydrated run). |

## Scrutiny prompts (for the independent pass)

1. Is there any reachable state in which a live run's `stage_results` holds a verdict for its **current** stage? (The resolver lets the verdict win.) **Answered: yes, and two paths outlast a brief window** (the scrutiny's condensed answer named only the brief ones: freshness and disabled skips, restore, `user_stopped` while CANCELLING). `_advance_pipeline`'s stuck-slot reset leaves `user_stopped` on the retried stage of a RUNNING run, so its row renders `idle` while it runs (pre-existing write, ROADMAP §9). A worker skip reported while PAUSING writes `"skipped"` on the still-current stage, which `_on_build_transition` re-dispatches at once with the verdict set (ROADMAP §9), and Resume again unless a skip on the run's last stage has settled the run (REFERENCE §1.1), so it renders `complete` while it re-runs (the verdict since M1 1c, the re-dispatch pre-existing). **Both long paths fixed 2026-10-18 (P1):** the reset writes nothing, and a completion under PAUSING advances the index without a dispatch.
2. Does any consumer outside the dashboard (MCP tools, CLI, `playwright_smoke.py`, the docs-site demos) read `stage_results` values or the removed `"failed: …"` prefix?
3. Is `_ZERO_OUTPUT_DEFECT_COUNT_KEYS` complete and correct, especially `knowledge` for projects with a deliberately empty knowledge scope? (ROADMAP DEC-2.)
4. With `last_runs` suppressed under a barrier, can a stuck barrier (§2v) make the panel look *worse* than today after a restart? (Today it shows cold state in the same situation; confirm the parity.) **Answered by A9:** the scrutiny confirmed parity, and `last_runs` no longer suppresses everything under a barrier: with nothing running it keeps the `failed` verdicts (`pipeline.py:769–774` at `7a8f6157`), so a stuck barrier shows the failure that explains it, as `error` (through StageRow's `error && isRebuilding` branch for rows in a rebuild barrier's scope, A8); the other rows keep their cold state, as before.
5. Do the Storybook stories still render meaningful states through the legacy-prop fallback?
6. Run the R1–R5 behavioral tests against the pre-M1 component: do they all fail? Any that pass are not pinning the change.

## Dry-run verification record (2026-10-06/07)

> **Counts as of 2026-10-07, at `3596543a`; not re-counted.** They describe this plan's code blocks applied to that base, before the v2.1 amendments, the review fixes and the hardening, all of which added tests. The execution on `phase145-m1` ran its suites per task; Task 10 Step 1 records the final counts (A10).

Tasks 1–8 were applied to scratch exports — every code block **verbatim, extracted from this file by script**; the few edits specified as exact strings in prose (Task 6 Step 1 renames, Task 8 registry pins, Task 5 Step 5b) applied exactly as written — to scratch exports of `3596543a` (`git archive` / `git ls-files | tar` into the session scratchpad; the working tree and git state were not touched), and the suites were run there. What was and was not exercised:

| Area | Result |
|---|---|
| Task 4 resolver, alone | 35/35 resolver tests pass; `tsc --noEmit` clean |
| Tasks 3 + 4 + 6 + 7 (whole `packages/ui`) | **38 files, 513/513 tests pass**; `tsc` clean; ESLint identical to `main` (3 pre-existing errors, 4 warnings, none in touched files) |
| Codemod | 30 replacements, 0 `i3SafeStageState(` and 0 `promoteForRebuild(` left (after fixing a comment in this plan that itself contained those strings) |
| Existing behavioral suite under the new resolver | 37/37 pass unchanged (legacy-prop path) |
| New behavioral tests R1–R5 against the **pre-M1** component | 5/5 fail — each pins the change. R4 reproduces §2r: four fast-sync rows running at once |
| R5 with only the freeze-green guard removed | fails at the guard's assertion (warning repainted complete) — the guard is pinned |
| Task 5 (dashboard) + Step 5b | 6 files, 34/34 tests pass (incl. new reducer test); `tsc --noEmit` exits 0 |
| Tasks 1 + 2 + 8 (backend + harness) | 324/324 in the state-machine, M1, invariants and run_session files; 405 passed across the wider set, with only the 4 pre-existing `test_pipeline_journal.py` failures |
| New backend tests against **pre-M1** code | Task 1 integration test fails at `stage_results["rules"] == "failed"`; Task 2 tests fail at import |
| Lint / types, backend | mypy: no new errors (7 pre-existing). Ruff: one new finding, the deliberate `UP006` (Task 1 Step 7) |

Defects the dry-run found **in this plan**, all fixed above before commit: a third harness registry pin (`len(ALL_INVARIANTS) == 6`) the plan had missed; a second source pin in `statsSafeState.test.ts` (§9.3 #34 PR-G `promoteForRebuild` wrap) the plan had missed; a ruff `C420` in Task 2's helper; a self-matching comment that broke Task 6's verification grep; a helper placement that would have detached a JSDoc; wrong "lint/type clean" expectations on files that are not clean on `main`.

Pre-existing defects it surfaced, **not caused by M1**: the dashboard `tsc` (and so `npm run build`) had failed since `4ac5bc2f` — since fixed ahead of M1 in `014bd021` (Task 5 Step 5b now only records it); four `test_pipeline_journal.py` tests fail on `main` (roadmap parking lot).

Not exercised by the dry-run: Task 9 (docstring only), Task 10 (needs the live daemon and dashboard), Storybook rendering, and anything requiring a real pipeline run.

## Cross-references

- Evidence: [`EVIDENCE_2026-10-06_code-reverification.md`](EVIDENCE_2026-10-06_code-reverification.md)
- Contract: [`REFERENCE_canonical-pipeline-behavior.md`](REFERENCE_canonical-pipeline-behavior.md) §1.1, §4, §7, §8
- Roadmap: [`ROADMAP_state-ownership_2026-10-06.md`](ROADMAP_state-ownership_2026-10-06.md)
- Superseded: [`PROPOSAL_state-machine-re-centering-v1.md`](PROPOSAL_state-machine-re-centering-v1.md), scrutiny [`SCRUTINY_v1_state-machine-re-centering.md`](SCRUTINY_v1_state-machine-re-centering.md)
- Prior art for the data path: §9.3 #28/#29 (`fastSyncPhase` plumbing); for the resolver: Phase 145 I3 (`freezeGreen.ts`)
