"""Phase 154 H1 (plan task 2.5): impact counts dependencies, not documents.

When ``prep_impact`` followed every in-edge kind, 16 planning documents
filled the dependents list of SourcePrep's ``llm_client.py`` while real
importers were cut by the caps. These tests pin the contract: impact
follows the dependency edge kinds by default, reports documents on their
own line, accepts ``edge_kinds`` end to end, and says "language not
parsed" when an empty list is not evidence that nothing depends on the
file.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

import prep.core.trace.index as trace_index_mod
from prep.core.trace.index import TraceIndex
from prep.core.trace.models import (
    DEPENDENCY_EDGE_KINDS,
    DEPENDENCY_PARSED_LANGUAGES,
    PARTIAL_DEPENDENCY_LANGUAGES,
)
from prep.mcp.server import DaemonUnavailableError, MCPServer
from prep.mcp_tools import TOOLS

# ── TraceIndex fixture ──────────────────────────────────────────────


def _file(path: str, language: str | None) -> dict[str, Any]:
    return {
        "id": f"file:{path}",
        "kind": "file",
        "name": path.rsplit("/", 1)[-1],
        "file_path": path,
        "span": None,
        "language": language,
        "metadata": {},
    }


def _edge(kind: str, source: str, target: str, line: int = 1) -> dict[str, Any]:
    return {
        "id": f"edge:{kind}:file:{source}:file:{target}:{line}",
        "kind": kind,
        "source": f"file:{source}",
        "target": f"file:{target}",
        "metadata": {"confidence": 1.0, "line": line},
    }


def _write_trace(index_dir: Path) -> None:
    """core.py has two importers and three documents that mention it."""
    nodes = [
        _file("core.py", "python"),
        _file("a.py", "python"),
        _file("b.py", "python"),
        _file("docs/one.md", "markdown"),
        _file("docs/two.md", "markdown"),
        _file("docs/three.md", "markdown"),
        _file("tools/registry.mjs", None),
    ]
    edges = [
        _edge("imports", "a.py", "core.py"),
        _edge("imports", "a.py", "core.py", line=9),
        _edge("imports", "b.py", "core.py"),
        _edge("references", "docs/one.md", "core.py"),
        _edge("references", "docs/two.md", "core.py"),
        _edge("references", "docs/three.md", "core.py"),
    ]
    index_dir.mkdir(parents=True, exist_ok=True)
    (index_dir / "trace_manifest.json").write_text(
        json.dumps({"version": "1.0", "counts": {"nodes": len(nodes), "edges": len(edges)}})
    )
    (index_dir / "trace_nodes.jsonl").write_text("".join(json.dumps(n) + "\n" for n in nodes))
    (index_dir / "trace_edges.jsonl").write_text("".join(json.dumps(e) + "\n" for e in edges))


@pytest.fixture(params=["python", "rust"])
def trace_index(request, tmp_path: Path, monkeypatch) -> TraceIndex:
    """The same graph through both TraceIndex backends."""
    if request.param == "rust" and trace_index_mod._rust_engine is None:
        pytest.skip("prep_engine is not importable")
    monkeypatch.setattr(trace_index_mod, "_ENGINE", request.param)
    _write_trace(tmp_path / "idx")
    idx = TraceIndex(tmp_path / "idx")
    assert idx.load()
    return idx


def _dependent_paths(result: dict[str, Any]) -> list[str]:
    return sorted(d["path"] for d in result["dependents"])


def test_dependency_edge_kinds_cover_code_dependencies() -> None:
    assert set(DEPENDENCY_EDGE_KINDS) >= {"imports", "calls", "inherits", "implements"}
    assert not set(DEPENDENCY_EDGE_KINDS) & {"references", "links_to", "contains"}


def test_impact_excludes_doc_edges_by_default(trace_index: TraceIndex) -> None:
    result = trace_index.get_impact_graph("file:core.py", max_hops=1)
    assert _dependent_paths(result) == ["a.py", "b.py"]
    assert result["total_dependents"] == 2


def test_impact_edge_kinds_can_include_documents(trace_index: TraceIndex) -> None:
    result = trace_index.get_impact_graph(
        "file:core.py", max_hops=1, edge_kinds=("imports", "references")
    )
    assert result["total_dependents"] == 5
    assert "docs/one.md" in _dependent_paths(result)


def test_impact_counts_documents_separately(trace_index: TraceIndex) -> None:
    result = trace_index.get_impact_graph("file:core.py", max_hops=1)
    assert result["doc_references"] == 3

    # Documents already listed as dependents are not counted twice.
    with_docs = trace_index.get_impact_graph(
        "file:core.py", max_hops=1, edge_kinds=("imports", "references", "links_to")
    )
    assert with_docs["doc_references"] == 0


def test_impact_marks_unparsed_language(trace_index: TraceIndex) -> None:
    parsed = trace_index.get_impact_graph("file:core.py", max_hops=1)
    assert parsed["language_parsed"] is True
    assert parsed["dependency_coverage"] == "full"
    assert parsed["target"]["language"] == "python"

    unparsed = trace_index.get_impact_graph("file:tools/registry.mjs", max_hops=1)
    assert unparsed["language_parsed"] is False
    assert unparsed["dependency_coverage"] == "none"
    assert unparsed["dependents"] == []


def test_dependency_parsed_languages_claim_only_what_the_graph_resolves() -> None:
    # The graph never resolves a C/C++ #include to a file, and it does not
    # see Rust `mod x;` declarations, so neither may claim full coverage.
    assert not DEPENDENCY_PARSED_LANGUAGES & {"c", "cpp"}
    assert "rust" in PARTIAL_DEPENDENCY_LANGUAGES
    assert set(PARTIAL_DEPENDENCY_LANGUAGES) <= DEPENDENCY_PARSED_LANGUAGES


# ── Dependent counts and caps ───────────────────────────────────────


def _write_graph(index_dir: Path, nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> None:
    index_dir.mkdir(parents=True, exist_ok=True)
    (index_dir / "trace_manifest.json").write_text(
        json.dumps({"version": "1.0", "counts": {"nodes": len(nodes), "edges": len(edges)}})
    )
    (index_dir / "trace_nodes.jsonl").write_text("".join(json.dumps(n) + "\n" for n in nodes))
    (index_dir / "trace_edges.jsonl").write_text("".join(json.dumps(e) + "\n" for e in edges))


@pytest.fixture(params=["python", "rust"])
def backend(request, monkeypatch) -> str:
    if request.param == "rust" and trace_index_mod._rust_engine is None:
        pytest.skip("prep_engine is not importable")
    monkeypatch.setattr(trace_index_mod, "_ENGINE", request.param)
    return str(request.param)


def test_impact_counts_distinct_importers_before_capping_edges(
    backend: str, tmp_path: Path
) -> None:
    # One importer that imports the target on 60 lines filled the 50-edge
    # window, so the two other importers were never seen.
    nodes = [_file("core.py", "python"), _file("big.py", "python"),
             _file("a.py", "python"), _file("b.py", "python")]
    edges = [_edge("imports", "big.py", "core.py", line=n) for n in range(1, 61)]
    edges += [_edge("imports", "a.py", "core.py"), _edge("imports", "b.py", "core.py")]
    _write_graph(tmp_path / "idx", nodes, edges)
    idx = TraceIndex(tmp_path / "idx")
    assert idx.load()

    result = idx.get_impact_graph("file:core.py", max_hops=1)
    assert _dependent_paths(result) == ["a.py", "b.py", "big.py"]
    assert result["total_direct"] == 3
    assert result["truncated"] is False


def test_impact_reports_the_direct_total_past_max_nodes(backend: str, tmp_path: Path) -> None:
    nodes = [_file("core.py", "python")]
    edges = []
    for n in range(35):
        nodes.append(_file(f"dep{n:02d}.py", "python"))
        edges.append(_edge("imports", f"dep{n:02d}.py", "core.py"))
    _write_graph(tmp_path / "idx", nodes, edges)
    idx = TraceIndex(tmp_path / "idx")
    assert idx.load()

    result = idx.get_impact_graph("file:core.py", max_hops=1, max_nodes=30)
    assert len(result["dependents"]) == 30
    assert result["total_direct"] == 35
    assert result["truncated"] is True


# ── MCP tool_impact ─────────────────────────────────────────────────


@pytest.fixture
def server() -> MCPServer:
    # Port 1 is never a daemon: any request that escapes a mock fails fast
    # instead of reaching a developer's running daemon.
    return MCPServer(daemon_url="http://127.0.0.1:1", project_id="proj_test", auto_detect=False)


def _impact_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "target": {"name": "llm_client.py", "file_path": "src/prep/core/llm_client.py",
                   "kind": "file", "language": "python"},
        "dependents": [
            {"name": "cluster.py", "path": "src/prep/core/cluster.py", "kind": "file",
             "edge_kind": "imports", "distance": 1},
        ],
        "doc_references": 16,
        "language_parsed": True,
    }
    payload.update(overrides)
    return payload


async def test_tool_impact_reports_documents_on_their_own_line(server: MCPServer) -> None:
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = _impact_payload()
        result = await server.tool_impact(file_path="src/prep/core/llm_client.py")

    md = result["_to_markdown"]
    assert "Direct dependents (1)" in md
    assert "Docs that reference this file: 16" in md
    assert result["doc_references"] == 16


async def test_tool_impact_omits_docs_line_without_documents(server: MCPServer) -> None:
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = _impact_payload(doc_references=0)
        result = await server.tool_impact(file_path="src/prep/core/llm_client.py")
    assert "Docs that reference" not in result["_to_markdown"]


async def test_tool_impact_says_language_not_parsed(server: MCPServer) -> None:
    payload = _impact_payload(
        target={"name": "registry.mjs", "file_path": "tools/registry.mjs",
                "kind": "file", "language": None},
        dependents=[],
        doc_references=0,
        language_parsed=False,
    )
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = payload
        result = await server.tool_impact(file_path="tools/registry.mjs")

    md = result["_to_markdown"]
    assert "language not parsed" in md
    assert "No dependents found" not in md


async def test_tool_impact_still_says_no_dependents_for_parsed_file(server: MCPServer) -> None:
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = _impact_payload(dependents=[], doc_references=0)
        result = await server.tool_impact(file_path="src/leaf.py")
    md = result["_to_markdown"]
    assert "No dependents found" in md
    assert "language not parsed" not in md


async def test_tool_impact_says_how_many_direct_dependents_it_left_out(
    server: MCPServer,
) -> None:
    shown = [
        {"name": f"m{n}.py", "path": f"src/m{n}.py", "kind": "file",
         "edge_kind": "imports", "distance": 1}
        for n in range(30)
    ]
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = _impact_payload(
            dependents=shown, total_direct=108, truncated=True
        )
        result = await server.tool_impact(file_path="src/prep/server.py")

    assert "Direct dependents: 108, showing 30" in result["_to_markdown"]
    assert result["total_direct"] == 108
    assert result["truncated"] is True


async def test_tool_impact_says_no_code_dependents_when_only_docs_point_here(
    server: MCPServer,
) -> None:
    payload = _impact_payload(
        target={"name": "notes.md", "file_path": "docs/notes.md",
                "kind": "file", "language": "markdown"},
        dependents=[],
        doc_references=2,
    )
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = payload
        result = await server.tool_impact(file_path="docs/notes.md")

    md = result["_to_markdown"]
    assert "Docs that reference this file: 2" in md
    assert "No code dependents" in md
    assert "no reverse dependencies" not in md


async def test_tool_impact_says_partial_coverage_instead_of_no_dependents(
    server: MCPServer,
) -> None:
    payload = _impact_payload(
        target={"name": "helper.rs", "file_path": "rs/src/helper.rs",
                "kind": "file", "language": "rust"},
        dependents=[],
        doc_references=0,
        dependency_coverage="partial",
        coverage_note="Rust `mod` declarations are not tracked",
    )
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = payload
        result = await server.tool_impact(file_path="rs/src/helper.rs")

    md = result["_to_markdown"]
    assert "no reverse dependencies" not in md
    assert "may be incomplete" in md
    assert "Rust `mod` declarations are not tracked" in md


@pytest.mark.parametrize("direction", ["dependencies", "all"])
async def test_prep_impact_splits_a_comma_separated_edge_kinds_string(
    server: MCPServer, direction: str
) -> None:
    # Joining the characters of "imports" sent edge_kinds=i,m,p,o,r,t,s.
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get, patch.object(
        server, "_resolve_project_id", new_callable=AsyncMock, return_value="proj_test"
    ):
        mock_get.return_value = {"center": None, "nodes": [], "edges": []}
        await server.handle_tools_call({
            "name": "prep_impact",
            "arguments": {"file_path": "pkg/a.py", "direction": direction,
                          "edge_kinds": "imports, calls"},
        })
    urls = [c.args[0] for c in mock_get.call_args_list if "/trace/neighbors/" in c.args[0]]
    assert urls, mock_get.call_args_list
    assert "edge_kinds=imports,calls" in urls[0]


async def test_tool_impact_passes_edge_kinds_to_the_route(server: MCPServer) -> None:
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = _impact_payload()
        await server.tool_impact(file_path="src/a.py", edge_kinds=["imports", "references"])
        url = mock_get.call_args[0][0]
    assert "edge_kinds=imports,references" in url

    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = _impact_payload()
        await server.tool_impact(file_path="src/a.py")
        url = mock_get.call_args[0][0]
    assert "edge_kinds" not in url


async def test_prep_impact_dispatch_forwards_edge_kinds(server: MCPServer) -> None:
    with patch.object(server, "tool_impact", new_callable=AsyncMock) as impact, patch.object(
        server, "_api_get", new_callable=AsyncMock, side_effect=DaemonUnavailableError("down")
    ):
        impact.return_value = {"_to_markdown": "ok"}
        await server.handle_tools_call({
            "name": "prep_impact",
            "arguments": {"file_path": "src/a.py", "edge_kinds": ["imports", "references"]},
        })
    assert impact.call_args.kwargs["edge_kinds"] == ["imports", "references"]


def test_prep_impact_schema_declares_edge_kinds() -> None:
    tool = next(t for t in TOOLS if t["name"] == "prep_impact")
    prop = tool["inputSchema"]["properties"]["edge_kinds"]
    assert prop["type"] == "array"
    assert prop["items"] == {"type": "string"}
    for kind in DEPENDENCY_EDGE_KINDS:
        assert kind in prop["description"]


# ── Daemon routes, unmocked ─────────────────────────────────────────


@pytest.fixture
def client(tmp_path: Path, monkeypatch) -> TestClient:
    import prep.server as server_mod
    import prep.services.project_helpers as ph
    from prep.core.project_registry import ProjectRegistry
    from prep.services.concept_store import ConceptStore
    from prep.services.observation_store import ObservationStore

    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server_mod._registry = reg
    ph._registry = reg
    server_mod._project_indexes.clear()
    server_mod._project_trace_indexes.clear()

    concepts = ConceptStore()
    concepts.init(db_path=tmp_path / "concepts.db")
    observations = ObservationStore()
    observations.init(db_path=tmp_path / "observations.db")
    monkeypatch.setattr("prep.services.concept_store.concept_store", concepts, raising=False)
    monkeypatch.setattr(
        "prep.services.observation_store.observation_store", observations, raising=False
    )
    return TestClient(server_mod.app)


def _project_with_doc_and_odd_edges(client: TestClient, tmp_path: Path) -> str:
    """core.py: one importer, one document reference, one edge of a kind
    that is neither a dependency nor a document."""
    from prep.core.ids import stable_file_node_id
    from prep.core.trace.builder import TraceBuilder

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "core.py").write_text("def helper():\n    return 1\n")
    (repo / "caller.py").write_text("import core\n")
    (repo / "other.py").write_text("X = 1\n")
    (repo / "notes.md").write_text("# Notes\n")
    res = client.post("/projects", json={"path": str(repo), "name": "t", "mode": "embedded"})
    assert res.status_code == 200
    pid = str(res.json()["data"]["project"]["id"])

    TraceBuilder(
        repo_root=repo,
        index_dir=repo / ".sourceprep",
        include_globs=["**/*.py", "**/*.md"],
    ).build()

    res = client.post(f"/projects/{pid}/trace/external-edges", json={"edges": [
        {"source": stable_file_node_id("notes.md"), "target": stable_file_node_id("core.py"),
         "kind": "references", "origin": "test"},
        {"source": stable_file_node_id("other.py"), "target": stable_file_node_id("core.py"),
         "kind": "mentions", "origin": "test"},
    ]})
    assert res.status_code == 200
    assert res.json()["data"]["accepted"] == 2
    return pid


def test_impact_route_filters_by_edge_kind(client: TestClient, tmp_path: Path) -> None:
    pid = _project_with_doc_and_odd_edges(client, tmp_path)
    node = quote("file:core.py", safe="")

    default = client.get(f"/projects/{pid}/trace/impact/{node}?max_hops=1").json()["data"]
    assert sorted(d["path"] for d in default["dependents"]) == ["caller.py"]
    assert default["doc_references"] == 1

    with_docs = client.get(
        f"/projects/{pid}/trace/impact/{node}?max_hops=1&edge_kinds=imports,references"
    ).json()["data"]
    assert sorted(d["path"] for d in with_docs["dependents"]) == ["caller.py", "notes.md"]


def test_pre_edit_brief_counts_the_same_edge_kinds_as_impact(
    client: TestClient, tmp_path: Path
) -> None:
    pid = _project_with_doc_and_odd_edges(client, tmp_path)
    node = quote("file:core.py", safe="")

    impact = client.get(f"/projects/{pid}/trace/impact/{node}?max_hops=1").json()["data"]
    brief = client.get(
        f"/projects/{pid}/pre-edit-brief", params={"path": "core.py"}
    ).json()["data"]
    assert brief["direct_dependents"] == impact["total_dependents"] == 1


def test_brief_and_impact_agree_past_every_cap(client: TestClient, tmp_path: Path) -> None:
    """205 importers, one of them importing core on 60 lines.

    prep_impact capped in-edges at 50 before counting sources and lists at
    most 30; the brief scanned 200 edges and reported "200+". Both now
    count distinct importers first and say what the list leaves out.
    """
    from prep.core.trace.builder import TraceBuilder

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "core.py").write_text("def helper():\n    return 1\n")
    (repo / "big.py").write_text("".join(f"import core  # {n}\n" for n in range(60)))
    for n in range(204):
        (repo / f"dep{n:03d}.py").write_text("import core\n")
    res = client.post("/projects", json={"path": str(repo), "name": "t", "mode": "embedded"})
    assert res.status_code == 200
    pid = str(res.json()["data"]["project"]["id"])
    TraceBuilder(repo_root=repo, index_dir=repo / ".sourceprep", include_globs=["**/*.py"]).build()

    node = quote("file:core.py", safe="")
    impact = client.get(f"/projects/{pid}/trace/impact/{node}?max_hops=1&max_nodes=30")
    impact_data = impact.json()["data"]
    brief = client.get(
        f"/projects/{pid}/pre-edit-brief", params={"path": "core.py"}
    ).json()["data"]

    assert impact_data["total_direct"] == 205
    assert impact_data["truncated"] is True
    assert len(impact_data["dependents"]) == 30
    assert brief["direct_dependents"] == impact_data["total_direct"]
    assert "205 direct dependents" in brief["brief"]
    assert "205+" not in brief["brief"]
