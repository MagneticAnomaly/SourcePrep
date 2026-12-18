"""Regression tests for SourcePrep favicons, manifests, and desktop icons."""
from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from prep.server import app

REPO = Path(__file__).resolve().parent.parent

BG_HEX = "#080E23"
BG_RGB = (8, 14, 35)
NEXT_APPS = ("marketing", "docs", "payments", "support")
TAURI_WINDOWS_TILES = (
    "Square30x30Logo.png",
    "Square44x44Logo.png",
    "Square71x71Logo.png",
    "Square89x89Logo.png",
    "Square107x107Logo.png",
    "Square142x142Logo.png",
    "Square150x150Logo.png",
    "Square284x284Logo.png",
    "Square310x310Logo.png",
    "StoreLogo.png",
)


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _decode_png(data: bytes) -> tuple[str, int, int, list[tuple[int, int, int, int]]]:
    """Decode an 8-bit RGB or RGBA PNG into ``(mode, width, height, pixels)``."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "Invalid PNG signature"
    pos = 8
    width = height = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(data):
        length, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, comp, filt, inter = struct.unpack(">IIBBBBB", chunk)
            assert bit_depth == 8 and comp == 0 and filt == 0 and inter == 0
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break

    assert color_type in (2, 6), f"Expected RGB or RGBA PNG, got color_type={color_type}"
    bpp = 3 if color_type == 2 else 4
    mode = "RGB" if color_type == 2 else "RGBA"
    raw = zlib.decompress(bytes(idat))
    stride = width * bpp
    prev = bytearray(stride)
    pixels: list[tuple[int, int, int, int]] = []
    idx = 0
    for _ in range(height):
        ftype = raw[idx]
        idx += 1
        row = bytearray(raw[idx : idx + stride])
        idx += stride
        for i in range(stride):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if ftype == 1:
                row[i] = (row[i] + a) & 0xFF
            elif ftype == 2:
                row[i] = (row[i] + b) & 0xFF
            elif ftype == 3:
                row[i] = (row[i] + ((a + b) >> 1)) & 0xFF
            elif ftype == 4:
                row[i] = (row[i] + _paeth(a, b, c)) & 0xFF
            elif ftype != 0:
                raise AssertionError(f"Unsupported PNG filter {ftype}")
        prev = row
        for x in range(0, stride, bpp):
            if bpp == 3:
                pixels.append((row[x], row[x + 1], row[x + 2], 255))
            else:
                pixels.append((row[x], row[x + 1], row[x + 2], row[x + 3]))
    return mode, width, height, pixels


def _decode_ico(data: bytes) -> dict[tuple[int, int], tuple[str, int, int, list[tuple[int, int, int, int]]]]:
    reserved, ico_type, count = struct.unpack("<HHH", data[:6])
    assert reserved == 0 and ico_type == 1 and count > 0
    frames = {}
    for i in range(count):
        entry = data[6 + i * 16 : 6 + (i + 1) * 16]
        bw, bh, _, _, _, _, size_bytes, offset = struct.unpack("<BBBBHHII", entry)
        w = 256 if bw == 0 else bw
        h = 256 if bh == 0 else bh
        frames[(w, h)] = _decode_png(data[offset : offset + size_bytes])
    return frames


def _assert_no_light_edge_halo(
    pixels: list[tuple[int, int, int, int]], width: int, label: str
) -> None:
    """Transparent and semi-transparent pixels must stay dark-matted (no white border)."""
    for idx, (r, g, b, a) in enumerate(pixels):
        if a < 255:
            x, y = idx % width, idx // width
            assert max(r, g, b) <= 45, (
                f"{label} pixel ({x},{y}) has light fringe rgba=({r},{g},{b},{a})"
            )


def _assert_rounded_badge_pixels(
    width: int, height: int, pixels: list[tuple[int, int, int, int]], label: str
) -> None:
    for cx, cy in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
        assert pixels[cy * width + cx][3] == 0, f"{label} corner ({cx},{cy}) should be transparent"
    assert pixels[1 * width + (width // 2)][3] >= 200, f"{label} top edge should be opaque badge"
    assert pixels[(height // 2) * width + 1][3] >= 200, f"{label} left edge should be opaque badge"
    _assert_no_light_edge_halo(pixels, width, label)


def _assert_opaque_full_bleed(path: Path) -> None:
    mode, width, height, pixels = _decode_png(path.read_bytes())
    assert mode == "RGB" or all(p[3] == 255 for p in pixels), (
        f"{path} must be 100% opaque (mode={mode})"
    )
    for cx, cy in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
        rgb = pixels[cy * width + cx][:3]
        assert rgb == BG_RGB, f"{path} corner ({cx},{cy})={rgb} != {BG_RGB}"


def _python3_with_pillow() -> str | None:
    """A ``python3`` on PATH that can import Pillow, or None."""
    py3 = shutil.which("python3")
    if not py3:
        return None
    probe = subprocess.run([py3, "-c", "import PIL"], capture_output=True)
    return py3 if probe.returncode == 0 else None


def test_favicon_generator_check_passes():
    try:
        import PIL  # noqa: F401
    except ModuleNotFoundError:
        # Pillow is not a project dependency, and the generator's check compares
        # bytes that depend on the Pillow that wrote them, so it is run only
        # where a Pillow is at hand. The tests below read the committed icons
        # with their own PNG decoder and need none.
        py3 = _python3_with_pillow()
        if py3 is None:
            pytest.skip(
                "scripts/generate_favicons.py needs Pillow, and neither this "
                "interpreter nor python3 on PATH has it"
            )
        res = subprocess.run(
            [py3, str(REPO / "scripts/generate_favicons.py"), "--check"],
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, res.stderr or res.stdout
    else:
        sys.path.insert(0, str(REPO))
        from scripts.generate_favicons import main as generate_main

        assert generate_main(["--check"]) == 0


def test_rounded_favicons_and_icos_have_no_light_border():
    rounded_pngs = [
        REPO / "public/images/favicons/favicon-16x16.png",
        REPO / "public/images/favicons/favicon-32x32.png",
        REPO / "src/prep/dashboard/public/favicon-16x16.png",
        REPO / "src/prep/dashboard/public/favicon-32x32.png",
        REPO / "src/prep/dashboard/src-tauri/icons/32x32.png",
        REPO / "src/prep/dashboard/src-tauri/icons/128x128.png",
        REPO / "src/prep/dashboard/src-tauri/icons/128x128@2x.png",
        REPO / "src/prep/dashboard/src-tauri/icons/icon.png",
        REPO / "websites/contextmax/assets/favicon-16x16.png",
        REPO / "websites/contextmax/assets/favicon-32x32.png",
        REPO / "packages/ui/.storybook/static/favicon-16x16.png",
        REPO / "packages/ui/.storybook/static/favicon-32x32.png",
    ]
    for app_name in NEXT_APPS:
        pub = REPO / "websites/apps" / app_name / "public"
        rounded_pngs.extend([pub / "favicon-16x16.png", pub / "favicon-32x32.png"])

    for png in rounded_pngs:
        assert png.exists(), f"Missing {png}"
        _, w, h, pixels = _decode_png(png.read_bytes())
        _assert_rounded_badge_pixels(w, h, pixels, str(png))

    ico_specs = {
        REPO / "public/images/favicons/favicon.ico": {(16, 16), (32, 32), (48, 48)},
        REPO / "src/prep/dashboard/public/favicon.ico": {(16, 16), (32, 32), (48, 48)},
        REPO / "websites/contextmax/assets/favicon.ico": {(16, 16), (32, 32), (48, 48)},
        REPO / "packages/ui/.storybook/static/favicon.ico": {(16, 16), (32, 32), (48, 48)},
        REPO / "src/prep/dashboard/src-tauri/icons/icon.ico": {
            (16, 16),
            (24, 24),
            (32, 32),
            (48, 48),
            (64, 64),
            (256, 256),
        },
        **{
            REPO / "websites/apps" / app_name / "public/favicon.ico": {(16, 16), (32, 32), (48, 48)}
            for app_name in NEXT_APPS
        },
    }
    for ico_path, expected_sizes in ico_specs.items():
        frames = _decode_ico(ico_path.read_bytes())
        assert set(frames.keys()) == expected_sizes, f"{ico_path} sizes={set(frames)} != {expected_sizes}"
        for sz, (_, w, h, pixels) in frames.items():
            assert pixels[0] != (0, 122, 255, 255), f"{ico_path} still Tauri default"
            _assert_rounded_badge_pixels(w, h, pixels, f"{ico_path}@{sz}")


def test_touch_android_and_windows_tile_icons_are_opaque():
    opaque_paths = [
        REPO / "public/images/favicons/apple-touch-icon.png",
        REPO / "public/images/favicons/android-chrome-192x192.png",
        REPO / "public/images/favicons/android-chrome-512x512.png",
        REPO / "src/prep/dashboard/public/apple-touch-icon.png",
        REPO / "websites/contextmax/assets/apple-touch-icon.png",
        REPO / "packages/ui/.storybook/static/apple-touch-icon.png",
        *(REPO / "src/prep/dashboard/src-tauri/icons" / tile for tile in TAURI_WINDOWS_TILES),
    ]
    for app_name in NEXT_APPS:
        pub = REPO / "websites/apps" / app_name / "public"
        opaque_paths.extend([
            pub / "apple-touch-icon.png",
            pub / "android-chrome-192x192.png",
            pub / "android-chrome-512x512.png",
        ])

    for path in opaque_paths:
        assert path.exists(), f"Missing {path}"
        _assert_opaque_full_bleed(path)


def test_no_stale_next_icons_or_legacy_favicon_dirs():
    assert not (REPO / "public/images/favicon_io").exists()
    assert not (REPO / "public/images/favicon_io-2").exists()
    assert not (REPO / "src/prep/dashboard/public/vite.svg").exists()

    for app_name in NEXT_APPS:
        app_root = REPO / "websites/apps" / app_name
        assert not (app_root / "src/app/icon.png").exists(), f"Remove {app_name}/src/app/icon.png"
        assert not (app_root / "public/icon.png").exists(), f"Remove {app_name}/public/icon.png"
        assert not (app_root / "public/favicon_io").exists(), f"Remove {app_name}/public/favicon_io"


def test_next_manifests_and_layouts_are_consistent():
    for app_name in NEXT_APPS:
        pub = REPO / "websites/apps" / app_name / "public"
        manifest_path = pub / "site.webmanifest"
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert data["name"], f"{manifest_path} missing name"
        assert data["short_name"], f"{manifest_path} missing short_name"
        assert data["theme_color"] == BG_HEX
        assert data["background_color"] == BG_HEX
        for icon in data["icons"]:
            rel = icon["src"].lstrip("/")
            assert (pub / rel).is_file(), f"{manifest_path} references missing {icon['src']}"

        layout = (REPO / "websites/apps" / app_name / "src/app/layout.tsx").read_text(encoding="utf-8")
        assert "manifest: '/site.webmanifest'" in layout
        assert "url: '/favicon.ico'" in layout
        assert "url: '/favicon-32x32.png'" in layout
        assert "url: '/favicon-16x16.png'" in layout
        assert "url: '/apple-touch-icon.png'" in layout
        assert "favicon_io" not in layout


def test_dashboard_storybook_and_contextmax_html():
    dash_html = (REPO / "src/prep/dashboard/index.html").read_text(encoding="utf-8")
    assert 'href="/favicon.ico"' in dash_html
    assert 'href="/favicon-32x32.png"' in dash_html
    assert 'href="/favicon-16x16.png"' in dash_html
    assert 'href="/apple-touch-icon.png"' in dash_html
    assert not re.search(r'<link[^>]+rel=["\']icon["\'][^>]+prep-logo\.png', dash_html)

    sb_svg = (REPO / "packages/ui/.storybook/static/favicon.svg").read_text(encoding="utf-8")
    assert "#FF4785" not in sb_svg.upper()
    assert "data:image/png;base64," in sb_svg

    ctx_html = (REPO / "websites/contextmax/index.html").read_text(encoding="utf-8")
    assert 'href="./assets/favicon-16x16.png"' in ctx_html
    assert 'content="#080E23"' in ctx_html


def test_daemon_root_favicon_route():
    client = TestClient(app)
    resp = client.get("/favicon.ico")
    assert resp.status_code == 200
    assert len(resp.content) > 0
