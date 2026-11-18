"""
Python AST-based analyzer for extracting symbols and imports.
"""
from __future__ import annotations

import ast
import os
from pathlib import Path
from typing import Any, List, Optional, Tuple

from prep.core.ids import (
    stable_edge_id,
    stable_external_module_id,
    stable_file_node_id,
    stable_symbol_node_id,
)
from ..models import TraceNode, TraceEdge

# Package roots, relative to the repository root, that absolute imports
# resolve from after the importer's own root (see _importer_root): "" for
# flat layouts, "src" for the src layout. Must equal PYTHON_SOURCE_ROOTS in
# engine/crates/prep-parser/src/python.rs, because
# tests/test_import_analyzer_parity.py holds the two analyzers to the same
# import edges.
PYTHON_SOURCE_ROOTS = ("", "src")


def _rel_join(*parts: str) -> str:
    """Join repo-relative parts with "/", skipping empty and "." parts.

    A file at the repository root has an empty package directory; skipping
    it keeps candidates such as ``x.py`` instead of ``/x.py`` or ``./x.py``.
    """
    return "/".join(p for p in parts if p and p != ".")


class PythonAnalyzer:
    """
    Python AST-based analyzer for extracting symbols and imports.
    """

    def __init__(self, file_path: str, source: str, repo_root: Path):
        self.file_path = file_path
        self.source = source
        self.repo_root = repo_root
        self.nodes: List[TraceNode] = []
        self.edges: List[TraceEdge] = []
        self._file_node_id = stable_file_node_id(file_path)
        # Entry names per directory read for exact-case checks, and the ids
        # of the import edges emitted so far.
        self._listings: dict[Path, frozenset[str] | None] = {}
        self._emitted: set[str] = set()
        self._roots: list[str] = []
        for root in (self._importer_root(), *PYTHON_SOURCE_ROOTS):
            if root not in self._roots:
                self._roots.append(root)

    def analyze(self) -> Tuple[List[TraceNode], List[TraceEdge]]:
        try:
            tree = ast.parse(self.source, filename=self.file_path)
        except SyntaxError as e:
            raise ValueError(f"Syntax error: {e}")

        self._extract_symbols(tree)
        self._extract_imports(tree)

        return self.nodes, self.edges

    def _extract_symbols(self, tree: ast.Module) -> None:
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.FunctionDef):
                self._add_function(node, is_async=False, parent_qualname=None)
            elif isinstance(node, ast.AsyncFunctionDef):
                self._add_function(node, is_async=True, parent_qualname=None)
            elif isinstance(node, ast.ClassDef):
                self._add_class(node)

    def _add_function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool, parent_qualname: Optional[str]
    ) -> None:
        name = node.name
        qualname = f"{parent_qualname}.{name}" if parent_qualname else name
        start_line = node.lineno
        end_line = node.end_lineno or node.lineno

        symbol_type = "async_method" if is_async and parent_qualname else "method" if parent_qualname else "async_function" if is_async else "function"
        is_public = not name.startswith("_")

        decorators = [self._decorator_name(d) for d in node.decorator_list]
        docstring = ast.get_docstring(node)
        if docstring and len(docstring) > 500:
            docstring = docstring[:497] + "..."

        node_id = stable_symbol_node_id(qualname, self.file_path, start_line)
        trace_node = TraceNode(
            id=node_id,
            kind="symbol",
            name=name,
            file_path=self.file_path,
            span={"start_line": start_line, "end_line": end_line},
            language="python",
            metadata={
                "symbol_type": symbol_type,
                "qualname": qualname,
                "is_async": is_async,
                "is_public": is_public,
                "decorators": decorators if decorators else None,
                "docstring": docstring,
            },
        )
        self.nodes.append(trace_node)

        edge_id = stable_edge_id("contains", self._file_node_id, node_id)
        self.edges.append(
            TraceEdge(id=edge_id, kind="contains", source=self._file_node_id, target=node_id, metadata={"confidence": 1.0})
        )

    def _add_class(self, node: ast.ClassDef) -> None:
        name = node.name
        qualname = name
        start_line = node.lineno
        end_line = node.end_lineno or node.lineno

        is_public = not name.startswith("_")
        decorators = [self._decorator_name(d) for d in node.decorator_list]
        docstring = ast.get_docstring(node)
        if docstring and len(docstring) > 500:
            docstring = docstring[:497] + "..."

        node_id = stable_symbol_node_id(qualname, self.file_path, start_line)
        trace_node = TraceNode(
            id=node_id,
            kind="symbol",
            name=name,
            file_path=self.file_path,
            span={"start_line": start_line, "end_line": end_line},
            language="python",
            metadata={
                "symbol_type": "class",
                "qualname": qualname,
                "is_public": is_public,
                "decorators": decorators if decorators else None,
                "docstring": docstring,
            },
        )
        self.nodes.append(trace_node)

        edge_id = stable_edge_id("contains", self._file_node_id, node_id)
        self.edges.append(
            TraceEdge(id=edge_id, kind="contains", source=self._file_node_id, target=node_id, metadata={"confidence": 1.0})
        )

        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef):
                self._add_function(child, is_async=False, parent_qualname=qualname)
            elif isinstance(child, ast.AsyncFunctionDef):
                self._add_function(child, is_async=True, parent_qualname=qualname)

    def _decorator_name(self, node: ast.expr) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return f"{self._decorator_name(node.value)}.{node.attr}"
        if isinstance(node, ast.Call):
            return self._decorator_name(node.func)
        return "?"

    def _extract_imports(self, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self._add_import_edge(alias.name, node.lineno)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                # A __future__ import is a compiler directive, not a
                # dependency; tree-sitter parses it as a separate statement
                # kind and the Rust analyzer emits no edge for it.
                if node.level == 0 and module == "__future__":
                    continue
                names = list(dict.fromkeys(a.name for a in node.names if a.name != "*"))
                if node.level > 0:
                    self._add_relative_import(module, node.level, node.lineno, names)
                else:
                    self._add_from_import(module, names, node.lineno)

    def _add_from_import(self, module: str, names: list[str], lineno: int) -> None:
        """``from pkg import name`` binds ``name`` to the submodule
        ``pkg/name.py`` when that file exists and to an attribute of ``pkg``
        otherwise, so each name is tried as a submodule first and the
        module gets one edge for the rest (or for a wildcard)."""
        module_needed = not names
        for name in names:
            submodule = f"{module}.{name}"
            resolved = self._resolve_import(submodule)
            if resolved:
                self._add_resolved_edge(submodule, resolved, lineno, relative=False)
            else:
                module_needed = True
        if module_needed:
            self._add_import_edge(module, lineno)

    def _push_import_edge(self, edge: TraceEdge) -> None:
        # Two statements on one line that import the same module are one
        # dependency, and duplicate ids are ambiguous downstream.
        if edge.id in self._emitted:
            return
        self._emitted.add(edge.id)
        self.edges.append(edge)

    def _add_resolved_edge(self, import_str: str, resolved: str, lineno: int, relative: bool) -> None:
        target_id = stable_file_node_id(resolved)
        disambiguator = f"{import_str}:{lineno}"
        edge_id = stable_edge_id("imports", self._file_node_id, target_id, disambiguator)
        metadata: dict[str, Any] = {"confidence": 1.0, "import": import_str, "line": lineno}
        if relative:
            metadata["relative"] = True
        self._push_import_edge(
            TraceEdge(
                id=edge_id,
                kind="imports",
                source=self._file_node_id,
                target=target_id,
                metadata=metadata,
            )
        )

    def _add_import_edge(self, module: str, lineno: int) -> None:
        resolved_path = self._resolve_import(module)
        if resolved_path:
            self._add_resolved_edge(module, resolved_path, lineno, relative=False)
        else:
            ext_id = stable_external_module_id(module)
            disambiguator = f"{module}:{lineno}"
            edge_id = stable_edge_id("imports", self._file_node_id, ext_id, disambiguator)
            self._push_import_edge(
                TraceEdge(
                    id=edge_id,
                    kind="imports",
                    source=self._file_node_id,
                    target=ext_id,
                    metadata={"confidence": 0.5, "import": module, "line": lineno, "external": True},
                )
            )

    def _importer_root(self) -> str:
        """The directory Python puts on sys.path for this file.

        That is the first directory above the file without an
        ``__init__.py``: the script directory for a file outside a package,
        the parent of the top-most package otherwise (pytest's rootdir
        insertion picks the same one). Without it a package rooted at
        ``backend/app/`` could not import itself as ``app``.
        """
        dirs = self.file_path.split("/")[:-1]
        while dirs and self._is_file(_rel_join("/".join(dirs), "__init__.py")):
            dirs.pop()
        return "/".join(dirs)

    def _is_file(self, rel: str) -> bool:
        """Whether ``rel`` is a file with exactly this case in every part.

        Python matches module file names case-sensitively, while
        ``is_file()`` on APFS and NTFS does not: a probe for
        ``pkg/Config.py`` found ``pkg/config.py`` and emitted an edge to a
        node that does not exist.
        """
        if not rel or not (self.repo_root / rel).is_file():
            return False
        directory = self.repo_root
        for part in rel.split("/"):
            if directory not in self._listings:
                try:
                    self._listings[directory] = frozenset(os.listdir(directory))
                except OSError:
                    self._listings[directory] = None
            names = self._listings[directory]
            if names is None or part not in names:
                return False
            directory = directory / part
        return True

    def _first_existing(self, candidates: list[str]) -> str | None:
        for candidate in candidates:
            if self._is_file(candidate):
                return candidate
        return None

    def _add_relative_import(self, module: str, level: int, lineno: int, names: list[str]) -> None:
        """Edges for ``from .m import a`` and ``from . import a``.

        ``level`` dots name the importing file's package, then one parent
        per extra dot. Names are tried as submodules first, as in
        ``_add_from_import``. An unresolved relative import emits no edge,
        because it cannot name a third-party package.
        """
        # file_path is repo-relative POSIX; string parts keep "." out of ids.
        package = self.file_path.split("/")[:-1]
        for _ in range(level - 1):
            # Climbing above the repository root is an ImportError in
            # Python; there is nothing to depend on.
            if not package:
                return
            package.pop()
        module_path = module.replace(".", "/")
        base_dir = _rel_join("/".join(package), module_path)
        prefix = "." * level

        module_needed = not names
        for name in names:
            name_path = name.replace(".", "/")
            resolved = self._first_existing([
                _rel_join(base_dir, f"{name_path}.py"),
                _rel_join(base_dir, name_path, "__init__.py"),
            ])
            if resolved:
                dotted = f"{module}.{name}" if module else name
                self._add_resolved_edge(prefix + dotted, resolved, lineno, relative=True)
            else:
                module_needed = True
        if not module_needed:
            return

        # `from . import x` names the package itself, whose code is its
        # __init__.py; a sibling `<package>.py` is a different module.
        if module:
            candidates = [f"{base_dir}.py", _rel_join(base_dir, "__init__.py")]
        else:
            candidates = [_rel_join(base_dir, "__init__.py")]
        resolved = self._first_existing(candidates)
        if resolved:
            self._add_resolved_edge(prefix + module, resolved, lineno, relative=True)

    def _resolve_import(self, module: str) -> Optional[str]:
        module_path = module.replace(".", "/")
        for root in self._roots:
            resolved = self._first_existing([
                _rel_join(root, f"{module_path}.py"),
                _rel_join(root, module_path, "__init__.py"),
            ])
            if resolved:
                return resolved
        return None
