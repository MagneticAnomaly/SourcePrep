"""Tests for GET /projects/{project_id}/agent-activity (Phase 150 Plan B)."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.core.audit_log import AuditLog
from prep.core.project_registry import ProjectRegistry
from prep.services.observation_store import ObservationStore

DAEMON = "http://127.0.0.1:8400"


def _seed_call(
    db_path: Path,
    *,
    ts: float,
    project_id: str | None,
    details: dict[str, Any],
) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """INSERT INTO audit_log
               (timestamp, event_type, severity, message, details, project_id, user)
               VALUES (?, 'mcp_tool_call', 'info', 'MCP tool called', ?, ?, NULL)""",
            (ts, json.dumps(details), project_id),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    repo_dir = tmp_path / "demo-repo"
    repo_dir.mkdir()
    proj = reg.add_project(path=str(repo_dir), name="demo-repo")

    monkeypatch.setattr(server, "_registry", reg)
    monkeypatch.setattr(ph, "_registry", reg)

    audit = AuditLog()
    audit_db = tmp_path / "audit_log.db"
    audit.init(audit_db)
    monkeypatch.setattr("prep.api.routers.projects.agent_activity.get_audit_log", lambda: audit)

    obs_store = ObservationStore()
    obs_store.init(tmp_path / "observations.db")
    monkeypatch.setattr("prep.services.observation_store.observation_store", obs_store)

    monkeypatch.delenv("PREP_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("PREP_DEV_ORIGINS", raising=False)

    client = TestClient(server.app, base_url=DAEMON)
    return {
        "client": client,
        "project": proj,
        "audit_db": audit_db,
        "obs_store": obs_store,
    }


def test_agent_activity_normalizes_clients_and_computes_metrics(env: dict[str, Any]) -> None:
    now = time.time()
    pid = env["project"].id
    db = env["audit_db"]

    # Attributed calls across diverse client strings
    _seed_call(db, ts=now - 300, project_id=pid, details={
        "tool": "prep_search", "client": "local-agent-mode-prep (via mcp-remote 0.16.6)",
        "query": "authentication middleware", "elapsed_ms": 40.0, "empty": False, "result_chars": 1200,
    })
    _seed_call(db, ts=now - 240, project_id=pid, details={
        "tool": "prep_impact", "client": "claude-code",
        "query": "handleBuild", "elapsed_ms": 80.0, "empty": False, "result_chars": 900,
    })
    _seed_call(db, ts=now - 180, project_id=pid, details={
        "tool": "prep_search", "client": "antigravity-client",
        "query": "missing symbol 1", "elapsed_ms": 120.0, "empty": True, "result_chars": 0,
    })
    _seed_call(db, ts=now - 120, project_id=pid, details={
        "tool": "prep_search", "client": "cursor-ide",
        "query": "missing symbol 2", "elapsed_ms": 200.0, "empty": True, "result_chars": 0,
    })
    _seed_call(db, ts=now - 60, project_id=pid, details={
        "tool": "prep_search", "client": "rmcp",
        "query": "missing symbol 3", "elapsed_ms": 300.0, "empty": True, "result_chars": 0,
    })

    # Null-project routing miss in window -> counted in unattributed_calls_in_window
    _seed_call(db, ts=now - 50, project_id=None, details={
        "tool": "prep_search", "client": "claude-code",
        "error": "ProjectSelectionAmbiguousError", "elapsed_ms": 10.0,
    })
    # Unregistered/test project ID -> MUST NOT pollute attributed OR unattributed counts
    _seed_call(db, ts=now - 40, project_id="proj_test_polluted", details={
        "tool": "prep_search", "client": "claude-code", "elapsed_ms": 15.0,
    })

    env["obs_store"].save(pid, "Auth tokens rotate hourly", file_path="auth.py", category="gotcha")

    res = env["client"].get(f"/projects/{pid}/agent-activity")
    assert res.status_code == 200
    data = res.json()["data"]

    assert data["project_id"] == pid
    assert data["served_over_mcp"] is True
    assert data["calls_24h"] == 5
    assert data["last_client"] == "Codex"
    assert data["last_tool"] == "prep_search"
    assert data["clients"] == {
        "Claude Desktop": 1,
        "Claude Code": 1,
        "Antigravity": 1,
        "Cursor": 1,
        "Codex": 1,
    }
    assert data["empty_calls"] == 3
    assert data["empty_search_streak"] == 3
    assert data["empty_search_alert"] is True
    assert data["p50_ms"] == 120.0
    assert data["p90_ms"] == 300.0
    assert data["unattributed_calls_in_window"] == 1
    assert data["observations"]["total"] == 1
    assert data["observations"]["fresh"] == 1
    # Privacy boundary: default omits all query text
    assert data["query_previews_included"] is False
    assert len(data["recent_calls"]) == 5
    assert all(call["query_preview"] is None for call in data["recent_calls"])


def test_agent_activity_redacts_opt_in_query_previews_and_caps_80_chars(env: dict[str, Any]) -> None:
    now = time.time()
    pid = env["project"].id
    db = env["audit_db"]

    secret_query = "ghp_1234567890abcdef1234567890abcdef1234 " + ("x" * 120)
    _seed_call(db, ts=now - 10, project_id=pid, details={
        "tool": "prep_search",
        "client": "claude-code",
        "query": secret_query,
        "elapsed_ms": 25.0,
        "empty": False,
        "result_chars": 400,
    })

    res = env["client"].get(f"/projects/{pid}/agent-activity?include_query_previews=true")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["query_previews_included"] is True
    preview = data["recent_calls"][0]["query_preview"]
    assert preview is not None
    assert "ghp_" not in preview
    assert "[REDACTED-SECRET]" in preview
    assert len(preview) <= 80


def test_agent_activity_rejects_unknown_project_and_enforces_host_security(env: dict[str, Any]) -> None:
    res_missing = env["client"].get("/projects/proj_test_unregistered/agent-activity")
    assert res_missing.status_code == 404

    pid = env["project"].id
    res_evil_host = env["client"].get(
        f"/projects/{pid}/agent-activity",
        headers={"Host": "rebind.attacker.example:8400"},
    )
    assert res_evil_host.status_code == 403
