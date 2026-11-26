"""No UI surface sells a tier as the way to unlock a capability.

The pricing page's rule is "convenience, not capability": every tier gets the
full product with unlimited projects (docs/Phase142_OSS-First/OPEN_CORE_SPLIT.md).
The dashboard, the shared component library and the VS Code extension used to
carry their own Free-tier project limit and "Upgrade to Pro" prompts, separate
from the backend's. This scan keeps them from coming back.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

SCANNED = [
    "src/prep/dashboard/src",
    "packages/ui/src",
    "packages/vscode/src",
    "packages/vscode/webview-ui/src",
    "packages/vscode/README.md",
    "packages/vscode/CHANGELOG.md",
]
SUFFIXES = {".ts", ".tsx", ".md"}

RETIRED = {
    "an upgrade prompt": re.compile(r"Upgrade to Pro", re.IGNORECASE),
    "a Pro-only label": re.compile(
        r"Pro feature|Pro Features|requires (a )?Pro (plan|license)"
        r"|(Trace|Trace Index|Watcher) \(Pro\)"
    ),
    "a project limit": re.compile(
        r"project limit reached|Unlock Unlimited Projects|3 active projects",
        re.IGNORECASE,
    ),
    "a project-limit flag": re.compile(
        r"\b(limitReached|isOverProjectLimit|isAtProjectLimit|projectLimit|currentLimit)\b"
    ),
    "a retired price": re.compile(r"\$79\b|\$7\s?/\s?mo"),
    # One app on every tier: no component branches on a Free/Pro flag.
    "a Free/Pro flag": re.compile(r"\bisPro\b|\bisFree\b|Free tier|Pro tier|on Pro\b"),
}


def _files() -> list[Path]:
    found: list[Path] = []
    for entry in SCANNED:
        root = REPO / entry
        candidates = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in candidates:
            if not path.is_file() or path.suffix not in SUFFIXES:
                continue
            parts = set(path.parts)
            if parts & {"node_modules", "dist", "__tests__"} or ".test." in path.name:
                continue
            found.append(path)
    return found


def test_the_scan_reaches_every_surface():
    """A moved directory must fail here, not silently scan nothing."""
    for entry in SCANNED:
        assert (REPO / entry).exists(), entry
    assert len(_files()) > 100


@pytest.mark.parametrize("what", sorted(RETIRED))
def test_no_ui_file_carries(what):
    pattern = RETIRED[what]
    hits = []
    for path in _files():
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{path.relative_to(REPO)}:{lineno}: {line.strip()[:100]}")
    assert not hits, f"{what} is back:\n" + "\n".join(hits)
