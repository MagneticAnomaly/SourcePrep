"""Phase 154 H1: the Rust and Python analyzers emit the same import edges.

The Rust ``prep_engine`` parser builds every project's trace graph, and
the Python ``PythonAnalyzer`` is the reference whose ``ImportFrom``
handling was already right. Nothing compared the two, so the Rust
extractor recorded the last imported name instead of the module and
ignored relative-import dots for months (07_DEFECTS_CRITICAL_HIGH.md, H1).

This test runs the real binding and the real Python analyzer, unmocked,
over one fixture package that covers absolute, relative, dot-only,
aliased, parenthesised, wildcard, function-local and src-layout imports.

It skips when the importable ``prep_engine`` was built before the fix,
detected by parsing one from-import, so a checkout whose venv still
holds an older build stays green until ``maturin develop`` is re-run.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

prep_engine = pytest.importorskip("prep_engine")

from prep.core.trace.analyzers.python_analyzer import PythonAnalyzer  # noqa: E402


def _engine_reads_from_import_modules() -> bool:
    """True when the loaded binding records the module of a from-import.

    Builds before the H1 fix give ``ext:c`` (the last imported name) for
    ``from a.b import c`` even when ``a/b.py`` exists.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "a").mkdir()
        (root / "a" / "b.py").write_text("")
        result = prep_engine.parse_file("probe.py", "from a.b import c\n", "python", str(root))
        targets = {e.target for e in result.edges if e.kind == "imports"}
    return targets == {"file:a/b.py"}


pytestmark = pytest.mark.skipif(
    not _engine_reads_from_import_modules(),
    reason=(
        "the importable prep_engine predates the Phase 154 H1 import-extractor "
        "fix; rebuild it (cd engine && maturin develop --release) to run this test"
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
}


Triple = tuple[str, str, str]


def _write_fixture(root: Path) -> None:
    for rel, content in FIXTURE.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def _rust_imports(root: Path) -> set[Triple]:
    edges: set[Triple] = set()
    for rel, content in FIXTURE.items():
        result = prep_engine.parse_file(rel, content, "python", str(root))
        for e in result.edges:
            if e.kind == "imports":
                edges.add((e.source, e.target, e.import_str or ""))
    return edges


def _python_imports(root: Path) -> set[Triple]:
    edges: set[Triple] = set()
    for rel, content in FIXTURE.items():
        _nodes, analyzer_edges = PythonAnalyzer(rel, content, root).analyze()
        for e in analyzer_edges:
            if e.kind == "imports":
                edges.add((e.source, e.target, str(e.metadata.get("import", ""))))
    return edges


def test_rust_and_python_analyzers_agree_on_imports(tmp_path: Path) -> None:
    _write_fixture(tmp_path)
    rust = _rust_imports(tmp_path)
    python = _python_imports(tmp_path)

    rust_pairs = {(source, target) for source, target, _ in rust}
    python_pairs = {(source, target) for source, target, _ in python}
    assert rust_pairs == python_pairs, (
        f"only Rust: {sorted(rust_pairs - python_pairs)}\n"
        f"only Python: {sorted(python_pairs - rust_pairs)}"
    )
    # Same edges should also name the same module.
    assert rust == python, (
        f"only Rust: {sorted(rust - python)}\nonly Python: {sorted(python - rust)}"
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
    }
    assert expected <= rust_pairs, f"missing: {sorted(expected - rust_pairs)}"

    forbidden_targets = {
        "ext:Path", "ext:List", "ext:Optional", "ext:join", "ext:helper",
        "ext:VALUE", "ext:x", "ext:__future__",
    }
    assert not {t for _, t in rust_pairs} & forbidden_targets
    # An unresolvable relative import cannot name a third-party package.
    assert not any("missing" in t for _, t in rust_pairs)
