"""Hatch build hook: never build a wheel whose dashboard will not load.

The dashboard bundle (`src/prep/dashboard/dist`) is a build artifact and is
not in git. A wheel built from a checkout that has no bundle, or a bundle
built before the dashboard used relative asset URLs, installs cleanly and
then serves a blank page at /ui. This hook stops the build instead.

Build the bundle first (`scripts/build_wheel.sh` does both steps):

    cd src/prep/dashboard && npm run build

Editable installs (`pip install -e .`) are not checked: they serve whatever
is in the working tree. Set PREP_WHEEL_WITHOUT_DASHBOARD=1 to build a wheel
with no UI on purpose, for a headless image for example.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

try:
    from hatchling.builders.hooks.plugin.interface import BuildHookInterface
except ImportError:  # the test suite imports this module without hatchling
    BuildHookInterface = object  # type: ignore[assignment,misc]

BUNDLE_DIR = Path("src") / "prep" / "dashboard" / "dist"
SKIP_ENV = "PREP_WHEEL_WITHOUT_DASHBOARD"

_ROOTED_ASSET = re.compile(r"""\b(?:src|href)\s*=\s*["'](/[^/"'][^"']*)["']""")


def bundle_problem(root: Path) -> str | None:
    """Say why the dashboard bundle under `root` cannot be shipped, or None."""
    index = root / BUNDLE_DIR / "index.html"
    if not index.is_file():
        return (
            f"No built dashboard at {index}. Run `npm run build` in src/prep/dashboard "
            f"(or scripts/build_wheel.sh), or set {SKIP_ENV}=1 to build without a UI."
        )
    rooted = _ROOTED_ASSET.findall(index.read_text(encoding="utf-8"))
    if rooted:
        return (
            f"The dashboard bundle at {index} is stale: it asks for {rooted[0]} at the "
            "server root, which is a 404 when the daemon serves it under /ui. "
            "Rebuild it with `npm run build` in src/prep/dashboard."
        )
    return None


class DashboardBundleHook(BuildHookInterface):  # type: ignore[misc,valid-type]
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if version == "editable" or os.environ.get(SKIP_ENV) == "1":
            return
        problem = bundle_problem(Path(self.root))
        if problem:
            raise RuntimeError(problem)
