"""
Prep Pipeline Journal — Phase 25 (Crash Protection)
======================================================

Persistent "black box" recorder for pipeline runs.  Survives process
crashes, power loss, and browser refreshes.

**Design:**
  - Uses the shared ``prep_settings.db`` SQLite database.
  - Dedicated ``pipeline_runs`` table (not the generic key-value store).
  - Every state transition is written *before* the work begins (WAL).
  - Heartbeat column updated every ~10s by running workers.
  - On startup, any row still marked ``running`` is a crash survivor.

**Recovery protocol:**
  1. On init, scan for ``status = 'running'``.
  2. If ``last_heartbeat`` is stale (>60s old), mark as ``crashed``.
  3. Expose crashed runs via ``get_crashed_runs()`` for the UI to offer
     "Resume" or "Discard".

**Idempotency insight:**
  Each pipeline stage reads from the *previous* stage's output and
  overwrites its own.  A crash mid-stage leaves the previous stage's
  files intact.  Therefore, restarting the crashed stage is always safe.

**Checkpoint files:**
  Before stages that *modify* existing overlay files (deepening re-writes
  ``trace_epistemic.jsonl``), we copy to ``.bak``.  On corrupt detection,
  we restore from ``.bak``.

Usage::

    from prep.services.pipeline_journal import journal

    run_id = journal.start_run("proj-1", "fast_sync", ["structural", "catalogue", ...])
    journal.stage_started(run_id, "structural")
    journal.heartbeat(run_id)
    journal.stage_completed(run_id, "structural")
    journal.run_completed(run_id)

    # On startup:
    crashed = journal.recover_crashed_runs()
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# How many seconds without a heartbeat before we consider a run crashed
HEARTBEAT_TIMEOUT_S = 60.0

# How often the heartbeat thread updates (seconds)
HEARTBEAT_INTERVAL_S = 10.0


# ── Data Classes ────────────────────────────────────────────────

@dataclass
class JournalEntry:
    """A single pipeline run record from the journal."""
    run_id: str
    project_id: str
    group: str  # "fast_sync" | "deep_enrichment"
    status: str  # "running" | "completed" | "failed" | "crashed" | "cancelled"
    stages: List[str]  # ordered stage IDs
    current_stage: Optional[str] = None
    current_stage_index: int = 0
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    last_heartbeat: Optional[float] = None
    error: Optional[str] = None
    stage_results: Dict[str, str] = field(default_factory=dict)
    checkpoint_path: Optional[str] = None  # path to .bak checkpoint dir
    chain_deep: bool = False  # whether deep enrichment should chain after fast

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "project_id": self.project_id,
            "group": self.group,
            "status": self.status,
            "stages": self.stages,
            "current_stage": self.current_stage,
            "current_stage_index": self.current_stage_index,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "last_heartbeat": self.last_heartbeat,
            "error": self.error,
            "stage_results": self.stage_results,
            "checkpoint_path": self.checkpoint_path,
            "chain_deep": self.chain_deep,
        }

    @staticmethod
    def from_row(row: sqlite3.Row) -> JournalEntry:
        return JournalEntry(
            run_id=row["run_id"],
            project_id=row["project_id"],
            group=row["group_name"],
            status=row["status"],
            stages=json.loads(row["stages"]),
            current_stage=row["current_stage"],
            current_stage_index=row["current_stage_index"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            last_heartbeat=row["last_heartbeat"],
            error=row["error"],
            stage_results=json.loads(row["stage_results"] or "{}"),
            checkpoint_path=row["checkpoint_path"],
            chain_deep=bool(row["chain_deep"]),
        )


# ── Pipeline Journal ────────────────────────────────────────────

class PipelineJournal:
    """SQLite-backed crash-resilient pipeline run tracker."""

    def __init__(self) -> None:
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = threading.Lock()
        self._heartbeat_threads: Dict[str, threading.Event] = {}  # run_id → stop_event

    # ── Lifecycle ────────────────────────────────────────────────

    def init(self, db_path: Path) -> None:
        """Initialize the journal.  Reuses the settings DB file."""
        with self._lock:
            if self._conn is not None:
                return
            self._conn = sqlite3.connect(
                str(db_path),
                check_same_thread=False,
                isolation_level="DEFERRED",
                timeout=30,
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=DELETE")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=30000")
            self._create_tables()
            # Immediately mark stale "running" entries as crashed while we
            # hold the only active connection — prevents zombie heartbeat
            # rows from blocking writes on other connections later.
            self._cleanup_zombies_on_init()
            logger.info("Pipeline journal initialized: %s", db_path)

    def _cleanup_zombies_on_init(self) -> None:
        """Mark any 'running' pipeline_runs with stale heartbeats as crashed.

        Called during init() so we clean up before other stores open
        connections and before crash recovery tries its own writes.
        """
        assert self._conn is not None
        try:
            cutoff = time.time() - HEARTBEAT_TIMEOUT_S
            cur = self._conn.execute(
                "UPDATE pipeline_runs SET status = 'crashed', "
                "error = 'Process terminated (cleaned on restart)' "
                "WHERE status = 'running' AND (last_heartbeat IS NULL OR last_heartbeat < ?)",
                (cutoff,),
            )
            self._conn.commit()
            if cur.rowcount > 0:
                logger.warning(
                    "Journal init: marked %d zombie pipeline run(s) as crashed",
                    cur.rowcount,
                )
        except Exception:
            try:
                self._conn.rollback()
            except Exception:
                pass

    def close(self) -> None:
        """Close the database and stop all heartbeat threads."""
        # Stop all heartbeat threads
        for stop_event in self._heartbeat_threads.values():
            stop_event.set()
        self._heartbeat_threads.clear()

        with self._lock:
            if self._conn:
                self._conn.close()
                self._conn = None

    def _create_tables(self) -> None:
        assert self._conn is not None
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                run_id             TEXT PRIMARY KEY,
                project_id         TEXT NOT NULL,
                group_name         TEXT NOT NULL,
                status             TEXT NOT NULL DEFAULT 'running',
                stages             TEXT NOT NULL,
                current_stage      TEXT,
                current_stage_index INTEGER NOT NULL DEFAULT 0,
                started_at         REAL,
                finished_at        REAL,
                last_heartbeat     REAL,
                error              TEXT,
                stage_results      TEXT NOT NULL DEFAULT '{}',
                checkpoint_path    TEXT,
                chain_deep         INTEGER NOT NULL DEFAULT 0,
                created_at         REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_pipeline_runs_project
                ON pipeline_runs (project_id, status);
        """)
        self._conn.commit()

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("PipelineJournal not initialized. Call journal.init(db_path) first.")
        return self._conn

    # ── Write Operations ─────────────────────────────────────────

    def start_run(
        self,
        project_id: str,
        group: str,
        stages: List[str],
        chain_deep: bool = False,
    ) -> str:
        """Record a new pipeline run.  Returns the run_id."""
        conn = self._require_conn()
        run_id = f"run-{uuid.uuid4().hex[:12]}"
        now = time.time()
        first_stage = stages[0] if stages else None

        with self._lock:
            conn.execute(
                """INSERT INTO pipeline_runs
                   (run_id, project_id, group_name, status, stages,
                    current_stage, current_stage_index, started_at,
                    last_heartbeat, stage_results, chain_deep, created_at)
                   VALUES (?, ?, ?, 'running', ?, ?, 0, ?, ?, '{}', ?, ?)""",
                (run_id, project_id, group, json.dumps(stages),
                 first_stage, now, now, int(chain_deep), now),
            )
            conn.commit()

        logger.info("Journal: started run %s (%s/%s)", run_id, project_id, group)
        self._start_heartbeat(run_id)
        return run_id

    def stage_started(self, run_id: str, stage: str, stage_index: int) -> None:
        """Record that a stage has begun executing."""
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            conn.execute(
                """UPDATE pipeline_runs
                   SET current_stage = ?, current_stage_index = ?, last_heartbeat = ?
                   WHERE run_id = ?""",
                (stage, stage_index, now, run_id),
            )
            conn.commit()
        logger.debug("Journal: stage started %s/%s", run_id, stage)

    def stage_completed(self, run_id: str, stage: str) -> None:
        """Record that a stage finished successfully."""
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            row = conn.execute(
                "SELECT stage_results FROM pipeline_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row:
                results = json.loads(row["stage_results"] or "{}")
                results[stage] = "completed"
                conn.execute(
                    """UPDATE pipeline_runs
                       SET stage_results = ?, last_heartbeat = ?
                       WHERE run_id = ?""",
                    (json.dumps(results), now, run_id),
                )
                conn.commit()
        logger.debug("Journal: stage completed %s/%s", run_id, stage)

    def stage_skipped(self, run_id: str, stage: str) -> None:
        """Record that a stage was skipped (freshness, disabled, or the
        worker reported nothing to do).

        Phase 145 M1 (A3): live S1 records ``"skipped"`` for every skip; the
        journal must agree. The run is still going, so status is unchanged.
        """
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            row = conn.execute(
                "SELECT stage_results FROM pipeline_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row:
                results = json.loads(row["stage_results"] or "{}")
                results[stage] = "skipped"
                conn.execute(
                    """UPDATE pipeline_runs
                       SET stage_results = ?, last_heartbeat = ?
                       WHERE run_id = ?""",
                    (json.dumps(results), now, run_id),
                )
                conn.commit()
        logger.debug("Journal: stage skipped %s/%s", run_id, stage)

    def stage_failed(self, run_id: str, stage: str, error: str) -> None:
        """Record that a stage failed."""
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            row = conn.execute(
                "SELECT stage_results FROM pipeline_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row:
                results = json.loads(row["stage_results"] or "{}")
                results[stage] = "failed"
                conn.execute(
                    """UPDATE pipeline_runs
                       SET status = 'failed', stage_results = ?,
                           error = ?, finished_at = ?, last_heartbeat = ?
                       WHERE run_id = ?""",
                    (json.dumps(results), error, now, now, run_id),
                )
                conn.commit()
        self._stop_heartbeat(run_id)
        logger.info("Journal: run failed %s at stage %s: %s", run_id, stage, error)

    def stage_stopped(self, run_id: str, stage: str) -> None:
        """Record that the user stopped a stage mid-run.

        Phase 145 M1 (A2): a user cancel fails the build slot with
        "Cancelled by user"; live S1 records ``"user_stopped"`` and the
        journal must agree, or after a restart it reports a failure the user
        never had. Only the stage verdict is written: status, error,
        finished_at and the heartbeat belong to ``run_cancelled``, which a
        user cancel calls next in ``_cancel_group``. The stuck-slot reset in
        ``_advance_pipeline`` calls neither (ROADMAP §9).
        """
        conn = self._require_conn()
        with self._lock:
            row = conn.execute(
                "SELECT stage_results FROM pipeline_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row:
                results = json.loads(row["stage_results"] or "{}")
                results[stage] = "user_stopped"
                conn.execute(
                    "UPDATE pipeline_runs SET stage_results = ? WHERE run_id = ?",
                    (json.dumps(results), run_id),
                )
                conn.commit()
        logger.debug("Journal: stage stopped by user %s/%s", run_id, stage)

    def stage_restored(self, run_id: str, stage: str) -> None:
        """Record that ``stage``'s output was restored from a snapshot after
        the run ended (the Recover panel).

        Phase 145 M1 (review): live S1 records ``"restored_from_backup"``
        for the restore, and after a restart ``/pipeline/status`` serves
        this row's verdicts, so the journal must agree or the restored
        stage reads as its old (failed) verdict again. Only the stage
        verdict is written: the run had already ended.
        """
        conn = self._require_conn()
        with self._lock:
            row = conn.execute(
                "SELECT stage_results FROM pipeline_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row:
                results = json.loads(row["stage_results"] or "{}")
                results[stage] = "restored_from_backup"
                conn.execute(
                    "UPDATE pipeline_runs SET stage_results = ? WHERE run_id = ?",
                    (json.dumps(results), run_id),
                )
                conn.commit()
        logger.debug("Journal: stage restored from backup %s/%s", run_id, stage)

    def run_completed(self, run_id: str) -> None:
        """Record that the entire run finished successfully."""
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            conn.execute(
                """UPDATE pipeline_runs
                   SET status = 'completed', finished_at = ?, last_heartbeat = ?
                   WHERE run_id = ?""",
                (now, now, run_id),
            )
            conn.commit()
        self._stop_heartbeat(run_id)
        logger.info("Journal: run completed %s", run_id)

    def run_cancelled(self, run_id: str) -> None:
        """Record that the run was cancelled by the user."""
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            conn.execute(
                """UPDATE pipeline_runs
                   SET status = 'cancelled', error = 'Cancelled by user',
                       finished_at = ?, last_heartbeat = ?
                   WHERE run_id = ?""",
                (now, now, run_id),
            )
            conn.commit()
        self._stop_heartbeat(run_id)
        logger.info("Journal: run cancelled %s", run_id)

    def run_resumed(self, run_id: str) -> None:
        """Mark a paused row running again before its worker retries."""
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            conn.execute(
                """UPDATE pipeline_runs
                   SET status = 'running', finished_at = NULL,
                       last_heartbeat = ?
                   WHERE run_id = ? AND status = 'paused'""",
                (now, run_id),
            )
            conn.commit()
        self._start_heartbeat(run_id)
        logger.info("Journal: run resumed %s", run_id)

    def run_paused(self, run_id: str) -> None:
        """Record that the run was paused by the user (distinct from cancelled).

        Phase 118 U23: pause and cancel were both recorded as 'cancelled',
        making it impossible for recovery to distinguish "user wants to
        resume" from "user discarded the run". The user_pause_marker on
        disk is the authoritative source, but having a matching journal
        status keeps the journal honest and lets crash-recovery filters
        skip paused runs without resurrecting them.
        """
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            conn.execute(
                """UPDATE pipeline_runs
                   SET status = 'paused', error = NULL,
                       finished_at = ?, last_heartbeat = ?
                   WHERE run_id = ?""",
                (now, now, run_id),
            )
            conn.commit()
        self._stop_heartbeat(run_id)
        logger.info("Journal: run paused %s", run_id)

    def set_checkpoint(self, run_id: str, checkpoint_path: str) -> None:
        """Record the path to a checkpoint backup directory."""
        conn = self._require_conn()
        with self._lock:
            conn.execute(
                "UPDATE pipeline_runs SET checkpoint_path = ? WHERE run_id = ?",
                (checkpoint_path, run_id),
            )
            conn.commit()

    def heartbeat(self, run_id: str) -> None:
        """Update the heartbeat timestamp for a running run."""
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            conn.execute(
                "UPDATE pipeline_runs SET last_heartbeat = ? WHERE run_id = ? AND status = 'running'",
                (now, run_id),
            )
            conn.commit()

    # ── Read Operations ──────────────────────────────────────────

    def get_run(self, run_id: str) -> Optional[JournalEntry]:
        """Get a specific run by ID."""
        conn = self._require_conn()
        with self._lock:
            row = conn.execute(
                "SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        return JournalEntry.from_row(row) if row else None

    def get_active_run(self, project_id: str, group: str) -> Optional[JournalEntry]:
        """Get the currently running run for a project+group, if any."""
        conn = self._require_conn()
        with self._lock:
            row = conn.execute(
                """SELECT * FROM pipeline_runs
                   WHERE project_id = ? AND group_name = ? AND status = 'running'
                   ORDER BY started_at DESC LIMIT 1""",
                (project_id, group),
            ).fetchone()
        return JournalEntry.from_row(row) if row else None

    def get_latest_run(self, project_id: str, group: str) -> Optional[JournalEntry]:
        """Get the most recent run for a project+group (any status)."""
        conn = self._require_conn()
        with self._lock:
            row = conn.execute(
                """SELECT * FROM pipeline_runs
                   WHERE project_id = ? AND group_name = ?
                   ORDER BY created_at DESC LIMIT 1""",
                (project_id, group),
            ).fetchone()
        return JournalEntry.from_row(row) if row else None

    def has_recent_completed_run(
        self,
        project_id: str,
        group: str,
        since_mtime: float,
    ) -> bool:
        """Phase 128: Authoritative "is this group provably done?" check.

        Returns True iff there exists at least one run for this
        ``(project_id, group)`` with ``status='completed'`` and
        ``finished_at >= since_mtime``. Used by Phase 61B as the primary
        gate before falling back to mtime/marker heuristics — a journal
        entry is conclusive proof of completion since it is written
        atomically inside a SQLite transaction.
        """
        conn = self._require_conn()
        with self._lock:
            row = conn.execute(
                """SELECT 1 FROM pipeline_runs
                   WHERE project_id = ?
                     AND group_name = ?
                     AND status = 'completed'
                     AND finished_at IS NOT NULL
                     AND finished_at >= ?
                   LIMIT 1""",
                (project_id, group, since_mtime),
            ).fetchone()
        return row is not None

    def get_project_runs(self, project_id: str, limit: int = 20) -> List[JournalEntry]:
        """Get recent runs for a project."""
        conn = self._require_conn()
        with self._lock:
            rows = conn.execute(
                """SELECT * FROM pipeline_runs
                   WHERE project_id = ?
                   ORDER BY created_at DESC LIMIT ?""",
                (project_id, limit),
            ).fetchall()
        return [JournalEntry.from_row(r) for r in rows]

    # ── Crash Recovery ───────────────────────────────────────────

    def recover_crashed_runs(self, timeout_s: float = HEARTBEAT_TIMEOUT_S) -> List[JournalEntry]:
        """Detect and mark crashed runs.  Called once on startup.

        Any run marked 'running' whose heartbeat is older than ``timeout_s``
        is transitioned to 'crashed'.  Returns the list of newly-crashed runs.
        """
        conn = self._require_conn()
        now = time.time()
        cutoff = now - timeout_s

        with self._lock:
            rows = conn.execute(
                """SELECT * FROM pipeline_runs
                   WHERE status = 'running' AND (last_heartbeat IS NULL OR last_heartbeat < ?)""",
                (cutoff,),
            ).fetchall()

            crashed: List[JournalEntry] = []
            for row in rows:
                entry = JournalEntry.from_row(row)
                conn.execute(
                    """UPDATE pipeline_runs
                       SET status = 'crashed', error = 'Process terminated unexpectedly'
                       WHERE run_id = ?""",
                    (entry.run_id,),
                )
                entry.status = "crashed"
                entry.error = "Process terminated unexpectedly"
                crashed.append(entry)
                logger.warning(
                    "Journal: recovered crashed run %s (%s/%s) — was at stage %s",
                    entry.run_id, entry.project_id, entry.group, entry.current_stage,
                )

            if crashed:
                conn.commit()

        return crashed

    def get_crashed_runs(self, project_id: Optional[str] = None) -> List[JournalEntry]:
        """Get all runs with status 'crashed' (not yet resolved)."""
        conn = self._require_conn()
        with self._lock:
            if project_id:
                rows = conn.execute(
                    "SELECT * FROM pipeline_runs WHERE status = 'crashed' AND project_id = ?",
                    (project_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM pipeline_runs WHERE status = 'crashed'"
                ).fetchall()
        return [JournalEntry.from_row(r) for r in rows]

    def resolve_crashed_run(self, run_id: str, action: str = "discarded") -> bool:
        """Mark a crashed run as resolved.

        ``action`` is 'resumed' (will create a new run) or 'discarded'.
        """
        conn = self._require_conn()
        now = time.time()
        with self._lock:
            cur = conn.execute(
                """UPDATE pipeline_runs
                   SET status = ?, finished_at = ?
                   WHERE run_id = ? AND status = 'crashed'""",
                (action, now, run_id),
            )
            conn.commit()
        resolved = cur.rowcount > 0
        if resolved:
            logger.info("Journal: resolved crashed run %s → %s", run_id, action)
        return resolved

    def clear_project(self, project_id: str) -> int:
        """Delete all journal entries for a project."""
        conn = self._require_conn()
        # Stop any heartbeats for this project
        with self._lock:
            rows = conn.execute(
                "SELECT run_id FROM pipeline_runs WHERE project_id = ? AND status = 'running'",
                (project_id,),
            ).fetchall()
        for row in rows:
            self._stop_heartbeat(row["run_id"])

        with self._lock:
            cur = conn.execute(
                "DELETE FROM pipeline_runs WHERE project_id = ?", (project_id,)
            )
            conn.commit()
        return cur.rowcount

    def delete_runs(
        self,
        project_id: str,
        *,
        groups: Optional[set[str]] = None,
    ) -> int:
        """Delete pipeline_runs rows for a project.

        Called by scoped reset endpoints to drop journal state that would
        otherwise drive stale "stage X completed" indicators in the dashboard
        after a reset.

        Args:
            project_id: project to scope the delete to
            groups: if provided, only delete runs whose group_name is in this
                set (e.g. {"deep_enrichment", "finalize"} for Reset 6-15).
                If None, deletes all runs for the project regardless of group.

        Returns:
            Number of rows deleted.
        """
        conn = self._require_conn()

        if groups is not None and not groups:
            return 0

        with self._lock:
            if groups is None:
                cur = conn.execute(
                    "DELETE FROM pipeline_runs WHERE project_id = ?",
                    (project_id,),
                )
            else:
                placeholders = ",".join("?" * len(groups))
                params = (project_id, *sorted(groups))
                cur = conn.execute(
                    f"DELETE FROM pipeline_runs "
                    f"WHERE project_id = ? AND group_name IN ({placeholders})",
                    params,
                )
            conn.commit()
            return cur.rowcount or 0

    # ── Heartbeat Thread ─────────────────────────────────────────

    def _start_heartbeat(self, run_id: str) -> None:
        """Start a background thread that updates the heartbeat for a run."""
        stop_event = threading.Event()
        self._heartbeat_threads[run_id] = stop_event

        def _beat() -> None:
            while not stop_event.wait(HEARTBEAT_INTERVAL_S):
                try:
                    self.heartbeat(run_id)
                except Exception:
                    logger.debug("Heartbeat write failed for %s", run_id, exc_info=True)
                    break

        t = threading.Thread(
            target=_beat,
            name=f"journal-heartbeat-{run_id[:16]}",
            daemon=True,
        )
        t.start()

    def _stop_heartbeat(self, run_id: str) -> None:
        """Stop the heartbeat thread for a run."""
        stop_event = self._heartbeat_threads.pop(run_id, None)
        if stop_event:
            stop_event.set()


# ── Module-level singleton ───────────────────────────────────────
journal = PipelineJournal()
