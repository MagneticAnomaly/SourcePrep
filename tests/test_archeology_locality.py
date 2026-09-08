"""Archeology honours the model-locality gate.

Archeology sends a project's *entire source* to the assigned endpoint — more
than any of the 15 stages. The gate that main added
(``orchestrator._locality_gate_blocks``) runs on the 15-stage group entry
points, and archeology goes through ``BuildOrchestrator.start`` instead, so
without this it was the widest hole in that control.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import prep.api.routers.archeology as arch
import prep.server as server
import prep.services.project_helpers as ph
from prep.core.archeology.build import ArcheologyBuild, assert_local_models
from prep.core.archeology.models import ConsentRecord
from prep.core.model_locality import CloudModelBlockedError
from prep.core.project_registry import ProjectRegistry
from prep.core.team_config import TEAM_CONFIG_REL_PATH
from prep.server import app

FILES = ["net/a.py", "net/b.py", "net/c.py", "store/x.py", "store/y.py", "store/z.py"]
EDGES = [
    {"source": "file:net/a.py", "target": "file:net/b.py", "kind": "imports"},
    {"source": "file:net/b.py", "target": "file:net/c.py", "kind": "imports"},
    {"source": "file:net/c.py", "target": "file:net/a.py", "kind": "calls"},
    {"source": "file:store/x.py", "target": "file:store/y.py", "kind": "imports"},
    {"source": "file:store/y.py", "target": "file:store/z.py", "kind": "imports"},
    {"source": "file:store/z.py", "target": "file:store/x.py", "kind": "calls"},
    {"source": "file:net/a.py", "target": "file:store/x.py", "kind": "imports"},
]


def _payload():
    """One body that satisfies both the worker and the coordinator contract."""
    from prep.core.archeology.prompts import (
        REQUIRED_COORDINATOR_KEYS,
        REQUIRED_WORKER_KEYS,
    )
    p = {k: [] for k in REQUIRED_WORKER_KEYS | REQUIRED_COORDINATOR_KEYS}
    p.update({"name": "n", "summary": "s", "component_status": "complete",
              "data_flow": "d", "tech_debt_summary": None, "glossary": {},
              "narrative": "n", "naming": {}, "executive": "e"})
    return json.dumps(p)


class Client:
    def __init__(self, provider="ollama", model="local-model", url="http://localhost:11434"):
        self.provider, self.model, self.endpoint_url = provider, model, url
        self.endpoint_id = "ep-1"
        self.calls = 0

    def generate(self, prompt, **kw):
        self.calls += 1
        return _payload(), 1


LOCAL = dict(provider="ollama", model="local-model", url="http://localhost:11434")
CLOUD_TAG = dict(provider="ollama", model="local-model:cloud", url="http://localhost:11434")
REMOTE_HOST = dict(provider="ollama", model="local-model", url="http://10.0.0.5:11434")
VENDOR = dict(provider="anthropic", model="some-model", url="https://api.example.com")


def _tree(tmp_path, require_local: bool):
    repo, idx = tmp_path / "repo", tmp_path / "idx"
    idx.mkdir()
    for f in FILES:
        p = repo / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# f\ndef go():\n    return 1\n")
    (idx / "trace_manifest.json").write_text(json.dumps({"file_hashes": {f: "h" for f in FILES}}))
    with open(idx / "trace_edges.jsonl", "w") as fh:
        for e in EDGES:
            fh.write(json.dumps(e) + "\n")
    if require_local:
        cfg = repo / TEAM_CONFIG_REL_PATH
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(json.dumps({"admin_policy": {"model": {"require_local_models": True}}}))
    return repo, idx


# ── the primitive ────────────────────────────────────────────────────

def test_opted_in_project_refuses_a_cloud_tagged_model(tmp_path):
    repo, _idx = _tree(tmp_path, require_local=True)
    with pytest.raises(CloudModelBlockedError):
        assert_local_models(repo, {"archeology.subsystem": Client(**CLOUD_TAG)})


def test_opted_in_project_refuses_a_non_loopback_endpoint(tmp_path):
    repo, _idx = _tree(tmp_path, require_local=True)
    with pytest.raises(CloudModelBlockedError):
        assert_local_models(repo, {"archeology.subsystem": Client(**REMOTE_HOST)})


def test_opted_in_project_refuses_a_vendor_provider(tmp_path):
    repo, _idx = _tree(tmp_path, require_local=True)
    with pytest.raises(CloudModelBlockedError):
        assert_local_models(repo, {"archeology.protocol": Client(**VENDOR)})


def test_opted_in_project_accepts_a_provably_local_target(tmp_path):
    repo, _idx = _tree(tmp_path, require_local=True)
    assert_local_models(repo, {"archeology.subsystem": Client(**LOCAL)})


def test_a_project_that_has_not_opted_in_is_left_alone(tmp_path):
    repo, _idx = _tree(tmp_path, require_local=False)
    assert_local_models(repo, {"archeology.subsystem": Client(**VENDOR)})


def test_every_task_is_checked_not_just_the_first(tmp_path):
    repo, _idx = _tree(tmp_path, require_local=True)
    with pytest.raises(CloudModelBlockedError) as exc:
        assert_local_models(repo, {
            "archeology.subsystem": Client(**LOCAL),
            "archeology.protocol": Client(**VENDOR),
        })
    assert "archeology.protocol" in str(exc.value)


def test_none_clients_are_skipped(tmp_path):
    repo, _idx = _tree(tmp_path, require_local=True)
    assert_local_models(repo, {"archeology.redteam": None})


# ── the build refuses before the first call ──────────────────────────

def _build(repo, idx, client):
    return ArcheologyBuild(
        idx_dir=idx, repo_root=repo,
        worker_client_factory=lambda: client,
        coordinator_client_factory=lambda: client,
        token_ceiling=10**7,
        consent=ConsentRecord("2026-09-08T00:00:00Z", "probe", "local"),
        cancel=threading.Event(),
    )


def test_build_refuses_before_spending_anything(tmp_path):
    repo, idx = _tree(tmp_path, require_local=True)
    cloud = Client(**CLOUD_TAG)
    with pytest.raises(CloudModelBlockedError):
        _build(repo, idx, cloud).run()
    assert cloud.calls == 0
    # Nothing was written either — no partial snapshot to mistake for a real one.
    assert not (idx / "trace_subsystem_blueprints.jsonl").exists()
    assert not (idx / "trace_archeology_manifest.json").exists()


def test_build_proceeds_for_a_project_that_has_not_opted_in(tmp_path):
    repo, idx = _tree(tmp_path, require_local=False)
    cloud = Client(**CLOUD_TAG)
    _build(repo, idx, cloud).run()
    assert cloud.calls > 0


# ── the router refuses with a usable error ───────────────────────────

@pytest.fixture
def env(tmp_path, monkeypatch):
    repo, idx = _tree(tmp_path, require_local=True)
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    proj = reg.add_project(path=repo, name="host-scope", mode="custom",
                           config={"index_path": str(idx)})
    monkeypatch.setattr(arch, "_ui_config", lambda: {"llm_config": {"saved_endpoints": [
        {"id": "ep-1", "name": "Frontier", "context_window": 1_000_000},
    ]}})
    monkeypatch.setattr(arch, "_gate", lambda: {"allowed": True, "tier": "pro", "current_tier": "pro"})
    return TestClient(app), proj.id


def _run_body():
    return {"consent": {"origin": "this machine", "acknowledged": True},
            "token_ceiling": 5_000_000, "resolution": 0.8}


def test_run_refuses_a_nonlocal_model_with_a_clear_code(env, monkeypatch):
    client, pid = env
    monkeypatch.setattr(arch, "_client_for_task", lambda t: Client(**CLOUD_TAG))
    from prep.services import build_orchestrator as bo
    started = []
    monkeypatch.setattr(bo.build_orchestrator, "start", lambda *a, **k: started.append(a) or True)

    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body())
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ARCHEOLOGY_NONLOCAL_MODEL"
    assert started == []  # the build never started


def test_run_allows_a_provably_local_model(env, monkeypatch):
    client, pid = env
    monkeypatch.setattr(arch, "_client_for_task", lambda t: Client(**LOCAL))
    from prep.services import build_orchestrator as bo
    monkeypatch.setattr(bo.build_orchestrator, "start", lambda *a, **k: True)
    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body())
    assert r.status_code == 200, r.text


# ── preflight tells the user before it quotes a cost ─────────────────

def test_preflight_reports_the_locality_requirement(env, monkeypatch):
    client, pid = env
    monkeypatch.setattr(arch, "_client_for_task", lambda t: Client(**CLOUD_TAG))
    d = client.get(f"/projects/{pid}/archeology/preflight").json()["data"]
    assert d["locality"]["required"] is True
    assert d["locality"]["satisfied"] is False
    assert d["locality"]["detail"]
    assert d["locality"]["tasks"] == ["archeology.protocol", "archeology.redteam",
                                      "archeology.subsystem"]
    assert d["fits"] is False  # never offer Authorize on a blocked project


def test_preflight_never_names_the_model_when_refusing_on_locality(env, monkeypatch):
    """A1 holds on the refusal path too — CloudModelBlockedError names the model."""
    client, pid = env
    monkeypatch.setattr(arch, "_client_for_task", lambda t: Client(**VENDOR))
    body = client.get(f"/projects/{pid}/archeology/preflight").text
    assert "some-model" not in body


def test_preflight_is_quiet_for_a_project_without_the_policy(tmp_path, monkeypatch):
    repo, idx = _tree(tmp_path, require_local=False)
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    proj = reg.add_project(path=repo, name="ordinary", mode="custom",
                           config={"index_path": str(idx)})
    monkeypatch.setattr(arch, "_client_for_task", lambda t: Client(**CLOUD_TAG))
    monkeypatch.setattr(arch, "_ui_config", lambda: {"llm_config": {"saved_endpoints": [
        {"id": "ep-1", "name": "Frontier", "context_window": 1_000_000}]}})
    monkeypatch.setattr(arch, "_gate", lambda: {"allowed": True, "tier": "pro", "current_tier": "pro"})
    d = TestClient(app).get(f"/projects/{proj.id}/archeology/preflight").json()["data"]
    assert d["locality"]["required"] is False
    assert d["locality"]["satisfied"] is True
    assert d["fits"] is True


def test_the_build_arms_the_per_call_gate_on_its_clients(tmp_path):
    """Config can change under a long run; the wire is the last defence."""
    repo, idx = _tree(tmp_path, require_local=True)
    local = Client(**LOCAL)
    _build(repo, idx, local).run()
    assert local.require_local_models is True


def test_an_unrestricted_project_leaves_the_per_call_gate_off(tmp_path):
    repo, idx = _tree(tmp_path, require_local=False)
    local = Client(**LOCAL)
    _build(repo, idx, local).run()
    assert getattr(local, "require_local_models", False) is False


def test_run_refusal_never_names_the_model(env, monkeypatch):
    client, pid = env
    monkeypatch.setattr(arch, "_client_for_task", lambda t: Client(**VENDOR))
    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body())
    assert r.status_code == 409
    assert "some-model" not in r.text
    assert r.json()["error"]["details"]["tasks"]
