#!/usr/bin/env python3
"""Render the Contextmax showcase share card (1200x630 PNG) from the showcase data.

Reads the SourcePrep self-index figures from ``websites/contextmax/data/showcase_data.json``
(the ``flagship`` runs that ``tools/p155_contextmax_export.py`` writes), lays the card out as
HTML in the showcase page's own type and colours, and screenshots it with headless Chromium
(Playwright). Writes ``websites/contextmax/assets/og-card.png`` and the marketing site's copy,
``websites/apps/marketing/public/images/og-contextmax.png``.

The card needs the page's three web fonts, so it needs network access to Google Fonts. It
stops without writing an image when a font did not load or the text does not fit the card.

``HEADLINE`` is the showcase page's headline. Change it here, in
``websites/contextmax/index.html`` and in ``ContextmaxShowcase.tsx`` together.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import shutil
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SHOWCASE_DIR = REPO_ROOT / "websites" / "contextmax"
DEFAULT_DATA = SHOWCASE_DIR / "data" / "showcase_data.json"
DEFAULT_LOGO = SHOWCASE_DIR / "assets" / "sourceprep-logo.png"
DEFAULT_OUT = SHOWCASE_DIR / "assets" / "og-card.png"
DEFAULT_MARKETING_OUT = (
    REPO_ROOT / "websites" / "apps" / "marketing" / "public" / "images" / "og-contextmax.png"
)

CARD_WIDTH = 1200
CARD_HEIGHT = 630
REQUIRED_FONTS = ("IBM Plex Serif", "Public Sans", "JetBrains Mono")
FONTS_HREF = (
    "https://fonts.googleapis.com/css2?family=IBM+Plex+Serif:wght@500;600"
    "&family=JetBrains+Mono:wght@400;500;600;700&family=Public+Sans:wght@400;500;600"
    "&display=block"
)

HEADLINE = (
    "With SubQ Savant, SourcePrep reads your codebase in 4M context and builds a compact "
    "epistemic framework for agents."
)

CARD_CSS = """
:root {
  --bg: #ffffff; --surface: #f7f9fa; --ink: #29333d; --muted: #555f69;
  --primary: #264673; --tint: #edf2f8; --border: #d9d9d9; --track: #e1e6ea; --capped: #6b7580;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 1200px; height: 630px; background: var(--bg); overflow: hidden; }
body {
  font-family: 'Public Sans', sans-serif; color: var(--ink);
  -webkit-font-smoothing: antialiased;
}
.card {
  width: 1200px; height: 630px; padding: 42px 56px 38px;
  display: flex; flex-direction: column; border: 1px solid var(--border);
}
.top {
  display: flex; align-items: center; justify-content: space-between;
  padding-bottom: 22px; border-bottom: 1px solid var(--border);
}
.brand { display: flex; align-items: center; gap: 16px; }
.brand img { width: 40px; height: 40px; }
.brand-name { font-family: 'IBM Plex Serif', serif; font-weight: 600; font-size: 23px; }
.brand-sub {
  font-family: 'JetBrains Mono', monospace; font-size: 13.5px; color: var(--muted);
  margin-top: 3px;
}
.pill {
  font-family: 'JetBrains Mono', monospace; font-weight: 600; font-size: 14px;
  color: var(--primary); background: var(--tint); border: 1px solid var(--primary);
  padding: 8px 14px;
}
.mid {
  flex: 1; min-height: 0; display: grid; grid-template-columns: 640px minmax(0, 1fr);
  gap: 44px; align-items: center;
}
h1 {
  font-family: 'IBM Plex Serif', serif; font-weight: 500; font-size: 35px;
  line-height: 1.2; letter-spacing: -0.015em; text-wrap: balance;
}
.sub { font-size: 18px; line-height: 1.45; color: var(--muted); margin-top: 16px; }
.sub code { font-family: 'JetBrains Mono', monospace; font-size: 16px; color: var(--ink); }
.panel { background: var(--surface); border: 1px solid var(--border); padding: 22px 24px; }
.panel-title {
  font-family: 'JetBrains Mono', monospace; font-size: 12px; letter-spacing: 0.07em;
  text-transform: uppercase; color: var(--muted); white-space: nowrap; margin-bottom: 18px;
}
.row + .row { margin-top: 18px; }
.row-head {
  display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 8px;
}
.row-label { font-weight: 600; font-size: 16px; }
.row-label.is-full { color: var(--primary); }
.row-value { font-family: 'JetBrains Mono', monospace; font-weight: 600; font-size: 15px; }
.track { height: 16px; background: var(--track); }
.fill { height: 100%; min-width: 4px; }
.fill.is-full { background: var(--primary); }
.fill.is-capped { background: var(--capped); }
.panel-note { font-size: 13px; line-height: 1.45; color: var(--muted); margin-top: 16px; }
.stats {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 28px;
  padding-top: 20px; border-top: 1px solid var(--border);
}
.stat strong {
  display: block; font-family: 'JetBrains Mono', monospace; font-weight: 700;
  font-size: 25px; color: var(--primary); white-space: nowrap;
}
.stat span { display: block; font-size: 14px; color: var(--muted); margin-top: 4px; }
"""


def _fmt_tokens(value: int) -> str:
    """Format a token count the way the showcase page does (3.22M, 139.4K)."""
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return f"{value:,}"


def _display_path(path: Path) -> str:
    """Return *path* relative to the repo when it is inside it, absolute otherwise."""
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def load_card_figures(data_path: Path) -> dict[str, Any]:
    """Pull the figures the card shows out of the showcase data file."""
    data = json.loads(data_path.read_text(encoding="utf-8"))
    flagship = data.get("flagship") or {}
    full = flagship.get("subq_run")
    if flagship.get("status") != "complete" or not full:
        raise SystemExit(
            f"{_display_path(data_path)} has no complete flagship run; run "
            "tools/p155_contextmax_export.py with --flagship-subq first."
        )
    totals = full["subq_totals"]
    modules = ((data.get("artifacts") or {}).get("atlas") or {}).get("module_count")
    figures: dict[str, Any] = {
        "window": int(data["meta"]["context_window"]),
        "files": full.get("files_indexed"),
        "modules": int(modules) if modules else 0,
        "largest_full": int(totals.get("largest_request_tokens") or 0),
        "frontier_1m": 1_048_576,
        "prompt_tokens": int(totals["prompt_tokens"]),
        "requests": int(totals["calls"]),
        "cache_hit_pct": totals["cache_hit_pct"],
        "requests_over_256k": totals.get("requests_over_256k"),
        "requests_over_1m": totals.get("requests_over_1m"),
    }
    missing = [key for key, value in figures.items() if value in (None, 0)]
    # The same snapshot built at other window settings, when the export has them.
    figures["window_runs"] = {
        str(run.get("key")): run for run in flagship.get("window_runs") or [] if run.get("key")
    }
    if missing:
        raise SystemExit(
            f"{_display_path(data_path)} is missing {', '.join(missing)}; regenerate it with "
            "tools/p155_contextmax_export.py."
        )
    return figures


def _panel(figures: dict[str, Any]) -> tuple[str, list[tuple[str, int, bool]], str]:
    """Return the bar panel's title, its rows as (label, tokens, is the 4M build) and its note.

    With the capped builds in the data the bars are three measured audit requests. Without
    them the one measured request is set against the size of a 1M window.
    """
    files = f"{figures['files']:,}"
    runs = figures.get("window_runs") or {}
    whole, at_1m, at_256k = (runs.get(key) for key in ("4m_whole", "1m", "256k"))
    measured = whole and at_1m and at_256k and all(
        run.get("audit_request_tokens") and run.get("audit_files_included")
        for run in (whole, at_1m, at_256k)
    )
    if measured:
        rows = [
            ("4M window, whole codebase", int(whole["audit_request_tokens"]), True),
            ("Window capped at 1M", int(at_1m["audit_request_tokens"]), False),
            ("Window capped at 256K", int(at_256k["audit_request_tokens"]), False),
        ]
        note = (
            f"The same {files}-file snapshot built at three window settings. At 4M one audit "
            f"request held all {whole['audit_files_included']:,} indexed files, whole. The capped "
            f"builds sent {at_1m['audit_files_included']:,} and {at_256k['audit_files_included']:,}."
        )
        return "Audit request vs Savant's 4M window", rows, note

    multiple = figures["largest_full"] // figures["frontier_1m"]
    rows = [
        ("Peak audit request (4M build)", figures["largest_full"], True),
        ("1M frontier ceiling (reference)", figures["frontier_1m"], False),
    ]
    note = (
        f"One {files}-file build compared to a 1M window ({figures['frontier_1m']:,} tok). The "
        f"peak audit prompt is over {multiple}x a 1M window inside Savant's "
        f"{figures['window']:,}-token context."
    )
    return "Prompt size vs Savant's 4M window", rows, note


def build_card_html(figures: dict[str, Any], logo_path: Path) -> str:
    """Return the card as a self-contained HTML document (fonts excepted)."""
    logo_b64 = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    window = figures["window"]
    files = f"{figures['files']:,}"
    panel_title, panel_rows, panel_note = _panel(figures)
    rows_html = "\n".join(
        f'      <div class="row">\n'
        f'        <div class="row-head"><span class="row-label{" is-full" if is_full else ""}">'
        f"{html.escape(label)}</span>\n"
        f'          <span class="row-value">{_fmt_tokens(tokens)} tok</span></div>\n'
        f'        <div class="track"><div class="fill {"is-full" if is_full else "is-capped"}" '
        f'style="width:{min(100.0, tokens / window * 100):.2f}%"></div></div>\n'
        f"      </div>"
        for label, tokens, is_full in panel_rows
    )
    stats = [
        (f"{_fmt_tokens(figures['prompt_tokens'])} tok",
         f"Savant input in {figures['requests']:,} requests"),
        (f"{figures['cache_hit_pct']}% cached", "Input read from the prefix cache"),
        (f"{figures['requests_over_256k']:,} requests",
         f"Over 256K ({figures['requests_over_1m']:,} audit calls over 1M)"),
        (f"{files} files", f"Indexed into {figures['modules']:,} modules"),
    ]
    stats_html = "\n".join(
        f'    <div class="stat"><strong>{html.escape(value)}</strong>'
        f"<span>{html.escape(label)}</span></div>"
        for value, label in stats
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{FONTS_HREF}" rel="stylesheet">
<style>{CARD_CSS}</style>
</head>
<body>
<div class="card">
  <div class="top">
    <div class="brand">
      <img src="data:image/png;base64,{logo_b64}" alt="">
      <div>
        <div class="brand-name">SourcePrep &times; SubQ Savant</div>
        <div class="brand-sub">{window:,}-Token Codebase Indexer</div>
      </div>
    </div>
    <div class="pill">#BuiltWithSavant &middot; @subquadratic</div>
  </div>
  <div class="mid">
    <div class="lead">
      <h1>{html.escape(HEADLINE)}</h1>
      <p class="sub"><code>subq-savant-1.4</code> runs once per build, and any MCP coding
      agent then queries the result locally.</p>
    </div>
    <div class="panel">
      <div class="panel-title">{html.escape(panel_title)}</div>
{rows_html}
      <p class="panel-note">{html.escape(panel_note)}</p>
    </div>
  </div>
  <div class="stats">
{stats_html}
  </div>
</div>
</body>
</html>
"""


def render_card(card_html: str, out_path: Path) -> None:
    """Screenshot *card_html* at 1200x630 into *out_path*, after checking fonts and fit."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise SystemExit("Playwright is not installed: pip install playwright") from exc

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(
                viewport={"width": CARD_WIDTH, "height": CARD_HEIGHT}, device_scale_factor=1
            )
            page.set_content(card_html, wait_until="networkidle")
            page.evaluate("() => document.fonts.ready.then(() => true)")
            loaded = set(
                page.evaluate(
                    "() => Array.from(document.fonts)"
                    ".filter((face) => face.status === 'loaded')"
                    ".map((face) => face.family.replace(/[\"']/g, ''))"
                )
            )
            missing = [family for family in REQUIRED_FONTS if family not in loaded]
            if missing:
                raise SystemExit(
                    f"Fonts did not load ({', '.join(missing)}); the card needs network access "
                    "to fonts.googleapis.com. No image written."
                )
            fit = page.evaluate(
                """() => {
                  const mid = document.querySelector('.mid');
                  const doc = document.documentElement;
                  const clipped = Array.from(document.querySelectorAll('.stat strong, .stat span,'
                    + ' .row-head, .panel-title')).filter((el) => el.scrollWidth > el.clientWidth);
                  return {
                    width: doc.scrollWidth, height: doc.scrollHeight,
                    midOverflow: mid.scrollHeight - mid.clientHeight,
                    clipped: clipped.length,
                  };
                }"""
            )
            if (
                fit["width"] > CARD_WIDTH
                or fit["height"] > CARD_HEIGHT
                or fit["midOverflow"] > 1
                or fit["clipped"]
            ):
                raise SystemExit(f"The card's text does not fit 1200x630: {fit}. No image written.")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(
                path=str(out_path),
                clip={"x": 0, "y": 0, "width": CARD_WIDTH, "height": CARD_HEIGHT},
            )
        finally:
            browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="showcase_data.json")
    parser.add_argument("--logo", type=Path, default=DEFAULT_LOGO, help="logo PNG for the card")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="card PNG to write")
    parser.add_argument(
        "--marketing-out", type=Path, default=DEFAULT_MARKETING_OUT,
        help="second copy, for the marketing site",
    )
    parser.add_argument(
        "--no-marketing-out", action="store_true", help="do not write the marketing copy"
    )
    parser.add_argument("--html-out", type=Path, help="also save the card's HTML here")
    args = parser.parse_args()

    card_html = build_card_html(load_card_figures(args.data), args.logo)
    if args.html_out:
        args.html_out.write_text(card_html, encoding="utf-8")
        print(f"Wrote {_display_path(args.html_out)}")
    render_card(card_html, args.out)
    print(f"Wrote {_display_path(args.out)} ({args.out.stat().st_size:,} bytes)")
    if not args.no_marketing_out:
        args.marketing_out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(args.out, args.marketing_out)
        print(f"Wrote {_display_path(args.marketing_out)}")


if __name__ == "__main__":
    main()
