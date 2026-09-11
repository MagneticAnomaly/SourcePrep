"""Fixed probe set run against a project through the daemon API.

Passive telemetry only covers projects an agent is working in.  The probe
asks every registered project the same five questions so regressions in
idle projects surface too.  The daemon is replaced by a routing fake here;
the HTTP wrapper is a thin unwrap of the daemon's success/data/error
envelope and is tested on its own.
"""

from unittest.mock import ANY

import pytest

from prep.core.audit_log import AuditLog
from prep.core.dogfood_probe import (
    PROBE_NAMES,
    DaemonError,
    list_projects,
    probe_project,
    record_scores,
    unwrap,
)
from prep.core.dogfood_report import build_report, render_text
from prep.core.project_registry import ProjectRegistry

AMBIENT = {
    "context": "[ATLAS | Codebase Map]\nIDENTITY: A project.\n\n---\n\n## Modules in scope\n- **Core** (3 files)",
    "ambient": True,
    "hub_files": 2,
    "atlas": {"included": True, "chars": 34},
}
UNBUILT = {"context": "## Prep (setup in progress)\n\nIndex not built yet.", "ambient": True}
HUBS = {"hub_files": [{"path": "src/app/core.py", "in_degree": 12}, {"path": "src/app/util.py", "in_degree": 3}]}
LOCATE = {"nodes": [{"id": "sym:core@src/app/core.py:1", "name": "core"}]}
IMPACT = {"target": {"name": "core.py"}, "dependents": [{"id": "file:src/app/a.py"}], "total_dependents": 1}
SEARCH = {"context": "core.py wires the app together.", "atlas": {}}


class FakeClient:
    """Routes by path prefix; POST handlers may inspect the payload."""

    def __init__(self, routes):
        self.routes = routes
        self.gets = []
        self.posts = []

    def get(self, path):
        self.gets.append(path)
        return self._serve(path, None)

    def post(self, path, payload):
        self.posts.append((path, payload))
        return self._serve(path, payload)

    def _serve(self, path, payload):
        for prefix, handler in self.routes.items():
            if path.startswith(prefix):
                if isinstance(handler, Exception):
                    raise handler
                return handler(payload) if callable(handler) else handler
        raise DaemonError(f"unrouted {path}")


def green_routes(pid):
    return {
        f"/projects/{pid}/context": lambda payload: SEARCH if payload.get("query") else AMBIENT,
        f"/projects/{pid}/trace/status": {"exists": True, "enabled": True},
        f"/projects/{pid}/trace/hub_files": HUBS,
        f"/projects/{pid}/trace/search": LOCATE,
        f"/projects/{pid}/trace/impact/": IMPACT,
    }


def _by_name(score):
    return {r.name: r for r in score.results}


def test_all_probes_pass_on_a_healthy_project():
    score = probe_project(FakeClient(green_routes("p1")), "p1", "Alpha")

    assert [r.name for r in score.results] == list(PROBE_NAMES)
    assert all(r.status == "pass" for r in score.results), score.results
    assert (score.passed, score.failed, score.skipped) == (6, 0, 0)
    assert all(r.ms >= 0 for r in score.results)


def test_locate_and_impact_target_the_top_hub_file():
    client = FakeClient(green_routes("p1"))
    probe_project(client, "p1", "Alpha")

    assert ("/projects/p1/trace/search", {"query": "core", "limit": 5}) in client.posts
    assert any(p.startswith("/projects/p1/trace/impact/file:src/app/core.py") for p in client.gets)


def test_unbuilt_index_skips_every_probe():
    routes = green_routes("p1")
    routes["/projects/p1/context"] = UNBUILT
    score = probe_project(FakeClient(routes), "p1", "Alpha")

    assert all(r.status == "skip" for r in score.results)
    assert "not built" in _by_name(score)["context"].note
    assert (score.passed, score.failed, score.skipped) == (0, 0, 6)


def test_index_not_built_http_409_also_skips_every_probe():
    """The daemon answers 409 INDEX_NOT_BUILT for context on unbuilt projects."""
    routes = green_routes("p1")
    routes["/projects/p1/context"] = DaemonError(
        'HTTP 409: {"success":false,"error":{"code":"INDEX_NOT_BUILT","message":"Index has not been built yet"}}'
    )
    score = probe_project(FakeClient(routes), "p1", "Alpha")

    assert all(r.status == "skip" for r in score.results), score.results
    assert "not built" in score.results[0].note


def test_project_without_a_trace_graph_skips_the_graph_probes():
    """Embeddings-only projects have no graph; that is not a tool failure."""
    routes = green_routes("p1")
    routes["/projects/p1/trace/status"] = {"exists": False, "enabled": True}
    by = _by_name(probe_project(FakeClient(routes), "p1", "Alpha"))

    assert by["context"].status == "pass"
    assert [by[n].status for n in ("hub_files", "locate", "impact")] == ["skip"] * 3
    assert "no trace graph" in by["hub_files"].note
    assert by["search"].status == "pass"


def test_no_hub_files_fails_that_probe_and_skips_the_ones_that_need_a_hub():
    routes = green_routes("p1")
    routes["/projects/p1/trace/hub_files"] = {"hub_files": []}
    by = _by_name(probe_project(FakeClient(routes), "p1", "Alpha"))

    assert by["hub_files"].status == "fail"
    assert by["locate"].status == "skip"
    assert by["impact"].status == "skip"
    assert by["context"].status == "pass"
    assert by["search"].status == "pass"


def test_daemon_error_fails_only_that_probe():
    routes = green_routes("p1")
    routes["/projects/p1/trace/impact/"] = DaemonError("500 boom")
    by = _by_name(probe_project(FakeClient(routes), "p1", "Alpha"))

    assert by["impact"].status == "fail"
    assert "boom" in by["impact"].note
    assert [by[n].status for n in ("context", "hub_files", "locate", "search")] == ["pass"] * 4


def test_empty_result_is_a_failure_that_names_the_query():
    routes = green_routes("p1")
    routes["/projects/p1/trace/search"] = {"nodes": []}
    by = _by_name(probe_project(FakeClient(routes), "p1", "Alpha"))

    assert by["locate"].status == "fail"
    assert "core" in by["locate"].note


@pytest.mark.parametrize(
    "data",
    [
        {"projects": [{"id": "p1", "name": "Alpha"}]},  # live daemon shape
        [{"id": "p1", "name": "Alpha"}],  # bare list
    ],
)
def test_list_projects_accepts_both_daemon_shapes(data):
    client = FakeClient({"/projects": data})
    assert list_projects(client) == [{"id": "p1", "name": "Alpha"}]


def test_unwrap_returns_data_or_raises_the_daemon_error():
    assert unwrap({"success": True, "data": {"x": 1}, "error": None}) == {"x": 1}
    with pytest.raises(DaemonError, match="nope"):
        unwrap({"success": False, "data": None, "error": "nope"})


def test_recorded_scores_show_up_in_the_report(tmp_path):
    audit = AuditLog()
    audit.init(tmp_path / "audit_log.db")
    reg = ProjectRegistry(tmp_path / "registry.db")
    pid = reg.add_project(path=tmp_path / "a", name="Alpha").id
    routes = green_routes(pid)
    routes[f"/projects/{pid}/trace/impact/"] = DaemonError("500 boom")

    record_scores([probe_project(FakeClient(routes), pid, "Alpha")], audit)
    report = build_report(tmp_path, days=7)

    assert report.probes == [
        {
            "project": "Alpha",
            "when": ANY,
            "passed": 5,
            "failed": 1,
            "skipped": 0,
            "failed_probes": ["impact"],
        }
    ]
    text = render_text(report)
    assert "Probe scorecard" in text
    assert "Alpha" in text
    assert "impact" in text


def test_only_the_latest_probe_per_project_is_reported(tmp_path):
    audit = AuditLog()
    audit.init(tmp_path / "audit_log.db")
    reg = ProjectRegistry(tmp_path / "registry.db")
    pid = reg.add_project(path=tmp_path / "a", name="Alpha").id
    bad = green_routes(pid)
    bad[f"/projects/{pid}/trace/impact/"] = DaemonError("500 boom")

    record_scores([probe_project(FakeClient(bad), pid, "Alpha")], audit)
    record_scores([probe_project(FakeClient(green_routes(pid)), pid, "Alpha")], audit)

    probes = build_report(tmp_path, days=7).probes
    assert len(probes) == 1
    assert probes[0]["failed"] == 0


# ── The atlas probe ─────────────────────────────────────────────────
# The harness asked for the atlas (include_atlas=True) and then only
# checked that *some* text came back, so it scored a pass for three
# dogfood cycles while the atlas reached no agent at all. A probe that
# requests something and never checks it arrived is not a probe.


def _routes_with_ambient(pid, ambient):
    routes = green_routes(pid)
    routes[f"/projects/{pid}/context"] = lambda payload: SEARCH if payload.get("query") else ambient
    return routes


def test_atlas_probe_fails_when_the_atlas_is_missing():
    ambient = {"context": "## Modules in scope\n- **Core** (3 files)", "ambient": True}
    score = probe_project(FakeClient(_routes_with_ambient("p1", ambient)), "p1", "Proj")
    atlas = _by_name(score)["atlas"]
    assert atlas.status == "fail", f"atlas probe passed with no atlas: {atlas.note}"


def test_atlas_probe_passes_when_the_atlas_is_present():
    score = probe_project(FakeClient(green_routes("p1")), "p1", "Proj")
    assert _by_name(score)["atlas"].status == "pass"


def test_atlas_probe_accepts_text_without_metadata():
    """Older daemons prepend the atlas without returning meta."""
    ambient = {"context": "[ATLAS | Codebase Map]\nIDENTITY: A project.", "ambient": True}
    score = probe_project(FakeClient(_routes_with_ambient("p1", ambient)), "p1", "Proj")
    assert _by_name(score)["atlas"].status == "pass"
