"""Keep credentials out of the embedding index.

Scans chunk and derived summary content before embedding or persisting to the
index. Redacting at query time cannot undo a vector already computed from a
credential or scrub the stored chunk text on disk.

Modes, set per project via ``admin_policy.data.index_secret_scan``:

``off``
    Default behavior. Nothing is scanned.
``redact``
    Matched secrets and credential-bearing URL components are replaced with
    ``[REDACTED-SECRET]``. Surrounding code or prose remains searchable.
``skip``
    The entire chunk is dropped so nothing derived from it enters the index.

An unrecognized mode is treated as ``skip`` so a configuration typo fails
closed rather than disabling the control.
"""

from __future__ import annotations

import logging
from pathlib import Path

from prep.core.content_sanitizer import scan_and_redact_secrets

logger = logging.getLogger(__name__)

__all__ = [
    "SECRET_PLACEHOLDER",
    "SECRET_SCAN_MODES",
    "apply_secret_policy",
    "apply_secret_policy_detailed",
    "resolve_index_secret_mode",
]

SECRET_PLACEHOLDER = "[REDACTED-SECRET]"
SECRET_SCAN_MODES = ("off", "redact", "skip")

_DEFAULT_MODE = "off"
_STRICTEST_MODE = "skip"


def apply_secret_policy_detailed(
    content: str,
    mode: str,
    *,
    exclude: frozenset[str] = frozenset(),
) -> tuple[str | None, list[str], list[dict[str, str]]]:
    """Applies ``mode`` to one chunk and returns ``(content, labels, fingerprinted_hits)``."""
    if not content:
        return content, [], []

    if mode == "off":
        return content, [], []

    if mode not in SECRET_SCAN_MODES:
        logger.error(
            "Unknown index_secret_scan mode %r; treating it as %r. Valid modes "
            "are %s.",
            mode,
            _STRICTEST_MODE,
            ", ".join(SECRET_SCAN_MODES),
        )
        mode = _STRICTEST_MODE

    placeholder = SECRET_PLACEHOLDER if mode == "redact" else None
    result = scan_and_redact_secrets(
        content,
        placeholder=placeholder,
        exclude=exclude,
    )
    if not result.matched_types:
        return content, [], []

    if mode == "redact":
        return result.content, result.matched_types, result.hits
    return None, result.matched_types, result.hits


def apply_secret_policy(content: str, mode: str) -> tuple[str | None, list[str]]:
    """Applies ``mode`` to one chunk's content before it is embedded.

    Returns ``(content, findings)`` where ``content`` is ``None`` when the
    chunk must be dropped and ``findings`` lists stable detector labels.
    """
    updated, findings, _ = apply_secret_policy_detailed(content, mode)
    return updated, findings


def resolve_index_secret_mode(project_root: Path | str) -> str:
    """Reads the pre-embed secret scan mode for ``project_root``, defaulting to ``off``."""
    from prep.core.team_config import load_admin_policy

    try:
        policy = load_admin_policy(Path(project_root))
    except Exception:
        logger.debug(
            "Could not load admin policy from %s for secret scanning",
            project_root,
            exc_info=True,
        )
        return _DEFAULT_MODE
    return policy.data.index_secret_scan or _DEFAULT_MODE
