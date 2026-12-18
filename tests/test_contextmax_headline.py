"""The SubQ Savant showcase headline is frozen.

The project owner chose this sentence on 2026-12-17. A rewrite of the page
replaced it that evening and it had to be restored, so every place that writes
it out is pinned here. It changes only when the owner asks, and then in every
copy and in ``HEADLINE`` below together.
"""
from __future__ import annotations

import ast
import html
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

HEADLINE = (
    "With SubQ Savant, SourcePrep reads your codebase in 4M context and builds a compact "
    "epistemic framework for agents."
)

# The page served at /contextmax. Its copy is in a config module.
LIVE_PAGE_COPY = REPO / "websites/apps/marketing/src/config/contextmaxMinimalContent.ts"
STATIC_PAGE = REPO / "websites/contextmax/index.html"
SHARE_CARD_SCRIPT = REPO / "tools/p155_contextmax_og_card.py"
# The longer page that /contextmax served until 2026-12-18. It is kept as legacy
# and no route renders it, so it is checked while the file exists.
LEGACY_PAGE = REPO / "websites/apps/marketing/src/components/broadsheet/ContextmaxShowcase.tsx"

FROZEN = (
    "The showcase headline is frozen and {where} no longer carries it word for word. "
    "Put it back; it changes only when the project owner asks."
)


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _h1(path: Path, element_id: str) -> str:
    """The text of the ``<h1>`` with this id, as a reader sees it."""
    pattern = rf'<h1\b[^>]*\bid="{re.escape(element_id)}"[^>]*>(.*?)</h1>'
    match = re.search(pattern, path.read_text(encoding="utf-8"), re.S)
    assert match, f'{path} has no <h1 id="{element_id}">'
    return _one_line(re.sub(r"<[^>]+>", "", match.group(1)))


def _share_card_headline() -> str:
    """``HEADLINE`` in the share card script, read without importing Playwright."""
    tree = ast.parse(SHARE_CARD_SCRIPT.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "HEADLINE" for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            assert isinstance(value, str), f"HEADLINE in {SHARE_CARD_SCRIPT} is not a string"
            return value
    raise AssertionError(f"{SHARE_CARD_SCRIPT} no longer assigns HEADLINE")


def _live_page_headline() -> str:
    source = LIVE_PAGE_COPY.read_text(encoding="utf-8")
    hero = source.find("hero: {")
    assert hero != -1, f"{LIVE_PAGE_COPY} has no hero block"
    match = re.search(r"headline:\s*'([^']*)'", source[hero:])
    assert match, f"{LIVE_PAGE_COPY} has no hero.headline"
    return _one_line(match.group(1))


COPIES = {
    "the page at /contextmax (contextmaxMinimalContent.ts)": _live_page_headline,
    "the static page (websites/contextmax/index.html)": lambda: _h1(STATIC_PAGE, "hero-title"),
    "the share card script (HEADLINE)": _share_card_headline,
}


@pytest.mark.parametrize("where", sorted(COPIES))
def test_showcase_headline_is_unchanged(where: str) -> None:
    assert COPIES[where]() == HEADLINE, FROZEN.format(where=where)


def test_legacy_page_carries_the_same_headline() -> None:
    if not LEGACY_PAGE.is_file():
        pytest.skip("the legacy page has been removed")
    assert _h1(LEGACY_PAGE, "contextmax-hero-title") == HEADLINE, FROZEN.format(
        where="the legacy page (ContextmaxShowcase.tsx)"
    )
