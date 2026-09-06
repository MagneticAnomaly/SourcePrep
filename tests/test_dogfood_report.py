"""Cross-project dogfood roll-up.

The report reads the three daemon-wide stores under ``data_dir()`` with
the real writers used here as fixtures, so a schema change on either side
breaks this test rather than the report silently going blank.
"""

import sqlite3
import time
from types import SimpleNamespace

import pytest

from prep.core.audit_log import AuditLog
from prep.core.dogfood_report import build_report, render_text
from prep.core.project_registry import ProjectRegistry
from prep.services.observation_store import ObservationStore

DAY = 86400.0


@pytest.fixture
def data(tmp_path):
    audit = AuditLog()
    audit.init(tmp_path / "audit_log.db")
    obs = ObservationStore()
    obs.init(tmp_path / "prep_observations.db")
    reg = ProjectRegistry(tmp_path / "registry.db")
    ids = {
        name: reg.add_project(path=tmp_path / name.lower(), name=name).id
        for name in ("Alpha", "Beta", "Gamma")
    }
    yield SimpleNamespace(dir=tmp_path, audit=audit, obs=obs, ids=ids)
    obs.close()


def _call(audit, project_id, tool, *, empty=False, ms=10.0, query=None, intent=None, error=None):
    return audit.record(
        "mcp_tool_call",
        f"MCP tool called: {tool}",
        severity="info",
        project_id=project_id,
        tool=tool,
        client="claude-code",
        query=query,
        intent=intent,
        result_chars=0 if empty else 500,
        empty=empty,
        error=error,
        elapsed_ms=ms,
        args_keys=[],
    )


def _backdate(db_path, row_id, days):
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE audit_log SET timestamp = ? WHERE id = ?", (time.time() - days * DAY, row_id)
        )


def _stats(report):
    return {(s.project, s.tool): s for s in report.per_tool}


def test_calls_are_grouped_by_project_and_tool_with_empty_counts_and_p95(data):
    a, b = data.ids["Alpha"], data.ids["Beta"]
    _call(data.audit, a, "prep_search", empty=True, ms=10, query="where is foo", intent="locate")
    _call(data.audit, a, "prep_search", empty=True, ms=20, query="where is bar", intent="locate")
    _call(data.audit, a, "prep_search", ms=30, query="how does baz work", intent="explain")
    _call(data.audit, b, "prep", ms=5)

    report = build_report(data.dir, days=7)

    assert report.calls == 4
    stats = _stats(report)
    assert stats[("Alpha", "prep_search")].calls == 3
    assert stats[("Alpha", "prep_search")].empty == 2
    assert stats[("Alpha", "prep_search")].p95_ms == 30.0
    assert stats[("Beta", "prep")].calls == 1
    assert stats[("Beta", "prep")].empty == 0


def test_errors_are_counted_separately_from_empties(data):
    a = data.ids["Alpha"]
    _call(data.audit, a, "prep", error="DaemonUnavailableError")
    _call(data.audit, a, "prep")

    stats = _stats(build_report(data.dir, days=7))
    assert stats[("Alpha", "prep")].errors == 1
    assert stats[("Alpha", "prep")].empty == 0


def test_legacy_rows_without_project_count_under_unknown(data):
    data.audit.record(
        "mcp_tool_call",
        "MCP tool called: prep",
        severity="info",
        metadata={"tool": "prep", "args_keys": []},
    )

    stats = _stats(build_report(data.dir, days=7))
    assert stats[("(unknown)", "prep")].calls == 1


def test_misses_list_the_queries_that_returned_nothing(data):
    a = data.ids["Alpha"]
    _call(data.audit, a, "prep_search", empty=True, query="where is foo", intent="locate")
    _call(data.audit, a, "prep_search", query="how does baz work", intent="explain")

    report = build_report(data.dir, days=7)

    assert [(m["project"], m["tool"], m["intent"], m["query"]) for m in report.misses] == [
        ("Alpha", "prep_search", "locate", "where is foo")
    ]


def test_dogfood_observations_are_swept_across_projects(data):
    a, b = data.ids["Alpha"], data.ids["Beta"]
    data.obs.save(a, "dogfood: prep_search 'where is foo' -> nothing -> expected foo()", category="bug")
    data.obs.save(b, "dogfood: prep_impact undercounts dependents", category="bug")
    data.obs.save(a, "Decided to keep the retry loop", category="decision")

    report = build_report(data.dir, days=7)

    assert sorted(o["project"] for o in report.observations) == ["Alpha", "Beta"]
    assert all(o["content"].startswith("dogfood:") for o in report.observations)


def test_idle_projects_are_registered_but_never_called(data):
    _call(data.audit, data.ids["Alpha"], "prep")
    _call(data.audit, data.ids["Beta"], "prep")

    assert build_report(data.dir, days=7).idle_projects == ["Gamma"]


def test_window_excludes_older_rows(data):
    a = data.ids["Alpha"]
    old = _call(data.audit, a, "prep")
    _backdate(data.dir / "audit_log.db", old, days=10)
    _call(data.audit, a, "prep")

    assert build_report(data.dir, days=7).calls == 1


def test_missing_stores_produce_an_empty_report(tmp_path):
    report = build_report(tmp_path, days=7)
    assert report.calls == 0
    assert report.per_tool == []
    assert report.observations == []


def test_render_text_shows_every_section(data):
    a = data.ids["Alpha"]
    _call(data.audit, a, "prep_search", empty=True, query="where is foo", intent="locate")
    data.obs.save(a, "dogfood: prep_search misses foo", category="bug")

    text = render_text(build_report(data.dir, days=7))

    assert "Alpha" in text
    assert "where is foo" in text
    assert "dogfood: prep_search misses foo" in text
    assert "Gamma" in text  # idle project
