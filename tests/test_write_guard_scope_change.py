"""Write Guard must not treat a SCOPE change as data loss.

Incident (Halbert, 2026-09-18 — wedged since 2026-09-09):

    Stage structural would shrink trace_nodes.jsonl from 24664 to 15698
    records (64% of original) (allowed up to 14% shrinkage given
    workload deletions)

Halbert's ``trace.ignore_patterns`` gained ``tests`` / ``tests/**``.
That removed 458 on-disk files worth 10,842 nodes from the walk — a
legitimate, user-requested 44% reduction.  ``_compute_allowed_shrink_ratio``
derives its budget solely from *changeset deletions* (files that vanished
from disk), so it allowed only 14% and blocked the write.

The orchestrator then restored the checkpoint and reported the stage
``completed`` anyway, so every later incremental run repeated the cycle:
the graph froze at 2026-09-08 while manifests kept advancing.

The missing signal is that shrinkage is *explained* when the vanished
records belong to files the current run no longer indexes.  These tests
pin that: records attributable to out-of-scope files are expected loss,
records attributable to in-scope files are still real loss.
"""
from __future__ import annotations

import json
from pathlib import Path

from prep.services.pipeline_integrity import (
    FileSnapshot,
    IntegrityGuard,
    StageSnapshot,
    scope_explained_shrink_ratio,
)


def _write_nodes(path: Path, per_file: dict[str, int]) -> None:
    """Write a trace_nodes.jsonl with ``count`` records per file_path."""
    with open(path, "w", encoding="utf-8") as f:
        for file_path, count in per_file.items():
            for i in range(count):
                f.write(json.dumps({
                    "id": f"{file_path}::{i}",
                    "file_path": file_path,
                    "kind": "function",
                }) + "\n")


def _guard_with_pre(pre_records: int) -> IntegrityGuard:
    guard = IntegrityGuard()
    pre = StageSnapshot(project_id="proj", stage_id="structural")
    pre.files["trace_nodes.jsonl"] = FileSnapshot(
        path="/tmp/trace_nodes.jsonl",
        exists=True,
        size_bytes=1_000_000,
        record_count=pre_records,
    )
    guard._snapshots[("proj", "structural")] = pre
    return guard


def _post(post_records: int) -> dict[str, FileSnapshot]:
    return {
        "trace_nodes.jsonl": FileSnapshot(
            path="/tmp/trace_nodes.jsonl",
            exists=True,
            size_bytes=500_000,
            record_count=post_records,
        )
    }


# ── the pure attribution helper ──────────────────────────────────────


def test_records_of_newly_excluded_files_are_explained(tmp_path):
    """Nodes belonging to files the run no longer walks are expected loss."""
    nodes = tmp_path / "trace_nodes.jsonl"
    _write_nodes(nodes, {"src/a.py": 3, "src/b.py": 3, "tests/t.py": 4})

    ratio = scope_explained_shrink_ratio(nodes, {"src/a.py", "src/b.py"})

    assert ratio == 0.4  # 4 of 10 records belong to the excluded tests/ file


def test_nothing_excluded_explains_nothing(tmp_path):
    """Every file still in scope → no shrinkage is explained by scope."""
    nodes = tmp_path / "trace_nodes.jsonl"
    _write_nodes(nodes, {"src/a.py": 5, "src/b.py": 5})

    ratio = scope_explained_shrink_ratio(nodes, {"src/a.py", "src/b.py"})

    assert ratio == 0.0


def test_missing_pre_file_explains_nothing(tmp_path):
    """No pre-state to attribute → never manufacture an allowance."""
    assert scope_explained_shrink_ratio(tmp_path / "absent.jsonl", {"src/a.py"}) == 0.0


def test_empty_scope_explains_nothing(tmp_path):
    """Safety: an empty in-scope set means 'we don't know', not 'all gone'.

    If the stage manifest were missing or unreadable, treating every
    record as out-of-scope would hand back a 100% allowance and disable
    the guard on exactly the run where something went wrong.
    """
    nodes = tmp_path / "trace_nodes.jsonl"
    _write_nodes(nodes, {"src/a.py": 5, "src/b.py": 5})

    assert scope_explained_shrink_ratio(nodes, set()) == 0.0


def test_records_without_file_path_explain_nothing(tmp_path):
    """A data file whose records carry no file_path yields no allowance."""
    nodes = tmp_path / "trace_modules.jsonl"
    with open(nodes, "w", encoding="utf-8") as f:
        for i in range(10):
            f.write(json.dumps({"id": f"m{i}", "name": "mod"}) + "\n")

    assert scope_explained_shrink_ratio(nodes, {"src/a.py"}) == 0.0


# ── the regression the incident actually needs ───────────────────────


def test_halbert_scope_shrink_is_not_blocked():
    """The exact Halbert numbers must pass once scope is accounted for.

    24,664 → 15,698 records is a 36% shrink.  Changeset deletions only
    justify 14%, but 10,842 of the 24,664 pre-records (44%) belong to
    files the run no longer indexes.  44% explained > 36% actual, so the
    write is legitimate and must not block.
    """
    guard = _guard_with_pre(24_664)
    deletion_allowance = 0.14
    scope_allowance = 10_842 / 24_664  # ≈ 0.4396

    blocked, reason = guard.should_block_stage_completion(
        "proj", "structural", _post(15_698),
        allowed_shrink_ratio=max(deletion_allowance, scope_allowance),
    )

    assert blocked is False, reason


def test_same_shrink_without_scope_change_still_blocks():
    """Discriminator: identical shrink, nothing newly excluded → blocks.

    This is what stops the fix from becoming a blanket bypass — the
    guard must still catch a parser regression that drops a third of the
    graph while every file is still in scope.
    """
    guard = _guard_with_pre(24_664)

    blocked, reason = guard.should_block_stage_completion(
        "proj", "structural", _post(15_698),
        allowed_shrink_ratio=max(0.14, 0.0),
    )

    assert blocked is True
    assert "24664" in reason and "15698" in reason


# ── the orchestrator must DERIVE that allowance, not be handed it ────


def _write_changeset(idx_dir: Path, *, added=(), deleted=(), unchanged=()):
    (idx_dir / "changeset.json").write_text(json.dumps({
        "version": 1,
        "run_id": "run-test",
        "base_run_id": "run-base",
        "added": list(added),
        "modified": [],
        "deleted": list(deleted),
        "unchanged": list(unchanged),
    }))


def _write_manifest(idx_dir: Path, name: str, in_scope: list[str]) -> None:
    (idx_dir / name).write_text(json.dumps({
        "format_version": "2.0",
        "stage_id": "structural",
        "file_hashes": dict.fromkeys(in_scope, "deadbeef"),
    }))


def _orch():
    from prep.services.pipeline.orchestrator import PipelineOrchestrator
    return PipelineOrchestrator.__new__(PipelineOrchestrator)


def test_scope_allowance_is_derived_from_manifest_and_checkpoint(tmp_path):
    """The Halbert shape: few deletions, but a whole tree left the scope.

    Deletions alone justify only the 0.10 baseline.  The checkpoint's
    copy of trace_nodes.jsonl shows 4 of 10 records belong to tests/,
    which the new manifest no longer lists — so 40% of the shrink is
    already explained and the allowance must reflect that.
    """
    idx_dir = tmp_path / "idx"
    ckpt = tmp_path / "ckpt"
    idx_dir.mkdir()
    ckpt.mkdir()

    _write_changeset(idx_dir, added=["new.py"], unchanged=["src/a.py", "src/b.py"])
    _write_manifest(idx_dir, "trace_manifest.json", ["src/a.py", "src/b.py"])
    _write_nodes(ckpt / "trace_nodes.jsonl",
                 {"src/a.py": 3, "src/b.py": 3, "tests/t.py": 4})

    orch = _orch()
    result = orch._compute_allowed_shrink_ratio(
        idx_dir, stage_id="structural", pre_state_dir=ckpt,
    )

    assert abs(result - 0.4) < 0.001


def test_deletion_allowance_wins_when_larger(tmp_path):
    """Scope is unchanged but half the files were deleted — keep the
    bigger, deletion-derived budget rather than clamping to scope."""
    idx_dir = tmp_path / "idx"
    ckpt = tmp_path / "ckpt"
    idx_dir.mkdir()
    ckpt.mkdir()

    _write_changeset(idx_dir, deleted=["d1.py", "d2.py"], unchanged=["src/a.py", "src/b.py"])
    _write_manifest(idx_dir, "trace_manifest.json", ["src/a.py", "src/b.py"])
    _write_nodes(ckpt / "trace_nodes.jsonl", {"src/a.py": 5, "src/b.py": 5})

    orch = _orch()
    result = orch._compute_allowed_shrink_ratio(
        idx_dir, stage_id="structural", pre_state_dir=ckpt,
    )

    assert abs(result - (0.5 * 1.5 + 0.10)) < 0.001


def test_without_scope_inputs_behaviour_is_unchanged(tmp_path):
    """Called the old way, the allowance is exactly what it always was."""
    _write_changeset(tmp_path, added=["a.py"], unchanged=["b.py"])
    orch = _orch()
    assert orch._compute_allowed_shrink_ratio(tmp_path) == 0.10


# ── the check must hand the scope context down ───────────────────────


def test_write_guard_check_passes_scope_context(tmp_path, monkeypatch):
    """``_write_guard_check`` must give the allowance its scope inputs.

    The two are wired through a ``try/except Exception`` that swallows
    everything, so a silent regression here is invisible: the guard
    would quietly fall back to the deletion-only budget and Halbert
    would re-wedge.  Asserting the call happened — and carried both
    ``stage_id`` and the checkpoint dir — is what pins that.
    """
    from prep.core import project_registry
    from prep.services import project_helpers
    from prep.services.pipeline.stages import StageId
    from prep.services.pipeline_journal import journal

    idx_dir = tmp_path / "idx"
    ckpt = tmp_path / "ckpt"
    idx_dir.mkdir()
    ckpt.mkdir()
    _write_nodes(idx_dir / "trace_nodes.jsonl", {"src/a.py": 3})
    _write_nodes(ckpt / "trace_nodes.jsonl", {"src/a.py": 3, "tests/t.py": 4})
    _write_manifest(idx_dir, "trace_manifest.json", ["src/a.py"])

    monkeypatch.setattr(project_helpers, "require_project", lambda pid: object())
    monkeypatch.setattr(project_registry, "project_index_dir", lambda proj: idx_dir)
    monkeypatch.setattr(
        journal, "get_run",
        lambda rid: type("E", (), {"checkpoint_path": str(ckpt)})(),
    )

    seen: dict = {}
    orch = _orch()
    orch._force_from_start_runs = set()

    def _spy(idx, **kwargs):
        seen.update(kwargs)
        seen["idx_dir"] = idx
        return 1.0  # wide enough that nothing blocks

    monkeypatch.setattr(orch, "_compute_allowed_shrink_ratio", _spy)

    run = type("R", (), {"project_id": "proj", "journal_run_id": "run-1"})()
    orch._write_guard_check(run, StageId.STRUCTURAL)

    assert seen, "_compute_allowed_shrink_ratio was never reached"
    assert seen.get("stage_id") == "structural"
    assert seen.get("pre_state_dir") is not None, (
        "the checkpoint holds the only pre-stage copy of the data file — "
        "without it no shrinkage can be attributed to a scope change"
    )
    assert Path(seen["pre_state_dir"]) == ckpt


# ── a rejected stage must not look like a clean one ──────────────────


class _Recorder:
    """Stand-in for the pipeline file logger."""

    def __init__(self) -> None:
        self.entries: list[tuple[str, str]] = []

    def log(self, stage: str, message: str) -> None:
        self.entries.append((stage, message))

    @property
    def messages(self) -> list[str]:
        return [m for _stage, m in self.entries]


def _blocking_orch(tmp_path, monkeypatch):
    """An orchestrator whose next guard check is guaranteed to block."""
    from prep.core import project_registry
    from prep.services import project_helpers
    from prep.services.pipeline_integrity import (
        FileSnapshot,
        StageSnapshot,
        integrity_guard,
    )

    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    _write_nodes(idx_dir / "trace_nodes.jsonl", {"src/a.py": 3})

    pre = StageSnapshot(project_id="proj", stage_id="structural")
    pre.files["trace_nodes.jsonl"] = FileSnapshot(
        path=str(idx_dir / "trace_nodes.jsonl"),
        exists=True, size_bytes=999_999, record_count=100,
    )
    integrity_guard._snapshots[("proj", "structural")] = pre

    monkeypatch.setattr(project_helpers, "require_project", lambda pid: object())
    monkeypatch.setattr(project_registry, "project_index_dir", lambda proj: idx_dir)

    orch = _orch()
    orch._force_from_start_runs = set()
    monkeypatch.setattr(orch, "_compute_allowed_shrink_ratio", lambda idx, **kw: 0.0)
    return orch, idx_dir


def test_recovered_rejection_is_not_logged_as_ok(tmp_path, monkeypatch):
    """A restore is not a success — the log must not say "Write guard: OK".

    This is the line the user reads.  Halbert's structural stage was
    rejected and rolled back, and the very next log line was
    ``Write guard: OK``, followed by ``fast_sync completed in 10.6s``.
    """
    from prep.services.pipeline.stages import StageId

    orch, _ = _blocking_orch(tmp_path, monkeypatch)
    monkeypatch.setattr(orch, "_attempt_write_guard_recovery",
                        lambda *a, **k: True)

    pfl = _Recorder()
    orch._write_guard_check(
        type("R", (), {"project_id": "proj", "journal_run_id": None})(),
        StageId.STRUCTURAL, pfl,
    )

    assert "Write guard: OK" not in pfl.messages, (
        f"a rolled-back stage reported clean: {pfl.messages}"
    )
    assert any("REJECTED" in m.upper() for m in pfl.messages), pfl.messages


def test_clean_stage_still_logs_ok(tmp_path, monkeypatch):
    """Discriminator: a stage that really did commit still logs OK."""
    from prep.services.pipeline.stages import StageId
    from prep.services.pipeline_integrity import (
        FileSnapshot,
        StageSnapshot,
        integrity_guard,
    )

    orch, idx_dir = _blocking_orch(tmp_path, monkeypatch)
    # Re-seed a pre-flight the current file does NOT shrink against.
    pre = StageSnapshot(project_id="proj", stage_id="structural")
    pre.files["trace_nodes.jsonl"] = FileSnapshot(
        path=str(idx_dir / "trace_nodes.jsonl"),
        exists=True, size_bytes=1, record_count=3,
    )
    integrity_guard._snapshots[("proj", "structural")] = pre

    pfl = _Recorder()
    orch._write_guard_check(
        type("R", (), {"project_id": "proj", "journal_run_id": None})(),
        StageId.STRUCTURAL, pfl,
    )

    assert "Write guard: OK" in pfl.messages


# ── a rollback must not leave the manifest describing a lost graph ───


def test_rollback_restores_the_previous_manifest(tmp_path):
    """The manifest must travel with the data it describes.

    F-67 renames the stale manifest to ``.f67_pending`` *before* the
    checkpoint is taken, so the manifest is not in the checkpoint set
    (Halbert: "Checkpoint: created ... (12 files)", then "RESTORED 12
    files").  The rollback put the old nodes back but left the *new*
    manifest in place — 1,623 freshly-hashed files describing a graph
    that no longer existed.  Downstream stages diffed against it, saw
    nothing to do, and no-opped in milliseconds.
    """
    from prep.services.pipeline.recovery import (
        reconcile_stage_manifest_after_rollback,
    )

    (tmp_path / "trace_manifest.json").write_text(
        json.dumps({"file_hashes": {"src/a.py": "new"}}))
    (tmp_path / "trace_manifest.json.f67_pending").write_text(
        json.dumps({"file_hashes": {"src/a.py": "old", "tests/t.py": "old"}}))

    reconcile_stage_manifest_after_rollback(tmp_path, "structural")

    restored = json.loads((tmp_path / "trace_manifest.json").read_text())
    assert restored["file_hashes"] == {"src/a.py": "old", "tests/t.py": "old"}
    assert not (tmp_path / "trace_manifest.json.f67_pending").exists()


def test_rollback_without_backup_removes_the_new_manifest(tmp_path):
    """No previous manifest → the stage must read as incomplete.

    Leaving the new manifest would claim a completed stage over data
    that was just rolled back.
    """
    from prep.services.pipeline.recovery import (
        reconcile_stage_manifest_after_rollback,
    )

    (tmp_path / "trace_manifest.json").write_text(
        json.dumps({"file_hashes": {"src/a.py": "new"}}))

    reconcile_stage_manifest_after_rollback(tmp_path, "structural")

    assert not (tmp_path / "trace_manifest.json").exists()


def test_rollback_reconcile_is_safe_for_unknown_stage(tmp_path):
    """An unmapped stage id is a no-op, not an error."""
    from prep.services.pipeline.recovery import (
        reconcile_stage_manifest_after_rollback,
    )

    reconcile_stage_manifest_after_rollback(tmp_path, "not_a_stage")
