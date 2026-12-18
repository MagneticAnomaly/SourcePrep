"""Which page the marketing site serves at ``/`` and at ``/contextmax``.

On 2026-12-18 the project owner chose the short pages for both routes. The
longer pages they replaced are kept as legacy: their components stay in the
repository and no route may import them, so they are not built or deployed.
An old branch that still wires up a longer page would undo that on merge, which
is what these tests catch. The choice changes only when the owner asks, and
then here too.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "websites/apps/marketing/src/app"

# Route file, relative to src/app, and the component it renders.
LIVE = {
    "page.tsx": "MinimalBroadsheet",
    "contextmax/page.tsx": "ContextmaxMinimal",
}

# The entry components of the two legacy pages.
LEGACY = ("YaleBroadsheet", "ContextmaxShowcase")

OWNER_CHOICE = "The project owner chose this on 2026-12-18; it changes only when they ask."


@pytest.mark.parametrize("route", sorted(LIVE))
def test_route_renders_the_short_page(route: str) -> None:
    component = LIVE[route]
    source = (APP / route).read_text(encoding="utf-8")
    assert re.search(rf"<{component}\b", source), (
        f"src/app/{route} no longer renders <{component}>. {OWNER_CHOICE}"
    )


def test_no_route_imports_a_legacy_page() -> None:
    # A static or dynamic import names the module in quotes, which a comment
    # that mentions the file does not.
    imported = re.compile(rf"""['"][^'"\n]*/({"|".join(LEGACY)})['"]""")
    found = [
        f"{path.relative_to(REPO)} imports {match.group(1)}"
        for path in sorted(APP.rglob("*.ts*"))
        for match in imported.finditer(path.read_text(encoding="utf-8"))
    ]
    assert not found, (
        "A route imports a legacy page, which would build and deploy it: "
        f"{'; '.join(found)}. {OWNER_CHOICE}"
    )
