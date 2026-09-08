"""Keep credentials out of the embedding index.

``detect_secrets`` already exists, but it runs only on the LLM-enrichment path
and in a security-health spot check that samples the first few documents.
Nothing scans content on its way into the index, so a credential in an indexed
file is embedded verbatim and comes back out of search.

Redacting at query time cannot fix that: by then the vector has already been
built from the secret and the stored chunk already holds it. The only place
the problem is actually solvable is before the chunk is embedded and stored,
which is what this module is for.

Modes, set per project via ``admin_policy.data.index_secret_scan``:

``off``
    Today's behavior, and the default. Nothing is scanned.
``redact``
    Matches are replaced with a placeholder. The chunk is still indexed, so
    the surrounding code remains searchable.
``skip``
    The whole chunk is dropped. Nothing derived from it reaches the index.
    Use this where a false negative is worse than a hole in the index, which
    is the case for a host-scope project.

An unrecognized mode is treated as ``skip``: a typo in a security setting must
not silently turn the control off.
"""

from __future__ import annotations

import logging
from pathlib import Path

from prep.core.content_sanitizer import BUILTIN_SECRET_PATTERNS, detect_secrets

logger = logging.getLogger(__name__)

__all__ = [
    "SECRET_PLACEHOLDER",
    "SECRET_SCAN_MODES",
    "apply_secret_policy",
    "resolve_index_secret_mode",
]

SECRET_PLACEHOLDER = "[REDACTED-SECRET]"
SECRET_SCAN_MODES = ("off", "redact", "skip")

_DEFAULT_MODE = "off"
_STRICTEST_MODE = "skip"


def _redact(text: str) -> str:
    for pattern in BUILTIN_SECRET_PATTERNS:
        text = pattern.sub(SECRET_PLACEHOLDER, text)
    return text


def apply_secret_policy(content: str, mode: str) -> tuple[str | None, list[str]]:
    """Apply ``mode`` to one chunk's content before it is embedded.

    Returns ``(content, findings)`` where ``content`` is ``None`` when the
    chunk must be dropped. ``findings`` lists the patterns that matched, for
    logging and audit; it is empty when nothing matched.
    """
    if not content:
        return content, []

    if mode == "off":
        return content, []

    if mode not in SECRET_SCAN_MODES:
        logger.error(
            "Unknown index_secret_scan mode %r; treating it as %r. Valid modes "
            "are %s.", mode, _STRICTEST_MODE, ", ".join(SECRET_SCAN_MODES),
        )
        mode = _STRICTEST_MODE

    findings = detect_secrets(content)
    if not findings:
        return content, []

    if mode == "redact":
        return _redact(content), findings
    return None, findings


def resolve_index_secret_mode(project_root: Path | str) -> str:
    """Read the scan mode for a project root, defaulting to ``off``."""
    from prep.core.team_config import load_admin_policy

    try:
        policy = load_admin_policy(Path(project_root))
    except Exception:
        logger.debug(
            "Could not load admin policy from %s for secret scanning", project_root,
            exc_info=True,
        )
        return _DEFAULT_MODE
    return policy.data.index_secret_scan or _DEFAULT_MODE
