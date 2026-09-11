"""S4 — `pipeline_mode` and the auto-rebuild guard.

A reverse-engineering project is a snapshot of a tree someone else wrote. It
must not rebuild itself when files move: archeology is expensive, consent is
recorded per run, and a watcher firing a frontier build off a `git pull` is
exactly the surprise the consent gate exists to prevent (addendum B6).

The key is `pipeline_mode`. `mode` already means index location — standalone /
embedded / custom — and overloading it would be a silent trap (B7).
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.core.project_registry import ProjectRegistry
from prep.server import app


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    return TestClient(app)


def _create(client: TestClient, tmp_path: Path, name: str = "proj") -> str:
    repo = tmp_path / name
    repo.mkdir(parents=True, exist_ok=True)
    r = client.post("/projects", json={"path": str(repo), "name": name, "mode": "standalone"})
    assert r.status_code == 200, r.text
    return r.json()["data"]["project"]["id"]


def _get_config(client: TestClient, pid: str) -> dict:
    r = client.get(f"/projects/{pid}")
    assert r.status_code == 200, r.text
    return r.json()["data"]["project"]["config"]


def _put(client: TestClient, pid: str, config: dict):
    return client.put(f"/projects/{pid}", json={"config": config})


# ── the default ──────────────────────────────────────────────────────

def test_a_new_project_is_a_production_project(client, tmp_path):
    pid = _create(client, tmp_path)
    assert _get_config(client, pid)["pipeline_mode"] == "production"


def test_pipeline_mode_is_its_own_key_not_an_overload_of_mode(client, tmp_path):
    """`mode` means index location. Conflating the two would be a silent trap."""
    pid = _create(client, tmp_path)
    r = client.get(f"/projects/{pid}")
    project = r.json()["data"]["project"]
    assert project["mode"] == "standalone"              # index location
    assert project["config"]["pipeline_mode"] == "production"  # pipeline shape


# ── the guard ────────────────────────────────────────────────────────

def test_switching_to_reverse_engineer_turns_auto_rebuild_off(client, tmp_path):
    pid = _create(client, tmp_path)
    r = _put(client, pid, {"pipeline_mode": "reverse_engineer"})
    assert r.status_code == 200, r.text
    cfg = _get_config(client, pid)
    assert cfg["pipeline_mode"] == "reverse_engineer"
    assert cfg["auto_rebuild"]["enabled"] is False


def test_auto_rebuild_cannot_be_turned_back_on_in_reverse_engineer_mode(client, tmp_path):
    pid = _create(client, tmp_path)
    _put(client, pid, {"pipeline_mode": "reverse_engineer"})

    r = _put(client, pid, {"auto_rebuild": {"enabled": True}})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "AUTO_REBUILD_NOT_ALLOWED"
    assert _get_config(client, pid)["auto_rebuild"]["enabled"] is False


def test_enabling_both_in_one_request_is_still_refused(client, tmp_path):
    """The guard reads the incoming mode, not only the stored one."""
    pid = _create(client, tmp_path)
    r = _put(client, pid, {"pipeline_mode": "reverse_engineer", "auto_rebuild": {"enabled": True}})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "AUTO_REBUILD_NOT_ALLOWED"


def test_a_production_project_may_still_enable_auto_rebuild(client, tmp_path):
    pid = _create(client, tmp_path)
    assert _put(client, pid, {"auto_rebuild": {"enabled": True}}).status_code == 200
    assert _get_config(client, pid)["auto_rebuild"]["enabled"] is True


def test_switching_back_to_production_lifts_the_guard(client, tmp_path):
    pid = _create(client, tmp_path)
    _put(client, pid, {"pipeline_mode": "reverse_engineer"})
    assert _put(client, pid, {"pipeline_mode": "production"}).status_code == 200
    assert _put(client, pid, {"auto_rebuild": {"enabled": True}}).status_code == 200


def test_an_unknown_pipeline_mode_is_rejected(client, tmp_path):
    pid = _create(client, tmp_path)
    r = _put(client, pid, {"pipeline_mode": "whatever"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


# ── the watcher ──────────────────────────────────────────────────────

def test_the_watcher_refuses_to_start_for_a_reverse_engineer_project(client, tmp_path):
    pid = _create(client, tmp_path)
    _put(client, pid, {"pipeline_mode": "reverse_engineer"})
    r = client.post(f"/projects/{pid}/watch/start")
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "AUTO_REBUILD_NOT_ALLOWED"
