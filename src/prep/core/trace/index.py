"""
TraceIndex — query interface for a built trace graph.

Dual backend: Rust TraceHandle when PREP_ENGINE=rust, else Python dicts.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .models import (
    DEPENDENCY_EDGE_KINDS,
    DEPENDENCY_PARSED_LANGUAGES,
    DOC_REFERENCE_EDGE_KINDS,
    PARTIAL_DEPENDENCY_LANGUAGES,
    SUPPORTED_LANGUAGES,
)

logger = logging.getLogger(__name__)

# Upper bound on the document in-edges read to count doc references; a
# count above it is reported as the bound.
_MAX_DOC_REFERENCE_SCAN = 500

# Upper bound on the in-edges read per node to find its direct dependents.
# The parser emits one edge per import statement, so a hub's in-edges can
# outnumber its importers many times over; the bound is set well above any
# real hub's edge count and a full window is reported as truncation.
_MAX_DEPENDENT_EDGE_SCAN = 5000

# --- Rust engine availability (set in core/__init__.py) ---
try:
    from prep.core import ENGINE as _ENGINE, _rust_engine
except ImportError:
    _ENGINE = "python"
    _rust_engine = None


class TraceIndex:
    """
    Query interface for a built trace index.
    Uses Rust TraceHandle when PREP_ENGINE=rust, else Python dicts.
    """

    def __init__(self, index_dir: Path):
        self.index_dir = Path(index_dir).resolve()
        self.manifest_path = self.index_dir / "trace_manifest.json"
        self.nodes_path = self.index_dir / "trace_nodes.jsonl"
        self.edges_path = self.index_dir / "trace_edges.jsonl"
        self.inferred_edges_path = self.index_dir / "trace_inferred_edges.jsonl"
        self.lsp_edges_path = self.index_dir / "trace_lsp_edges.jsonl"
        self.external_edges_path = self.index_dir / "trace_external_edges.jsonl"
        self.external_nodes_path = self.index_dir / "trace_external_nodes.jsonl"

        self._manifest: Optional[Dict[str, Any]] = None
        self._nodes: Dict[str, Dict[str, Any]] = {}
        self._edges: List[Dict[str, Any]] = []
        self._edges_by_source: Dict[str, List[Dict[str, Any]]] = {}
        self._edges_by_target: Dict[str, List[Dict[str, Any]]] = {}
        self._loaded = False
        self._last_mtime: float = 0.0
        self._rust_handle = None  # Rust TraceHandle when using Rust engine

    def exists(self) -> bool:
        return self.manifest_path.exists() and self.nodes_path.exists() and self.edges_path.exists()

    def load(self, force: bool = False) -> bool:
        if not self.exists():
            return False

        # Check for staleness. External nodes/edges and LSP edges live
        # outside the manifest — include their mtimes so an ingest is
        # picked up by the next load() without waiting for a full rebuild.
        try:
            current_mtime = self.manifest_path.stat().st_mtime
            for _ext in (
                self.external_edges_path,
                self.external_nodes_path,
                self.lsp_edges_path,
            ):
                try:
                    _m = _ext.stat().st_mtime
                    if _m > current_mtime:
                        current_mtime = _m
                except OSError:
                    pass
            if not force and self._loaded and current_mtime <= self._last_mtime:
                return True
        except OSError:
            current_mtime = None  # manifest vanished mid-stat — attempt the load anyway

        loaded = False
        if _ENGINE == "rust" and _rust_engine is not None:
            loaded = self._load_rust()
        else:
            loaded = self._load_python()

        # Commit the staleness watermark only after a successful load:
        # a failed reload must not gate off retries for the same mtime
        # (review fix — previously _last_mtime advanced up-front and a
        # mid-parse failure left a poisoned partial graph served
        # until the next mtime change).
        if loaded and current_mtime is not None:
            self._last_mtime = current_mtime
        return loaded

    def _load_rust(self) -> bool:
        """Load trace index via Rust engine — much faster than Python JSONL parsing."""
        try:
            self._rust_handle = _rust_engine.load_trace(str(self.index_dir))
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                self._manifest = json.load(f)
            self._loaded = True
            logger.debug("Loaded trace index via Rust engine: %d nodes", self._rust_handle.node_count())

            # Load external nodes + edges (not handled by Rust engine).
            # Parsed nodes are needed in the Python dict too: external edge
            # endpoints resolve against it in get_neighbors/get_node.
            # Each section is independent (review fix): one corrupt file
            # must not abort the others — external edges used to be
            # skipped entirely whenever the (large) parsed-nodes file
            # hit a torn line first.
            nodes: Dict[str, Dict[str, Any]] = {}
            if self.nodes_path.exists():
                try:
                    with open(self.nodes_path, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                try:
                                    node = json.loads(line)
                                    nodes[node["id"]] = node
                                except (json.JSONDecodeError, KeyError):
                                    continue
                except Exception as e:
                    logger.warning("Failed to load parsed nodes for external resolution: %s", e)
            if self.external_nodes_path.exists():
                try:
                    with open(self.external_nodes_path, encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                try:
                                    node = json.loads(line)
                                    # External nodes never shadow parsed ones
                                    nodes.setdefault(node["id"], node)
                                except (json.JSONDecodeError, KeyError):
                                    continue
                except Exception as e:
                    logger.warning("Failed to load external nodes: %s", e)

            edges: List[Dict[str, Any]] = []
            edges_by_source: Dict[str, List[Dict[str, Any]]] = {}
            edges_by_target: Dict[str, List[Dict[str, Any]]] = {}
            if self.external_edges_path.exists():
                try:
                    with open(self.external_edges_path, encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                try:
                                    edge = json.loads(line)
                                    edges.append(edge)
                                    edges_by_source.setdefault(edge["source"], []).append(edge)
                                    edges_by_target.setdefault(edge["target"], []).append(edge)
                                except (json.JSONDecodeError, KeyError):
                                    continue
                except Exception as e:
                    logger.warning("Failed to load external edges: %s", e)

            # Atomic rebind: concurrent readers keep a consistent
            # snapshot even if a reload interleaves (review fix).
            self._nodes = nodes
            self._edges = edges
            self._edges_by_source = edges_by_source
            self._edges_by_target = edges_by_target

            return True
        except Exception as e:
            logger.error(f"Rust engine load failed, falling back to Python: {e}")
            self._rust_handle = None
            return self._load_python()

    def _load_python(self) -> bool:
        """Original Python JSONL loading — used as fallback.

        Builds into locals and rebinds atomically at the end (review fix):
        a mid-parse failure leaves the previous consistent snapshot in
        place instead of a poisoned partial graph, and concurrent
        readers never observe a half-rebuilt state.
        """
        try:
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                self._manifest = json.load(f)

            nodes: Dict[str, Dict[str, Any]] = {}
            with open(self.nodes_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        node = json.loads(line)
                        nodes[node["id"]] = node

            # External nodes (discoveries, services, runtime state) merge
            # without shadowing parsed nodes.
            if self.external_nodes_path.exists():
                try:
                    with open(self.external_nodes_path, encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                node = json.loads(line)
                                nodes.setdefault(node["id"], node)
                except Exception as e:
                    logger.warning("Failed to load external nodes: %s", e)

            edges: List[Dict[str, Any]] = []
            edges_by_source: Dict[str, List[Dict[str, Any]]] = {}
            edges_by_target: Dict[str, List[Dict[str, Any]]] = {}

            def _add_edge(edge: Dict[str, Any]) -> None:
                edges.append(edge)
                edges_by_source.setdefault(edge["source"], []).append(edge)
                edges_by_target.setdefault(edge["target"], []).append(edge)

            with open(self.edges_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        _add_edge(json.loads(line))

            # Load LLM-inferred edges (produced by Stage 1.5)
            if self.inferred_edges_path.exists():
                try:
                    with open(self.inferred_edges_path, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                _add_edge(json.loads(line))
                except Exception as e:
                    logger.warning("Failed to load inferred edges: %s", e)

            # W1a: Load LSP edges (posted by IDE extensions)
            if self.lsp_edges_path.exists():
                try:
                    with open(self.lsp_edges_path, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                _add_edge(json.loads(line))
                except Exception as e:
                    logger.warning("Failed to load LSP edges: %s", e)

            # Load external edges (posted by external tools like Halbert's config extractor)
            if self.external_edges_path.exists():
                try:
                    with open(self.external_edges_path, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                _add_edge(json.loads(line))
                except Exception as e:
                    logger.warning("Failed to load external edges: %s", e)

            self._nodes = nodes
            self._edges = edges
            self._edges_by_source = edges_by_source
            self._edges_by_target = edges_by_target
            self._loaded = True
            return True
        except Exception as e:
            logger.error(f"Failed to load trace index: {e}")
            return False

    def is_loaded(self) -> bool:
        return self._loaded

    def node_count(self) -> int:
        """Return total number of nodes in the graph."""
        if not self._loaded:
            self.load()
        if self._rust_handle is not None:
            return self._rust_handle.node_count()
        return len(self._nodes)

    def node_degree(self, node_id: str) -> Tuple[int, int]:
        """Return (in_degree, out_degree) for a node. Works with both Rust and Python backends."""
        if not self._loaded:
            self.load()
        if self._rust_handle is not None:
            result = self._rust_handle.get_neighbors(node_id, direction="both", max_nodes=10000)
            return (len(result.in_edges), len(result.out_edges))
        in_deg = len(self._edges_by_target.get(node_id, []))
        out_deg = len(self._edges_by_source.get(node_id, []))
        return (in_deg, out_deg)

    def status(self) -> Dict[str, Any]:
        engine = _ENGINE if _ENGINE else "python"
        base = {
            "engine": engine,
            "supported_languages": SUPPORTED_LANGUAGES,
        }

        if not self.exists():
            return {
                **base,
                "enabled": True,
                "exists": False,
                "building": False,
                "counts": {"nodes": 0, "edges": 0},
                "last_build_at": None,
                "last_error": None,
                "degraded": False,
                "degraded_reason": None,
            }

        # Always check if we need to reload (checks mtime internally)
        self.load()

        if self._rust_handle is not None:
            rust_status = self._rust_handle.status()
            rust_status.update(base)
            rust_status.setdefault("degraded", False)
            rust_status.setdefault("degraded_reason", None)
            return rust_status

        manifest = self._manifest or {}
        counts = manifest.get("counts") or {}
        node_count = counts.get("nodes", 0)
        edge_count = counts.get("edges", 0)

        # Fallback: if manifest lacks counts (e.g. Rust engine didn't write them),
        # use the actual loaded data
        if node_count == 0 and self._nodes:
            node_count = len(self._nodes)
        if edge_count == 0 and self._edges:
            edge_count = len(self._edges)

        degraded = False
        degraded_reason = None
        if node_count > 0 and edge_count == 0:
            degraded = True
            if engine == "python":
                degraded_reason = (
                    "The Python fallback analyzer only extracts relationships for .py files. "
                    "Install the Rust engine (pip install prep-engine) for full "
                    "TypeScript/JavaScript/Go/Rust/Java/C/C++ analysis."
                )
            else:
                degraded_reason = (
                    "The graph has nodes but no cross-references. "
                    "This project may not have detectable import relationships."
                )

        return {
            **base,
            "enabled": True,
            "exists": True,
            "building": False,
            "counts": {"nodes": node_count, "edges": edge_count},
            "last_build_at": manifest.get("built_at"),
            "last_error": manifest.get("last_error"),
            "degraded": degraded,
            "degraded_reason": degraded_reason,
        }

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        if not self._loaded:
            self.load()
        if self._rust_handle is not None:
            n = self._rust_handle.get_node(node_id)
            if n is not None:
                return n.to_dict()
            # External nodes live only in the Python dict — mirrors the
            # external-edges merge in get_neighbors.
            return self._nodes.get(node_id)
        return self._nodes.get(node_id)

    def search_nodes(self, query: str, kind: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if not self._loaded:
            self.load()

        if self._rust_handle is not None:
            results = self._rust_handle.search(query, kind=kind, limit=limit)
            return [r.to_dict() for r in results]

        query_lower = query.lower()
        results: List[Tuple[float, Dict[str, Any]]] = []

        for node in self._nodes.values():
            if kind and node.get("kind") != kind:
                continue

            name = str(node.get("name", "")).lower()
            qualname = str(node.get("metadata", {}).get("qualname", "")).lower()

            score = 0.0
            if name == query_lower:
                score = 1.0
            elif name.startswith(query_lower):
                score = 0.8
            elif query_lower in name:
                score = 0.6
            elif query_lower in qualname:
                score = 0.4

            if score > 0:
                results.append((score, node))

        results.sort(key=lambda x: (-x[0], x[1].get("file_path", ""), x[1].get("name", "")))
        return [r[1] for r in results[:limit]]

    def get_neighbors(
        self,
        node_id: str,
        direction: str = "both",
        edge_kinds: Optional[List[str]] = None,
        max_nodes: int = 50,
    ) -> Dict[str, Any]:
        if not self._loaded:
            self.load()

        if self._rust_handle is not None:
            result = self._rust_handle.get_neighbors(
                node_id, direction=direction, edge_kinds=edge_kinds, max_nodes=max_nodes
            )
            in_edges = [e.to_dict() for e in result.in_edges]
            out_edges = [e.to_dict() for e in result.out_edges]
            in_nodes = [n.to_dict() for n in result.in_nodes]
            out_nodes = [n.to_dict() for n in result.out_nodes]

            # Merge external edges (not stored in Rust engine). Nodes are
            # appended positionally with their edge — a missing node gets
            # a placeholder so in_nodes stays index-aligned with in_edges
            # (get_impact_graph zips them; desync misattributes every
            # dependent after the gap — review fix).
            if direction in ("in", "both"):
                for edge in self._edges_by_target.get(node_id, []):
                    if edge_kinds and edge["kind"] not in edge_kinds:
                        continue
                    if any(e.get("source") == edge["source"] and e.get("kind") == edge["kind"] for e in in_edges):
                        continue
                    in_edges.append(edge)
                    in_nodes.append(self._nodes.get(edge["source"]) or {
                        "id": edge["source"], "name": edge["source"],
                        "kind": "", "file_path": "",
                    })
            if direction in ("out", "both"):
                for edge in self._edges_by_source.get(node_id, []):
                    if edge_kinds and edge["kind"] not in edge_kinds:
                        continue
                    if any(e.get("target") == edge["target"] and e.get("kind") == edge["kind"] for e in out_edges):
                        continue
                    out_edges.append(edge)
                    out_nodes.append(self._nodes.get(edge["target"]) or {
                        "id": edge["target"], "name": edge["target"],
                        "kind": "", "file_path": "",
                    })

            in_edges = in_edges[:max_nodes]
            out_edges = out_edges[:max_nodes]
            in_nodes = in_nodes[:max_nodes]
            out_nodes = out_nodes[:max_nodes]

            return {
                "in_edges": in_edges,
                "out_edges": out_edges,
                "in_nodes": in_nodes,
                "out_nodes": out_nodes,
            }

        in_edges: List[Dict[str, Any]] = []
        out_edges: List[Dict[str, Any]] = []

        if direction in ("in", "both"):
            for edge in self._edges_by_target.get(node_id, []):
                if edge_kinds and edge["kind"] not in edge_kinds:
                    continue
                in_edges.append(edge)

        if direction in ("out", "both"):
            for edge in self._edges_by_source.get(node_id, []):
                if edge_kinds and edge["kind"] not in edge_kinds:
                    continue
                out_edges.append(edge)

        in_edges = in_edges[:max_nodes]
        out_edges = out_edges[:max_nodes]

        # Placeholder for missing nodes keeps in_nodes index-aligned
        # with in_edges (get_impact_graph zips them — desync
        # misattributes dependents — review fix).
        in_nodes = [self._nodes.get(e["source"]) or {
            "id": e["source"], "name": e["source"], "kind": "", "file_path": "",
        } for e in in_edges]
        out_nodes = [self._nodes.get(e["target"]) or {
            "id": e["target"], "name": e["target"], "kind": "", "file_path": "",
        } for e in out_edges]

        return {
            "in_edges": in_edges,
            "out_edges": out_edges,
            "in_nodes": in_nodes,
            "out_nodes": out_nodes,
        }

    def get_file_skeleton(self, file_path: str, max_symbols: int = 20) -> str:
        """Return a structural skeleton for a file: signatures, classes, exports.

        Uses trace node metadata (symbol_type, qualname, docstring) to build
        a compact overview without implementation bodies.  70-80% token
        reduction compared to raw source chunks.

        Returns empty string if no symbol nodes exist for the file.
        """
        if not self._loaded:
            self.load()

        # Collect symbol nodes for this file
        symbols: List[Dict[str, Any]] = []

        if self._rust_handle is not None:
            # Rust backend: _nodes is empty. Use get_neighbors on the file node
            # to find contained symbols via "contains" edges.
            from prep.core.ids import stable_file_node_id
            file_nid = stable_file_node_id(file_path)
            neighbors = self.get_neighbors(file_nid, direction="out", edge_kinds=["contains"], max_nodes=max_symbols * 2)
            for node in neighbors.get("out_nodes", []):
                if node.get("kind") == "symbol":
                    symbols.append(node)
        else:
            for nid, node_dict in self._nodes.items():
                if node_dict.get("file_path") == file_path and node_dict.get("kind") == "symbol":
                    symbols.append(node_dict)

        if not symbols:
            return ""

        # Sort by span start line for natural order
        symbols.sort(key=lambda s: (s.get("span") or {}).get("start_line", 0))

        lines: List[str] = [f"// @{file_path}"]
        for sym in symbols[:max_symbols]:
            meta = sym.get("metadata") or {}
            stype = meta.get("symbol_type", "")
            qualname = meta.get("qualname") or sym.get("name", "?")
            is_public = meta.get("is_public", True)
            is_async = meta.get("is_async", False)
            docstring = meta.get("docstring", "")

            # Skip private symbols to keep skeleton concise
            if not is_public:
                continue

            prefix = ""
            if stype == "class":
                prefix = "class "
            elif stype in ("function", "method"):
                prefix = "async " if is_async else ""
                prefix += "function " if stype == "function" else ""
            elif stype == "variable":
                prefix = "const "
            elif stype == "interface":
                prefix = "interface "

            line = f"{prefix}{qualname}"

            # Add brief docstring if available
            if docstring:
                brief = docstring.split("\n")[0][:80]
                line += f"  -- {brief}"

            lines.append(line)

        if len(symbols) > max_symbols:
            lines.append(f"... +{len(symbols) - max_symbols} more symbols")

        return "\n".join(lines)

    def get_direct_dependents(
        self,
        node_id: str,
        edge_kinds: Sequence[str] | None = DEPENDENCY_EDGE_KINDS,
        max_edges: int = _MAX_DEPENDENT_EDGE_SCAN,
    ) -> dict[str, Any]:
        """Distinct sources of ``node_id``'s in-edges of ``edge_kinds``.

        Sources are counted before any cap on what a caller shows: a file
        that imports the target on sixty lines is one dependent, and
        capping edges first let it crowd every other importer out.
        ``prep_impact`` and the pre-edit brief both count through here so
        they report the same number. ``edge_kinds=None`` follows every
        kind.

        Returns::

            {
                "dependents": [{"edge": dict, "node": dict}],  # one per source,
                                                               # in edge order
                "total": int,
                "truncated": bool,  # the edge window filled, so more may exist
            }
        """
        if not self._loaded:
            self.load()

        kinds = list(edge_kinds) if edge_kinds else None
        neighbors = self.get_neighbors(
            node_id, direction="in", edge_kinds=kinds, max_nodes=max_edges
        )
        in_edges = neighbors.get("in_edges", [])
        # Look nodes up by id rather than zipping: the Rust backend omits a
        # node it cannot find, which would shift every later pairing.
        nodes_by_id = {
            n.get("id"): n for n in neighbors.get("in_nodes", []) if n.get("id")
        }
        seen: set[str] = set()
        dependents: list[dict[str, Any]] = []
        for edge in in_edges:
            source = edge.get("source", "")
            if not source or source == node_id or source in seen:
                continue
            seen.add(source)
            node = nodes_by_id.get(source) or self._nodes.get(source) or {
                "id": source, "name": source, "kind": "", "file_path": "",
            }
            dependents.append({"edge": edge, "node": node})
        return {
            "dependents": dependents,
            "total": len(dependents),
            "truncated": len(in_edges) >= max_edges,
        }

    def get_impact_graph(
        self,
        node_id: str,
        max_hops: int = 2,
        max_nodes: int = 30,
        edge_kinds: Sequence[str] | None = DEPENDENCY_EDGE_KINDS,
    ) -> Dict[str, Any]:
        """BFS reverse traversal: everything that depends on ``node_id``.

        Follows in-edges of ``edge_kinds`` only (importers, callers,
        subclasses by default; ``None`` follows every kind) up to
        ``max_hops`` hops. Returns LOD-compressed result: distance-1 nodes
        get full signature, distance-2+ nodes get file path + name only.

        Returns::

            {
                "target": {node info, including "language"},
                "dependents": [{"path", "name", "kind", "distance", "signature"}],
                "total_dependents": int, # len(dependents), at most max_nodes
                "total_direct": int,     # distinct direct dependents, uncapped;
                                         # the same count the pre-edit brief shows
                "truncated": bool,       # dependents exist beyond the list
                "doc_references": int,   # documents mentioning the target,
                                         # unless edge_kinds already lists them
                "language_parsed": bool, # False: the graph cannot see this
                                         # file's dependents, so none is not
                                         # evidence of none
                "dependency_coverage": "full" | "partial" | "none",
                "coverage_note": str,    # what a partial language misses
            }
        """
        if not self._loaded:
            self.load()

        kinds: list[str] | None = list(edge_kinds) if edge_kinds else None
        target_node = self._nodes.get(node_id) or {}

        direct = self.get_direct_dependents(node_id, edge_kinds=kinds)
        truncated = bool(direct["truncated"])

        visited: Set[str] = {node_id}
        queue: List[Tuple[str, int]] = [(node_id, 0)]  # (node_id, distance)
        dependents: List[Dict[str, Any]] = []
        full = False

        while queue and not full:
            current_id, dist = queue.pop(0)
            if dist >= max_hops:
                continue

            # Distinct in-neighbours of the current node. Counting sources
            # before any cap keeps one many-line importer, or documents,
            # from crowding the others out.
            found = direct if current_id == node_id else self.get_direct_dependents(
                current_id, edge_kinds=kinds
            )
            truncated = truncated or bool(found["truncated"])
            for item in found["dependents"]:
                edge, node = item["edge"], item["node"]
                nid = node.get("id") or edge.get("source", "")
                if nid in visited:
                    continue
                if len(dependents) >= max_nodes:
                    # An unlisted dependent exists, so say the list is cut.
                    truncated = full = True
                    break
                visited.add(nid)

                fp = node.get("file_path", "")
                name = node.get("name", "")
                meta = node.get("metadata") or {}
                next_dist = dist + 1

                dep_info: Dict[str, Any] = {
                    "path": fp,
                    "name": name,
                    # The dependent NODE kind — consumers filtering
                    # external modules (MCP tool_impact) rely on it.
                    "kind": node.get("kind", ""),
                    "edge_kind": edge.get("kind", ""),
                    "distance": next_dist,
                }

                # LOD: distance-1 gets full signature, distance-2+ gets name only
                if next_dist == 1:
                    qualname = meta.get("qualname", name)
                    stype = meta.get("symbol_type", node.get("kind", ""))
                    docstring = (meta.get("docstring") or "")[:80]
                    dep_info["signature"] = qualname
                    dep_info["symbol_type"] = stype
                    if docstring:
                        dep_info["docstring"] = docstring
                else:
                    dep_info["signature"] = name

                dependents.append(dep_info)

                # Enqueue for further traversal
                queue.append((nid, next_dist))

        # Documents that mention the target, counted by distinct source so
        # a file mentioned twice by one document counts once.
        doc_references = 0
        doc_kinds = [k for k in DOC_REFERENCE_EDGE_KINDS if kinds is not None and k not in kinds]
        if doc_kinds:
            doc_neighbors = self.get_neighbors(
                node_id, direction="in", edge_kinds=doc_kinds, max_nodes=_MAX_DOC_REFERENCE_SCAN
            )
            doc_references = len({e.get("source") for e in doc_neighbors.get("in_edges", [])})

        target_kind = target_node.get("kind", "")
        target_language = target_node.get("language")
        coverage_note = ""
        if target_kind != "file":
            coverage = "full"
        elif target_language in PARTIAL_DEPENDENCY_LANGUAGES:
            coverage = "partial"
            coverage_note = PARTIAL_DEPENDENCY_LANGUAGES[target_language]
        elif target_language in DEPENDENCY_PARSED_LANGUAGES:
            coverage = "full"
        else:
            coverage = "none"

        return {
            "target": {
                "id": node_id,
                "name": target_node.get("name", ""),
                "file_path": target_node.get("file_path", ""),
                "kind": target_kind,
                "language": target_language,
            },
            "dependents": dependents,
            "total_dependents": len(dependents),
            "total_direct": direct["total"],
            "truncated": truncated,
            "max_hops": max_hops,
            "doc_references": doc_references,
            "language_parsed": coverage != "none",
            "dependency_coverage": coverage,
            "coverage_note": coverage_note,
        }

    def get_hub_files(
        self,
        scope_paths: Optional[Set[str]] = None,
        k: int = 10,
    ) -> List[Tuple[str, int]]:
        """Return top-k hub files by in-degree, optionally scoped to a set of paths.

        Args:
            scope_paths: If provided, only consider files whose path starts with
                         one of these prefixes (files or directories).  Directories
                         should end with ``/`` or be an exact file match.
            k: Maximum number of hub files to return.

        Returns:
            List of ``(file_path, in_degree)`` tuples sorted by descending in-degree.
        """
        if not self._loaded:
            self.load()

        # Compute in-degree per file from edges.
        # Works with both Rust and Python backends by reading edges files
        # directly (Rust backend doesn't populate self._edges_by_target).
        in_degree: Dict[str, int] = {}

        for edge_file in ("trace_edges.jsonl", "trace_inferred_edges.jsonl", "trace_lsp_edges.jsonl"):
            edge_path = self.index_dir / edge_file
            if not edge_path.exists():
                continue
            try:
                with open(edge_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                            target = d.get("target", "")
                            if target.startswith("file:"):
                                fp = target[5:]
                            else:
                                # Symbol target — resolve to file path via node
                                node = self._nodes.get(target)
                                fp = node.get("file_path") if node else None
                            if fp:
                                in_degree[fp] = in_degree.get(fp, 0) + 1
                        except json.JSONDecodeError:
                            continue
            except OSError:
                continue

        # Scope filter
        if scope_paths:
            exact: Set[str] = set()
            prefixes: List[str] = []
            for sp in scope_paths:
                s = str(sp)
                if s.endswith("/"):
                    prefixes.append(s)
                else:
                    exact.add(s)
                    prefixes.append(s.rstrip("/") + "/")

            def _in_scope(fp: str) -> bool:
                if fp in exact:
                    return True
                return any(fp.startswith(pfx) for pfx in prefixes)

            in_degree = {fp: deg for fp, deg in in_degree.items() if _in_scope(fp)}

        sorted_files = sorted(in_degree.items(), key=lambda x: -x[1])
        return sorted_files[:k]
