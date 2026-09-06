"""Dogfood telemetry for MCP tool calls.

Every ``tools/call`` is recorded to the audit log with enough detail to
compute per-project, per-tool empty-result rates and latency without any
agent discipline.  This is the passive half of the dogfooding loop: the
active half is agents saving ``dogfood:`` observations.

Before this change the audit record carried only the tool name and the
argument key names, and ``project_id`` was always NULL.
"""

from unittest.mock import AsyncMock, patch

import pytest

from prep.core import audit_log as audit_mod
from prep.core.audit_log import AuditLog
from prep.mcp.server import DaemonUnavailableError, MCPServer, MethodNotFoundError


@pytest.fixture
def audit(tmp_path, monkeypatch):
    """A fresh audit log so assertions see exactly one record."""
    fresh = AuditLog()
    fresh.init(tmp_path / "audit.db")
    monkeypatch.setattr(audit_mod, "get_audit_log", lambda: fresh)
    return fresh


@pytest.fixture
def server():
    srv = MCPServer(
        daemon_url="http://127.0.0.1:8400", project_id="proj_test", auto_detect=False
    )
    srv._client_name = "claude-code"
    return srv


def _only_call(audit: AuditLog):
    entries = audit.query(event_type="mcp_tool_call")
    assert len(entries) == 1, entries
    return entries[0]


def _daemon_down():
    """Project-name lookup must not reach a real daemon in tests."""
    return patch.object(
        MCPServer, "_api_get", new_callable=AsyncMock, side_effect=DaemonUnavailableError("down")
    )


async def test_records_project_client_query_size_and_latency(server, audit):
    with patch.object(server, "tool_context", new_callable=AsyncMock) as ctx, _daemon_down():
        ctx.return_value = {"_to_markdown": "## Modules\n- a\n- b\n" * 20}
        await server.handle_tools_call(
            {"name": "prep", "arguments": {"project_id": "proj_test", "task": "review auth"}}
        )

    entry = _only_call(audit)
    assert entry.project_id == "proj_test"
    d = entry.details
    assert d["tool"] == "prep"
    assert d["client"] == "claude-code"
    assert d["query"] == "review auth"
    assert d["result_chars"] > 0
    assert d["empty"] is False
    assert d["error"] is None
    assert d["elapsed_ms"] >= 0


async def test_zero_hit_locate_is_flagged_empty_with_intent(server, audit):
    with patch.object(server, "tool_trace_search", new_callable=AsyncMock) as ts, _daemon_down():
        ts.return_value = {
            "count": 0,
            "results": [],
            "_to_markdown": "No symbols found matching: frobnicate",
        }
        await server.handle_tools_call(
            {
                "name": "prep_search",
                "arguments": {"project_id": "proj_test", "query": "where is frobnicate"},
            }
        )

    d = _only_call(audit).details
    assert d["tool"] == "prep_search"
    assert d["intent"] == "locate"
    assert d["query"] == "where is frobnicate"
    assert d["empty"] is True


async def test_legacy_alias_records_canonical_tool_and_alias(server, audit):
    with patch.object(server, "tool_trace_search", new_callable=AsyncMock) as ts, _daemon_down():
        ts.return_value = {"count": 1, "results": [{"name": "x"}], "_to_markdown": "x"}
        await server.handle_tools_call(
            {"name": "prep_trace_search", "arguments": {"project_id": "proj_test", "query": "x"}}
        )

    d = _only_call(audit).details
    assert d["tool"] == "prep_search"
    assert d["alias"] == "prep_trace_search"
    assert d["empty"] is False


async def test_daemon_error_is_recorded_as_error(server, audit):
    with patch.object(
        server,
        "tool_context",
        new_callable=AsyncMock,
        side_effect=DaemonUnavailableError("Cannot connect"),
    ):
        resp = await server.handle_tools_call(
            {"name": "prep", "arguments": {"project_id": "proj_test"}}
        )

    assert resp["isError"] is True
    entry = _only_call(audit)
    assert entry.project_id == "proj_test"
    assert entry.details["error"] == "DaemonUnavailableError"
    assert entry.details["empty"] is False


async def test_unknown_tool_is_recorded_then_raised(server, audit):
    with pytest.raises(MethodNotFoundError):
        await server.handle_tools_call({"name": "prep_nope", "arguments": {}})

    d = _only_call(audit).details
    assert d["tool"] == "prep_nope"
    assert d["error"] == "MethodNotFoundError"
