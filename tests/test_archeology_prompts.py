"""Prompts pin the response contract and number source lines (F4)."""
from __future__ import annotations

from prep.core.archeology.prompts import (
    REQUIRED_COORDINATOR_KEYS, REQUIRED_WORKER_KEYS, missing_keys,
    render_coordinator_prompt, render_redteam_prompt, render_worker_prompt,
    source_bundle,
)


def test_source_bundle_numbers_lines_and_sorts_paths() -> None:
    b = source_bundle({"z.py": "x = 1\ny = 2", "a.py": "pass"})
    assert b.index("=== a.py") < b.index("=== z.py")
    assert "    1| x = 1" in b and "    2| y = 2" in b


def test_worker_prompt_names_every_required_key() -> None:
    p = render_worker_prompt(
        cluster_id="c1", cluster_name="net", files={"a.py": "import b"},
        edges=[{"kind": "imports", "source": "file:a.py", "target": "file:b.py"}],
        boundary_surface="def b(): ...",
    )
    for k in REQUIRED_WORKER_KEYS:
        assert f'"{k}"' in p, k
    assert "imports    file:a.py -> file:b.py" in p
    assert "c1-c<N>" in p


def test_coordinator_prompt_carries_absences_and_keys() -> None:
    p = render_coordinator_prompt(
        dossiers=[{"cluster_id": "c1"}], boundary_edges=[],
        absences=[{"claim_id": "c1-c3", "statement": "a calls z"}],
    )
    assert "c1-c3" in p and "(no edges)" in p
    for k in REQUIRED_COORDINATOR_KEYS:
        assert f'"{k}"' in p, k


def test_redteam_prompt_is_bounded() -> None:
    assert "At most 12 questions" in render_redteam_prompt(dossiers=[])


def test_missing_keys_reports_sorted_gaps() -> None:
    assert missing_keys({"name": 1}, frozenset({"name", "claims", "narrative"})) == ["claims", "narrative"]
