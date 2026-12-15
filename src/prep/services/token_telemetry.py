"""
Token Telemetry Module — Phase 56F
===================================
Tracks LLM token usage across the application using ContextVars.
"""
from __future__ import annotations

import contextvars
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import logging

logger = logging.getLogger(__name__)

# Core context variable for telemetry
_telemetry_ctx: contextvars.ContextVar[Optional[Dict[str, str]]] = contextvars.ContextVar(
    "telemetry_ctx", default=None
)

# Thread-safe fallback for Python 3.11 where ThreadPoolExecutor does NOT
# propagate ContextVars to child threads.  The pipeline processes one stage
# per project at a time, so this fallback always reflects the active stage.
_fallback_ctx: Optional[Dict[str, str]] = None
_fallback_entries: List[tuple[int, Dict[str, str]]] = []
_fallback_seq = 0
_fallback_lock = threading.Lock()
_thread_ctx_local = threading.local()


def get_active_telemetry_context() -> Optional[Dict[str, str]]:
    """Return active ``{project_id, task_id}`` from ContextVar, thread-local, or fallback."""
    ctx = _telemetry_ctx.get()
    if ctx:
        return ctx
    local_ctx = getattr(_thread_ctx_local, "ctx", None)
    if local_ctx:
        return local_ctx
    with _fallback_lock:
        return _fallback_ctx


def inherit_telemetry_context(fn):
    """Wrap ``fn`` so it inherits the caller's ``{project_id, task_id}`` in worker threads."""
    captured = get_active_telemetry_context()
    if not captured:
        return fn

    def _wrapped(*args, **kwargs):
        with set_telemetry_context(captured["project_id"], captured["task_id"]):
            return fn(*args, **kwargs)

    return _wrapped

@dataclass
class ActiveLLMRequest:
    project_id: str
    task_id: str
    model: str
    provider: str
    start_time: float
    model_slot: Optional[str] = None
    # Phase 119 Swarm Authority: per-call swarm phase tag.  Set by
    # SwarmOrchestrator around _coordinate / _fan_out / _synthesize so the
    # AI Gateway can render the three-phase breakdown when a swarm is
    # actually running.  None for non-swarm calls (parallel, sequential,
    # agent ops).  Values: "coordinator" | "worker" | "synthesizer".
    swarm_role: Optional[str] = None

# Track active requests uniquely by thread ID
_active_requests: Dict[int, ActiveLLMRequest] = {}
_active_requests_lock = threading.Lock()

# Phase 119 Swarm Authority: per-thread swarm role context.
# Lifecycle: SwarmOrchestrator wraps each phase in `set_swarm_role(role)`.
# track_active_request reads it and stamps the role onto the
# ActiveLLMRequest entry so /llm/slots/status can group by role.
#
# Like telemetry context, we keep both a ContextVar (asyncio-correct) and
# a thread-local fallback (Python 3.11 ThreadPoolExecutor doesn't
# propagate ContextVars to child threads).  The fan-out path crosses
# thread boundaries, so the fallback is the load-bearing path here.
_swarm_role_ctx: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "swarm_role_ctx", default=None,
)
_swarm_role_local = threading.local()


def _get_swarm_role() -> Optional[str]:
    """Resolve the active swarm role for the current thread.

    Checks the ContextVar first (asyncio path), then the thread-local
    fallback (ThreadPoolExecutor children).  Returns None when no swarm
    is active.
    """
    role = _swarm_role_ctx.get()
    if role is not None:
        return role
    return getattr(_swarm_role_local, "role", None)


@contextmanager
def set_swarm_role(role: Optional[str]) -> Iterator[None]:
    """Tag any LLM call inside this block with a swarm phase role.

    Use ``coordinator`` for the planning call, ``worker`` for fan-out
    calls, ``synthesizer`` for the aggregation call.  The wrapper is a
    no-op when ``role`` is None — useful for caller code that wants a
    single ``with set_swarm_role(maybe_role):`` regardless of whether the
    enclosing path is actually a swarm.
    """
    if role is None:
        yield
        return
    token = _swarm_role_ctx.set(role)
    prev = getattr(_swarm_role_local, "role", None)
    _swarm_role_local.role = role
    try:
        yield
    finally:
        _swarm_role_ctx.reset(token)
        _swarm_role_local.role = prev


@contextmanager
def set_telemetry_context(project_id: str, task_id: str) -> Iterator[None]:
    """Set the telemetry context for the current thread/asyncio task.

    Any LLM generation performed within this block will automatically
    log token usage against this project and task.
    """
    global _fallback_ctx, _fallback_seq
    ctx_data = {"project_id": project_id, "task_id": task_id}
    token = _telemetry_ctx.set(ctx_data)
    prev_local = getattr(_thread_ctx_local, "ctx", None)
    _thread_ctx_local.ctx = ctx_data
    with _fallback_lock:
        _fallback_seq += 1
        entry_id = _fallback_seq
        _fallback_entries.append((entry_id, ctx_data))
        _fallback_ctx = ctx_data
    try:
        yield
    finally:
        _telemetry_ctx.reset(token)
        _thread_ctx_local.ctx = prev_local
        with _fallback_lock:
            _fallback_entries[:] = [(eid, d) for eid, d in _fallback_entries if eid != entry_id]
            _fallback_ctx = _fallback_entries[-1][1] if _fallback_entries else None


@dataclass
class TokenUsageRow:
    project_id: str
    task_id: str
    timestamp: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    model: str
    provider: str
    cached_tokens: int = 0
    reasoning_tokens: int = 0
    endpoint_id: str = ""
    cost_usd: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_id": self.project_id,
            "task_id": self.task_id,
            "timestamp": self.timestamp,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "cached_tokens": self.cached_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "endpoint_id": self.endpoint_id,
            "cost_usd": self.cost_usd,
            "model": self.model,
            "provider": self.provider,
        }

    @staticmethod
    def from_row(row: sqlite3.Row) -> "TokenUsageRow":
        keys = set(row.keys())
        return TokenUsageRow(
            project_id=row["project_id"],
            task_id=row["task_id"],
            timestamp=row["timestamp"],
            prompt_tokens=row["prompt_tokens"],
            completion_tokens=row["completion_tokens"],
            total_tokens=row["total_tokens"],
            model=row["model"],
            provider=row["provider"],
            cached_tokens=int(row["cached_tokens"] or 0) if "cached_tokens" in keys else 0,
            reasoning_tokens=int(row["reasoning_tokens"] or 0) if "reasoning_tokens" in keys else 0,
            endpoint_id=str(row["endpoint_id"] or "") if "endpoint_id" in keys else "",
            cost_usd=row["cost_usd"] if "cost_usd" in keys else None,
        )


class TokenTelemetryStore:
    """Thread-safe SQLite store for LLM token usage telemetry.
    
    Uses WAL mode for concurrent read/write and autocommit to avoid
    blocking the write lock on every INSERT during concurrent pipeline.
    """

    def __init__(self) -> None:
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = threading.Lock()

    def init(self, db_path: Path) -> None:
        """Initialize the telemetry table. Reuses the shared settings DB."""
        with self._lock:
            if self._conn is not None:
                return
            self._conn = sqlite3.connect(
                str(db_path),
                check_same_thread=False,
                # autocommit — WAL handles durability; avoids blocking the
                # lock with a commit() on every pipeline INSERT.
                isolation_level=None,
                timeout=30,
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=DELETE")
            self._conn.execute("PRAGMA busy_timeout=30000")
            self._create_tables()

    def close(self) -> None:
        with self._lock:
            if self._conn:
                self._conn.close()
                self._conn = None

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("TokenTelemetryStore not initialized")
        return self._conn

    def _create_tables(self) -> None:
        conn = self._conn
        if conn is None:
            return
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS token_usage (
                project_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                timestamp REAL NOT NULL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                total_tokens INTEGER NOT NULL DEFAULT 0,
                cached_tokens INTEGER NOT NULL DEFAULT 0,
                reasoning_tokens INTEGER NOT NULL DEFAULT 0,
                endpoint_id TEXT NOT NULL DEFAULT '',
                cost_usd REAL,
                model TEXT NOT NULL,
                provider TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_token_usage_project ON token_usage (project_id, timestamp DESC);
            CREATE INDEX IF NOT EXISTS idx_token_usage_task ON token_usage (project_id, task_id);
        """)
        existing_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(token_usage)").fetchall()
        }
        migrations = (
            ("cached_tokens", "INTEGER NOT NULL DEFAULT 0"),
            ("reasoning_tokens", "INTEGER NOT NULL DEFAULT 0"),
            ("endpoint_id", "TEXT NOT NULL DEFAULT ''"),
            ("cost_usd", "REAL"),
        )
        for col_name, col_def in migrations:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE token_usage ADD COLUMN {col_name} {col_def}")

    def record_usage(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        model: str,
        provider: str,
        *,
        cached_tokens: int = 0,
        reasoning_tokens: int = 0,
        endpoint_id: str = "",
        cost_usd: Optional[float] = None,
    ) -> None:
        """Record usage if a telemetry context is currently active."""
        ctx = get_active_telemetry_context()
        if not ctx:
            return  # No active pipeline context

        project_id = ctx["project_id"]
        task_id = ctx["task_id"]

        # Don't record zero-token events
        if total_tokens <= 0:
            return

        with self._lock:
            if self._conn is None:
                return
            self._conn.execute(
                """INSERT INTO token_usage
                   (project_id, task_id, timestamp, prompt_tokens, completion_tokens,
                    total_tokens, cached_tokens, reasoning_tokens, endpoint_id, cost_usd,
                    model, provider)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    project_id,
                    task_id,
                    time.time(),
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    int(cached_tokens or 0),
                    int(reasoning_tokens or 0),
                    str(endpoint_id or ""),
                    cost_usd,
                    model,
                    provider,
                )
            )
            # No explicit commit — autocommit mode + WAL handles durability

    def get_aggregated_usage(self, project_id: str, since_timestamp: float = 0.0) -> Dict[str, Any]:
        """
        Returns aggregated usage for a project grouped by task_id.
        Useful for building the AI Gateway metrics response.
        """
        conn = self._require_conn()
        with self._lock:
            rows = conn.execute(
                """SELECT task_id,
                          SUM(prompt_tokens) as prompt,
                          SUM(completion_tokens) as completion,
                          SUM(total_tokens) as total,
                          SUM(cached_tokens) as cached,
                          SUM(reasoning_tokens) as reasoning,
                          SUM(COALESCE(cost_usd, 0.0)) as cost
                   FROM token_usage
                   WHERE project_id = ? AND timestamp >= ?
                   GROUP BY task_id""",
                (project_id, since_timestamp)
            ).fetchall()

        result = {}
        for row in rows:
            result[row["task_id"]] = {
                "prompt_tokens": row["prompt"],
                "completion_tokens": row["completion"],
                "total_tokens": row["total"],
                "cached_tokens": row["cached"] or 0,
                "reasoning_tokens": row["reasoning"] or 0,
                "cost_usd": round(float(row["cost"] or 0.0), 6),
            }
        return result

    def track_active_request(self, model: str, provider: str, model_slot: Optional[str] = None) -> None:
        ctx = get_active_telemetry_context()
        if not ctx:
            return

        tid = threading.get_ident()
        with _active_requests_lock:
            _active_requests[tid] = ActiveLLMRequest(
                project_id=ctx["project_id"],
                task_id=ctx["task_id"],
                model=model,
                provider=provider,
                start_time=time.time(),
                model_slot=model_slot,
                # Phase 119 Swarm Authority: stamp the swarm phase role
                # if SwarmOrchestrator opened a `set_swarm_role(...)`
                # block above this call.  None for normal calls.
                swarm_role=_get_swarm_role(),
            )

    def untrack_active_request(self) -> None:
        tid = threading.get_ident()
        with _active_requests_lock:
            _active_requests.pop(tid, None)

    def get_active_requests(self) -> List[Dict[str, Any]]:
        with _active_requests_lock:
            now = time.time()
            return [
                {
                    "project_id": req.project_id,
                    "task_id": req.task_id,
                    "model": req.model,
                    "provider": req.provider,
                    "model_slot": req.model_slot,
                    "swarm_role": req.swarm_role,
                    "duration_seconds": now - req.start_time,
                }
                for req in _active_requests.values()
            ]

    def dump_active_state(self) -> List[Dict[str, Any]]:
        """Phase 136 Part 15 — diagnostic snapshot of ``_active_requests``.

        Returns one dict per entry annotated with the thread's name and
        liveness so a leak hunter can tell whether stale entries are
        orphaned on dead threads (``thread_alive=False``) or actively
        held by live threads that just haven't called
        ``untrack_active_request`` yet.

        Use case: when ``len(_active_requests for project X) > scheduler
        in_flight for that project's node``, dump this and look for
        entries whose ``thread_name`` doesn't match the currently-active
        ThreadPoolExecutor (e.g. a ``swarm-fanout`` name appearing while
        the live stage is ``inferred_edges``).
        """
        now = time.time()
        # threading.enumerate() returns only currently-alive threads.
        # Build a tid → Thread map once so we don't re-walk per entry.
        alive_by_tid: Dict[int, threading.Thread] = {
            t.ident: t for t in threading.enumerate() if t.ident is not None
        }
        with _active_requests_lock:
            out: List[Dict[str, Any]] = []
            for tid, req in _active_requests.items():
                thread = alive_by_tid.get(tid)
                out.append({
                    "tid": tid,
                    "thread_name": thread.name if thread is not None else None,
                    "thread_alive": thread is not None,
                    "age_seconds": max(0.0, now - req.start_time),
                    "project_id": req.project_id,
                    "task_id": req.task_id,
                    "model": req.model,
                    "provider": req.provider,
                    "model_slot": req.model_slot,
                    "swarm_role": req.swarm_role,
                })
            return out

telemetry = TokenTelemetryStore()
