"""Native OS folder/file dialog invoked by the local daemon.

When SourcePrep runs locally on a desktop OS (macOS, Windows, Linux with an
active GUI session), opening the operating system's native folder picker
(Finder's ``NSOpenPanel`` on macOS, Explorer on Windows, ``zenity``/``kdialog``
on Linux) gives the user their real file manager—sidebar favorites, Spotlight
search, mounted volumes, keyboard shortcuts—and returns the full filesystem
path that browser sandboxes strip from ``window.showDirectoryPicker()``.

When no local GUI dialog can be shown (headless server, SSH/Docker without a
display, or a remote browser reaching the daemon over the network),
``pick_folder_native`` reports ``{"supported": False, ...}`` so the dashboard
can fall back cleanly to the inline directory browser.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import sys
from typing import TypedDict
from urllib.parse import urlsplit
from weakref import WeakKeyDictionary

from prep.api.disconnect import RequestCancellationToken

_LOOPBACK_CLIENT_HOSTS: frozenset[str] = frozenset(
    {"127.0.0.1", "::1", "localhost", "testclient"}
)
_LOOPBACK_ORIGIN_HOSTS: frozenset[str] = frozenset(
    {"127.0.0.1", "::1", "localhost", "tauri.localhost"}
)

# Elevates osascript from NSApplicationActivationPolicyProhibited (2) to
# Accessory (1) and activates it before StandardAdditions presents NSOpenPanel,
# so Finder's folder dialog opens in front of the browser without adding a bare
# CLI icon to the macOS Dock. Arguments arrive via argv (never interpolated).
_MACOS_SCRIPT = """\
use framework "AppKit"
use scripting additions

on run argv
    set appRef to current application's NSApplication's sharedApplication()
    appRef's setActivationPolicy:(current application's NSApplicationActivationPolicyAccessory)
    appRef's activateIgnoringOtherApps:true
    set promptText to item 1 of argv
    set isDir to (item 2 of argv) is "1"
    if (count of argv) > 2 then
        try
            set startAlias to (POSIX file (item 3 of argv)) as alias
            if isDir then
                return POSIX path of (choose folder with prompt promptText default location startAlias)
            else
                return POSIX path of (choose file with prompt promptText default location startAlias)
            end if
        on error errMsg number errNum
            if errNum is -128 then error errMsg number errNum
        end try
    end if
    if isDir then
        return POSIX path of (choose folder with prompt promptText)
    else
        return POSIX path of (choose file with prompt promptText)
    end if
end run
"""

# Runs in PowerShell -STA. Inputs arrive via environment variables so paths
# with quotes or dollar signs require no escaping. Exit code 2 signals cancel.
_WINDOWS_SCRIPT = """\
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true }
try {
  if ($env:PREP_PICK_DIR -eq '1') {
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = $env:PREP_PICK_PROMPT
    $dlg.ShowNewFolderButton = $true
    if ($env:PREP_PICK_INITIAL -and (Test-Path -LiteralPath $env:PREP_PICK_INITIAL)) {
      $dlg.SelectedPath = $env:PREP_PICK_INITIAL
    }
    $res = $dlg.ShowDialog($owner)
    if ($res -eq [System.Windows.Forms.DialogResult]::OK -and $dlg.SelectedPath) {
      [Console]::Out.Write($dlg.SelectedPath)
      exit 0
    }
    exit 2
  } else {
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = $env:PREP_PICK_PROMPT
    if ($env:PREP_PICK_INITIAL -and (Test-Path -LiteralPath $env:PREP_PICK_INITIAL)) {
      $dlg.InitialDirectory = $env:PREP_PICK_INITIAL
    }
    $res = $dlg.ShowDialog($owner)
    if ($res -eq [System.Windows.Forms.DialogResult]::OK -and $dlg.FileName) {
      [Console]::Out.Write($dlg.FileName)
      exit 0
    }
    exit 2
  }
} finally {
  $owner.Dispose()
}
"""

_LOCKS: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()


class PickResult(TypedDict):
    supported: bool
    cancelled: bool
    path: str | None


def _unsupported() -> PickResult:
    return {"supported": False, "cancelled": False, "path": None}


def _cancelled() -> PickResult:
    return {"supported": True, "cancelled": True, "path": None}


def _picked(raw: str) -> PickResult:
    return {"supported": True, "cancelled": False, "path": os.path.normpath(raw.strip())}


def _loop_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _LOCKS[loop] = lock
    return lock


def is_local_client(client_host: str | None, origin: str | None) -> bool:
    """True when the HTTP caller is on the same machine as the daemon.

    Checks both the socket peer and the browser's ``Origin`` hostname so a LAN
    browser routed through a loopback dev proxy does not pop a GUI dialog on
    the server's monitor.
    """
    if client_host is not None:
        peer = client_host.strip().lower().strip("[]")
        if peer and peer not in _LOOPBACK_CLIENT_HOSTS:
            return False
    if origin:
        host = (urlsplit(origin.strip().lower()).hostname or "").strip("[]")
        if not host or host not in _LOOPBACK_ORIGIN_HOSTS:
            return False
    return True


def resolve_start_dir(initial_path: str | None) -> str | None:
    """Closest existing directory for ``initial_path``, or the home directory."""
    text = (initial_path or "").strip()
    if text:
        expanded = os.path.expanduser(text)
        if os.path.isabs(expanded):
            cur = os.path.normpath(expanded)
            while cur:
                if os.path.isdir(cur):
                    return cur
                parent = os.path.dirname(cur)
                if parent == cur:
                    break
                cur = parent
    home = os.path.expanduser("~")
    return home if os.path.isdir(home) else None


def _build_command(
    prompt: str, *, directory: bool, start_dir: str | None
) -> tuple[str, list[str], dict[str, str] | None] | None:
    """Return ``(backend_kind, argv, env)`` for the host OS, or ``None`` if headless."""
    if sys.platform == "darwin":
        osascript = shutil.which("osascript")
        if not osascript:
            return None
        argv = [osascript, "-e", _MACOS_SCRIPT, "--", prompt, "1" if directory else "0"]
        if start_dir:
            argv.append(start_dir)
        return ("darwin", argv, None)

    if sys.platform == "win32":
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            return None
        env = {
            **os.environ,
            "PREP_PICK_PROMPT": prompt,
            "PREP_PICK_DIR": "1" if directory else "0",
            "PREP_PICK_INITIAL": start_dir or "",
        }
        argv = [ps, "-NoProfile", "-NonInteractive", "-STA", "-Command", _WINDOWS_SCRIPT]
        return ("win32", argv, env)

    if sys.platform.startswith("linux"):
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return None
        zenity = shutil.which("zenity")
        if zenity:
            argv = [zenity, "--file-selection", f"--title={prompt}"]
            if directory:
                argv.append("--directory")
            if start_dir:
                argv.append(f"--filename={start_dir.rstrip('/')}/")
            return ("linux_dialog", argv, None)
        kdialog = shutil.which("kdialog")
        if kdialog:
            flag = "--getexistingdirectory" if directory else "--getopenfilename"
            argv = [kdialog, flag, start_dir or os.path.expanduser("~"), "--title", prompt]
            return ("linux_dialog", argv, None)
        return None

    return None


def _parse_output(kind: str, returncode: int, stdout: str, stderr: str) -> PickResult:
    if returncode == 0 and stdout.strip():
        return _picked(stdout)

    if kind == "darwin":
        lowered = stderr.lower()
        if "(-128)" in stderr or "user canceled" in lowered or "user cancelled" in lowered:
            return _cancelled()
        return _unsupported()

    if kind == "win32":
        if returncode == 2:
            return _cancelled()
        return _unsupported()

    if kind == "linux_dialog":
        # Both zenity and kdialog exit 1 on user cancel and >1 (e.g. 255) when
        # the display cannot be opened.
        if returncode == 1:
            return _cancelled()
        return _unsupported()

    return _unsupported()


async def _terminate_process(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is not None:
        return
    with contextlib.suppress(ProcessLookupError):
        proc.terminate()
    try:
        await asyncio.wait_for(proc.wait(), timeout=1.0)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(Exception):
            await proc.wait()


async def pick_folder_native(
    initial_path: str | None = None,
    *,
    directory: bool = True,
    prompt: str | None = None,
    client_host: str | None = None,
    origin: str | None = None,
    cancel_token: RequestCancellationToken | None = None,
) -> PickResult:
    """Open the host OS's native folder/file dialog and return the chosen path."""
    if not is_local_client(client_host, origin):
        return _unsupported()

    label = (prompt or "").strip() or (
        "Select Project Folder" if directory else "Select File"
    )
    start_dir = resolve_start_dir(initial_path)
    built = _build_command(label, directory=directory, start_dir=start_dir)
    if built is None:
        return _unsupported()
    kind, argv, env = built

    async with _loop_lock():
        if cancel_token is not None and cancel_token.cancelled:
            return _cancelled()

        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
        except OSError:
            return _unsupported()

        comm_task = asyncio.create_task(proc.communicate())
        wait_tasks: set[asyncio.Task[object]] = {comm_task}
        disc_task: asyncio.Task[None] | None = None
        if cancel_token is not None:
            disc_task = asyncio.create_task(cancel_token.wait())
            wait_tasks.add(disc_task)

        try:
            done, _ = await asyncio.wait(
                wait_tasks, return_when=asyncio.FIRST_COMPLETED
            )
            if disc_task is not None and disc_task in done and comm_task not in done:
                await _terminate_process(proc)
                return _cancelled()
            stdout_b, stderr_b = await comm_task
        except asyncio.CancelledError:
            await _terminate_process(proc)
            raise
        finally:
            if disc_task is not None and not disc_task.done():
                disc_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await disc_task
            if not comm_task.done():
                comm_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await comm_task

        rc = proc.returncode if proc.returncode is not None else 1
        stdout = stdout_b.decode("utf-8", errors="replace")
        stderr = stderr_b.decode("utf-8", errors="replace")
        return _parse_output(kind, rc, stdout, stderr)
