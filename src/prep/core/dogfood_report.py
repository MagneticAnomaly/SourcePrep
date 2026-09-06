"""Cross-project dogfood roll-up.

Two signals feed the dogfooding loop, both written under ``data_dir()``:

* ``audit_log.db`` — one ``mcp_tool_call`` row per MCP tool call, written
  by ``prep.mcp.server`` with tool, project, query, empty flag, error and
  latency.  Nothing is required of the agent; every session in every
  registered project is a sample.
* ``prep_observations.db`` — agent-saved observations.  The ``dogfood:``
  prefix (see the managed rules block) marks feedback about a SourcePrep
  result that was unhelpful, incomplete, or wrong.

``registry.db`` supplies project names and the set of registered
projects, so the report can also say which projects have gone quiet.

All stores are opened read-only; a missing store or table reads as empty.
"""

from __future__ import annotations

import json
import math
import sqlite3
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

DOGFOOD_PREFIX = "dogfood:"
UNKNOWN_PROJECT = "(unknown)"
DAY_SECONDS = 86400.0


@dataclass
class ToolStats:
    project: str
    tool: str
    calls: int = 0
    empty: int = 0
    errors: int = 0
    p50_ms: float = 0.0
    p95_ms: float = 0.0


@dataclass
class Report:
    since: float
    until: float
    calls: int = 0
    clients: Dict[str, int] = field(default_factory=dict)
    per_tool: List[ToolStats] = field(default_factory=list)
    misses: List[Dict[str, Any]] = field(default_factory=list)
    observations: List[Dict[str, Any]] = field(default_factory=list)
    idle_projects: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["per_tool"] = [asdict(s) for s in self.per_tool]
        return d


# ── Store readers ───────────────────────────────────────────────────


def _rows(db_path: Path, sql: str, params: Sequence[Any]) -> List[Tuple[Any, ...]]:
    """Run one read-only query; a missing file or table is an empty result."""
    if not db_path.exists():
        return []
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.OperationalError:
        return []
    try:
        return list(conn.execute(sql, tuple(params)))
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def _project_names(registry_db: Path) -> Dict[str, str]:
    return {pid: name for pid, name in _rows(registry_db, "SELECT id, name FROM projects", ())}


def _mcp_calls(audit_db: Path, since: float, until: float) -> Iterator[Dict[str, Any]]:
    """Yield normalised ``mcp_tool_call`` rows, newest first.

    Rows written before the outcome telemetry landed carry only
    ``{"metadata": {"tool": ...}}`` and no project; they are still counted.
    """
    sql = (
        "SELECT timestamp, project_id, details FROM audit_log "
        "WHERE event_type = 'mcp_tool_call' AND timestamp >= ? AND timestamp <= ? "
        "ORDER BY timestamp DESC, id DESC"
    )
    for ts, project_id, details_json in _rows(audit_db, sql, (since, until)):
        try:
            d = json.loads(details_json or "{}")
        except json.JSONDecodeError:
            d = {}
        legacy = d.get("metadata") if isinstance(d.get("metadata"), dict) else {}
        yield {
            "ts": ts,
            "project_id": project_id,
            "tool": d.get("tool") or legacy.get("tool") or "?",
            "client": d.get("client") or "unknown",
            "query": d.get("query"),
            "intent": d.get("intent"),
            "empty": bool(d.get("empty")),
            "error": d.get("error"),
            "elapsed_ms": d.get("elapsed_ms"),
        }


def _dogfood_observations(obs_db: Path, since: float, until: float) -> List[Tuple[Any, ...]]:
    sql = (
        "SELECT project_id, category, content, file_path, created_at FROM observations "
        "WHERE content LIKE ? AND created_at >= ? AND created_at <= ? "
        "ORDER BY created_at DESC"
    )
    return _rows(obs_db, sql, (DOGFOOD_PREFIX + "%", since, until))


# ── Aggregation ─────────────────────────────────────────────────────


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100.0 * len(ordered)))
    return float(ordered[rank - 1])


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def build_report(data_dir: Path, *, days: int = 7, now: Optional[float] = None) -> Report:
    until = time.time() if now is None else now
    since = until - days * DAY_SECONDS
    names = _project_names(data_dir / "registry.db")

    def label(project_id: Optional[str]) -> str:
        if not project_id:
            return UNKNOWN_PROJECT
        return names.get(project_id, project_id[:8])

    report = Report(since=since, until=until)
    clients: Counter[str] = Counter()
    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    active_ids: set[str] = set()

    for call in _mcp_calls(data_dir / "audit_log.db", since, until):
        report.calls += 1
        clients[call["client"]] += 1
        if call["project_id"]:
            active_ids.add(call["project_id"])
        grouped[(label(call["project_id"]), call["tool"])].append(call)
        if call["empty"] and not call["error"]:
            report.misses.append(
                {
                    "when": _iso(call["ts"]),
                    "project": label(call["project_id"]),
                    "tool": call["tool"],
                    "intent": call["intent"],
                    "query": call["query"],
                }
            )

    report.clients = dict(clients.most_common())
    for (project, tool), calls in grouped.items():
        latencies = [float(c["elapsed_ms"]) for c in calls if c["elapsed_ms"] is not None]
        report.per_tool.append(
            ToolStats(
                project=project,
                tool=tool,
                calls=len(calls),
                empty=sum(1 for c in calls if c["empty"] and not c["error"]),
                errors=sum(1 for c in calls if c["error"]),
                p50_ms=_percentile(latencies, 50),
                p95_ms=_percentile(latencies, 95),
            )
        )
    report.per_tool.sort(key=lambda s: (s.project, -s.calls, s.tool))

    for project_id, category, content, file_path, created_at in _dogfood_observations(
        data_dir / "prep_observations.db", since, until
    ):
        report.observations.append(
            {
                "when": _iso(created_at),
                "project": label(project_id),
                "category": category,
                "content": content,
                "file_path": file_path,
            }
        )

    report.idle_projects = sorted(
        name for pid, name in names.items() if pid not in active_ids
    )
    return report


# ── Rendering ───────────────────────────────────────────────────────


def render_text(report: Report, *, max_misses: int = 40) -> str:
    days = round((report.until - report.since) / DAY_SECONDS)
    projects = {s.project for s in report.per_tool}
    clients = ", ".join(f"{name} {n}" for name, n in report.clients.items()) or "none"
    lines = [
        f"Dogfood report — last {days} days ({_iso(report.since)} → {_iso(report.until)} UTC)",
        f"Calls: {report.calls} across {len(projects)} projects · clients: {clients}",
        "",
        f"{'Project / tool':<44}{'calls':>6}{'empty':>7}{'errors':>8}{'p50ms':>8}{'p95ms':>8}",
    ]
    for s in report.per_tool:
        empty_pct = f"{s.empty}({s.empty * 100 // s.calls}%)" if s.calls else "0"
        lines.append(
            f"  {s.project + ' / ' + s.tool:<42}{s.calls:>6}{empty_pct:>7}"
            f"{s.errors:>8}{s.p50_ms:>8.0f}{s.p95_ms:>8.0f}"
        )
    if not report.per_tool:
        lines.append("  (no calls in window)")

    lines += ["", f"Misses — empty results, newest first ({len(report.misses)} total)"]
    for m in report.misses[:max_misses]:
        intent = f"[{m['intent']}]" if m["intent"] else ""
        query = f'"{m["query"]}"' if m["query"] else "(no query)"
        lines.append(f"  {m['when']}  {m['project']}  {m['tool']}{intent}  {query}")
    if not report.misses:
        lines.append("  (none)")

    lines += ["", f"{DOGFOOD_PREFIX} observations ({len(report.observations)})"]
    for o in report.observations:
        where = f"  @ {o['file_path']}" if o["file_path"] else ""
        lines.append(f"  {o['when']}  {o['project']} [{o['category']}]{where}")
        lines.append(f"      {o['content']}")
    if not report.observations:
        lines.append("  (none)")

    lines += ["", "Idle projects — registered, no calls in window"]
    lines.append("  " + (", ".join(report.idle_projects) if report.idle_projects else "(none)"))
    return "\n".join(lines) + "\n"
