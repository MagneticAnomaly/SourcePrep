"""
Stale-daemon guard — is the running daemon executing the code on disk?
=====================================================================

``prep serve`` has no hot reload. An edit or a ``git pull`` under a
running daemon leaves it on the old code, and nothing said so: on
2026-10-16 a daemon started eleven days earlier kept a fixed chain bug
alive (docs/Phase145_Pipeline-UI-Reliability/FINDING_pipeline-stops-at-
group-boundaries.md §5.4).

The guard snapshots the mtime and content hash of every loaded ``prep``
source file the first time it sees it and reports the files whose
content has changed since (a deleted file counts as changed; a bare
mtime change such as ``touch`` or a branch switch and back does not). Modules imported lazily after
startup are baselined when first seen, so they are not flagged for an
edit made before they loaded. An installed wheel never changes under
the process, so this only fires on source checkouts and in-place
upgrades.

A background thread rechecks every ``PREP_CODE_FRESHNESS_POLL_SEC``
(default 30 s); ``GET /health`` reads the cached result, so the event
loop never stats files (F-70).

Safe to ``start()`` / ``stop()`` multiple times.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_DEFAULT_POLL_SEC = 30.0
# Enough to name the culprit in a banner; the count carries the rest.
_MAX_LISTED = 5

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop_event: threading.Event | None = None
# path -> (mtime, sha1) when first seen; the mtime is refreshed when only
# the timestamp moved.
_baseline: dict[str, tuple[float, str]] = {}
_started_at: str | None = None
_result: dict[str, Any] = {}


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _poll_sec() -> float:
    raw = os.environ.get("PREP_CODE_FRESHNESS_POLL_SEC", "")
    try:
        v = float(raw) if raw else _DEFAULT_POLL_SEC
    except ValueError:
        return _DEFAULT_POLL_SEC
    return v if v > 0 else _DEFAULT_POLL_SEC


def _package_root() -> Path:
    import prep

    return Path(prep.__file__).resolve().parent.parent


def _display(path: str, root: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(root))
    except ValueError:
        return path


def _digest(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def _loaded_prep_sources() -> list[str]:
    files = []
    for name, mod in list(sys.modules.items()):
        if name != "prep" and not name.startswith("prep."):
            continue
        path = getattr(mod, "__file__", None)
        if isinstance(path, str) and path.endswith(".py"):
            files.append(path)
    return files


def check() -> dict[str, Any]:
    """Compare every loaded ``prep`` source with its baseline mtime."""
    global _started_at, _result
    changed: list[str] = []
    with _lock:
        if _started_at is None:
            _started_at = _now_iso()
        for path in _loaded_prep_sources():
            try:
                mtime = os.stat(path).st_mtime
                seen = _baseline.get(path)
                if seen is None:
                    _baseline[path] = (mtime, _digest(path))
                    continue
                if mtime == seen[0]:
                    continue
                if _digest(path) == seen[1]:
                    _baseline[path] = (mtime, seen[1])
                    continue
            except OSError:
                if path not in _baseline:
                    continue
            changed.append(path)
        root = _package_root()
        changed.sort()
        _result = {
            "stale": bool(changed),
            "changed_count": len(changed),
            "changed": [_display(p, root) for p in changed[:_MAX_LISTED]],
            "started_at": _started_at,
            "checked_at": _now_iso(),
        }
        return dict(_result)


def status() -> dict[str, Any]:
    """The last check's result; empty until the first check has run."""
    with _lock:
        return dict(_result)


def _loop(stop: threading.Event, poll: float) -> None:
    reported = False
    while not stop.wait(timeout=poll):
        try:
            result = check()
            if result["stale"] and not reported:
                logger.warning(
                    "Daemon is running older code than what is on disk: %d loaded "
                    "source file(s) changed since startup (e.g. %s). Restart the "
                    "daemon to load them.",
                    result["changed_count"], ", ".join(result["changed"][:3]),
                )
                reported = True
        except Exception as e:
            logger.debug("Code freshness check failed (non-fatal): %s", e)


def start() -> bool:
    """Take the startup baseline and start the recheck thread. Idempotent."""
    global _thread, _stop_event
    check()
    with _lock:
        if _thread is not None and _thread.is_alive():
            return True
        _stop_event = threading.Event()
        _thread = threading.Thread(
            target=_loop,
            args=(_stop_event, _poll_sec()),
            name="prep-code-freshness",
            daemon=True,
        )
        _thread.start()
    return True


def stop() -> None:
    """Stop the recheck thread. Idempotent."""
    global _thread, _stop_event
    with _lock:
        stop_event, thread = _stop_event, _thread
        _thread = None
        _stop_event = None
    if stop_event is not None:
        stop_event.set()
    if thread is not None:
        thread.join(timeout=2)


def _reset_for_tests() -> None:
    global _started_at, _result
    stop()
    with _lock:
        _baseline.clear()
        _started_at = None
        _result = {}
