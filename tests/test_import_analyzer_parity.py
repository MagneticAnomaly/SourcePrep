"""Phase 154 H1: the Rust and Python analyzers emit the same import edges.

The Rust ``prep_engine`` parser builds every project's trace graph, and
the Python ``PythonAnalyzer`` is the reference whose ``ImportFrom``
handling was already right. Nothing compared the two, so the Rust
extractor recorded the last imported name instead of the module and
ignored relative-import dots for months (07_DEFECTS_CRITICAL_HIGH.md, H1).

This test runs the real binding and the real Python analyzer, unmocked,
over one fixture package that covers absolute, relative, dot-only,
aliased, parenthesised, wildcard, function-local, src-layout,
nested-root, script-directory and case-mismatched imports.

It skips when the importable ``prep_engine`` reports a ``PARSER_VERSION``
older than the one this test was written against (or none, which means a
build from before the stamp existed), so a checkout whose venv still
holds an older build stays green until ``maturin develop`` is re-run. A
current build that regresses fails instead of skipping.
"""
from __future__ import annotations

from pathlib import Path

import pytest

prep_engine = pytest.importorskip("prep_engine")

from prep.core.trace.analyzers.python_analyzer import PythonAnalyzer  # noqa: E402

# The prep_parser::PARSER_VERSION whose import resolution this module pins.
REQUIRED_PARSER_VERSION = 1

pytestmark = pytest.mark.skipif(
    getattr(prep_engine, "PARSER_VERSION", 0) < REQUIRED_PARSER_VERSION,
    reason=(
        f"the importable prep_engine reports PARSER_VERSION "
        f"{getattr(prep_engine, 'PARSER_VERSION', None)}, older than "
        f"{REQUIRED_PARSER_VERSION}; rebuild it (cd engine && maturin develop "
        "--release) to run this test"
    ),
)


FIXTURE: dict[str, str] = {
    "pkg/__init__.py": "from . import x\n",
    "pkg/x.py": "VALUE = 1\n",
    "pkg/core.py": "def helper():\n    return 1\n",
    "pkg/m.py": (
        "from __future__ import annotations\n"
        "from .x import VALUE\n"
        "from . import x, core\n"
        "from . import not_a_module\n"
        "from .core import helper as h\n"
        "from .missing import gone\n"
    ),
    "pkg/sub/__init__.py": "",
    "pkg/sub/deep.py": "from ..core import helper\nfrom .. import x\n",
    "app.py": (
        "import pkg.x as px\n"
        "import os.path\n"
        "from pkg import (\n"
        "    x as xx,\n"
        "    core,\n"
        ")\n"
        "from pkg.core import helper\n"
        "from os.path import join\n"
        "from pathlib import Path\n"
        "from typing import List, Optional\n"
        "from pkg import *\n"
        "\n"
        "def late():\n"
        "    from pkg.sub import deep\n"
        "    return deep\n"
    ),
    "src/srclib/__init__.py": "",
    "src/srclib/util.py": "def f():\n    return 1\n",
    "src/srclib/consumer.py": (
        "from srclib.util import f\n"
        "from srclib import util\n"
        "import srclib.util\n"
        "from . import util as u\n"
    ),
    "uses_src.py": "from srclib.util import f\n",
    # The submodule file is config.py, so `Config` is an attribute of the
    # package however the filesystem compares case.
    "casepkg/__init__.py": "",
    "casepkg/config.py": "",
    "casepkg/sub.py": "from . import Config\n",
    "case_user.py": "from casepkg import Config\n",
    # A package rooted below the repository root imports itself by name.
    "backend/app/__init__.py": "",
    "backend/app/models.py": "",
    "backend/app/api.py": (
        "from app.models import User\nimport app.models\nfrom app import models\n"
    ),
    # A script directory (no __init__.py) is on sys.path for its scripts.
    "scripts/helper.py": "",
    "scripts/main.py": "import helper\nfrom helper import x\n",
    # Four dots from pkg/sub/ climb above the repository root.
    "pkg/sub/climb.py": "from .... import x\n",
    "dup.py": "from os import path; from os import sep\n",
    "cont.py": "import os.\\\n    path\n",
}


Triple = tuple[str, str, str]


def _write_fixture(root: Path) -> None:
    for rel, content in FIXTURE.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def _rust_imports(root: Path) -> list[Triple]:
    edges: list[Triple] = []
    for rel, content in FIXTURE.items():
        result = prep_engine.parse_file(rel, content, "python", str(root))
        for e in result.edges:
            if e.kind == "imports":
                edges.append((e.source, e.target, e.import_str or ""))
    return sorted(edges)


def _python_imports(root: Path) -> list[Triple]:
    edges: list[Triple] = []
    for rel, content in FIXTURE.items():
        _nodes, analyzer_edges = PythonAnalyzer(rel, content, root).analyze()
        for e in analyzer_edges:
            if e.kind == "imports":
                edges.append((e.source, e.target, str(e.metadata.get("import", ""))))
    return sorted(edges)


def test_rust_and_python_analyzers_agree_on_imports(tmp_path: Path) -> None:
    _write_fixture(tmp_path)
    # Lists, not sets: a duplicate edge in one analyzer is a disagreement.
    rust = _rust_imports(tmp_path)
    python = _python_imports(tmp_path)

    rust_pairs = {(source, target) for source, target, _ in rust}
    python_pairs = {(source, target) for source, target, _ in python}
    assert rust_pairs == python_pairs, (
        f"only Rust: {sorted(rust_pairs - python_pairs)}\n"
        f"only Python: {sorted(python_pairs - rust_pairs)}"
    )
    # Same edges should also name the same module, the same number of times.
    assert rust == python, (
        f"only Rust: {sorted(set(rust) - set(python))}\n"
        f"only Python: {sorted(set(python) - set(rust))}\n"
        f"Rust: {rust}\nPython: {python}"
    )

    # Both analyzers could agree by being wrong in the same way; pin the
    # edges each import form must produce.
    expected = {
        ("file:pkg/__init__.py", "file:pkg/x.py"),          # dot-only submodule
        ("file:pkg/m.py", "file:pkg/x.py"),                 # single dot
        ("file:pkg/m.py", "file:pkg/core.py"),              # dot-only, two names
        ("file:pkg/m.py", "file:pkg/__init__.py"),          # dot-only attribute
        ("file:pkg/sub/deep.py", "file:pkg/core.py"),       # two dots
        ("file:pkg/sub/deep.py", "file:pkg/x.py"),          # two dots, dot-only
        ("file:app.py", "file:pkg/x.py"),                   # aliased, parenthesised
        ("file:app.py", "file:pkg/core.py"),                # parenthesised submodule
        ("file:app.py", "file:pkg/__init__.py"),            # wildcard
        ("file:app.py", "file:pkg/sub/deep.py"),            # function-local
        ("file:app.py", "ext:os.path"),
        ("file:app.py", "ext:pathlib"),
        ("file:app.py", "ext:typing"),
        ("file:uses_src.py", "file:src/srclib/util.py"),    # src layout
        ("file:src/srclib/consumer.py", "file:src/srclib/util.py"),
        ("file:case_user.py", "file:casepkg/__init__.py"),  # case mismatch
        ("file:casepkg/sub.py", "file:casepkg/__init__.py"),
        ("file:backend/app/api.py", "file:backend/app/models.py"),  # nested root
        ("file:scripts/main.py", "file:scripts/helper.py"),  # script directory
        ("file:dup.py", "ext:os"),
        ("file:cont.py", "ext:os.path"),                    # line continuation
    }
    assert expected <= rust_pairs, f"missing: {sorted(expected - rust_pairs)}"

    forbidden_targets = {
        "ext:Path", "ext:List", "ext:Optional", "ext:join", "ext:helper",
        "ext:VALUE", "ext:x", "ext:__future__", "file:casepkg/Config.py",
        "ext:app", "ext:app.models",
    }
    assert not {t for _, t in rust_pairs} & forbidden_targets
    # An unresolvable relative import cannot name a third-party package.
    assert not any("missing" in t for _, t in rust_pairs)
    # Neither can one that climbs above the repository root.
    assert not any(s == "file:pkg/sub/climb.py" for s, _ in rust_pairs)
    # Each statement on dup.py's one line imports `os`: one dependency.
    assert [t for s, t, _ in rust if s == "file:dup.py"] == ["ext:os"]
