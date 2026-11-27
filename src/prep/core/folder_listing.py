"""List the folders inside a folder, for the dashboard's folder browser.

A page in a browser cannot learn the absolute path of a folder the user
picks: the File System Access API hands back a name, never a path. The
desktop app has a native dialog for this. The dashboard served at ``/ui``
has the daemon, which runs on the same machine as the folders.

A listing names directories only. It never returns a file name or file
content, and it never changes anything on disk.
"""
from __future__ import annotations

import errno
import os
import string
import sys
from pathlib import Path
from typing import Any

# A folder with more subfolders than this is listed up to the limit and
# marked ``truncated``. The user can still type the path.
MAX_ENTRIES = 1000


class FolderListingError(Exception):
    """A folder that cannot be listed, with the API error code to report."""

    def __init__(
        self, code: str, message: str, status_code: int = 400, hint: str | None = None
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.hint = hint
        super().__init__(message)


def _home() -> str:
    return os.path.expanduser("~")


def _root() -> str:
    return os.path.abspath(os.sep)


def _volume_parents() -> list[str]:
    """Folders whose children are mounted volumes on this platform."""
    if sys.platform == "darwin":
        return ["/Volumes"]
    if sys.platform.startswith("linux"):
        parents = ["/mnt"]
        user = os.environ.get("USER") or os.environ.get("LOGNAME")
        if user:
            parents += [f"/media/{user}", f"/run/media/{user}"]
        return parents
    return []


def _drive_roots() -> list[str]:
    """Windows drive roots such as ``C:\\``; empty on other platforms."""
    if sys.platform != "win32":
        return []
    return [f"{letter}:\\" for letter in string.ascii_uppercase if os.path.exists(f"{letter}:\\")]


def _is_folder(entry: os.DirEntry[str]) -> bool:
    try:
        # Follows symlinks, so a link to a folder counts and a broken link does not.
        return entry.is_dir()
    except OSError:
        return False


def _subfolders(path: str, *, show_hidden: bool) -> list[str]:
    """Names of the folders in ``path``, sorted without regard to case."""
    with os.scandir(path) as it:
        names = [
            entry.name
            for entry in it
            if (show_hidden or not entry.name.startswith(".")) and _is_folder(entry)
        ]
    names.sort(key=lambda name: (name.casefold(), name))
    return names


def places() -> list[dict[str, str]]:
    """Starting points for browsing: the home folder, drives and mounted volumes."""
    found = [{"label": "Home", "path": _home()}]
    for drive in _drive_roots():
        found.append({"label": drive.rstrip("\\/"), "path": drive})
    for parent in _volume_parents():
        try:
            names = _subfolders(parent, show_hidden=False)
        except OSError:
            continue
        for name in names:
            # Mounts macOS makes for itself, such as Time Machine snapshots.
            if name.startswith("com.apple."):
                continue
            path = os.path.join(parent, name)
            # macOS lists the boot volume as a symlink to the root.
            if os.path.realpath(path) == _root():
                continue
            found.append({"label": name, "path": path})
    return found


def _normalise(path: str | None) -> str:
    text = (path or "").strip()
    if not text:
        return _home()
    expanded = os.path.expanduser(text)
    if not os.path.isabs(expanded):
        raise FolderListingError(
            "PATH_NOT_ABSOLUTE",
            f"'{text}' is not an absolute path.",
            hint="Start the path at the root of a disk, or at ~ for the home folder.",
        )
    # Tidy dots and trailing slashes, but leave symlinks alone so the user
    # sees the path they walked.
    return os.path.normpath(expanded)


def _crumbs(path: str) -> list[dict[str, str]]:
    crumbs: list[dict[str, str]] = []
    walked = ""
    for part in Path(path).parts:
        walked = os.path.join(walked, part) if walked else part
        crumbs.append({"name": part, "path": walked})
    return crumbs


def _unreadable(path: str, exc: OSError) -> FolderListingError:
    if not isinstance(exc, PermissionError):
        return FolderListingError(
            "PATH_NOT_READABLE", f"'{path}' could not be read: {exc.strerror or exc}."
        )
    hint = None
    # macOS privacy controls (Desktop, Documents, external disks) answer EPERM;
    # a folder's own permissions answer EACCES, which no setting changes.
    if sys.platform == "darwin" and exc.errno == errno.EPERM:
        hint = (
            "macOS may be blocking it. Grant access to the app that started the daemon "
            "(your terminal, for example) under System Settings › Privacy & Security › "
            "Files and Folders, or type the path instead."
        )
    return FolderListingError(
        "PATH_NOT_READABLE",
        f"The daemon is not allowed to read '{path}'.",
        status_code=403,
        hint=hint,
    )


def list_folder(
    path: str | None = None, *, show_hidden: bool = False, limit: int = MAX_ENTRIES
) -> dict[str, Any]:
    """List the folders inside ``path``; the home folder when no path is given.

    Returns the folder's own ``path``, its ``parent`` (None at a root), the
    ``crumbs`` from the root down to it, its subfolders as ``entries`` (each
    with ``name``, ``path`` and ``is_repo``), whether the entries were cut at
    ``limit``, and the ``places`` to start browsing from.

    Raises ``FolderListingError`` when the path is relative, missing, not a
    folder or not readable.
    """
    target = _normalise(path)
    if not os.path.exists(target):
        raise FolderListingError("PATH_NOT_FOUND", f"'{target}' does not exist.", status_code=404)
    if not os.path.isdir(target):
        raise FolderListingError("NOT_A_DIRECTORY", f"'{target}' is not a folder.")
    try:
        names = _subfolders(target, show_hidden=show_hidden)
    except OSError as exc:
        raise _unreadable(target, exc) from exc

    entries = []
    for name in names[:limit]:
        child = os.path.join(target, name)
        # .git is a folder in a clone and a file in a worktree or submodule.
        entries.append(
            {"name": name, "path": child, "is_repo": os.path.exists(os.path.join(child, ".git"))}
        )
    parent = os.path.dirname(target)
    return {
        "path": target,
        "parent": parent if parent != target else None,
        "crumbs": _crumbs(target),
        "entries": entries,
        "truncated": len(names) > limit,
        "places": places(),
    }
