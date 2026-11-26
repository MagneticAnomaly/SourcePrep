"""Archeology endpoints: pre-flight, consent-gated run, discard (plan O4)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import prep.api.routers.archeology as arch
import prep.server as server
import prep.services.project_helpers as ph
from prep.core.archeology import (
    BLUEPRINTS_FILE,
    MANIFEST_FILE,
    PROTOCOLS_FILE,
    REFLEXION_FILE,
)
from prep.core.project_registry import ProjectRegistry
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


class FakeClient:
    endpoint_id = "ep-1"
    model = "assigned-model"
    provider = "testprov"

    def generate(self, prompt, **kw):  # pragma: no cover — the run is stubbed
        return "{}", 1


@pytest.fixture
def env(tmp_path, monkeypatch):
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

    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    proj = reg.add_project(path=repo, name="probe", mode="custom",
                           config={"index_path": str(idx)})

    monkeypatch.setattr(arch, "_client_for_task", lambda task_id: FakeClient())
    monkeypatch.setattr(arch, "_ui_config", lambda: {"llm_config": {"saved_endpoints": [
        {"id": "ep-1", "name": "Local frontier", "context_window": 1_000_000},
    ]}})
    return TestClient(app), proj.id, idx, repo


def _data(resp):
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["success"], body
    return body["data"]


# ── preflight ────────────────────────────────────────────────────────

def test_preflight_lists_clusters_and_fits(env):
    client, pid, _idx, _repo = env
    d = _data(client.get(f"/projects/{pid}/archeology/preflight"))
    assert len(d["clusters"]) == 2
    assert d["window_tokens"] == 1_000_000
    assert d["fits"] is True and d["reason"] == "ok"
    assert d["total_input_tokens"] > 0
    assert d["endpoint"]["display_name"] == "Local frontier"
    assert "gate" not in d  # archeology has no license gate


def test_preflight_never_names_the_model(env):
    """A1: the endpoint's own name and window, never the vendor model id."""
    client, pid, _idx, _repo = env
    body = client.get(f"/projects/{pid}/archeology/preflight").text
    assert "assigned-model" not in body


def test_preflight_refuses_when_the_window_is_unknown(env, monkeypatch):
    client, pid, _idx, _repo = env
    monkeypatch.setattr(arch, "_ui_config", lambda: {"llm_config": {"saved_endpoints": [
        {"id": "ep-1", "name": "Local frontier"},
    ]}})
    d = _data(client.get(f"/projects/{pid}/archeology/preflight"))
    assert d["window_tokens"] is None
    assert d["fits"] is False and d["reason"] == "window_unknown"


def test_preflight_flags_clusters_that_cannot_fit(env, monkeypatch):
    client, pid, _idx, _repo = env
    monkeypatch.setattr(arch, "_ui_config", lambda: {"llm_config": {"saved_endpoints": [
        {"id": "ep-1", "name": "Tiny", "context_window": 5_000},
    ]}})
    d = _data(client.get(f"/projects/{pid}/archeology/preflight"))
    assert d["fits"] is False
    assert any(c["parts_needed"] != 1 for c in d["clusters"])


def test_preflight_prefers_the_listed_model_window(env, monkeypatch):
    client, pid, _idx, _repo = env
    monkeypatch.setattr(arch, "_ui_config", lambda: {"llm_config": {"saved_endpoints": [
        {"id": "ep-1", "name": "Local frontier", "context_window": 8_000,
         "models": [{"name": "assigned-model", "context_length": 400_000}]},
    ]}})
    assert _data(client.get(f"/projects/{pid}/archeology/preflight"))["window_tokens"] == 400_000


# ── run ──────────────────────────────────────────────────────────────

def _run_body(**over):
    body = {"consent": {"origin": "public repo", "acknowledged": True},
            "token_ceiling": 5_000_000, "resolution": 0.8}
    body.update(over)
    return body


def test_run_refuses_without_consent(env):
    client, pid, _idx, _repo = env
    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body(consent=None))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ARCHEOLOGY_CONSENT_REQUIRED"


def test_run_refuses_when_consent_is_not_acknowledged(env):
    client, pid, _idx, _repo = env
    r = client.post(f"/projects/{pid}/archeology/run",
                    json=_run_body(consent={"origin": "x", "acknowledged": False}))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ARCHEOLOGY_CONSENT_REQUIRED"


def test_run_refuses_without_a_ceiling(env):
    client, pid, _idx, _repo = env
    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body(token_ceiling=0))
    assert r.json()["error"]["code"] == "ARCHEOLOGY_CEILING_REQUIRED"


def test_run_refuses_when_no_model_is_assigned(env, monkeypatch):
    client, pid, _idx, _repo = env
    monkeypatch.setattr(arch, "_client_for_task", lambda task_id: None)
    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body())
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ARCHEOLOGY_NO_MODEL"


def test_run_does_not_consult_the_license_tier(env, monkeypatch):
    """A Free install gets as far as the size check, like any other tier."""
    from prep.core.feature_gate import clear_license_cache
    client, pid, _idx, _repo = env
    monkeypatch.setenv("PREP_TIER", "free")
    clear_license_cache()
    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body(window_tokens=5_000))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ARCHEOLOGY_DOES_NOT_FIT"


def test_run_refuses_when_a_cluster_does_not_fit(env, monkeypatch):
    client, pid, _idx, _repo = env
    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body(window_tokens=5_000))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ARCHEOLOGY_DOES_NOT_FIT"


def test_run_starts_the_build_and_records_consent(env, monkeypatch):
    client, pid, _idx, _repo = env
    captured = {}

    def fake_start(project_id, build_type, worker):
        captured["project_id"], captured["build_type"] = project_id, build_type
        return True

    from prep.services import build_orchestrator as bo
    monkeypatch.setattr(bo.build_orchestrator, "start", fake_start)
    d = _data(client.post(f"/projects/{pid}/archeology/run", json=_run_body()))
    assert d["started"] is True and d["clusters"] == 2
    assert captured["project_id"] == pid
    assert captured["build_type"] is bo.BuildType.ARCHEOLOGY


def test_run_stores_a_supplied_window_on_the_endpoint(env, monkeypatch):
    client, pid, _idx, _repo = env
    cfg = {"llm_config": {"saved_endpoints": [{"id": "ep-1", "name": "Local frontier"}]}}
    saved = {}
    monkeypatch.setattr(arch, "_ui_config", lambda: cfg)
    monkeypatch.setattr(arch, "_save_ui_config", lambda c: saved.update(c))
    from prep.services import build_orchestrator as bo
    monkeypatch.setattr(bo.build_orchestrator, "start", lambda *a, **k: True)

    client.post(f"/projects/{pid}/archeology/run", json=_run_body(window_tokens=1_000_000))
    assert saved["llm_config"]["saved_endpoints"][0]["context_window"] == 1_000_000


def test_run_refuses_a_second_concurrent_build(env, monkeypatch):
    client, pid, _idx, _repo = env
    from prep.services import build_orchestrator as bo
    monkeypatch.setattr(bo.build_orchestrator, "start", lambda *a, **k: False)
    r = client.post(f"/projects/{pid}/archeology/run", json=_run_body())
    assert r.json()["error"]["code"] == "ARCHEOLOGY_ALREADY_RUNNING"


# ── discard ──────────────────────────────────────────────────────────

def test_discard_removes_the_four_files(env):
    client, pid, idx, _repo = env
    for name in (BLUEPRINTS_FILE, PROTOCOLS_FILE, REFLEXION_FILE, MANIFEST_FILE):
        (idx / name).write_text("{}")
    d = _data(client.post(f"/projects/{pid}/archeology/discard"))
    assert sorted(d["removed"]) == sorted(
        [BLUEPRINTS_FILE, PROTOCOLS_FILE, REFLEXION_FILE, MANIFEST_FILE])
    assert not any((idx / n).exists()
                   for n in (BLUEPRINTS_FILE, PROTOCOLS_FILE, REFLEXION_FILE, MANIFEST_FILE))


def test_discard_is_idempotent(env):
    client, pid, _idx, _repo = env
    assert _data(client.post(f"/projects/{pid}/archeology/discard"))["removed"] == []


def test_discard_leaves_the_rest_of_the_index_alone(env):
    client, pid, idx, _repo = env
    (idx / BLUEPRINTS_FILE).write_text("{}")
    client.post(f"/projects/{pid}/archeology/discard")
    assert (idx / "trace_edges.jsonl").is_file()
    assert (idx / "trace_manifest.json").is_file()


def test_archeology_is_open_on_every_tier():
    """Paid tiers add convenience and hosted services, never capabilities."""
    from prep.core.feature_gate import FEATURE_TIERS, Tier
    assert FEATURE_TIERS["archeology"] == Tier.FREE


def test_discard_refuses_while_a_build_is_running(env, monkeypatch):
    """Deleting the outputs under a live build leaves a half-written snapshot."""
    client, pid, idx, _repo = env
    (idx / BLUEPRINTS_FILE).write_text("{}")
    from prep.services import build_orchestrator as bo
    monkeypatch.setattr(bo.build_orchestrator, "is_active", lambda *a, **k: True)
    r = client.post(f"/projects/{pid}/archeology/discard")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "ARCHEOLOGY_RUNNING"
    assert (idx / BLUEPRINTS_FILE).is_file()


# ── snapshot (the panel's data) ──────────────────────────────────────

def _seed_snapshot(idx):
    (idx / BLUEPRINTS_FILE).write_text(
        json.dumps({"cluster_id": "c1", "name": "Networking", "state": "complete",
                    "member_files": ["net/a.py"], "narrative": "a very long story",
                    "state_machine": [], "workarounds": [], "claims": []}) + "\n"
        + json.dumps({"cluster_id": "c2", "name": "Storage", "state": "complete",
                      "member_files": ["store/x.py"], "narrative": "another story",
                      "state_machine": [], "workarounds": [], "claims": []}) + "\n")
    (idx / PROTOCOLS_FILE).write_text(
        json.dumps({"protocol_id": "x-1", "name": "tick", "kind": "event",
                    "ingress_cluster": "c1", "egress_cluster": "c2", "verdict": "verified"}) + "\n")
    (idx / REFLEXION_FILE).write_text(json.dumps({"convergence_rate": 0.5, "per_cluster": {}}))
    (idx / MANIFEST_FILE).write_text(json.dumps({
        "started": "s", "finished": "f", "executive": "two halves",
        "model_name": "some-vendor-model", "coordinator_model_name": "another-one",
        "provider": "vendor", "endpoint_id": "ep-1",
    }))


def test_snapshot_returns_the_store_for_the_panel(env):
    client, pid, idx, _repo = env
    _seed_snapshot(idx)
    d = _data(client.get(f"/projects/{pid}/archeology/snapshot"))
    assert [x["cluster_id"] for x in d["dossiers"]] == ["c1", "c2"]
    assert d["protocols"][0]["verdict"] == "verified"
    assert d["audit"]["convergence_rate"] == 0.5
    assert d["manifest"]["executive"] == "two halves"


def test_snapshot_omits_narratives_unless_asked(env):
    client, pid, idx, _repo = env
    _seed_snapshot(idx)
    d = _data(client.get(f"/projects/{pid}/archeology/snapshot"))
    assert all("narrative" not in x for x in d["dossiers"])
    full = _data(client.get(f"/projects/{pid}/archeology/snapshot?include_narrative=true"))
    assert full["dossiers"][0]["narrative"] == "a very long story"


def test_snapshot_never_returns_model_identity(env):
    """A1: provenance lives in the manifest; nothing rendering-bound needs it."""
    client, pid, idx, _repo = env
    _seed_snapshot(idx)
    body = client.get(f"/projects/{pid}/archeology/snapshot").text
    assert "some-vendor-model" not in body
    assert "another-one" not in body


def test_snapshot_is_empty_but_valid_without_a_run(env):
    client, pid, _idx, _repo = env
    d = _data(client.get(f"/projects/{pid}/archeology/snapshot"))
    assert d == {"dossiers": [], "protocols": [], "audit": None, "manifest": {}, "stale": False}
