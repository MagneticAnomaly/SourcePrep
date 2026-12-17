#!/usr/bin/env python3
"""Generate and verify all SourcePrep favicon and desktop icon assets.

Derives every web favicon, touch icon, manifest icon, Storybook icon, and
Tauri desktop icon deterministically from ``prep-logo.png`` on a dark
``#080E23`` canvas so there are never white corner fringes in dark mode or
washed-out transparent icons in light mode.

Usage:
    python3 scripts/generate_favicons.py          # Generate all target files
    python3 scripts/generate_favicons.py --check  # Verify all targets match
"""
from __future__ import annotations

import argparse
import base64
import json
import shutil
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_LOGO = REPO_ROOT / "prep-logo.png"

BG_RGB = (8, 14, 35)
BG_HEX = "#080E23"

MASTER_SIZE = 1024
BADGE_MARK_FRACTION = 0.80
BLEED_MARK_FRACTION = 0.72
CORNER_RADIUS_RATIO = 0.22

NEXT_APPS: dict[str, tuple[str, str]] = {
    "marketing": ("SourcePrep", "SourcePrep"),
    "docs": ("SourcePrep Docs", "SourcePrep Docs"),
    "payments": ("SourcePrep Payments", "SourcePrep Payments"),
    "support": ("SourcePrep Support", "SourcePrep Support"),
}

TAURI_WINDOWS_TILES: dict[str, int] = {
    "Square30x30Logo.png": 30,
    "Square44x44Logo.png": 44,
    "Square71x71Logo.png": 71,
    "Square89x89Logo.png": 89,
    "Square107x107Logo.png": 107,
    "Square142x142Logo.png": 142,
    "Square150x150Logo.png": 150,
    "Square284x284Logo.png": 284,
    "Square310x310Logo.png": 310,
    "StoreLogo.png": 50,
}

ICONSET_SPECS: list[tuple[str, int]] = [
    ("icon_16x16.png", 16),
    ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32),
    ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128),
    ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256),
    ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512),
    ("icon_512x512@2x.png", 1024),
]


def _compose_master(src: Image.Image, mark_fraction: float, canvas_size: int = MASTER_SIZE) -> Image.Image:
    """Crop the source mark to its visible bounds and center it over ``BG_RGB``."""
    rgba = src.convert("RGBA")
    alpha = rgba.getchannel("A")
    bbox = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()
    if bbox is None:
        raise ValueError("Source logo has no visible pixels")

    cropped = rgba.crop(bbox)
    cw, ch = cropped.size
    target_max = round(canvas_size * mark_fraction)
    scale = target_max / max(cw, ch)
    new_w = max(1, round(cw * scale))
    new_h = max(1, round(ch * scale))
    resized = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (canvas_size, canvas_size), (*BG_RGB, 255))
    layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    offset = ((canvas_size - new_w) // 2, (canvas_size - new_h) // 2)
    layer.paste(resized, offset)
    return Image.alpha_composite(canvas, layer).convert("RGB")


def render_rounded_rgba(master_rgb: Image.Image, size: int) -> Image.Image:
    """Downscale an opaque RGB master and apply a 4x supersampled rounded mask.

    Because the underlying RGB pixels retain ``BG_RGB`` even where alpha reaches 0,
    no light border or grey halo appears when browsers composite or downscale on
    dark tabs.
    """
    resized = master_rgb.resize((size, size), Image.Resampling.LANCZOS)
    scale = 4
    ms = size * scale
    radius = max(2, round(CORNER_RADIUS_RATIO * ms))
    mask_hi = Image.new("L", (ms, ms), 0)
    draw = ImageDraw.Draw(mask_hi)
    draw.rounded_rectangle((0, 0, ms - 1, ms - 1), radius=radius, fill=255)
    mask = mask_hi.resize((size, size), Image.Resampling.BOX)
    out = resized.convert("RGBA")
    out.putalpha(mask)
    return out


def render_opaque_rgb(master_rgb: Image.Image, size: int) -> Image.Image:
    """Downscale an opaque RGB master with no alpha channel."""
    return master_rgb.resize((size, size), Image.Resampling.LANCZOS).convert("RGB")


def _png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _ico_bytes(master_rgb: Image.Image, sizes: list[int]) -> bytes:
    ordered = sorted(sizes)
    frames = [render_rounded_rgba(master_rgb, s) for s in ordered]
    buf = BytesIO()
    frames[-1].save(
        buf,
        format="ICO",
        append_images=frames[:-1],
        sizes=[(s, s) for s in ordered],
    )
    data = buf.getvalue()
    with Image.open(BytesIO(data)) as check:
        found = set(check.info.get("sizes", ()))
        expected = {(s, s) for s in ordered}
        if found != expected:
            raise RuntimeError(f"ICO sizes mismatch: expected {expected}, got {found}")
    return data


def _svg_bytes(master_rgb: Image.Image) -> bytes:
    png_b64 = base64.b64encode(_png_bytes(render_rounded_rgba(master_rgb, 128))).decode("ascii")
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">\n'
        f'  <image width="128" height="128" href="data:image/png;base64,{png_b64}" />\n'
        "</svg>\n"
    )
    return svg.encode("utf-8")


def _manifest_bytes(name: str, short_name: str) -> bytes:
    payload = {
        "name": name,
        "short_name": short_name,
        "icons": [
            {
                "src": "/android-chrome-192x192.png",
                "sizes": "192x192",
                "type": "image/png",
            },
            {
                "src": "/android-chrome-512x512.png",
                "sizes": "512x512",
                "type": "image/png",
            },
        ],
        "theme_color": BG_HEX,
        "background_color": BG_HEX,
        "display": "standalone",
    }
    return (json.dumps(payload, indent=2) + "\n").encode("utf-8")


def build_target_map() -> dict[Path, bytes]:
    """Build the complete map of ``repo-relative Path -> expected file bytes``."""
    if not SOURCE_LOGO.exists():
        raise FileNotFoundError(f"Missing source logo: {SOURCE_LOGO}")

    with Image.open(SOURCE_LOGO) as src:
        badge_master = _compose_master(src, BADGE_MARK_FRACTION)
        bleed_master = _compose_master(src, BLEED_MARK_FRACTION)

    web_ico = _ico_bytes(badge_master, [16, 32, 48])
    png_16 = _png_bytes(render_rounded_rgba(badge_master, 16))
    png_32 = _png_bytes(render_rounded_rgba(badge_master, 32))
    apple_180 = _png_bytes(render_opaque_rgb(bleed_master, 180))
    chrome_192 = _png_bytes(render_opaque_rgb(bleed_master, 192))
    chrome_512 = _png_bytes(render_opaque_rgb(bleed_master, 512))
    favicon_svg = _svg_bytes(badge_master)

    targets: dict[Path, bytes] = {}

    # 1. Canonical reference set
    canonical_dir = REPO_ROOT / "public" / "images" / "favicons"
    targets[canonical_dir / "favicon.ico"] = web_ico
    targets[canonical_dir / "favicon-16x16.png"] = png_16
    targets[canonical_dir / "favicon-32x32.png"] = png_32
    targets[canonical_dir / "apple-touch-icon.png"] = apple_180
    targets[canonical_dir / "android-chrome-192x192.png"] = chrome_192
    targets[canonical_dir / "android-chrome-512x512.png"] = chrome_512
    targets[canonical_dir / "favicon.svg"] = favicon_svg

    # 2. Next.js apps (marketing, docs, payments, support)
    for app, (name, short_name) in NEXT_APPS.items():
        pub = REPO_ROOT / "websites" / "apps" / app / "public"
        targets[pub / "favicon.ico"] = web_ico
        targets[pub / "favicon-16x16.png"] = png_16
        targets[pub / "favicon-32x32.png"] = png_32
        targets[pub / "apple-touch-icon.png"] = apple_180
        targets[pub / "android-chrome-192x192.png"] = chrome_192
        targets[pub / "android-chrome-512x512.png"] = chrome_512
        targets[pub / "site.webmanifest"] = _manifest_bytes(name, short_name)

    # 3. Contextmax static page
    ctx_assets = REPO_ROOT / "websites" / "contextmax" / "assets"
    targets[ctx_assets / "favicon.ico"] = web_ico
    targets[ctx_assets / "favicon-16x16.png"] = png_16
    targets[ctx_assets / "favicon-32x32.png"] = png_32
    targets[ctx_assets / "apple-touch-icon.png"] = apple_180

    # 4. Dashboard web UI
    dash_pub = REPO_ROOT / "src" / "prep" / "dashboard" / "public"
    targets[dash_pub / "favicon.ico"] = web_ico
    targets[dash_pub / "favicon-16x16.png"] = png_16
    targets[dash_pub / "favicon-32x32.png"] = png_32
    targets[dash_pub / "apple-touch-icon.png"] = apple_180

    # 5. Storybook
    sb_static = REPO_ROOT / "packages" / "ui" / ".storybook" / "static"
    targets[sb_static / "favicon.svg"] = favicon_svg
    targets[sb_static / "favicon.ico"] = web_ico
    targets[sb_static / "favicon-16x16.png"] = png_16
    targets[sb_static / "favicon-32x32.png"] = png_32
    targets[sb_static / "apple-touch-icon.png"] = apple_180

    # 6. Tauri desktop icons
    tauri_icons = REPO_ROOT / "src" / "prep" / "dashboard" / "src-tauri" / "icons"
    targets[tauri_icons / "icon.png"] = _png_bytes(render_rounded_rgba(badge_master, 1024))
    targets[tauri_icons / "128x128@2x.png"] = _png_bytes(render_rounded_rgba(badge_master, 256))
    targets[tauri_icons / "128x128.png"] = _png_bytes(render_rounded_rgba(badge_master, 128))
    targets[tauri_icons / "32x32.png"] = png_32
    targets[tauri_icons / "icon.ico"] = _ico_bytes(badge_master, [16, 24, 32, 48, 64, 256])

    for filename, tile_size in TAURI_WINDOWS_TILES.items():
        targets[tauri_icons / filename] = _png_bytes(render_opaque_rgb(bleed_master, tile_size))

    return targets


def _write_icns(badge_master: Image.Image, target: Path) -> bool:
    iconutil = shutil.which("iconutil")
    if not iconutil:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prep-iconset-") as tmpdir:
        iconset_dir = Path(tmpdir) / "icon.iconset"
        iconset_dir.mkdir()
        for fname, size in ICONSET_SPECS:
            (iconset_dir / fname).write_bytes(_png_bytes(render_rounded_rgba(badge_master, size)))
        subprocess.run(
            [iconutil, "-c", "icns", "-o", str(target), str(iconset_dir)],
            check=True,
        )
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="Verify existing assets match generated bytes")
    args = parser.parse_args(argv)

    targets = build_target_map()
    icns_path = REPO_ROOT / "src" / "prep" / "dashboard" / "src-tauri" / "icons" / "icon.icns"

    if args.check:
        mismatches: list[str] = []
        for path, expected in sorted(targets.items()):
            rel = path.relative_to(REPO_ROOT)
            if not path.exists():
                mismatches.append(f"MISSING: {rel}")
                continue
            actual = path.read_bytes()
            if actual != expected:
                mismatches.append(f"DRIFT: {rel} (actual={len(actual)}B, expected={len(expected)}B)")

        if not icns_path.exists():
            mismatches.append(f"MISSING: {icns_path.relative_to(REPO_ROOT)}")
        else:
            icns_bytes = icns_path.read_bytes()
            if len(icns_bytes) < 1024 or icns_bytes[:4] != b"icns":
                mismatches.append(f"INVALID ICNS: {icns_path.relative_to(REPO_ROOT)}")

        if mismatches:
            print(f"Favicon check failed ({len(mismatches)} issue(s)):", file=sys.stderr)
            for item in mismatches:
                print(f"  - {item}", file=sys.stderr)
            return 1
        print(f"OK: {len(targets)} deterministic favicon/icon targets + icon.icns verified.")
        return 0

    for path, content in sorted(targets.items()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    with Image.open(SOURCE_LOGO) as src:
        badge_master = _compose_master(src, BADGE_MARK_FRACTION)
    wrote_icns = _write_icns(badge_master, icns_path)

    print(
        f"Generated {len(targets)} favicon/icon files"
        + (" and icon.icns" if wrote_icns else " (iconutil not found; skipped icon.icns)")
        + "."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
