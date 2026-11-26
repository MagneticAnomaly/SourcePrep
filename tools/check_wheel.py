#!/usr/bin/env python3
"""Check that a built `prep` wheel carries a dashboard that will load.

A user who installs the wheel runs `prep serve` and opens
http://localhost:8400/ui. That only works if the wheel holds the built
dashboard and the page asks for its files relative to itself. This tool
opens a wheel and reports anything that would break that, plus anything
that has no business in a wheel.

    python tools/check_wheel.py dist/prep-0.1.0-py3-none-any.whl

Exit status is 0 when the wheel is fine and 1 otherwise. Standard library
only, so CI can run it without installing the project.
"""
from __future__ import annotations

import argparse
import posixpath
import re
import sys
import zipfile
from pathlib import Path

BUNDLE = "prep/dashboard/dist/"
INDEX = BUNDLE + "index.html"

# Sources and build trees of the dashboard. The Tauri build directory alone
# is about 2 GB.
STRAY_PREFIXES = ("prep/dashboard/src/", "prep/dashboard/src-tauri/")
STRAY_PARTS = ("/node_modules/",)

DEFAULT_MAX_MB = 60.0

_ATTR = re.compile(r"""\b(?:src|href)\s*=\s*["']([^"']+)["']""")
_NOT_A_FILE = ("http://", "https://", "//", "data:", "mailto:", "#")


def asset_urls(html: str) -> list[str]:
    """The files a page asks its own server for, in document order."""
    return [url for url in _ATTR.findall(html) if not url.startswith(_NOT_A_FILE)]


def check_wheel(path: Path, max_mb: float = DEFAULT_MAX_MB) -> list[str]:
    """Return what is wrong with the wheel at `path`. Empty means fine."""
    problems: list[str] = []
    with zipfile.ZipFile(path) as wheel:
        names = set(wheel.namelist())
        size_mb = sum(info.file_size for info in wheel.infolist()) / 1_000_000

        if INDEX not in names:
            problems.append(
                f"no dashboard bundle: {INDEX} is not in the wheel. "
                "Run `npm run build` in src/prep/dashboard before building."
            )
        else:
            html = wheel.read(INDEX).decode("utf-8")
            for url in asset_urls(html):
                if url.startswith("/"):
                    problems.append(
                        f"{url}: a root-absolute URL cannot load when the daemon serves "
                        "the bundle under /ui. Rebuild the dashboard (vite `base: './'`)."
                    )
                    continue
                target = posixpath.normpath(posixpath.join(BUNDLE, url.split("?")[0]))
                if target not in names:
                    problems.append(f"{url}: the page asks for it but it is missing from the wheel.")

        stray = sorted(
            name
            for name in names
            if name.startswith(STRAY_PREFIXES) or any(part in name for part in STRAY_PARTS)
        )
        if stray:
            problems.append(
                f"{len(stray)} files that do not belong in a wheel, e.g. {stray[0]}. "
                "Only the built bundle of the dashboard is shipped."
            )

        if size_mb > max_mb:
            problems.append(f"the wheel unpacks to {size_mb:.0f} MB; the limit is {max_mb:.0f} MB.")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB)
    args = parser.parse_args(argv)

    problems = check_wheel(args.wheel, max_mb=args.max_mb)
    if problems:
        print(f"{args.wheel.name}: {len(problems)} problem(s)")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    with zipfile.ZipFile(args.wheel) as wheel:
        infos = wheel.infolist()
        bundle = [i for i in infos if i.filename.startswith(BUNDLE)]
    print(
        f"{args.wheel.name}: ok. {len(infos)} files, "
        f"{sum(i.file_size for i in infos) / 1_000_000:.1f} MB unpacked, "
        f"dashboard bundle {len(bundle)} files."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
