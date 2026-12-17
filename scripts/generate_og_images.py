#!/usr/bin/env python3
"""Generate minimal, mobile-legible 1200x630 OpenGraph cards for SourcePrep.

Uses Playwright Chromium to render the ``direction-m`` + ``YaleHero`` aesthetic:
``#0B1024`` midnight-indigo canvas, ``10px`` ``#1AEBFF`` top accent rule, large
``prep-logo.png`` mark, ``SourcePrep`` monospace wordmark, a Yale hairline
divider, and a single crisp line below it so every card stays readable down to
mobile social feed thumbnails (~340px wide).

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
        "subtitle": "Structural codebase context over MCP.",
        "subtitle_color": "#B8D9E6",
        "subtitle_size": "42px",
    },
    {
        "output": REPO_ROOT / "websites/apps/docs/public/images/og-image.png",
        "subtitle": "Documentation",
        "subtitle_color": "#1AEBFF",
        "subtitle_size": "48px",
    },
    {
        "output": REPO_ROOT / "websites/apps/support/public/images/og-image.png",
        "subtitle": "Support",
        "subtitle_color": "#1AEBFF",
        "subtitle_size": "48px",
    },
    {
        "output": REPO_ROOT / "websites/apps/payments/public/images/og-image.png",
        "subtitle": "Licensing",
        "subtitle_color": "#1AEBFF",
        "subtitle_size": "48px",
    },
]


def _render_html(card: dict, logo_data_uri: str) -> str:
    subtitle = html.escape(card["subtitle"])
    subtitle_color = html.escape(card["subtitle_color"])
    subtitle_size = html.escape(card["subtitle_size"])

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Serif:wght@500&family=JetBrains+Mono:wght@700&display=swap" rel="stylesheet" />
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 1200px;
      height: 630px;
      overflow: hidden;
      background: #0B1024;
      color: #D6FAFF;
      -webkit-font-smoothing: antialiased;
    }}
    .card {{
      width: 1200px;
      height: 630px;
      border-top: 10px solid #1AEBFF;
      background:
        radial-gradient(560px 360px at 30% 42%, rgba(26, 235, 255, 0.10), transparent 70%),
        radial-gradient(480px 320px at 72% 45%, rgba(168, 85, 247, 0.08), transparent 70%),
        linear-gradient(180deg, #0B1024 0%, #080D1F 100%);
      padding: 0 96px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
    }}
    .stack {{
      width: 100%;
      max-width: 920px;
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
    }}
    .lockup {{
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 32px;
    }}
    .mark-box {{
      width: 184px;
      height: 184px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .mark {{
      width: 244px;
      height: 244px;
      object-fit: contain;
      display: block;
      margin-top: 8px;
    }}
    .wordmark {{
      font-family: 'JetBrains Mono', Menlo, monospace;
      font-size: 96px;
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1;
      color: #D6FAFF;
    }}
    .rule {{
      width: 100%;
      height: 1px;
      background: rgba(26, 235, 255, 0.35);
      margin: 44px 0 36px;
    }}
    .subtitle {{
      font-family: 'IBM Plex Serif', Georgia, serif;
      font-size: {subtitle_size};
      font-weight: 500;
      line-height: 1.2;
      letter-spacing: -0.015em;
      color: {subtitle_color};
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="stack">
      <div class="lockup">
        <div class="mark-box">
          <img class="mark" src="{logo_data_uri}" alt="" />
        </div>
        <div class="wordmark">SourcePrep</div>
      </div>
      <div class="rule"></div>
      <div class="subtitle">{subtitle}</div>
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
