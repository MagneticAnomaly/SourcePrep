"""
EA-H1: Append-only audit log for enterprise security and compliance.

Records security events, policy violations, LLM API calls, license
activations, and admin actions. Stored in a SQLite table alongside
the settings store.

This is NOT the codebase audit system (core/audit/) — this is the
activity/security event log designed in ENTERPRISE_ADMIN_DESIGN.md §13A.

Usage:
    from prep.core.audit_log import audit_log
    audit_log.record("llm_api_call", provider="google", model="gemini-2.5-flash", tokens=1500)
    audit_log.record("policy_violation", action="add_endpoint", provider="openai", blocked=True)
    entries = audit_log.query(severity="WARNING", limit=50)
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SCHEMA_VERSION = 1


@dataclass
class AuditEntry:
    """A single audit log entry."""
    id: int = 0
    timestamp: float = 0.0
    event_type: str = ""
    severity: str = "INFO"
    message: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    project_id: Optional[str] = None
    user: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "severity": self.severity,
            "message": self.message,
            "details": self.details,
            "project_id": self.project_id,
            "user": self.user,
        }


# Event types and their default severities
EVENT_SEVERITIES: Dict[str, str] = {
    # License events
    "license_activated": "INFO",
    "license_deactivated": "INFO",
    "license_verification_failed": "WARNING",
    "license_expired": "WARNING",
    # Policy events
    "policy_violation_blocked": "WARNING",
    "policy_violation_allowed": "INFO",
    "config_drift_detected": "WARNING",
    # LLM/DLP events
    "llm_api_call": "INFO",
    "dlp_file_blocked": "INFO",
    "dlp_provider_blocked": "WARNING",
    "dlp_secrets_redacted": "INFO",
    # Security events
    "secrets_in_config": "CRITICAL",
    "index_hash_mismatch": "CRITICAL",
    "ssrf_attempt_blocked": "WARNING",
    "mcp_rate_limit_exceeded": "WARNING",
    "suspicious_llm_output": "WARNING",
    "unicode_injection_detected": "WARNING",
    "lookalike_text_detected": "WARNING",
    # Sync events
    "s3_endpoint_changed": "WARNING",
    "index_downloaded": "INFO",
    "index_uploaded": "INFO",
    # Admin actions
    "machine_revoked": "INFO",
    "project_quarantined": "WARNING",
    "endpoint_blocked": "WARNING",
    "config_approved": "INFO",
    "security_report_exported": "INFO",
    # Budget events
    "budget_threshold_80": "WARNING",
    "budget_threshold_100": "WARNING",
    "budget_exceeded": "WARNING",
}


class AuditLog:
    """Append-only SQLite audit log for enterprise security events."""

    def __init__(self):
        self._db_path: Optional[Path] = None
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = threading.Lock()

    def init(self, db_path: Path) -> None:
        """Initialize with a database path. Safe to call multiple times."""
        with self._lock:
            if self._conn is not None:
                return
            self._db_path = db_path
            db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._create_tables()
            logger.debug("Audit log initialized at %s", db_path)

    def _create_tables(self) -> None:
        assert self._conn
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'INFO',
                message TEXT NOT NULL DEFAULT '',
                details TEXT NOT NULL DEFAULT '{}',
                project_id TEXT,
                user TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp DESC);
            CREATE INDEX IF NOT EXISTS idx_audit_event_type ON audit_log(event_type);
            CREATE INDEX IF NOT EXISTS idx_audit_severity ON audit_log(severity);
            CREATE INDEX IF NOT EXISTS idx_audit_project ON audit_log(project_id);
        """)
        self._conn.commit()

    def _ensure_init(self) -> None:
        """Auto-initialize under data_dir() if not already initialized."""
        if self._conn is not None:
            return
        from prep.core.paths import data_dir

        self.init(data_dir() / "audit_log.db")

    def record(
        self,
        event_type: str,
        message: str = "",
        *,
        severity: Optional[str] = None,
        project_id: Optional[str] = None,
        user: Optional[str] = None,
        **details: Any,
    ) -> int:
        """Record an audit event. Returns the entry ID.

        Args:
            event_type: Event type key (see EVENT_SEVERITIES)
            message: Human-readable description
            severity: Override severity (default: lookup from EVENT_SEVERITIES)
            project_id: Associated project ID (optional)
            user: User identifier (optional)
            **details: Additional key-value data stored as JSON
        """
        self._ensure_init()
        assert self._conn

        if severity is None:
            severity = EVENT_SEVERITIES.get(event_type, "INFO")

        now = time.time()
        details_json = json.dumps(details, default=str)

        with self._lock:
            cursor = self._conn.execute(
                """INSERT INTO audit_log (timestamp, event_type, severity, message, details, project_id, user)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (now, event_type, severity, message, details_json, project_id, user),
            )
            self._conn.commit()
            entry_id = cursor.lastrowid or 0

        logger.debug("Audit [%s] %s: %s", severity, event_type, message[:100])
        return entry_id

    def query(
        self,
        *,
        event_type: Optional[str] = None,
        severity: Optional[str] = None,
        project_id: Optional[str] = None,
        since: Optional[float] = None,
        until: Optional[float] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[AuditEntry]:
        """Query audit log entries with filters.

        Returns entries ordered by timestamp descending (newest first).
        """
        self._ensure_init()
        assert self._conn

        conditions: List[str] = []
        params: List[Any] = []

        if event_type:
            conditions.append("event_type = ?")
            params.append(event_type)
        if severity:
            conditions.append("severity = ?")
            params.append(severity)
        if project_id:
            conditions.append("project_id = ?")
            params.append(project_id)
        if since is not None:
            conditions.append("timestamp >= ?")
            params.append(since)
        if until is not None:
            conditions.append("timestamp <= ?")
            params.append(until)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        sql = f"SELECT id, timestamp, event_type, severity, message, details, project_id, user FROM audit_log {where} ORDER BY timestamp DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()

        entries: List[AuditEntry] = []
        for row in rows:
            try:
                details = json.loads(row[5]) if row[5] else {}
            except (json.JSONDecodeError, TypeError):
                details = {}
            entries.append(AuditEntry(
                id=row[0],
                timestamp=row[1],
                event_type=row[2],
                severity=row[3],
                message=row[4],
                details=details,
                project_id=row[6],
                user=row[7],
            ))
        return entries

    def count(
        self,
        *,
        event_type: Optional[str] = None,
        severity: Optional[str] = None,
        since: Optional[float] = None,
        until: Optional[float] = None,
    ) -> int:
        """Count entries matching filters."""
        self._ensure_init()
        assert self._conn

        conditions: List[str] = []
        params: List[Any] = []
        if event_type:
            conditions.append("event_type = ?")
            params.append(event_type)
        if severity:
            conditions.append("severity = ?")
            params.append(severity)
        if since is not None:
            conditions.append("timestamp >= ?")
            params.append(since)
        if until is not None:
            conditions.append("timestamp <= ?")
            params.append(until)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        sql = f"SELECT COUNT(*) FROM audit_log {where}"

        with self._lock:
            return self._conn.execute(sql, params).fetchone()[0]

    def purge_before(self, cutoff_timestamp: float) -> int:
        """Delete entries older than the cutoff. Returns count deleted.

        Used for data retention policy (EA-K4).
        """
        self._ensure_init()
        assert self._conn

        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM audit_log WHERE timestamp < ?", (cutoff_timestamp,)
            )
            self._conn.commit()
            return cursor.rowcount

    # ── EA-H3: Token usage tracking ───────────────────────────────

    def record_token_usage(
        self,
        provider: str,
        model: str,
        tokens: int,
        *,
        stage: str = "",
        project_id: Optional[str] = None,
        endpoint_url: str = "",
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cached_tokens: int = 0,
        reasoning_tokens: int = 0,
        cost_usd: Optional[float] = None,
    ) -> int:
        """Record token usage for an LLM API call.

        Convenience wrapper around record() that standardizes the token
        usage event format for aggregation queries.
        """
        return self.record(
            "llm_api_call",
            f"{provider}/{model}: {tokens} tokens" + (f" [{stage}]" if stage else ""),
            project_id=project_id,
            provider=provider,
            model=model,
            tokens=tokens,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            reasoning_tokens=reasoning_tokens,
            cost_usd=cost_usd,
            stage=stage,
            endpoint_url=endpoint_url,
        )

    # ── EA-H8: CSV export ────────────────────────────────────────

    def export_csv(self, *, limit: int = 50_000) -> str:
        """Export the audit log as a CSV string.

        Used by the ``/admin/audit-log/export?format=csv`` endpoint.
        Returns a UTF-8 CSV string with headers.
        """
        import csv
        import io

        entries = self.query(limit=limit)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "timestamp", "event_type", "severity", "message", "details", "project_id", "user"])
        for e in entries:
            writer.writerow([
                e.id, e.timestamp, e.event_type, e.severity,
                e.message, json.dumps(e.details, default=str),
                e.project_id or "", e.user or "",
            ])
        return buf.getvalue()

    def get_token_usage(
        self,
        *,
        project_id: Optional[str] = None,
        since: Optional[float] = None,
        until: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Aggregate token usage and exact cost from audit log via SQL.

        Uses SQLite aggregation so large histories are never truncated at
        an arbitrary query limit. Returns breakdown by provider, model, stage,
        and exact ``prompt_tokens``/``completion_tokens``/``cached_tokens``/
        ``reasoning_tokens``/``cost_usd``.
        """
        self._ensure_init()
        assert self._conn

        conditions: List[str] = ["event_type = ?", "json_valid(details)"]
        params: List[Any] = ["llm_api_call"]
        if project_id:
            conditions.append("project_id = ?")
            params.append(project_id)
        if since is not None:
            conditions.append("timestamp >= ?")
            params.append(since)
        if until is not None:
            conditions.append("timestamp <= ?")
            params.append(until)
        where = f"WHERE {' AND '.join(conditions)}"

        totals_sql = f"""
            SELECT
                COUNT(*),
                COALESCE(SUM(CAST(json_extract(details, '$.tokens') AS INTEGER)), 0),
                COALESCE(SUM(CAST(json_extract(details, '$.prompt_tokens') AS INTEGER)), 0),
                COALESCE(SUM(CAST(json_extract(details, '$.completion_tokens') AS INTEGER)), 0),
                COALESCE(SUM(CAST(json_extract(details, '$.cached_tokens') AS INTEGER)), 0),
                COALESCE(SUM(CAST(json_extract(details, '$.reasoning_tokens') AS INTEGER)), 0),
                COALESCE(SUM(CAST(json_extract(details, '$.cost_usd') AS REAL)), 0.0)
            FROM audit_log
            {where}
            AND json_extract(details, '$.tokens') IS NOT NULL
        """
        by_provider_sql = f"""
            SELECT COALESCE(NULLIF(json_extract(details, '$.provider'), ''), 'unknown'),
                   COALESCE(SUM(CAST(json_extract(details, '$.tokens') AS INTEGER)), 0)
            FROM audit_log {where} AND json_extract(details, '$.tokens') IS NOT NULL
            GROUP BY 1
        """
        by_model_sql = f"""
            SELECT COALESCE(NULLIF(json_extract(details, '$.model'), ''), 'unknown'),
                   COALESCE(SUM(CAST(json_extract(details, '$.tokens') AS INTEGER)), 0),
                   COALESCE(SUM(CAST(json_extract(details, '$.cost_usd') AS REAL)), 0.0),
                   COALESCE(SUM(CASE WHEN json_extract(details, '$.cost_usd') IS NULL
                                     THEN CAST(json_extract(details, '$.tokens') AS INTEGER)
                                     ELSE 0 END), 0),
                   COALESCE(SUM(CASE WHEN json_extract(details, '$.cost_usd') IS NOT NULL
                                     THEN 1 ELSE 0 END), 0)
            FROM audit_log {where} AND json_extract(details, '$.tokens') IS NOT NULL
            GROUP BY 1
        """
        by_stage_sql = f"""
            SELECT COALESCE(NULLIF(json_extract(details, '$.stage'), ''), 'unknown'),
                   COALESCE(SUM(CAST(json_extract(details, '$.tokens') AS INTEGER)), 0)
            FROM audit_log {where} AND json_extract(details, '$.tokens') IS NOT NULL
            GROUP BY 1
        """

        with self._lock:
            row = self._conn.execute(totals_sql, params).fetchone()
            prov_rows = self._conn.execute(by_provider_sql, params).fetchall()
            model_rows = self._conn.execute(by_model_sql, params).fetchall()
            stage_rows = self._conn.execute(by_stage_sql, params).fetchall()

        call_count = int(row[0] or 0) if row else 0
        total_tokens = int(row[1] or 0) if row else 0
        prompt_tokens = int(row[2] or 0) if row else 0
        completion_tokens = int(row[3] or 0) if row else 0
        cached_tokens = int(row[4] or 0) if row else 0
        reasoning_tokens = int(row[5] or 0) if row else 0
        cost_usd = round(float(row[6] or 0.0), 6) if row else 0.0

        by_provider = {str(p or "unknown"): int(t or 0) for p, t in prov_rows}
        by_model = {str(m or "unknown"): int(t or 0) for m, t, _c, _u, _n in model_rows}
        exact_cost_by_model = {
            str(m or "unknown"): round(float(c or 0.0), 6)
            for m, _t, c, _u, priced_count in model_rows
            if priced_count and int(priced_count) > 0
        }
        unpriced_tokens_by_model = {
            str(m or "unknown"): int(unpriced or 0)
            for m, _t, _c, unpriced, _p in model_rows
            if unpriced and int(unpriced) > 0
        }
        by_stage = {str(s or "unknown"): int(t or 0) for s, t in stage_rows}

        return {
            "total_tokens": total_tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "cached_tokens": cached_tokens,
            "reasoning_tokens": reasoning_tokens,
            "cost_usd": cost_usd,
            "exact_cost_by_model": exact_cost_by_model,
            "unpriced_tokens_by_model": unpriced_tokens_by_model,
            "call_count": call_count,
            "by_provider": by_provider,
            "by_model": by_model,
            "by_stage": by_stage,
        }


# Security-relevant event types (for EA-I9 security event log filtering)
SECURITY_EVENT_TYPES = {
    "license_verification_failed", "license_expired",
    "policy_violation_blocked", "policy_violation_allowed",
    "config_drift_detected",
    "dlp_file_blocked", "dlp_provider_blocked", "dlp_secrets_redacted",
    "secrets_in_config", "index_hash_mismatch",
    "ssrf_attempt_blocked", "mcp_rate_limit_exceeded",
    "suspicious_llm_output", "unicode_injection_detected", "lookalike_text_detected",
    "s3_endpoint_changed",
    "machine_revoked", "project_quarantined", "endpoint_blocked",
    "budget_threshold_80", "budget_threshold_100", "budget_exceeded",
}


# Singleton instance
audit_log = AuditLog()


def get_audit_log() -> AuditLog:
    """Return the global AuditLog singleton.

    Preferred accessor — callers should use this instead of importing
    the ``audit_log`` variable directly so the singleton is always
    returned regardless of import-time initialisation order.
    """
    return audit_log
