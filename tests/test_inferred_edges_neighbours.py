"""H4.1 (plan O7) — incremental inferred edges revisit parser neighbours.

An inferred edge is a claim about a pair of files. When one side changes, the
other side's inference can go stale even though its own bytes did not move.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from prep.core.inferred_edges import InferredEdgesAnalyzer
from prep.services.pipeline.changeset import Changeset


@pytest.fixture
def analyzer(tmp_path: Path) -> InferredEdgesAnalyzer:
    repo, idx = tmp_path / "repo", tmp_path / "idx"
    repo.mkdir()
    idx.mkdir()
    llm = MagicMock()
    llm.model, llm.provider = "test-model", "test"
    return InferredEdgesAnalyzer(index_dir=idx, repo_root=repo, llm_client=llm,
                                 batch_profile=None)


def _changeset(modified=("b.py",), unchanged=("a.py", "c.py")):
    return Changeset(
        added=frozenset(), modified=frozenset(modified), deleted=frozenset(),
        unchanged=frozenset(unchanged), run_id="r1", base_run_id=None,
    )


def _nodes(*paths):
    return [{"kind": "file", "file_path": p, "language": "python"} for p in paths]


EDGES = [
    {"source": "file:a.py", "target": "file:b.py", "kind": "imports"},
    {"source": "file:b.py", "target": "file:c.py", "kind": "calls"},
    {"source": "file:d.py", "target": "file:e.py", "kind": "imports"},
]


def test_neighbours_are_found_in_both_directions(analyzer):
    analyzer.changeset = _changeset(modified=("b.py",), unchanged=("a.py", "c.py"))
    assert analyzer._neighbour_files(EDGES) == {"a.py", "c.py"}


def test_changed_files_are_not_their_own_neighbours(analyzer):
    analyzer.changeset = _changeset(modified=("a.py", "b.py"), unchanged=("c.py",))
    assert analyzer._neighbour_files(EDGES) == {"c.py"}


def test_files_outside_the_changed_neighbourhood_are_untouched(analyzer):
    analyzer.changeset = _changeset(modified=("b.py",), unchanged=("d.py", "e.py"))
    assert "d.py" not in analyzer._neighbour_files(EDGES)
    assert "e.py" not in analyzer._neighbour_files(EDGES)


def test_no_changeset_means_no_neighbour_expansion(analyzer):
    """Without a changeset should_process already returns True for everything."""
    assert analyzer._neighbour_files(EDGES) == set()


def test_an_empty_changeset_expands_nothing(analyzer):
    analyzer.changeset = _changeset(modified=(), unchanged=("a.py", "b.py", "c.py"))
    assert analyzer._neighbour_files(EDGES) == set()


def test_unchanged_neighbour_is_still_analysed(analyzer):
    analyzer.changeset = _changeset(modified=("b.py",), unchanged=("a.py", "c.py", "e.py"))
    picked = {n["file_path"]
              for n in analyzer._files_to_analyze(_nodes("a.py", "b.py", "c.py", "e.py"), EDGES)}
    assert picked == {"a.py", "b.py", "c.py"}
    assert "e.py" not in picked  # not adjacent to anything that changed


def test_inferred_edges_do_not_widen_the_neighbourhood(analyzer):
    """Only parser edges expand the set, or each run grows its own input."""
    analyzer.changeset = _changeset(modified=("b.py",), unchanged=("a.py", "c.py", "z.py"))
    inferred = [{"source": "file:b.py", "target": "file:z.py", "kind": "calls"}]
    picked = {n["file_path"]
              for n in analyzer._files_to_analyze(_nodes("a.py", "b.py", "c.py", "z.py"), EDGES)}
    assert "z.py" not in picked
    # ...and it *would* be picked if the inferred edge were fed in as a parser edge
    assert "z.py" in analyzer._neighbour_files(EDGES + inferred)


def test_the_profile_gate_still_rejects_a_neighbour(analyzer):
    class Gate:
        def allows(self, fp):
            return fp != "a.py"

    analyzer.changeset = _changeset(modified=("b.py",), unchanged=("a.py", "c.py"))
    analyzer.profile_gate = Gate()
    picked = {n["file_path"]
              for n in analyzer._files_to_analyze(_nodes("a.py", "b.py", "c.py"), EDGES)}
    assert picked == {"b.py", "c.py"}


def test_full_rebuild_still_analyses_everything(analyzer):
    picked = {n["file_path"]
              for n in analyzer._files_to_analyze(_nodes("a.py", "b.py", "e.py"), EDGES)}
    assert picked == {"a.py", "b.py", "e.py"}
