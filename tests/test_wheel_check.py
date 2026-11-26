"""The Python wheel must carry a working dashboard and nothing it does not need.

``pip install`` is how a user gets SourcePrep without compiling anything, so
the wheel has to hold the built dashboard bundle. ``tools/check_wheel.py``
inspects a built wheel, and ``hatch_build.py`` refuses to build one from a
checkout whose bundle is missing or stale. Both are tested here against small
synthetic inputs; the real wheel is checked by ``scripts/build_wheel.sh``.
"""
from __future__ import annotations

import tomllib
import zipfile
from pathlib import Path

import pytest

import hatch_build
from tools.check_wheel import asset_urls, check_wheel

REPO = Path(__file__).resolve().parent.parent

GOOD_INDEX = """<!DOCTYPE html>
<html><head>
<link rel="icon" href="./prep-logo.png" />
<link rel="stylesheet" href="./assets/index-1.css">
</head><body><div id="root"></div>
<script type="module" src="./assets/index-1.js"></script>
</body></html>
"""
ROOTED_INDEX = GOOD_INDEX.replace("./assets/", "/assets/")

DIST = "prep/dashboard/dist/"
GOOD_FILES = {
    "prep/__init__.py": "",
    DIST + "index.html": GOOD_INDEX,
    DIST + "assets/index-1.js": "console.log(1)",
    DIST + "assets/index-1.css": "body{}",
    DIST + "prep-logo.png": "png",
}


def _wheel(tmp_path: Path, files: dict[str, str]) -> Path:
    path = tmp_path / "prep-0.0.0-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as z:
        for name, body in files.items():
            z.writestr(name, body)
    return path


# ── asset_urls ───────────────────────────────────────────────────────


def test_asset_urls_lists_local_references_only():
    html = GOOD_INDEX + '<a href="https://sourceprep.io">site</a><a href="#top">top</a>'
    assert asset_urls(html) == [
        "./prep-logo.png",
        "./assets/index-1.css",
        "./assets/index-1.js",
    ]


# ── check_wheel ──────────────────────────────────────────────────────


def test_a_wheel_with_a_loadable_bundle_passes(tmp_path):
    assert check_wheel(_wheel(tmp_path, GOOD_FILES)) == []


def test_a_wheel_without_the_bundle_fails(tmp_path):
    files = {k: v for k, v in GOOD_FILES.items() if not k.startswith(DIST)}
    problems = check_wheel(_wheel(tmp_path, files))
    assert any("no dashboard bundle" in p for p in problems), problems


def test_a_bundle_that_asks_for_root_paths_fails(tmp_path):
    files = {**GOOD_FILES, DIST + "index.html": ROOTED_INDEX}
    problems = check_wheel(_wheel(tmp_path, files))
    assert any("/assets/index-1.js" in p and "/ui" in p for p in problems), problems


def test_a_bundle_that_asks_for_a_file_the_wheel_lacks_fails(tmp_path):
    files = {k: v for k, v in GOOD_FILES.items() if not k.endswith("index-1.css")}
    problems = check_wheel(_wheel(tmp_path, files))
    assert any("index-1.css" in p and "missing" in p for p in problems), problems


@pytest.mark.parametrize(
    "stray",
    [
        "prep/dashboard/src/App.tsx",
        "prep/dashboard/src-tauri/target/release/app",
        "prep/dashboard/node_modules/react/index.js",
    ],
)
def test_dashboard_sources_and_build_trees_are_rejected(tmp_path, stray):
    problems = check_wheel(_wheel(tmp_path, {**GOOD_FILES, stray: "x"}))
    assert any("do not belong" in p for p in problems), problems


def test_an_oversized_wheel_fails(tmp_path):
    files = {**GOOD_FILES, "prep/blob.bin": "x" * 2_000_000}
    problems = check_wheel(_wheel(tmp_path, files), max_mb=1)
    assert any("MB" in p for p in problems), problems


# ── the build hook's check ───────────────────────────────────────────


def _bundle(root: Path, index: str | None) -> Path:
    dist = root / "src" / "prep" / "dashboard" / "dist"
    dist.mkdir(parents=True)
    if index is not None:
        (dist / "index.html").write_text(index, encoding="utf-8")
    return root


def test_the_hook_accepts_a_fresh_bundle(tmp_path):
    assert hatch_build.bundle_problem(_bundle(tmp_path, GOOD_INDEX)) is None


def test_the_hook_refuses_a_checkout_with_no_bundle(tmp_path):
    problem = hatch_build.bundle_problem(_bundle(tmp_path, None))
    assert problem is not None and "npm run build" in problem


def test_the_hook_refuses_a_stale_bundle_built_for_the_root(tmp_path):
    problem = hatch_build.bundle_problem(_bundle(tmp_path, ROOTED_INDEX))
    assert problem is not None and "/assets/index-1.css" in problem


# ── packaging config ─────────────────────────────────────────────────


@pytest.fixture(scope="module")
def pyproject() -> dict:
    return tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_wheel_target_ships_the_git_ignored_bundle(pyproject):
    wheel = pyproject["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert "src/prep/dashboard/dist/**" in wheel["artifacts"]
    assert "custom" in wheel["hooks"]


def test_the_engine_is_installable_by_name(pyproject):
    """`pip install "prep[engine]"` pulls the Rust engine the daemon needs."""
    extras = pyproject["project"]["optional-dependencies"]
    assert any(req.startswith("prep-engine") for req in extras["engine"])
