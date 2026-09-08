"""Tests for the pre-edit brief endpoint (Phase 151 §6 — passive safety net).

One line of injected context when an agent is about to edit a file:
direct dependents, hub flag, anchored active concepts, anchored fresh
observations. Empty brief when there is nothing notable (quiet mode).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from fastapi.testclient import TestClient

import prep.server as server
from prep.server import app


def _setup_client(tmp_path: Path, monkeypatch) -> TestClient:
    """Fresh registry + stores rooted in tmp_path; project with trace data."""
    from prep.core.project_registry import ProjectRegistry
    import prep.services.project_helpers as ph

    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    server._project_trace_indexes.clear()

    monkeypatch.setattr(
        "prep.services.concept_store.concept_store",
        _make_concept_store(tmp_path),
        raising=False,
    )
    monkeypatch.setattr(
        "prep.services.observation_store.observation_store",
        _make_observation_store(tmp_path),
        raising=False,
    )
    return TestClient(app)


def _make_concept_store(tmp_path: Path):
    from prep.services.concept_store import ConceptStore

    store = ConceptStore()
    store.init(db_path=tmp_path / "concepts.db")
    return store


def _make_observation_store(tmp_path: Path):
    from prep.services.observation_store import ObservationStore

    store = ObservationStore()
    store.init(db_path=tmp_path / "observations.db")
    return store


def _add_project(client: TestClient, repo_root: Path) -> str:
    res = client.post(
        "/projects", json={"path": str(repo_root), "name": "t", "mode": "embedded"}
    )
    assert res.status_code == 200
    return str(res.json()["data"]["project"]["id"])


def _brief(client: TestClient, project_id: str, path: str) -> Dict[str, Any]:
    res = client.get(f"/projects/{project_id}/pre-edit-brief", params={"path": path})
    assert res.status_code == 200
    return res.json()["data"]


def test_brief_empty_when_nothing_notable(tmp_path: Path, monkeypatch) -> None:
    """Quiet mode: an isolated file with no dependents/concepts/observations
    produces an empty brief the hook can stay silent on."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "isolated.py").write_text("x = 1\n")
    client = _setup_client(tmp_path, monkeypatch)
    pid = _add_project(client, repo)

    data = _brief(client, pid, "isolated.py")
    assert data["brief"] == ""
    assert data["direct_dependents"] == 0
    assert data["hub"] is False


def test_brief_reports_dependents_and_concepts(tmp_path: Path, monkeypatch) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "hub.py").write_text("def core():\n    return 1\n")
    (repo / "caller_a.py").write_text("from hub import core\n")
    (repo / "caller_b.py").write_text("from hub import core\n")
    client = _setup_client(tmp_path, monkeypatch)
    pid = _add_project(client, repo)

    # Trace data: caller_* import hub.py (direct dependents)
    from prep.core.ids import stable_file_node_id
    from prep.core.trace.builder import TraceBuilder

    TraceBuilder(repo_root=repo, index_dir=repo / ".sourceprep").build()

    # Concept anchored to hub.py
    from prep.services.concept_store import concept_store

    concept_store.save(project_id=pid, title="Hub invariants", content="Hub must stay stable",
                       category="architecture", status="active",
                       anchors=["hub.py"], kind="concept")

    # Observation anchored to hub.py
    from prep.services.observation_store import observation_store

    observation_store.save(pid, "hub.py renamed twice — careful", file_path="hub.py")

    data = _brief(client, pid, "hub.py")
    assert data["direct_dependents"] >= 1
    assert data["hub"] is False  # 2 dependents < threshold 10
    assert any(c["title"] == "Hub invariants" for c in data["concepts"])
    assert data["observations"] == 1
    assert "hub.py" in data["brief"]
    assert "Hub invariants" in data["brief"]

    # Absolute path under the project root relativizes
    data_abs = _brief(client, pid, str(repo / "hub.py"))
    assert data_abs["direct_dependents"] == data["direct_dependents"]


def test_brief_ignores_doc_reference_edges(tmp_path: Path, monkeypatch) -> None:
    """Doc cross-references must not count as dependents (bug-6.2 class):
    a live corpus has thousands of doc->code 'references' edges that
    would dominate the brief and the HUB threshold."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "hub.py").write_text("def core():\n    return 1\n")
    (repo / "caller.py").write_text("from hub import core\n")
    client = _setup_client(tmp_path, monkeypatch)
    pid = _add_project(client, repo)

    from prep.core.trace.builder import TraceBuilder

    TraceBuilder(repo_root=repo, index_dir=repo / ".sourceprep").build()

    # A 'references' edge into hub.py must not be counted as a dependent.
    from prep.core.ids import stable_file_node_id

    res = client.post(f"/projects/{pid}/trace/external-edges", json={
        "edges": [
            {"source": stable_file_node_id("caller.py"),
             "target": stable_file_node_id("hub.py"),
             "kind": "references", "origin": "test"},
        ],
    })
    assert res.status_code == 200

    data = _brief(client, pid, "hub.py")
    # One real import dependent; the references edge counts for nothing.
    assert data["direct_dependents"] == 1
    assert data["hub"] is False
    assert "caller.py" in data["brief"]
    assert data["brief"].count("caller") == 1


def test_brief_flags_hub(tmp_path: Path, monkeypatch) -> None:
    """At/above the in-degree threshold the brief leads with HUB."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "hub.py").write_text("def core():\n    return 1\n")
    for i in range(12):
        (repo / f"caller_{i}.py").write_text("from hub import core\n")
    client = _setup_client(tmp_path, monkeypatch)
    pid = _add_project(client, repo)

    from prep.core.trace.builder import TraceBuilder

    TraceBuilder(repo_root=repo, index_dir=repo / ".sourceprep").build()

    data = _brief(client, pid, "hub.py")
    assert data["hub"] is True
    assert data["direct_dependents"] >= 10
    assert data["brief"].startswith("hub.py: HUB file")