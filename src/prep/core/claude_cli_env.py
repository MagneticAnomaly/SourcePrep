"""Isolated environment builder for spawning Claude Code CLI / Agent SDK subprocesses.

When a daemon invokes the ``claude`` CLI or Claude Agent SDK as a subscription-backed
LLM provider, inheriting the user's ``~/.claude/`` configuration or the daemon's
working directory causes operator-installed Claude Code plugins and lifecycle
hooks (``Stop``, ``SessionStart``, ``PreToolUse``) to fire inside every enrichment
worker subprocess, creating recursive feedback loops.

This helper creates a process-lifetime isolated ``CLAUDE_CONFIG_DIR`` containing
a minimal hook-free ``settings.json`` while preserving macOS Keychain OAuth
lookup via ``CLAUDE_SECURESTORAGE_CONFIG_DIR=""`` when no explicit setup token
is supplied.

Adapted under the MIT License from hindsight
(Copyright (c) 2025 Vectorize AI, Inc.).
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import shutil
import tempfile
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "CLI_EFFORT_LEVELS",
    "build_isolated_claude_env",
    "get_isolated_claude_config_dir",
    "isolated_claude_subprocess_kwargs",
]

CLI_EFFORT_LEVELS: frozenset[str] = frozenset({"low", "medium", "high", "xhigh", "max"})

_ISOLATED_DIR: Path | None = None
_ISOLATED_LOCK = threading.Lock()


def _cleanup_isolated_dir() -> None:
    global _ISOLATED_DIR
    with _ISOLATED_LOCK:
        target, _ISOLATED_DIR = _ISOLATED_DIR, None
    if target is not None:
        shutil.rmtree(target, ignore_errors=True)


def get_isolated_claude_config_dir() -> Path:
    """Returns a process-lifetime hook-free ``CLAUDE_CONFIG_DIR`` directory."""
    global _ISOLATED_DIR
    if _ISOLATED_DIR is not None and _ISOLATED_DIR.is_dir():
        return _ISOLATED_DIR

    with _ISOLATED_LOCK:
        if _ISOLATED_DIR is not None and _ISOLATED_DIR.is_dir():
            return _ISOLATED_DIR
        created = Path(tempfile.mkdtemp(prefix="prep-claude-isolated-"))
        if os.name != "nt":
            os.chmod(created, 0o700)
        settings_path = created / "settings.json"
        settings_path.write_text(json.dumps({"hooks": {}}, indent=2) + "\n", encoding="utf-8")
        if os.name != "nt":
            os.chmod(settings_path, 0o600)
        _ISOLATED_DIR = created
        atexit.register(_cleanup_isolated_dir)
        logger.debug("Initialized isolated CLAUDE_CONFIG_DIR at %s", created)
        return created


def build_isolated_claude_env(
    *,
    oauth_token: str | None = None,
    base_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Constructs a subprocess environment isolating ``claude`` from user plugins and hooks.

    - Without ``oauth_token``: sets ``CLAUDE_SECURESTORAGE_CONFIG_DIR=""`` so the
      CLI still locates the host's canonical ``claude auth login`` keychain entry
      rather than namespacing by ``sha256(CLAUDE_CONFIG_DIR)``.
    - With ``oauth_token`` (``claude setup-token``): omits
      ``CLAUDE_SECURESTORAGE_CONFIG_DIR`` and sets ``CLAUDE_CODE_OAUTH_TOKEN``
      so the server-held token takes precedence over any interactive host login.
    """
    env = dict(os.environ if base_env is None else base_env)
    isolated_dir = get_isolated_claude_config_dir()
    env["CLAUDE_CONFIG_DIR"] = str(isolated_dir)

    token = (oauth_token or "").strip()
    if token:
        env.pop("CLAUDE_SECURESTORAGE_CONFIG_DIR", None)
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    else:
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        env["CLAUDE_SECURESTORAGE_CONFIG_DIR"] = ""
    return env


def isolated_claude_subprocess_kwargs(
    *,
    oauth_token: str | None = None,
    base_env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Returns ``cwd``, ``env``, and SDK ``setting_sources`` isolating project and user hooks.

    Pinning ``cwd`` to the isolated directory and ``setting_sources=[]`` prevents
    a workspace's ``.claude/settings.json`` from re-enabling hooks when the
    daemon runs inside a repository root.
    """
    isolated_dir = get_isolated_claude_config_dir()
    return {
        "cwd": str(isolated_dir),
        "env": build_isolated_claude_env(oauth_token=oauth_token, base_env=base_env),
        "setting_sources": [],
    }
