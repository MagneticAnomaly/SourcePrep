#!/usr/bin/env python3
"""Generate refined sans-serif Yale-hero 1200x630 OpenGraph cards for SourcePrep.

Refines the original YaleHero screenshot aesthetic for social feeds and mobile
thumbnails: midnight-indigo ``#0B1024`` canvas, ``10px`` ``#1AEBFF`` top accent
bar, asymmetric 2-column Yale grid with large glowing ``prep-logo.png`` +
``SourcePrep`` wordmark on the left, tight ``IBM Plex Sans`` headline on the
right, a full-width cyan hairline rule, and a single crisp ``JetBrains Mono``
summary line aligned below.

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
PREP_LOGO = REPO_ROOT / "prep-logo.png"

CARDS = [
    {
        "output": REPO_ROOT / "websites/apps/marketing/public/images/og-image.png",
        "headline": "Give your AI access to the epistemic context it needs to understand your codebase.",
        "headline_size": "56px",
        "tagline_parts": ["Local MCP Server", "Rust + Tree-sitter", "Apache 2.0"],
    },
    {
        "output": REPO_ROOT / "websites/apps/docs/public/images/og-image.png",
        "headline": "SourcePrep Documentation",
        "headline_size": "68px",
        "tagline_parts": ["Install", "Code Graph", "MCP Setup", "CLI"],
    },
    {
        "output": REPO_ROOT / "websites/apps/support/public/images/og-image.png",
        "headline": "SourcePrep Support",
        "headline_size": "68px",
        "tagline_parts": ["GitHub Discussions", "Bug Reports", "Security"],
    },
    {
        "output": REPO_ROOT / "websites/apps/payments/public/images/og-image.png",
        "headline": "SourcePrep Licensing",
        "headline_size": "68px",
        "tagline_parts": ["Apache-2.0 Core", "Pro Installers", "Teams"],
    },
]


def _render_html(card: dict, logo_data_uri: str) -> str:
    headline = html.escape(card["headline"])
    headline_size = html.escape(card["headline_size"])
    tagline_html = '<span class="dot">&middot;</span>'.join(
        f"<span>{html.escape(part)}</span>" for part in card["tagline_parts"]
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@500;600;700&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet" />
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
      border-top: 10px solid #1AEBFF;
      background:
        radial-gradient(540px 360px at 17% 42%, rgba(26, 235, 255, 0.11), transparent 72%),
        radial-gradient(640px 420px at 78% 18%, rgba(26, 235, 255, 0.06), transparent 70%),
        linear-gradient(180deg, #0B1024 0%, #080D1F 100%);
      padding: 52px 68px 48px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    .yale-grid {{
      display: grid;
      grid-template-columns: 270px 1fr;
      column-gap: 48px;
    }}
    .hero-row {{
      flex: 1;
      align-items: center;
    }}
    .brand-col {{
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 18px;
    }}
    .mark-box {{
      width: 148px;
      height: 148px;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .mark {{
      width: 200px;
      height: 200px;
      object-fit: contain;
      display: block;
      margin-top: 6px;
    }}
    .wordmark {{
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 38px;
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1;
      color: #D6FAFF;
    }}
    .headline-col {{
      display: flex;
      align-items: center;
    }}
    h1 {{
      font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, sans-serif;
      font-size: {headline_size};
      font-weight: 600;
      line-height: 1.07;
      letter-spacing: -0.03em;
      color: #D6FAFF;
    }}
    .rule {{
      width: 100%;
      height: 1px;
      background: rgba(26, 235, 255, 0.45);
      margin: 28px 0 30px;
    }}
    .bottom-row {{
      align-items: center;
    }}
    .tagline {{
      grid-column: 2;
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 23px;
      font-weight: 500;
      line-height: 1.2;
      letter-spacing: -0.01em;
      color: #9FD1DF;
      white-space: nowrap;
      display: flex;
      align-items: center;
      gap: 14px;
    }}
    .dot {{
      color: #1AEBFF;
      font-weight: 700;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="yale-grid hero-row">
      <div class="brand-col">
        <div class="mark-box">
          <img class="mark" src="{logo_data_uri}" alt="" />
        </div>
        <div class="wordmark">SourcePrep</div>
      </div>
      <div class="headline-col">
        <h1>{headline}</h1>
      </div>
    </div>

    <div class="rule"></div>

    <div class="yale-grid bottom-row">
      <div class="tagline">{tagline_html}</div>
    </div>
  </div>
</body>
</html>
"""


def main() -> int:
    logo_b64 = base64.b64encode(PREP_LOGO.read_bytes()).decode("ascii")
    logo_data_uri = f"data:image/png;base64,{logo_b64}"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
        for card in CARDS:
            out_path: Path = card["output"]
            out_path.parent.mkdir(parents=True, exist_ok=True)
            page.set_content(_render_html(card, logo_data_uri), wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            page.screenshot(path=str(out_path))
            print(f"Generated {out_path.relative_to(REPO_ROOT)}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
