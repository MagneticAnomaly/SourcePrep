#!/usr/bin/env python3
"""PreToolUse hook → SourcePrep pre-edit brief (Phase 151 §6 experiment).

Stdlib-only; runs in the user's shell, not the repo venv. Reads the
PreToolUse JSON on stdin, resolves the project via .sourceprep/
project.json (or $PREP_PROJECT_ID), asks the daemon for a one-line
structural brief on the file about to be edited, and injects it via
hookSpecificOutput.additionalContext.

Never blocks: always exit 0, silent on any failure (daemon down, no
project pointer, timeout). An empty brief also means silence — that is
the quiet mode.

Wiring (opt-in, in ~/.claude/settings.json or the project's
.claude/settings.json):

    "hooks": {
      "PreToolUse": [
        {
          "matcher": "Edit|Write",
          "hooks": [
            { "type": "command",
              "command": "python3 /path/to/repo/tools/prep_pre_edit_hook.py",
              "timeout": 10 }
          ]
        }
      ]
    }
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

_TIMEOUT_SEC = 1.5
_DAEMON_DEFAULT = "http://127.0.0.1:8400"


def _project_pointer(file_path: Path) -> tuple[str | None, str]:
    """Walk up from the file to find .sourceprep/project.json.

    Returns (project_id, daemon_url) or (None, default) if not embedded.
    """
    for candidate in [file_path.parent, *file_path.parents]:
        pointer = candidate / ".sourceprep" / "project.json"
        if pointer.is_file():
            try:
                data = json.loads(pointer.read_text(encoding="utf-8"))
                pid = data.get("id")
                if pid:
                    return str(pid), data.get("daemon") or _DAEMON_DEFAULT
            except (OSError, json.JSONDecodeError):
                pass
            break
    return None, _DAEMON_DEFAULT


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw else {}
    except (json.JSONDecodeError, OSError):
        return  # never block; garbage in, silence out

    tool_input = payload.get("tool_input") or {}
    file_path_str = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not file_path_str:
        return

    file_path = Path(file_path_str)
    project_id = os.environ.get("PREP_PROJECT_ID")
    daemon = os.environ.get("PREP_DAEMON_URL") or _DAEMON_DEFAULT
    if not project_id:
        project_id, daemon = _project_pointer(file_path)
        if not project_id:
            return

    try:
        rel = file_path.resolve().relative_to(Path.cwd().resolve())
        path_param = str(rel)
    except ValueError:
        # Outside the CWD — send the absolute path; the endpoint
        # relativizes against the project root or leaves it as-is.
        path_param = file_path_str

    url = (
        f"{daemon.rstrip('/')}/projects/{project_id}/pre-edit-brief"
        f"?path={urllib.request.quote(path_param, safe='')}"
    )
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=_TIMEOUT_SEC) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return  # daemon down / timeout / bad payload — stay silent

    brief = ((body or {}).get("data") or {}).get("brief") or ""
    if not brief:
        return

    # Factual statement, not an imperative — imperative framing reads as
    # injection to the model's defenses. additionalContext must nest inside
    # hookSpecificOutput with the event name; top-level is ignored.
    sys.stdout.write(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": f"SourcePrep structural context: {brief}",
                }
            }
        )
    )


if __name__ == "__main__":
    main()
    sys.exit(0)  # explicit exit 0 — a non-zero exit 2 would block the edit
