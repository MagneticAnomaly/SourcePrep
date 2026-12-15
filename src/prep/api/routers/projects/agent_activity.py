"""
Read-only agent supervision telemetry for a project — Phase 150 (Plan B).

Aggregates local ``audit_log.db`` ``mcp_tool_call`` rows and observation stats
for a registered project without inventing fake stdio connection state.

Privacy & security invariants:
- Mounted under the daemon's Phase 154 C3 ``LoopbackHostMiddleware`` and
  ``OriginGuardMiddleware`` (``src/prep/api/security.py``).
- Rejects unregistered or test-polluted project IDs via ``_require_project``.
- Default responses expose **zero query text** (``query_preview`` is ``None``).
- Opt-in ``include_query_previews=true`` passes every query through
  ``prep.core.secret_scan.apply_secret_policy(..., "redact")`` and caps it at 80 characters.
"""
from __future__ import annotations

import json
import logging
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Query

from prep.api.envelope import ok
from prep.api.routers.projects.helpers import _srv
from prep.core.audit_log import get_audit_log
from prep.core.dogfood_report import _percentile, _rows
from prep.core.paths import data_dir
from prep.core.secret_scan import apply_secret_policy

logger = logging.getLogger(__name__)

router = APIRouter(tags=["agent-activity"])

_SEARCH_TOOLS = frozenset({"prep_search", "search", "code_search", "prep_trace_search"})
_MAX_QUERY_PREVIEW_CHARS = 80
_EMPTY_SEARCH_ALERT_THRESHOLD = 3


def normalize_client_name(raw_client: Optional[str]) -> str:
    """Normalize raw MCP client identifiers into readable display names."""
    if not raw_client:
        return "Unknown client"
    cleaned = str(raw_client).strip()
    if not cleaned:
        return "Unknown client"
    lower = cleaned.lower()
    if lower in ("unknown", "none", "?"):
        return "Unknown client"
    if "claude-code" in lower or "claude code" in lower:
        return "Claude Code"
    if (
        "local-agent-mode-prep" in lower
        or "claude-desktop" in lower
        or "claude desktop" in lower
        or "claude-ai" in lower
    ):
        return "Claude Desktop"
    if "antigravity" in lower:
        return "Antigravity"
    if "cursor" in lower:
        return "Cursor"
    if "codex" in lower or lower == "rmcp" or lower.startswith("rmcp/") or "rmcp " in lower:
        return "Codex"
    if "windsurf" in lower:
        return "Windsurf"
    if "vscode" in lower or "vs code" in lower or "copilot" in lower:
        return "VS Code"
    return cleaned


def _redact_preview(query: Optional[str]) -> Optional[str]:
    """Redact credentials and cap opt-in query previews at 80 chars."""
    if not query:
        return None
    text = " ".join(str(query).split())
    if not text:
        return None
    redacted = apply_secret_policy(text, "redact")[0] or ""
    if len(redacted) <= _MAX_QUERY_PREVIEW_CHARS:
        return redacted
    return redacted[: _MAX_QUERY_PREVIEW_CHARS - 1].rstrip() + "…"


def _resolve_audit_db_path() -> Path:
    """Return the active audit_log SQLite path without mutating or creating it."""
    audit = get_audit_log()
    db_path = getattr(audit, "_db_path", None)
    if isinstance(db_path, Path):
        return db_path
    return data_dir() / "audit_log.db"


def _parse_mcp_row(ts: float, project_id: Optional[str], details_json: Optional[str]) -> Dict[str, Any]:
    try:
        d = json.loads(details_json or "{}")
    except (json.JSONDecodeError, TypeError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    legacy = d.get("metadata") if isinstance(d.get("metadata"), dict) else {}
    raw_client = d.get("client") or legacy.get("client")
    elapsed = d.get("elapsed_ms")
    elapsed_ms = float(elapsed) if isinstance(elapsed, (int, float)) else None
    result_chars_raw = d.get("result_chars")
    result_chars = int(result_chars_raw) if isinstance(result_chars_raw, (int, float)) else None
    return {
        "ts": float(ts),
        "project_id": project_id or None,
        "tool": str(d.get("tool") or legacy.get("tool") or "?"),
        "raw_client": str(raw_client) if raw_client else None,
        "client": normalize_client_name(raw_client),
        "query": d.get("query") if isinstance(d.get("query"), str) else None,
        "intent": d.get("intent") if isinstance(d.get("intent"), str) else None,
        "result_chars": result_chars,
        "empty": bool(d.get("empty")),
        "error": str(d.get("error")) if d.get("error") else None,
        "elapsed_ms": elapsed_ms,
        "is_legacy": bool(legacy and "tool" not in d),
    }


def _read_project_calls(
    audit_db: Path,
    project_id: str,
    since: float,
    until: float,
) -> Tuple[List[Dict[str, Any]], int, Optional[Dict[str, Any]]]:
    """Read attributed calls in window, unattributed routing misses, and latest attributed call."""
    # Query attributed calls and null-project routing misses in the window in one read-only scan.
    window_sql = (
        "SELECT timestamp, project_id, details FROM audit_log "
        "WHERE event_type = 'mcp_tool_call' "
        "AND timestamp >= ? AND timestamp <= ? "
        "AND (project_id = ? OR project_id IS NULL OR project_id = '') "
        "ORDER BY timestamp DESC, id DESC"
    )
    raw_rows = _rows(audit_db, window_sql, (since, until, project_id))

    attributed: List[Dict[str, Any]] = []
    unattributed_count = 0
    for ts, row_pid, details_json in raw_rows:
        parsed = _parse_mcp_row(ts, row_pid, details_json)
        if parsed["project_id"] == project_id:
            attributed.append(parsed)
        elif parsed["project_id"] is None and not parsed["is_legacy"]:
            unattributed_count += 1

    latest_call: Optional[Dict[str, Any]] = attributed[0] if attributed else None
    if latest_call is None:
        latest_sql = (
            "SELECT timestamp, project_id, details FROM audit_log "
            "WHERE event_type = 'mcp_tool_call' AND project_id = ? "
            "ORDER BY timestamp DESC, id DESC LIMIT 1"
        )
        latest_rows = _rows(audit_db, latest_sql, (project_id,))
        if latest_rows:
            ts, row_pid, details_json = latest_rows[0]
            latest_call = _parse_mcp_row(ts, row_pid, details_json)

    return attributed, unattributed_count, latest_call


def _observation_summary(project_id: str) -> Dict[str, Any]:
    """Best-effort observation stats for the project."""
    try:
        from prep.services.observation_store import observation_store

        stats = observation_store.get_stats(project_id)
        return {
            "total": int(stats.get("total", 0)),
            "fresh": int(stats.get("fresh", 0)),
            "stale": int(stats.get("stale", 0)),
            "by_category": dict(stats.get("by_category") or {}),
        }
    except Exception:
        logger.debug("Observation stats unavailable for %s", project_id, exc_info=True)
        return {"total": 0, "fresh": 0, "stale": 0, "by_category": {}}


@router.get("/projects/{project_id}/agent-activity")
def get_project_agent_activity(
    project_id: str,
    window_hours: int = Query(default=24, ge=1, le=168),
    recent_limit: int = Query(default=20, ge=0, le=50),
    include_query_previews: bool = Query(default=False),
) -> Dict[str, Any]:
    """Return honest local MCP agent activity summary for a registered project.

    Reads ``audit_log.db`` (``mcp_tool_call`` rows) and observation statistics
    read-only. Never reports fabricated stdio connection status.
    """
    _srv()._require_project(project_id)

    from prep.services.project_helpers import get_project_activity_status

    activity_status = get_project_activity_status(project_id)
    served_over_mcp = activity_status == "active"

    now = time.time()
    since = now - (window_hours * 3600.0)
    audit_db = _resolve_audit_db_path()

    attributed, unattributed_in_window, latest_call = _read_project_calls(
        audit_db, project_id, since, now
    )

    clients: Counter[str] = Counter()
    by_tool: Counter[str] = Counter()
    latencies: List[float] = []
    empty_calls = 0
    error_calls = 0

    for call in attributed:
        clients[call["client"]] += 1
        by_tool[call["tool"]] += 1
        if call["elapsed_ms"] is not None:
            latencies.append(call["elapsed_ms"])
        if call["empty"]:
            empty_calls += 1
        if call["error"]:
            error_calls += 1

    # Consecutive empty search streak from the newest search call backward.
    empty_search_streak = 0
    for call in attributed:
        if call["tool"] not in _SEARCH_TOOLS:
            continue
        if call["empty"] and not call["error"]:
            empty_search_streak += 1
        else:
            break

    total_calls = len(attributed)
    empty_rate = round(empty_calls / total_calls, 4) if total_calls > 0 else 0.0
    p50_ms = round(_percentile(latencies, 50.0), 1) if latencies else 0.0
    p90_ms = round(_percentile(latencies, 90.0), 1) if latencies else 0.0

    recent_calls: List[Dict[str, Any]] = []
    for call in attributed[:recent_limit]:
        recent_calls.append({
            "timestamp": call["ts"],
            "client": call["client"],
            "tool": call["tool"],
            "intent": call["intent"],
            "result_chars": call["result_chars"],
            "elapsed_ms": call["elapsed_ms"],
            "empty": call["empty"],
            "error": call["error"],
            "query_preview": _redact_preview(call["query"]) if include_query_previews else None,
        })

    return ok({
        "project_id": project_id,
        "window_hours": window_hours,
        "activity_status": activity_status,
        "served_over_mcp": served_over_mcp,
        "last_call_at": latest_call["ts"] if latest_call else None,
        "last_client": latest_call["client"] if latest_call else None,
        "last_tool": latest_call["tool"] if latest_call else None,
        "calls_24h": total_calls,
        "clients": dict(clients.most_common()),
        "by_tool": dict(by_tool.most_common()),
        "empty_calls": empty_calls,
        "empty_rate": empty_rate,
        "error_calls": error_calls,
        "empty_search_streak": empty_search_streak,
        "empty_search_alert": empty_search_streak >= _EMPTY_SEARCH_ALERT_THRESHOLD,
        "p50_ms": p50_ms,
        "p90_ms": p90_ms,
        "unattributed_calls_in_window": unattributed_in_window,
        "observations": _observation_summary(project_id),
        "query_previews_included": include_query_previews,
        "recent_calls": recent_calls,
    })
