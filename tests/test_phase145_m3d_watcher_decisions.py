"""Phase 145 M3d — the auto-run watcher records why it fired or did not.

Before M3d the watcher's decisions lived only in log lines: a refused
trigger, a throttle, a coverage cooldown or the untraceable-set backoff
left nothing a user or agent could query, which is how §2q ("auto-run
never fired") went undiagnosed for weeks. AutoRebuildWatcher now keeps
its last DECISION_HISTORY_MAX decisions and status() (served by
GET /projects/{id}/watch/status) returns them, newest last.

Each decision: {"at", "source", "action", "reason", ...detail}.
source: debounce | coverage | watchdog | deep_check.
action: fired | refused | deferred | skipped | repaired | error.

Contract: REFERENCE_canonical-pipeline-behavior.md §6.5.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from prep.core.watcher import AutoRebuildWatcher


@pytest.fixture
def watcher_setup(tmp_path: Path):
    """Minimal watcher with a repo policy, enabled but not started."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "main.py").write_text("def main(): pass\n")
    idx_dir = tmp_path / "index"
    idx_dir.mkdir()
    (idx_dir / "repo_policy.json").write_text(json.dumps({
        "version": "1.0",
        "repo_root": str(repo),
        "include_globs": ["**/*.py"],
        "exclude_globs": [],
    }))
    trigger = MagicMock(return_value=True)
    is_building = MagicMock(return_value=False)
    watcher = AutoRebuildWatcher(
        repo_root=repo,
        index_dir=idx_dir,
        on_trigger_build=trigger,
        is_building=is_building,
        debounce_ms=100,
        min_rebuild_gap_ms=50,
        project_id="m3d-proj",
    )
    watcher._enabled = True
    watcher._state = "idle"
    yield watcher, trigger, is_building
    watcher._enabled = False
    for t in (watcher._timer, watcher._coverage_timer):
        if t is not None:
            try:
                t.cancel()
            except Exception:
                pass


@pytest.fixture
def mock_orchestrator():
    with patch("prep.services.pipeline_orchestrator.pipeline_orchestrator") as po:
        po._is_fast_sync_auto.return_value = True
        po._is_deep_enrichment_auto.return_value = False
        po.status.return_value = {"any_running": False}
        po.force_reset_stale_runs.return_value = []
        yield po


def _fire(watcher: AutoRebuildWatcher, paths: list[str]) -> None:
    """One debounce fire. Thread and Timer are stubbed so the build-wait
    thread and the retry timers cannot re-enter the watcher mid-test."""
    with watcher._lock:
        watcher._pending_paths = set(paths)
    with patch("threading.Thread"), patch("threading.Timer"):
        watcher._on_debounce_fire()


def _last(watcher: AutoRebuildWatcher) -> dict:
    decisions = watcher.status()["decisions"]
    assert decisions, "no decision recorded"
    return decisions[-1]


def _gap(untraced=3, stale=0, paths=None) -> dict:
    return {
        "untraced": untraced,
        "stale": stale,
        "coverage_pct": 97.0,
        "needs_rebuild": (untraced + stale) > 0,
        "changed_paths": set(paths or []),
    }


# ── debounce ────────────────────────────────────────────────────


def test_a_fired_trigger_is_recorded_with_its_path_count(watcher_setup):
    watcher, trigger, _ = watcher_setup
    _fire(watcher, ["a.py", "b.py"])
    trigger.assert_called_once()
    d = _last(watcher)
    assert (d["source"], d["action"], d["reason"]) == ("debounce", "fired", "files_changed")
    assert d["paths"] == 2
    assert isinstance(d["at"], str) and d["at"].endswith("+00:00")


def test_a_refused_trigger_is_recorded_with_its_retry(watcher_setup):
    watcher, trigger, _ = watcher_setup
    trigger.return_value = False
    _fire(watcher, ["a.py"])
    d = _last(watcher)
    assert (d["source"], d["action"], d["reason"]) == ("debounce", "refused", "trigger_refused")
    assert d["attempt"] == 1 and d["retry_in_s"] > 0
    _fire(watcher, ["a.py"])
    assert _last(watcher)["attempt"] == 2
    assert watcher.status()["consecutive_trigger_failures"] == 2


def test_a_change_during_a_build_is_recorded_as_deferred(watcher_setup):
    watcher, trigger, is_building = watcher_setup
    is_building.return_value = True
    _fire(watcher, ["a.py"])
    trigger.assert_not_called()
    d = _last(watcher)
    assert (d["action"], d["reason"]) == ("deferred", "build_in_progress")


def test_a_throttled_trigger_is_recorded_as_deferred(watcher_setup):
    watcher, trigger, _ = watcher_setup
    watcher._last_trigger_at_epoch = time.time()
    watcher.min_rebuild_gap_ms = 60_000
    _fire(watcher, ["a.py"])
    trigger.assert_not_called()
    d = _last(watcher)
    assert (d["action"], d["reason"]) == ("deferred", "min_rebuild_gap")
    assert d["retry_in_s"] > 0


def test_an_empty_debounce_records_nothing(watcher_setup):
    watcher, _, _ = watcher_setup
    _fire(watcher, [])
    assert watcher.status()["decisions"] == []


def test_the_history_keeps_only_the_newest_decisions(watcher_setup):
    watcher, _, _ = watcher_setup
    for i in range(AutoRebuildWatcher.DECISION_HISTORY_MAX + 5):
        _fire(watcher, [f"f{i}.py"])
    decisions = watcher.status()["decisions"]
    assert len(decisions) == AutoRebuildWatcher.DECISION_HISTORY_MAX
    assert decisions[-1]["paths"] == 1


def test_status_returns_a_copy(watcher_setup):
    watcher, _, _ = watcher_setup
    _fire(watcher, ["a.py"])
    snapshot = watcher.status()["decisions"]
    snapshot.clear()
    assert len(watcher.status()["decisions"]) == 1


# ── coverage check ──────────────────────────────────────────────


def test_a_coverage_gap_trigger_is_recorded(watcher_setup, mock_orchestrator):
    watcher, trigger, _ = watcher_setup
    mock_orchestrator.check_coverage_gap.return_value = _gap(paths={"x.py"})
    with patch.object(watcher, "_schedule_coverage_check"):
        watcher._on_coverage_check()
    trigger.assert_called_once_with(["__coverage_gap__"])
    coverage = [d for d in watcher.status()["decisions"] if d["source"] == "coverage"]
    assert coverage[-1]["action"] == "fired" and coverage[-1]["untraced"] == 3


def test_a_refused_coverage_trigger_is_recorded(watcher_setup, mock_orchestrator):
    watcher, trigger, _ = watcher_setup
    trigger.return_value = False
    mock_orchestrator.check_coverage_gap.return_value = _gap(paths={"x.py"})
    with patch.object(watcher, "_schedule_coverage_check"):
        watcher._on_coverage_check()
    coverage = [d for d in watcher.status()["decisions"] if d["source"] == "coverage"]
    assert (coverage[-1]["action"], coverage[-1]["reason"]) == ("refused", "trigger_refused")


def test_the_untraceable_loop_guard_is_recorded(watcher_setup, mock_orchestrator):
    watcher, trigger, _ = watcher_setup
    watcher._last_coverage_trigger_sig = frozenset({"x.py"})
    mock_orchestrator.check_coverage_gap.return_value = _gap(paths={"x.py"})
    with patch.object(watcher, "_schedule_coverage_check"):
        watcher._on_coverage_check()
    trigger.assert_not_called()
    d = [d for d in watcher.status()["decisions"] if d["source"] == "coverage"][-1]
    assert (d["action"], d["reason"]) == ("skipped", "untraceable_unchanged")
    assert d["backoff_s"] > 0


@pytest.mark.parametrize("setup, reason", [
    ("cooldown", "cooldown"),
    ("backoff", "untraceable_backoff"),
    ("pending", "pending_changes"),
    ("active", "pipeline_active"),
    ("manual", "fast_sync_not_auto"),
])
def test_each_coverage_skip_is_recorded_with_its_reason(
    watcher_setup, mock_orchestrator, setup, reason,
):
    watcher, trigger, _ = watcher_setup
    if setup == "cooldown":
        watcher._last_coverage_trigger_at = time.time()
    elif setup == "backoff":
        watcher._coverage_suppress_until = time.time() + 600
    elif setup == "pending":
        watcher._pending_paths = {"a.py"}
    elif setup == "active":
        mock_orchestrator.status.return_value = {"any_running": True}
    elif setup == "manual":
        mock_orchestrator._is_fast_sync_auto.return_value = False
    with patch.object(watcher, "_schedule_coverage_check"):
        watcher._on_coverage_check()
    trigger.assert_not_called()
    d = _last(watcher)
    assert (d["source"], d["action"], d["reason"]) == ("coverage", "skipped", reason)


def test_a_coverage_check_over_pending_changes_does_not_deadlock(watcher_setup, mock_orchestrator):
    """Since 16de446f (2026-03-15) the pending-changes skip called
    _schedule_coverage_check() while holding self._lock, and that method
    takes self._lock (a plain Lock): the coverage thread blocked on its
    own lock forever, and every later status(), file event and debounce
    for the project hung behind it. A refused trigger re-queues its paths
    for up to 5 minutes, so the 5-minute coverage check lands in that
    window in practice."""
    import threading

    watcher, trigger, _ = watcher_setup
    watcher._pending_paths = {"a.py"}
    with patch("threading.Timer"):
        check = threading.Thread(target=watcher._on_coverage_check, daemon=True)
        check.start()
        check.join(3)
    assert not check.is_alive(), "coverage check deadlocked on the watcher lock"
    probe = threading.Thread(target=watcher.status, daemon=True)
    probe.start()
    probe.join(2)
    assert not probe.is_alive(), "status() hangs after the coverage check"
    trigger.assert_not_called()


def test_a_coverage_check_with_nothing_to_do_records_nothing(watcher_setup, mock_orchestrator):
    watcher, _, _ = watcher_setup
    mock_orchestrator.check_coverage_gap.return_value = _gap(untraced=0, stale=0)
    with patch.object(watcher, "_schedule_coverage_check"):
        watcher._on_coverage_check()
    assert [d for d in watcher.status()["decisions"] if d["source"] == "coverage"] == []


# ── the route's fallback shape ──────────────────────────────────


def test_the_no_watcher_status_has_an_empty_history():
    from prep.services.project_helpers import get_project_watcher_status

    project = MagicMock(id="no-watcher")
    with patch("prep.services.project_helpers.get_project_watcher", return_value=None):
        status = get_project_watcher_status(project, {})
    assert status["decisions"] == []
    assert status["consecutive_trigger_failures"] == 0
