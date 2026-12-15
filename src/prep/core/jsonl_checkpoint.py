"""Thread-safe content-addressed JSONL checkpointing.

Promoted from Archeology's per-cluster JSONL resume pattern so long-running
LLM stages (concept seeding, validation, enrichment, clustering) can persist
completed items incrementally and resume without re-spending tokens when source
or upstream inputs haven't changed.
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class JsonlCheckpoint:
    """Append-only last-line-wins JSONL checkpoint keyed by string item key."""

    def __init__(self, path: Path, *, key_field: str = "key") -> None:
        self.path = Path(path)
        self.key_field = key_field
        self._lock = threading.Lock()

    def load(self) -> Dict[str, Dict[str, Any]]:
        """Load all valid checkpoint records; last line wins per key."""
        with self._lock:
            if not self.path.is_file():
                return {}
            out: Dict[str, Dict[str, Any]] = {}
            try:
                lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError as exc:
                logger.warning("Failed to read checkpoint %s: %s", self.path, exc)
                return {}
            for line in lines:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    rec = json.loads(stripped)
                except (json.JSONDecodeError, TypeError):
                    logger.warning("Skipping corrupt checkpoint line in %s", self.path)
                    continue
                if not isinstance(rec, dict):
                    continue
                k = rec.get(self.key_field)
                if isinstance(k, str) and k:
                    out[k] = rec
            return out

    def is_fresh(
        self,
        cache: Dict[str, Dict[str, Any]],
        key: str,
        input_hash: str,
        *,
        required_state: str = "complete",
    ) -> bool:
        """True if *key* exists with matching *input_hash* and *required_state*."""
        prev = cache.get(key)
        if not prev:
            return False
        if required_state and prev.get("state") != required_state:
            return False
        return bool(input_hash) and prev.get("input_hash") == input_hash

    def append(
        self,
        key: str,
        record: Dict[str, Any],
        *,
        input_hash: str = "",
        state: str = "complete",
    ) -> Dict[str, Any]:
        """Append one record safely and return the persisted dict."""
        entry = dict(record)
        entry[self.key_field] = key
        if input_hash:
            entry["input_hash"] = input_hash
        if state:
            entry["state"] = state

        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
        return entry
