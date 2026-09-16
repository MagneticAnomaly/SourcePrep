""""Serve over MCP" must gate what the MCP server serves.

The dashboard toggle writes ``config.active`` -> ``activity_status``.  Before
this change the MCP server never consulted it: pointer resolution, an
explicit ``project_id`` and the daemon-hosted SSE server all served inactive
projects, and the SSE server (whose cwd is the daemon's own repo) answered
every remote client with the daemon's project.  An agent working in a repo
whose project is off must be told so — never handed another project's
context.
"""
import json
from unittest.mock import AsyncMock, patch

import pytest

from prep.mcp.errors import ProjectNotServedError, ProjectSelectionAmbiguousError
from prep.mcp.server import MCPServer

PROJECTS = [
    {"id": "p-on", "name": "Served", "path": "/repos/served", "activity_status": "active"},
    {"id": "p-off", "name": "Haloysius", "path": "/repos/haloysius", "activity_status": "inactive"},
    {"id": "p-locked", "name": "Archived", "path": "/repos/archived", "activity_status": "locked"},
]


def _api_get_for(projects=PROJECTS):
    by_id = {p["id"]: p for p in projects}

    async def _get(path):
        if path == "/projects":
            return {"projects": [dict(p) for p in projects]}
        pid = path.rsplit("/", 1)[-1]
        if path.startswith("/projects/") and pid in by_id:
            return {"project": dict(by_id[pid])}
        raise AssertionError(f"unexpected GET {path}")

    return _get


def _server(**kw):
    return MCPServer(daemon_url="http://127.0.0.1:8400", project_id=None, **kw)


def _pointer(pid):
    return patch("prep.core.project_registry.read_project_pointer", return_value={"id": pid})


@pytest.fixture(autouse=True)
def _no_env_pin(monkeypatch):
    monkeypatch.delenv("PREP_PROJECT", raising=False)
    monkeypatch.delenv("PREP_WORKSPACE", raising=False)


# ── The served-state gate ──────────────────────────────────────────


async def test_pointer_to_unserved_project_raises_not_served():
    srv = _server()
    with _pointer("p-off"), patch.object(srv, "_api_get", side_effect=_api_get_for()):
        with pytest.raises(ProjectNotServedError) as ei:
            await srv._resolve_project_id()
    msg = str(ei.value)
    assert "Haloysius" in msg and "/repos/haloysius" in msg
    assert "Serve over MCP" in msg


async def test_explicit_project_id_to_unserved_project_raises_not_served():
    srv = _server()
    with patch.object(srv, "_api_get", side_effect=_api_get_for()):
        with pytest.raises(ProjectNotServedError):
            await srv._resolve_project_id(override="p-off")


async def test_locked_project_is_reported_as_locked():
    srv = _server()
    with patch.object(srv, "_api_get", side_effect=_api_get_for()):
        with pytest.raises(ProjectNotServedError) as ei:
            await srv._resolve_project_id(override="p-locked")
    assert "locked" in str(ei.value).lower()


async def test_served_project_resolves_normally():
    srv = _server()
    with _pointer("p-on"), patch.object(srv, "_api_get", side_effect=_api_get_for()):
        assert await srv._resolve_project_id() == "p-on"


async def test_missing_activity_status_is_treated_as_served():
    """A daemon that predates activity_status must not lock every project out."""
    srv = _server()
    old = [{"id": "p-old", "name": "Old", "path": "/repos/old"}]
    with _pointer("p-old"), patch.object(srv, "_api_get", side_effect=_api_get_for(old)):
        assert await srv._resolve_project_id() == "p-old"


async def test_prep_call_on_unserved_project_returns_error_and_fetches_no_context():
    srv = _server()
    with _pointer("p-off"), patch.object(srv, "_api_get", side_effect=_api_get_for()), \
         patch.object(srv, "_api_post", new_callable=AsyncMock) as post:
        resp = await srv.handle_tools_call({"name": "prep", "arguments": {}})
    assert resp["isError"] is True
    text = resp["content"][0]["text"]
    assert "PROJECT_NOT_SERVED" in text
    assert "Haloysius" in text
    # Recovery in the same round trip: the served projects are listed.
    assert "p-on" in text and "Served" in text
    post.assert_not_called()


# ── A daemon-hosted server must not use the daemon's cwd ─────────────


async def test_daemon_hosted_server_ignores_process_cwd(tmp_path, monkeypatch):
    (tmp_path / ".sourceprep").mkdir()
    (tmp_path / ".sourceprep" / "project.json").write_text(
        json.dumps({"id": "p-on", "mode": "embedded"})
    )
    monkeypatch.chdir(tmp_path)

    local = _server()
    with patch.object(local, "_api_get", side_effect=_api_get_for()):
        assert await local._resolve_project_id() == "p-on"

    remote = _server(use_process_cwd=False)
    with patch.object(remote, "_api_get", side_effect=_api_get_for()):
        with pytest.raises(ProjectSelectionAmbiguousError) as ei:
            await remote._resolve_project_id()
    assert "prep_projects" in str(ei.value)


async def test_ambiguous_error_marks_each_project_served_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no pointer, no match
    srv = _server()
    with patch.object(srv, "_api_get", side_effect=_api_get_for()):
        with pytest.raises(ProjectSelectionAmbiguousError) as ei:
            await srv._resolve_project_id()
    lines = str(ei.value).splitlines()
    assert any("Haloysius" in line and "off" in line for line in lines)
    assert any("Served" in line and "served" in line for line in lines)


# ── prep_projects: any agent can list what is served ─────────────────


async def test_prep_projects_tool_is_listed_read_only_with_no_required_args():
    srv = _server()
    tools = (await srv.handle_tools_list({}))["tools"]
    tool = next(t for t in tools if t["name"] == "prep_projects")
    assert tool["annotations"]["readOnlyHint"] is True
    assert tool["inputSchema"].get("required", []) == []


async def test_prep_projects_lists_every_project_served_first_with_status():
    srv = _server()
    with patch.object(srv, "_api_get", side_effect=_api_get_for()), \
         patch.object(srv, "_api_post", new_callable=AsyncMock) as post:
        resp = await srv.handle_tools_call({"name": "prep_projects", "arguments": {}})
    assert resp["isError"] is False
    text = resp["content"][0]["text"]
    assert text.index("p-on") < text.index("p-off") < text.index("p-locked")
    for path in ("/repos/served", "/repos/haloysius", "/repos/archived"):
        assert path in text
    for tag in ("served", "off", "locked"):
        assert tag in text
    assert not text.startswith("[project:")
    post.assert_not_called()


# ── The SSE router, the rules file and the instructions carry it ──────


def test_sse_session_server_does_not_use_process_cwd():
    from prep.api.routers.mcp_sse import _new_session_server

    assert _new_session_server().use_process_cwd is False


def test_reference_file_tells_agents_to_check_header_and_list_projects():
    from prep.core.rules_generator import _build_reference_file

    content = _build_reference_file("proj", "IDENTITY: x", None, False, None, project_id="pid-1")
    assert "prep_projects" in content
    assert "[project:" in content
    assert 'project_id="pid-1"' in content


def test_instructions_tell_every_client_to_verify_the_project_header():
    srv = _server()
    for client in ("claude-code", "unknown"):
        srv._client_name = client
        text = srv._build_instructions()
        assert "[project:" in text and "prep_projects" in text, client


# ── Direct mode (no daemon): the one in-process project is always served ──


async def test_direct_mode_prep_projects_lists_its_single_project(mini_repo, fake_embedder):
    from prep.mcp_direct import DirectMCPServer

    server = DirectMCPServer(repo_root=mini_repo, embedder=fake_embedder)
    resp = await server.handle_tools_call({"name": "prep_projects", "arguments": {}})
    assert resp["isError"] is False
    text = resp["content"][0]["text"]
    assert str(mini_repo) in text
    assert "served" in text


async def test_daemon_hosted_response_is_labelled_when_working_dir_routes_it(tmp_path, monkeypatch):
    """The [project: …] header is how an agent notices a misroute, so a call
    routed by working_dir on a daemon-hosted server must carry it too."""
    (tmp_path / ".sourceprep").mkdir()
    (tmp_path / ".sourceprep" / "project.json").write_text(
        json.dumps({"id": "p-on", "mode": "embedded"})
    )
    srv = _server(use_process_cwd=False)
    ambient = {"context": "[hub | @src/main.py]\ndef main(): ...", "total_chars": 40, "ambient": True}
    with patch.object(srv, "_api_get", side_effect=_api_get_for()), \
         patch.object(srv, "_api_post", new_callable=AsyncMock, return_value=ambient), \
         patch.object(srv, "_check_atlas_signal", new_callable=AsyncMock), \
         patch.object(srv, "_project_has_rules_file", return_value=False):
        resp = await srv.handle_tools_call(
            {"name": "prep", "arguments": {"working_dir": str(tmp_path)}}
        )
    assert resp["isError"] is False
    assert resp["content"][0]["text"].startswith("[project: Served]")
