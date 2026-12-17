#!/usr/bin/env python3
"""Generate 1200x630 Yale-style OpenGraph cards for all SourcePrep websites.

Uses Playwright Chromium to render crisp typography in the ``direction-m`` +
``YaleHero`` palette (``#0B1024`` background, ``#1AEBFF`` top accent rule,
``#D6FAFF`` ink, ``IBM Plex Serif`` + ``JetBrains Mono``) with the SourcePrep
icon badge embedded from ``public/images/favicons/favicon.svg``.

Usage:
    .venv/bin/python scripts/generate_og_images.py
"""
from __future__ import annotations

import base64
import html
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
FAVICON_SVG = REPO_ROOT / "public" / "images" / "favicons" / "favicon.svg"

CARDS = [
    {
        "output": REPO_ROOT / "websites/apps/marketing/public/images/og-image.png",
        "domain": "SOURCEPREP.IO",
        "kicker_top": "MCP SERVER",
        "kicker_sub": "APACHE 2.0",
        "headline": "Structural codebase context for AI coding agents.",
        "specs": [
            ("INDEX", "Vector + Graph"),
            ("ENGINE", "Rust + Tree-sitter"),
            ("MEMORY", "Local SQLite"),
            ("MODELS", "Local or BYOK"),
        ],
    },
    {
        "output": REPO_ROOT / "websites/apps/docs/public/images/og-image.png",
        "domain": "DOCS.SOURCEPREP.IO",
        "kicker_top": "DOCUMENTATION",
        "kicker_sub": "REFERENCE & GUIDES",
        "headline": "SourcePrep Documentation",
        "specs": [
            ("INSTALL", "macOS & Windows"),
            ("GRAPH", "8 Languages + MD"),
            ("PROTOCOL", "MCP Native"),
            ("LICENSE", "Apache 2.0"),
        ],
    },
    {
        "output": REPO_ROOT / "websites/apps/support/public/images/og-image.png",
        "domain": "SUPPORT.SOURCEPREP.IO",
        "kicker_top": "SUPPORT",
        "kicker_sub": "HELP & SECURITY",
        "headline": "SourcePrep Support",
        "specs": [
            ("COMMUNITY", "GitHub Discussions"),
            ("ISSUES", "Bug Reports"),
            ("SECURITY", "security@sourceprep.io"),
            ("DOCS", "docs.sourceprep.io"),
        ],
    },
    {
        "output": REPO_ROOT / "websites/apps/payments/public/images/og-image.png",
        "domain": "PAYMENTS.SOURCEPREP.IO",
        "kicker_top": "LICENSING",
        "kicker_sub": "PLANS & RECOVERY",
        "headline": "SourcePrep Licensing",
        "specs": [
            ("OPEN SOURCE", "$0 · Apache 2.0"),
            ("PRO", "Signed Installers"),
            ("TEAMS", "Shared Index & SSO"),
            ("ENTERPRISE", "Air-Gapped"),
        ],
    },
]


def _render_html(card: dict, icon_data_uri: str) -> str:
    domain = html.escape(card["domain"])
    kicker_top = html.escape(card["kicker_top"])
    kicker_sub = html.escape(card["kicker_sub"])
    headline = html.escape(card["headline"])
    headline_size = "58px" if len(card["headline"]) > 32 else "64px"

    specs_html = "\n".join(
        f"""
        <div class="spec-cell">
          <div class="spec-label">{html.escape(label)}</div>
          <div class="spec-value">{html.escape(value)}</div>
        </div>
        """
        for label, value in card["specs"]
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Serif:wght@500;600&family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 1200px;
      height: 630px;
      overflow: hidden;
      background: #0B1024;
      color: #D6FAFF;
      font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    .card {{
      width: 1200px;
      height: 630px;
      border-top: 8px solid #1AEBFF;
      background:
        radial-gradient(900px 420px at 88% 12%, rgba(26, 235, 255, 0.08), transparent 65%),
        linear-gradient(180deg, #0B1024 0%, #090E20 100%);
      padding: 40px 64px 44px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    .top-rail {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-bottom: 24px;
      border-bottom: 1px solid rgba(0, 178, 194, 0.30);
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 14px;
    }}
    .brand-icon {{
      width: 36px;
      height: 36px;
      display: block;
      border-radius: 8px;
      box-shadow: 0 0 0 1px rgba(26, 235, 255, 0.25);
    }}
    .brand-text {{
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 15px;
      letter-spacing: 0.10em;
      text-transform: uppercase;
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .brand-name {{
      font-weight: 700;
      color: #D6FAFF;
    }}
    .brand-sep {{
      color: rgba(0, 178, 194, 0.55);
    }}
    .brand-org {{
      font-weight: 500;
      color: #A5ADC9;
    }}
    .domain {{
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 14px;
      font-weight: 600;
      letter-spacing: 0.12em;
      color: #1AEBFF;
      text-transform: uppercase;
    }}
    .hero-plate {{
      display: grid;
      grid-template-columns: repeat(12, minmax(0, 1fr));
      column-gap: 28px;
      align-items: center;
      padding: 36px 0;
      flex: 1;
    }}
    .kicker-col {{
      grid-column: span 3;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .kicker-top {{
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 14px;
      font-weight: 700;
      letter-spacing: 0.14em;
      color: #1AEBFF;
      text-transform: uppercase;
    }}
    .kicker-sub {{
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 13px;
      font-weight: 500;
      letter-spacing: 0.10em;
      color: #A5ADC9;
      text-transform: uppercase;
    }}
    .headline-col {{
      grid-column: span 9;
      padding-left: 28px;
      border-left: 1px solid rgba(0, 178, 194, 0.25);
    }}
    h1 {{
      font-family: 'IBM Plex Serif', Georgia, serif;
      font-size: {headline_size};
      font-weight: 500;
      line-height: 1.08;
      letter-spacing: -0.025em;
      color: #D6FAFF;
      max-width: 780px;
    }}
    .spec-rail {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      border-top: 1px solid rgba(0, 178, 194, 0.30);
      padding-top: 24px;
    }}
    .spec-cell {{
      padding-right: 16px;
    }}
    .spec-cell + .spec-cell {{
      padding-left: 20px;
      border-left: 1px solid rgba(0, 178, 194, 0.22);
    }}
    .spec-label {{
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 12px;
      font-weight: 500;
      letter-spacing: 0.12em;
      color: #A5ADC9;
      text-transform: uppercase;
      margin-bottom: 6px;
    }}
    .spec-value {{
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 16px;
      font-weight: 700;
      color: #D6FAFF;
      letter-spacing: -0.01em;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="top-rail">
      <div class="brand">
        <img class="brand-icon" src="{icon_data_uri}" alt="" />
        <div class="brand-text">
          <span class="brand-name">SOURCEPREP</span>
          <span class="brand-sep">&middot;</span>
          <span class="brand-org">MAGNETIC ANOMALY LLC</span>
        </div>
      </div>
      <div class="domain">{domain}</div>
    </div>

    <div class="hero-plate">
      <div class="kicker-col">
        <div class="kicker-top">{kicker_top}</div>
        <div class="kicker-sub">{kicker_sub}</div>
      </div>
      <div class="headline-col">
        <h1>{headline}</h1>
      </div>
    </div>

    <div class="spec-rail">
      {specs_html}
    </div>
  </div>
</body>
</html>
"""


def main() -> int:
    svg_b64 = base64.b64encode(FAVICON_SVG.read_bytes()).decode("ascii")
    icon_data_uri = f"data:image/svg+xml;base64,{svg_b64}"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
        for card in CARDS:
            out_path: Path = card["output"]
            out_path.parent.mkdir(parents=True, exist_ok=True)
            page.set_content(_render_html(card, icon_data_uri), wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            page.screenshot(path=str(out_path))
            print(f"Generated {out_path.relative_to(REPO_ROOT)}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
