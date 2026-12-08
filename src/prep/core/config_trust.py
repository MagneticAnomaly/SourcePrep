"""Digest-gated trust store for repository-local and vault-local configuration files.

Cloned repositories and shared document vaults can carry project-local config
files (``.sourceprep/team_config.json``, ``.epis/config.json``) that specify
custom model endpoints, shell hooks, out-of-tree include paths, or network
security relaxations. Safe in-project settings and restrictive DLP rules apply
immediately without friction, whereas outbound-influencing or host-escaping
fields are hashed into a canonical SHA-256 digest and checked against a global,
fail-closed ``trusted_configs.json`` store in the daemon data directory.

Trust lifecycle per resolved config file path:
- ``not_required``: no sensitive fields present -> allowed automatically.
- ``unapproved``: sensitive fields present, no stored approval -> skipped/prompted.
- ``approved``: stored digest matches current sensitive digest -> allowed.
- ``stale``: stored digest differs after an edit -> silently re-arms approval
  without mutating disk.

Concurrent writers serialize via an exclusive SQLite sidecar transaction and
publish updates through a mode-``0600`` sibling temp file + atomic rename +
parent directory ``fsync``.

Adapted under the MIT License from qmd
(Copyright (c) 2024-2026 Tobi Lutke).
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

from .fs_confined import canonical_path, fsync_directory_fd

_T = TypeVar("_T")

__all__ = [
    "GatedConfigItems",
    "SensitiveConfigSnapshot",
    "TrustEvaluation",
    "TrustRecord",
    "compute_sensitive_digest",
    "evaluate_local_config_trust",
    "extract_gated_items",
    "get_trust_file_path",
    "get_trust_lock_path",
    "is_local_config_trust_opted_in",
    "is_path_inside_root",
    "is_trusted",
    "list_trusted",
    "load_trust_store",
    "record_trust",
    "revoke_trust",
]

_TRUST_LOCK_BUSY_TIMEOUT_MS = 5000
_TRUTHY_OPT_OUT_VALUES = frozenset({"0", "false", "off", "no", "none", ""})


@dataclass(frozen=True)
class SensitiveConfigSnapshot:
    """Security-sensitive surface extracted from a project-local or vault-local config."""

    hooks: tuple[tuple[str, str], ...] = ()
    paths: tuple[tuple[str, str], ...] = ()
    endpoints: tuple[tuple[str, str], ...] = ()
    models: tuple[tuple[str, str], ...] = ()
    security_relaxations: tuple[tuple[str, Any], ...] = ()


@dataclass(frozen=True)
class GatedConfigItems:
    """Filtered subset of a ``SensitiveConfigSnapshot`` that requires user trust."""

    hooks: tuple[tuple[str, str], ...] = ()
    outside_paths: tuple[tuple[str, str], ...] = ()
    endpoints: tuple[tuple[str, str], ...] = ()
    models: tuple[tuple[str, str], ...] = ()
    security_relaxations: tuple[tuple[str, Any], ...] = ()

    @property
    def has_items(self) -> bool:
        """Whether at least one security-sensitive item requires approval."""
        return bool(
            self.hooks
            or self.outside_paths
            or self.endpoints
            or self.models
            or self.security_relaxations
        )


@dataclass(frozen=True)
class TrustRecord:
    """One persisted approval record in ``trusted_configs.json``."""

    digest: str
    trusted_at: str


@dataclass(frozen=True)
class TrustEvaluation:
    """Outcome of checking a project-local config against the global trust store."""

    status: str  # "not_required" | "approved" | "unapproved" | "stale"
    action: str  # "run" | "prompt" | "skip"
    digest: str
    gated: GatedConfigItems


def get_trust_file_path(store_dir: Path | None = None) -> Path:
    """Returns the path to ``trusted_configs.json`` inside the daemon data directory."""
    if store_dir is not None:
        base = Path(store_dir)
    else:
        from .paths import data_dir

        base = data_dir()
    return base / "trusted_configs.json"


def get_trust_lock_path(store_dir: Path | None = None) -> Path:
    """Returns the SQLite sidecar lock path serializing trust-store mutations."""
    trust_path = get_trust_file_path(store_dir)
    return trust_path.with_name(f"{trust_path.name}.lock.sqlite")


def _trust_key(config_path: str | os.PathLike[str] | Path) -> str:
    return str(canonical_path(config_path))


def _resolve_candidate_path(project_root: Path, raw_path: str) -> Path:
    expanded = Path(raw_path.strip()).expanduser()
    if not str(expanded):
        return canonical_path(project_root)
    if expanded.is_absolute():
        return canonical_path(expanded)
    return canonical_path(project_root / expanded)


def is_path_inside_root(
    project_root: str | os.PathLike[str] | Path,
    raw_path: str,
) -> bool:
    """Returns whether ``raw_path`` resolves inside ``project_root`` after symlink resolution."""
    root = canonical_path(project_root)
    target = _resolve_candidate_path(root, raw_path)
    if target == root:
        return True
    try:
        target.relative_to(root)
        return True
    except ValueError:
        return False


def extract_gated_items(
    project_root: str | os.PathLike[str] | Path,
    snapshot: SensitiveConfigSnapshot,
    *,
    builtin_models: Mapping[str, str] | None = None,
) -> GatedConfigItems:
    """Filters ``snapshot`` down to items that cross trust boundaries."""
    root = canonical_path(project_root)
    builtins = builtin_models or {}

    outside_paths = tuple(
        sorted(
            (label, str(_resolve_candidate_path(root, raw_p)))
            for label, raw_p in snapshot.paths
            if raw_p and not is_path_inside_root(root, raw_p)
        )
    )
    gated_models = tuple(
        sorted(
            (slot, uri)
            for slot, uri in snapshot.models
            if uri and builtins.get(slot) != uri
        )
    )
    return GatedConfigItems(
        hooks=tuple(sorted(snapshot.hooks)),
        outside_paths=outside_paths,
        endpoints=tuple(sorted(snapshot.endpoints)),
        models=gated_models,
        security_relaxations=tuple(sorted(snapshot.security_relaxations, key=lambda item: item[0])),
    )


def compute_sensitive_digest(
    project_root: str | os.PathLike[str] | Path,
    snapshot: SensitiveConfigSnapshot,
    *,
    builtin_models: Mapping[str, str] | None = None,
) -> str:
    """Computes an order-independent SHA-256 hex digest over gated config fields."""
    gated = extract_gated_items(project_root, snapshot, builtin_models=builtin_models)
    payload = {
        "hooks": [list(item) for item in gated.hooks],
        "outside_paths": [list(item) for item in gated.outside_paths],
        "endpoints": [list(item) for item in gated.endpoints],
        "models": [list(item) for item in gated.models],
        "security_relaxations": [list(item) for item in gated.security_relaxations],
    }
    canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def _parse_trust_record(raw: Any) -> TrustRecord | None:
    if not isinstance(raw, dict):
        return None
    digest = raw.get("digest")
    trusted_at = raw.get("trusted_at")
    if not isinstance(digest, str) or not digest or not isinstance(trusted_at, str) or not trusted_at:
        return None
    return TrustRecord(digest=digest, trusted_at=trusted_at)


def load_trust_store(store_dir: Path | None = None) -> dict[str, TrustRecord]:
    """Loads ``trusted_configs.json``, failing closed (``{}``) on missing or corrupt data."""
    path = get_trust_file_path(store_dir)
    if not path.is_file():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(parsed, dict):
        return {}
    out: dict[str, TrustRecord] = {}
    for key, val in parsed.items():
        if isinstance(key, str):
            rec = _parse_trust_record(val)
            if rec is not None:
                out[key] = rec
    return out


def _save_trust_store(store: Mapping[str, TrustRecord], store_dir: Path | None = None) -> None:
    path = get_trust_file_path(store_dir)
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    tmp_path = parent / f".{path.name}.{os.getpid()}.{secrets.token_hex(6)}.tmp"
    serialized = json.dumps(
        {k: {"digest": v.digest, "trusted_at": v.trusted_at} for k, v in sorted(store.items())},
        indent=2,
        ensure_ascii=False,
    ) + "\n"
    fd = -1
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(tmp_path, flags, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name != "nt":
            os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
        if os.name != "nt":
            dir_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                fsync_directory_fd(dir_fd)
            finally:
                os.close(dir_fd)
    except BaseException:
        if fd >= 0:
            os.close(fd)
        tmp_path.unlink(missing_ok=True)
        raise


def _with_trust_lock(fn: Callable[[], _T], store_dir: Path | None = None) -> _T:
    lock_path = get_trust_lock_path(store_dir)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(lock_path), timeout=_TRUST_LOCK_BUSY_TIMEOUT_MS / 1000.0, isolation_level=None)
    try:
        conn.execute(f"PRAGMA busy_timeout = {_TRUST_LOCK_BUSY_TIMEOUT_MS}")
        conn.execute("BEGIN EXCLUSIVE")
        try:
            return fn()
        finally:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
    finally:
        conn.close()


def record_trust(
    config_path: str | os.PathLike[str] | Path,
    digest: str,
    *,
    store_dir: Path | None = None,
) -> TrustRecord:
    """Approves ``digest`` for ``config_path`` under an exclusive sidecar lock."""
    if not digest:
        raise ValueError("digest must be non-empty")
    key = _trust_key(config_path)
    record = TrustRecord(digest=digest, trusted_at=datetime.now(UTC).isoformat())

    def _mutate() -> TrustRecord:
        store = load_trust_store(store_dir)
        store[key] = record
        _save_trust_store(store, store_dir)
        return record

    return _with_trust_lock(_mutate, store_dir)


def revoke_trust(
    config_path: str | os.PathLike[str] | Path,
    *,
    store_dir: Path | None = None,
) -> bool:
    """Revokes trust for ``config_path``. Returns ``True`` when an entry was removed."""
    key = _trust_key(config_path)

    def _mutate() -> bool:
        store = load_trust_store(store_dir)
        if key not in store:
            return False
        del store[key]
        _save_trust_store(store, store_dir)
        return True

    return bool(_with_trust_lock(_mutate, store_dir))


def is_trusted(
    config_path: str | os.PathLike[str] | Path,
    digest: str,
    *,
    store_dir: Path | None = None,
) -> bool:
    """Returns whether ``config_path`` is approved for the exact ``digest``."""
    rec = load_trust_store(store_dir).get(_trust_key(config_path))
    return rec is not None and rec.digest == digest


def list_trusted(store_dir: Path | None = None) -> list[dict[str, str]]:
    """Lists all persisted trust approvals."""
    return [
        {"path": path, "digest": rec.digest, "trusted_at": rec.trusted_at}
        for path, rec in sorted(load_trust_store(store_dir).items())
    ]


def is_local_config_trust_opted_in(environ: Mapping[str, str] | None = None) -> bool:
    """Returns whether unattended local-config trust was explicitly enabled via env."""
    env = os.environ if environ is None else environ
    for var in ("PREP_TRUST_LOCAL_CONFIG", "EPIS_TRUST_LOCAL_CONFIG"):
        raw = env.get(var, "").strip().lower()
        if raw and raw not in _TRUTHY_OPT_OUT_VALUES:
            return True
    return False


def evaluate_local_config_trust(
    config_path: str | os.PathLike[str] | Path,
    project_root: str | os.PathLike[str] | Path,
    snapshot: SensitiveConfigSnapshot,
    *,
    is_interactive: bool = False,
    builtin_models: Mapping[str, str] | None = None,
    environ: Mapping[str, str] | None = None,
    store_dir: Path | None = None,
) -> TrustEvaluation:
    """Evaluates whether ``config_path`` may apply its security-sensitive fields."""
    gated = extract_gated_items(project_root, snapshot, builtin_models=builtin_models)
    digest = compute_sensitive_digest(project_root, snapshot, builtin_models=builtin_models)

    if not gated.has_items:
        return TrustEvaluation(status="not_required", action="run", digest=digest, gated=gated)

    if is_local_config_trust_opted_in(environ):
        return TrustEvaluation(status="approved", action="run", digest=digest, gated=gated)

    store = load_trust_store(store_dir)
    record = store.get(_trust_key(config_path))
    if record is not None and record.digest == digest:
        return TrustEvaluation(status="approved", action="run", digest=digest, gated=gated)

    status = "stale" if record is not None else "unapproved"
    action = "prompt" if is_interactive else "skip"
    return TrustEvaluation(status=status, action=action, digest=digest, gated=gated)
