"""Regression tests for the augmenter's per-symbol import lookup.

Context (2026-08-26 warp dogfood): `TraceAugmenter._get_file_imports` did a
full linear scan of `nodes` AND a full linear scan of `edges` on *every*
call, and the batched symbol pre-filter (`_augment_symbols_batched`) calls it
once per symbol.  On a repo with 83,177 nodes / 118,918 edges / 66,323
symbols that is ~1.3e10 dict lookups — measured at 11.6 ms/call, i.e. ~13
minutes of pure CPU before the augmenter issued its first LLM request.  The
pipeline looked wedged and starved the daemon's status executor of the GIL.

These tests pin the *complexity* contract (build the lookup once, not once
per symbol) alongside the behavioural contract, so the O(n·m) shape cannot
come back without turning a test red.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock

import pytest

from prep.core.augmenter import TraceAugmenter
from prep.core.llm_client import LLMClient


# ── Instrumented containers ───────────────────────────────────


class CountingList(list):
    """A list that records how many times it has been iterated."""

    def __init__(self, items: List[Any]) -> None:
        super().__init__(items)
        self.iter_count = 0

    def __iter__(self):  # type: ignore[override]
        self.iter_count += 1
        return super().__iter__()


class CountingDict(dict):
    """A dict that records how many times ``.items()`` was walked."""

    def __init__(self, mapping: Dict[str, Any]) -> None:
        super().__init__(mapping)
        self.items_calls = 0

    def items(self):  # type: ignore[override]
        self.items_calls += 1
        return super().items()


# ── Fixtures ──────────────────────────────────────────────────


N_FILES = 12
SYMBOLS_PER_FILE = 5


@pytest.fixture
def augmenter(tmp_path: Path) -> TraceAugmenter:
    idx = tmp_path / "index"
    idx.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    return TraceAugmenter(
        index_dir=idx,
        repo_root=repo,
        llm_client=MagicMock(spec=LLMClient),
    )


def _graph() -> tuple[CountingDict, CountingList, List[str]]:
    """Build a small trace graph: N_FILES files, each importing 3 modules.

    Returns (nodes_by_id, edges, file_paths).
    """
    nodes: Dict[str, Any] = {}
    edges: List[Dict[str, Any]] = []
    file_paths: List[str] = []

    for f in range(N_FILES):
        fp = f"pkg/mod_{f}.py"
        file_paths.append(fp)
        file_id = f"file:{fp}"
        nodes[file_id] = {"id": file_id, "kind": "file", "file_path": fp}

        for s in range(SYMBOLS_PER_FILE):
            sid = f"sym:{fp}:{s}"
            nodes[sid] = {"id": sid, "kind": "symbol", "file_path": fp}

        for imp in (f"os_{f}", f"sys_{f}", f"json_{f}"):
            edges.append({
                "source": file_id,
                "target": f"ext:{imp}",
                "kind": "imports",
                "metadata": {"import": imp},
            })
        # Noise the lookup must ignore.
        edges.append({
            "source": file_id,
            "target": f"file:pkg/mod_{(f + 1) % N_FILES}.py",
            "kind": "calls",
            "metadata": {},
        })

    return CountingDict(nodes), CountingList(edges), file_paths


# ── Behaviour ─────────────────────────────────────────────────


def test_returns_only_import_edges_for_the_requested_file(augmenter: TraceAugmenter) -> None:
    nodes, edges, file_paths = _graph()

    assert augmenter._get_file_imports(file_paths[3], edges, nodes) == "os_3, sys_3, json_3"


def test_returns_empty_string_for_a_path_with_no_file_node(augmenter: TraceAugmenter) -> None:
    nodes, edges, _ = _graph()

    assert augmenter._get_file_imports("pkg/does_not_exist.py", edges, nodes) == ""


def test_caps_the_import_list_at_twenty_entries(augmenter: TraceAugmenter) -> None:
    file_id = "file:big.py"
    nodes = CountingDict({file_id: {"id": file_id, "kind": "file", "file_path": "big.py"}})
    edges = CountingList([
        {"source": file_id, "target": f"ext:m{i}", "kind": "imports",
         "metadata": {"import": f"m{i}"}}
        for i in range(50)
    ])

    result = augmenter._get_file_imports("big.py", edges, nodes)

    assert result.split(", ") == [f"m{i}" for i in range(20)]


def test_tolerates_edges_whose_metadata_is_none(augmenter: TraceAugmenter) -> None:
    file_id = "file:a.py"
    nodes = CountingDict({file_id: {"id": file_id, "kind": "file", "file_path": "a.py"}})
    edges = CountingList([
        {"source": file_id, "target": "ext:x", "kind": "imports", "metadata": None},
        {"source": file_id, "target": "ext:y", "kind": "imports", "metadata": {"import": "y"}},
    ])

    assert augmenter._get_file_imports("a.py", edges, nodes) == "y"


# ── Complexity contract ───────────────────────────────────────


def test_resolving_every_symbol_walks_the_edge_list_a_constant_number_of_times(
    augmenter: TraceAugmenter,
) -> None:
    """The pre-filter calls this once per symbol; it must not rescan per call."""
    nodes, edges, file_paths = _graph()
    symbols = [n for n in nodes.values() if n["kind"] == "symbol"]
    assert len(symbols) == N_FILES * SYMBOLS_PER_FILE

    for node in symbols:
        augmenter._get_file_imports(node["file_path"], edges, nodes)

    assert edges.iter_count <= 2, (
        f"edge list walked {edges.iter_count}x for {len(symbols)} symbols — "
        "the import index is being rebuilt per call (O(n·m))"
    )
    assert nodes.items_calls <= 2, (
        f"node map walked {nodes.items_calls}x for {len(symbols)} symbols — "
        "the file-node lookup is being rebuilt per call (O(n·m))"
    )


def test_index_is_rebuilt_when_the_graph_contents_change(augmenter: TraceAugmenter) -> None:
    """A cached index must not leak across two different graphs."""
    nodes_a, edges_a, paths_a = _graph()
    assert augmenter._get_file_imports(paths_a[0], edges_a, nodes_a) == "os_0, sys_0, json_0"

    file_id = "file:pkg/mod_0.py"
    nodes_b = CountingDict({file_id: {"id": file_id, "kind": "file", "file_path": paths_a[0]}})
    edges_b = CountingList([
        {"source": file_id, "target": "ext:brand_new", "kind": "imports",
         "metadata": {"import": "brand_new"}},
    ])

    assert augmenter._get_file_imports(paths_a[0], edges_b, nodes_b) == "brand_new"
