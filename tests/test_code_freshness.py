"""The daemon says when it is running code older than what is on disk.

`prep serve` has no hot reload. On 2026-10-16 an 11-day-old daemon kept a
fixed chain bug alive because nothing said it predated the fix
(FINDING_pipeline-stops-at-group-boundaries §5.4).
"""
from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import pytest

from prep.services import code_freshness


@pytest.fixture(autouse=True)
def _fresh_state():
    code_freshness._reset_for_tests()
    yield
    code_freshness._reset_for_tests()


@pytest.fixture
def probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A loaded `prep.*` module whose source file the test controls."""
    src = tmp_path / "zz_probe.py"
    src.write_text("X = 1\n")
    mod = types.ModuleType("prep.zz_probe")
    mod.__file__ = str(src)
    monkeypatch.setitem(sys.modules, "prep.zz_probe", mod)
    return src


def _bump_mtime(path: Path) -> None:
    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + 5))


def test_unchanged_sources_are_not_stale(probe: Path) -> None:
    code_freshness.check()
    result = code_freshness.check()
    assert result["stale"] is False
    assert result["changed_count"] == 0


def test_an_edited_loaded_source_makes_the_daemon_stale(probe: Path) -> None:
    code_freshness.check()
    probe.write_text("X = 2\n")
    _bump_mtime(probe)
    result = code_freshness.check()
    assert result["stale"] is True
    assert result["changed_count"] == 1
    assert result["changed"] == [str(probe)] or result["changed"][0].endswith("zz_probe.py")
    assert code_freshness.status()["stale"] is True


def test_a_touch_without_a_content_change_is_not_stale(probe: Path) -> None:
    code_freshness.check()
    _bump_mtime(probe)
    assert code_freshness.check()["stale"] is False
    # The new mtime is the baseline now; a later real edit still counts.
    probe.write_text("X = 3\n")
    _bump_mtime(probe)
    assert code_freshness.check()["stale"] is True


def test_a_module_first_seen_later_is_baselined_not_flagged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    code_freshness.check()
    late = tmp_path / "zz_late.py"
    late.write_text("Y = 2\n")
    mod = types.ModuleType("prep.zz_late")
    mod.__file__ = str(late)
    monkeypatch.setitem(sys.modules, "prep.zz_late", mod)
    assert code_freshness.check()["stale"] is False


def test_a_deleted_loaded_source_counts_as_changed(probe: Path) -> None:
    code_freshness.check()
    probe.unlink()
    assert code_freshness.check()["stale"] is True


def test_modules_outside_prep_are_ignored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    other = tmp_path / "other.py"
    other.write_text("Z = 3\n")
    mod = types.ModuleType("prepx_not_ours")
    mod.__file__ = str(other)
    monkeypatch.setitem(sys.modules, "prepx_not_ours", mod)
    code_freshness.check()
    other.write_text("Z = 4\n")
    _bump_mtime(other)
    assert code_freshness.check()["stale"] is False


def test_health_reports_code_freshness(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from prep.server import app

    monkeypatch.setattr(code_freshness, "status", lambda: {
        "stale": True, "changed_count": 2,
        "changed": ["prep/services/pipeline/orchestrator.py", "prep/server.py"],
        "started_at": "2026-10-04T16:43:13Z", "checked_at": "2026-10-16T15:00:00Z",
    })
    body = TestClient(app).get("/health").json()
    assert body["status"] == "ok"
    assert body["code"]["stale"] is True
    assert body["code"]["changed_count"] == 2
    assert body["code"]["started_at"] == "2026-10-04T16:43:13Z"
