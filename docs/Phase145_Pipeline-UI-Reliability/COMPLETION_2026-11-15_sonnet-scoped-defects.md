# Phase 145 scoped defects: completion record

Date: 2026-11-15.
Branch: `claude/musing-dubinsky-6a76d4`.
Local implementation commit: `6fc799bf`.
Scope: stale test fixture triage and F-87c checkpoint creation. No daemon, live project, website or launch configuration was touched.

## Fixture triage

All five failures from the handoff were reproduced on this branch at `3596543a` with the exact command in the scoped handoff: 5 failed in 1.11 s. The branch was then rebased onto local `main` at `605e9430`. The tests use the main checkout's Python virtual environment with `PYTHONPATH="$PWD/src:$PWD"` so they load this worktree's code.

* `test_no_checkpoint_for_safe_stage`: stale test. Commit `dabe45b5` intentionally expanded checkpoint coverage to every trace-producing stage for stop/pause recovery; `a2cf9322` and `tests/test_checkpoint_stages.py` extended that contract. Replaced with `test_checkpoint_for_structural_stage` and a negative unknown-stage case. Coverage was not removed.
* `test_start_group_writes_journal`, `test_cancel_writes_journal`, `test_resume_crashed_run`: stale fixtures. The unregistered project id was `locked`, so the real guard refused START. The tests now register a real temporary embedded project and use its actual id. The real orchestrator, build boundary, scheduler and journal remain in use; only worker construction is replaced. The test asserts the real start/cancel calls succeed. `test_worker_factory_legacy_name_is_canonical` checks that patching the compatibility re-export affects the canonical class too.
* `test_cancel_unknown_group_returns_400`: stale test. `pipeline_cancel` deliberately shares the route with ProgressManager's extensible task types. An absent `not_a_group` task returns 409 `NOT_RUNNING`. Changed to `test_cancel_unknown_group_is_a_task_type_miss`; added real ProgressManager coverage for `index_build`, `trace_build`, `knowledge_build` and `delta_build`. No route or API behavior changed, so no product approval or API contract revision was needed.

Changed files: `tests/test_pipeline_journal.py`, `tests/test_pipeline_stage_endpoint.py`.

## Pre-rebuild checkpoint

`create_pre_rebuild_checkpoint(index_dir, checkpoint_id)` copies the established `TRACE_FILES` set into the `pre_rebuild_*` namespace. It rejects other checkpoint ids. Empty checkpoints remove their new directory, matching ordinary checkpoint cleanup.

The legacy `create_checkpoint(idx_dir, "pre_rebuild_<ts>", "pre_rebuild")` caller delegates only when the id carries the `pre_rebuild_` prefix. Other unknown ordinary stages return `None`. `pre_rebuild` was not added to `CHECKPOINT_STAGES`, so RecoveryManager's stage-set consumer is unchanged. The shared copy helper retains the existing file-copy behavior.

Focused coverage in `tests/test_pre_rebuild_checkpoint.py` checks:

* `test_pre_rebuild_checkpoint_copies_trace_files`: copied bytes survive a source-file overwrite.
* `test_existing_rebuild_call_uses_pre_rebuild_entry_point`: the existing caller works without weakening ordinary stage gating.
* `test_empty_pre_rebuild_checkpoint_leaves_no_empty_directory`: empty snapshot cleanup.
* `test_pre_rebuild_entry_point_rejects_other_namespaces`: explicit namespace validation.
* `test_rebuild_start_saves_trace_before_existing_stage_wipe`: real `_wipe_rebuild_caches` followed by the real catalogue stage wipe; structural's atomic-overwrite output is retained and catalogue's original bytes remain in the checkpoint.
* `test_f84_selects_newest_actual_pre_rebuild_over_golden`: the real existing F-84 selection chooses the newest actual pre-rebuild checkpoint over `_golden`. This is an existing-behavior regression test on temporary state, not a change to rollback semantics.

Changed files: `src/prep/services/pipeline_checkpoint.py`, `tests/test_pre_rebuild_checkpoint.py`. REFERENCE §5.3 and its changelog record the behavior change.

## Test outcomes

```bash
PYTHONPATH="$PWD/src:$PWD" /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest tests/test_pre_rebuild_checkpoint.py tests/test_pipeline_journal.py tests/test_pipeline_stage_endpoint.py tests/test_checkpoint_stages.py tests/test_queue_active_tasks.py -q
```

Outcome: 72 passed, 1 Pydantic deprecation warning, in 2.11 s. The final rerun also passed: 72 passed, 1 warning in 2.18 s. This is a focused suite, not a full-suite claim.

```bash
PYTHONPATH="$PWD/src:$PWD" /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest tests/test_pipeline_orchestrator.py -q
```

Outcome: 98 passed, 1 Pydantic deprecation warning, in 14.89 s.

```bash
PYTHONPATH="$PWD/src:$PWD" /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest tests/test_recovery_manager.py tests/test_orchestrator_single_stage.py -q
```

Outcome: 27 passed and 1 failed: `TestCleanShutdownMarker::test_check_marker_read_only`. Its isolated rerun passed, 1 passed in 0.52 s. A separate recovery-file rerun reproduced the file-order failure (16 passed, 1 failed in 0.63 s): an earlier test sets `recovery._clean_shutdown_snapshot_taken`, and this file has no fixture resetting it or `_clean_shutdown_at_startup`, so the marker check reads the startup snapshot instead of its temporary directory. This is a separate stale-fixture diagnosis, not a checkpoint regression; neither the test nor recovery code was changed here.

```bash
/Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/ruff check tests/test_pre_rebuild_checkpoint.py tests/test_pipeline_stage_endpoint.py
```

Outcome: all checks passed. `git diff --check` passed. Ruff's selected F/E9 check on the checkpoint module passed. The wider existing files retain pre-existing style findings (legacy typing annotations and unused imports in `test_pipeline_journal.py`); this task did not clean unrelated code.

## Deferred orchestrator work

Tasks 2, 4 and 5 were not implemented. Their product changes are in `src/prep/services/pipeline/orchestrator.py`, owned by the main session's M3c work. No nonoverlapping tested patch is claimed. Drain timeout should ultimately call `cancel_live_runs(project_id, revert=False)`, not introduce a broad `cancel` alias. Solo Regenerate and U22 require coordination with rebuild ownership and cancel semantics.

The checkpoint copies established trace files only. DEC-8's explicit Stop confirmation, attempt-owned file manifest and conflict handling belong to the coordinated rebuild work. No whole-index overlay was added, and M3a/M3c proposals were not edited.
