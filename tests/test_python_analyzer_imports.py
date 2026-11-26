"""Phase 154 H1: the Python analyzer resolves imports the way Python does.

These are the Python-side twins of the import-resolution tests in
``engine/crates/prep-parser/src/python.rs``. They need no ``prep_engine``
build, so they run wherever the suite runs;
``tests/test_import_analyzer_parity.py`` then holds the two analyzers to
the same edges.
"""
from __future__ import annotations

from pathlib import Path

from prep.core.trace.analyzers.python_analyzer import PythonAnalyzer


def _import_targets(root: Path, files: list[str], importer: str, code: str) -> list[str]:
    for rel in [*files, importer]:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    (root / importer).write_text(code)
    _nodes, edges = PythonAnalyzer(importer, code, root).analyze()
    return sorted(e.target for e in edges if e.kind == "imports")


def test_absolute_from_import_matches_submodule_case_exactly(tmp_path: Path) -> None:
    # Python binds `Config` to an attribute of pkg/__init__.py when the
    # submodule file is config.py; on APFS and NTFS `pkg/Config.py` still
    # answers is_file().
    targets = _import_targets(
        tmp_path, ["pkg/__init__.py", "pkg/config.py"], "main.py", "from pkg import Config\n"
    )
    assert targets == ["file:pkg/__init__.py"]


def test_relative_from_import_matches_submodule_case_exactly(tmp_path: Path) -> None:
    targets = _import_targets(
        tmp_path, ["pkg/__init__.py", "pkg/config.py"], "pkg/sub.py", "from . import Config\n"
    )
    assert targets == ["file:pkg/__init__.py"]


def test_module_directory_case_is_matched_exactly(tmp_path: Path) -> None:
    targets = _import_targets(
        tmp_path, ["models/__init__.py", "models/user.py"], "main.py", "import Models.user\n"
    )
    assert targets == ["ext:Models.user"]


def test_nested_package_imports_resolve_from_its_root(tmp_path: Path) -> None:
    targets = _import_targets(
        tmp_path,
        ["backend/app/__init__.py", "backend/app/models.py"],
        "backend/app/api.py",
        "from app.models import User\nimport app.models\nfrom app import models\n",
    )
    assert targets == ["file:backend/app/models.py"] * 3


def test_script_directory_is_an_import_root(tmp_path: Path) -> None:
    targets = _import_targets(
        tmp_path, ["scripts/helper.py"], "scripts/main.py", "import helper\nfrom helper import x\n"
    )
    assert targets == ["file:scripts/helper.py"] * 2


def test_relative_import_beyond_the_repository_root_has_no_edge(tmp_path: Path) -> None:
    targets = _import_targets(tmp_path, ["x.py"], "pkg/m.py", "from ... import x\n")
    assert targets == []


def test_one_module_imported_twice_on_a_line_is_one_edge(tmp_path: Path) -> None:
    targets = _import_targets(tmp_path, [], "m.py", "from os import path; from os import sep\n")
    assert targets == ["ext:os"]
