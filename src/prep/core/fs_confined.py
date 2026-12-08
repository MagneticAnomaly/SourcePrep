"""Confined regular-file reads and safe directory fsync helpers.

Protects repository and prose-vault indexers against symlink-swap TOCTOU
escapes outside a project root and prevents hanging worker threads on named
pipes (FIFOs) or device nodes planted inside an untrusted directory tree.

Adapted under the MIT License from claude-obsidian
(Copyright (c) 2026 AgriciDaniel / AI Marketing Hub).
"""

from __future__ import annotations

import errno
import os
import stat
from pathlib import Path

__all__ = [
    "ConfinedPathError",
    "assert_within_root",
    "canonical_path",
    "fsync_directory_fd",
    "is_name_surrogate",
    "read_confined_regular_bytes",
    "read_confined_regular_text",
]

_IGNORED_DIR_FSYNC_ERRNOS = frozenset(
    code
    for name in ("EINVAL", "ENOTSUP", "EOPNOTSUPP", "EROFS")
    if (code := getattr(errno, name, None)) is not None
)

# Only path-redirecting reparse tags (symlinks and junctions/mount points) count
# as name surrogates; cloud sync placeholders (iCloud/OneDrive/Dropbox) stay
# readable.
_NAME_SURROGATE_REPARSE_TAGS = frozenset(
    {
        getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
        getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),
    }
)


class ConfinedPathError(RuntimeError):
    """Raised when a candidate path resolves outside the confined root."""


def canonical_path(path: str | os.PathLike[str] | Path) -> Path:
    """Expands user home markers and resolves symlinks without requiring existence."""
    return Path(path).expanduser().resolve(strict=False)


def is_name_surrogate(metadata: os.stat_result) -> bool:
    """Returns whether ``metadata`` names a symlink or Windows directory junction."""
    return (
        stat.S_ISLNK(metadata.st_mode)
        or getattr(metadata, "st_reparse_tag", 0) in _NAME_SURROGATE_REPARSE_TAGS
    )


def assert_within_root(
    root: str | os.PathLike[str] | Path,
    candidate: str | os.PathLike[str] | Path,
    *,
    allow_root: bool = False,
) -> Path:
    """Returns the canonicalized ``candidate`` path or raises ``ConfinedPathError``."""
    base = canonical_path(root)
    raw = Path(candidate)
    joined = raw if raw.is_absolute() else base / raw
    resolved = joined.resolve(strict=False)
    if resolved == base and allow_root:
        return resolved
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise ConfinedPathError(
            f"Path resolves outside confined root ({base}): {candidate}"
        ) from exc
    if resolved == base:
        raise ConfinedPathError(f"Expected descendant of confined root ({base}): {candidate}")
    return resolved


def fsync_directory_fd(fd: int) -> None:
    """Flushes a directory file descriptor, ignoring only unsupported-FS errnos.

    Preserves genuine hardware or storage failures such as ``EIO`` and ``ENOSPC``.
    """
    try:
        os.fsync(fd)
    except OSError as exc:
        if exc.errno in _IGNORED_DIR_FSYNC_ERRNOS:
            return
        raise


def read_confined_regular_bytes(
    root: str | os.PathLike[str] | Path,
    relative: str | os.PathLike[str] | Path,
    *,
    limit: int,
) -> bytes | None:
    """Reads up to ``limit`` bytes from a regular file strictly inside ``root``.

    Walks intermediate directories via ``O_DIRECTORY | O_NOFOLLOW`` descriptors
    on POSIX and opens the target leaf with ``O_NOFOLLOW | O_NONBLOCK``,
    verifying ``S_ISREG`` via ``fstat`` before reading.

    Returns ``None`` if the target does not exist, is a symlink/FIFO/directory,
    or escapes ``root``. Raises ``ValueError`` if the regular file exceeds
    ``limit`` bytes (or if ``limit < 0``).
    """
    if limit < 0:
        raise ValueError(f"limit must be non-negative, got {limit}")

    raw_root = Path(root)
    base = canonical_path(raw_root)
    rel = Path(relative)
    if rel.is_absolute():
        matched: Path | None = None
        for candidate_root in (raw_root, raw_root.expanduser(), base):
            try:
                matched = rel.relative_to(candidate_root)
                break
            except ValueError:
                continue
        if matched is None:
            return None
        rel = matched

    if not rel.parts or any(part in {"", ".", ".."} for part in rel.parts):
        return None

    dir_flags = (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    file_flags = (
        os.O_RDONLY
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )

    if os.name != "nt" and os.open in os.supports_dir_fd and hasattr(os, "O_DIRECTORY"):
        try:
            parent_fd = os.open(base, dir_flags)
        except OSError:
            return None
        try:
            for part in rel.parts[:-1]:
                child_fd = os.open(part, dir_flags, dir_fd=parent_fd)
                os.close(parent_fd)
                parent_fd = child_fd
            descriptor = os.open(rel.parts[-1], file_flags, dir_fd=parent_fd)
        except OSError:
            os.close(parent_fd)
            return None
        os.close(parent_fd)
    else:
        target = base / rel
        try:
            resolved = assert_within_root(base, target)
        except ConfinedPathError:
            return None
        if target.is_symlink() or resolved != target.resolve(strict=False):
            return None
        cursor = base
        for part in rel.parts:
            cursor = cursor / part
            try:
                meta = cursor.lstat()
            except OSError:
                return None
            if is_name_surrogate(meta):
                return None
        try:
            descriptor = os.open(target, file_flags)
        except OSError:
            return None

    try:
        with os.fdopen(descriptor, "rb") as handle:
            meta = os.fstat(handle.fileno())
            if not stat.S_ISREG(meta.st_mode):
                return None
            data = handle.read(limit + 1)
    except OSError:
        return None

    if len(data) > limit:
        raise ValueError(f"{rel.as_posix()} exceeds the {limit}-byte read limit")
    return data


def read_confined_regular_text(
    root: str | os.PathLike[str] | Path,
    relative: str | os.PathLike[str] | Path,
    *,
    limit: int,
    encoding: str = "utf-8",
    errors: str = "replace",
) -> str | None:
    """Reads a regular file inside ``root`` as decoded text, or ``None`` if refused."""
    raw = read_confined_regular_bytes(root, relative, limit=limit)
    if raw is None:
        return None
    return raw.decode(encoding, errors=errors)
