"""The Free tier has no project limit (decision D9, 2026-07-17).

SourcePrep is open source and every tier gets unlimited projects
(docs/Phase142_OSS-First/OPEN_CORE_SPLIT.md). These tests drive the project
routes as a Free-tier user, which is what a fresh install is. The rest of the
suite runs at Pro (tests/conftest.py), so it would not notice a limit coming
back.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.api.envelope import ApiException
from prep.core.feature_gate import clear_license_cache
from prep.core.project_registry import ProjectRegistry
from prep.server import app


@pytest.fixture(autouse=True)
def _free_tier(monkeypatch):
    """Run as a fresh install: no license, Free tier."""
    monkeypatch.setenv("PREP_TIER", "free")
    monkeypatch.setenv("PREP_DEV_MODE", "1")
    clear_license_cache()
    yield
    clear_license_cache()


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    return TestClient(app)


def _create(client: TestClient, tmp_path: Path, name: str) -> str:
    repo = tmp_path / name
    repo.mkdir(parents=True, exist_ok=True)
    r = client.post("/projects", json={"path": str(repo), "name": name, "mode": "standalone"})
    assert r.status_code == 200, r.text
    return r.json()["data"]["project"]["id"]


def _statuses(client: TestClient) -> dict:
    projects = client.get("/projects").json()["data"]["projects"]
    return {p["name"]: p["activity_status"] for p in projects}


def test_a_fourth_project_can_be_added(client, tmp_path):
    ids = [_create(client, tmp_path, f"proj{i}") for i in range(4)]
    assert len(set(ids)) == 4


def test_every_project_stays_active(client, tmp_path):
    for i in range(5):
        _create(client, tmp_path, f"proj{i}")
    assert set(_statuses(client).values()) == {"active"}


def test_unarchive_does_not_count_the_other_projects(client, tmp_path):
    first = _create(client, tmp_path, "first")
    _create(client, tmp_path, "second")
    _create(client, tmp_path, "third")
    assert client.post(f"/projects/{first}/archive").status_code == 200
    _create(client, tmp_path, "fourth")

    r = client.post(f"/projects/{first}/unarchive")

    assert r.status_code == 200, r.text
    assert set(_statuses(client).values()) == {"active"}


def test_delete_keeps_the_index_unless_purge_is_asked_for(client, tmp_path):
    pid = _create(client, tmp_path, "proj")

    r = client.delete(f"/projects/{pid}")

    assert r.status_code == 200, r.text
    assert r.json()["data"]["purged"] is False


def test_delete_purges_when_asked(client, tmp_path):
    pid = _create(client, tmp_path, "proj")

    r = client.delete(f"/projects/{pid}", params={"purge": "true"})

    assert r.status_code == 200, r.text
    assert r.json()["data"]["purged"] is True


def test_a_locked_project_tells_the_user_to_unarchive_it(client, tmp_path):
    """The error names the way out. It used to say "Upgrade to Pro"."""
    pid = _create(client, tmp_path, "proj")
    assert client.post(f"/projects/{pid}/archive").status_code == 200

    with pytest.raises(ApiException) as excinfo:
        ph.require_project_writable(pid)

    assert excinfo.value.code == "PROJECT_LOCKED"
    assert "unarchive" in excinfo.value.hint.lower()
    assert "upgrade" not in excinfo.value.hint.lower()


def test_a_new_project_gets_auto_run_on_like_every_other_tier(client, tmp_path):
    """The default used to be off on Free and on for paid tiers."""
    pid = _create(client, tmp_path, "proj")

    config = client.get(f"/projects/{pid}").json()["data"]["project"]["config"]

    assert config["auto_rebuild"]["enabled"] is True
