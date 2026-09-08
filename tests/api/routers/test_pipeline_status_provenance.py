"""Phase 117: /pipeline/status attaches a 'provenance' field per stage.

This test asserted nothing for its whole life, in two independent ways.

It requested a project id that does not exist and then guarded every
assertion behind ``if resp.status_code == 200``. The endpoint answers 404 for
an unknown project, so the body never ran. And had it run, it iterated
``stages`` as a list of stage dicts, while the endpoint returns a *map* keyed
by stage id, so ``"provenance" in stage`` would have tested substring
membership against a stage name and failed.

It is written against a resolvable project now, and asserts the real shape.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import prep.server as server
from prep.api.routers.pipeline import _reset_status_cache_for_tests
from prep.core.project_registry import Project
from prep.server import app

VALID_PROVENANCE_STATES = {
    "match",
    "drift",
    "recovered_stub",
    "recovered_soft",
    "missing",
}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def resolvable_project(tmp_path, monkeypatch):
    """A project the status endpoint can resolve, over an empty index dir.

    The handler looks the project up through ``prep.server._require_project``,
    re-reading that attribute per request, so this is the name to patch.
    Patching ``project_helpers.require_project`` does not reach it: the server
    module bound that function at import time.

    The status cache is keyed by project id and lives at module scope, so it
    is cleared either side of the test.
    """
    proj = Project(
        id="proj-provenance-test",
        name="Provenance Test",
        path=str(tmp_path),
        mode="standalone",
        config={"included_paths": []},
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )
    monkeypatch.setattr(server, "_require_project", lambda _pid: proj)
    _reset_status_cache_for_tests()
    yield proj
    _reset_status_cache_for_tests()


def test_pipeline_status_includes_provenance_per_stage(
    client, monkeypatch, resolvable_project
):
    """Every stage in the status payload carries a usable 'provenance' dict."""

    def fake_prov(_pid, stage_id):
        return {
            "state": "match",
            "manifest_model": {"provider": "ollama", "model_name": "a-model"},
            "current_config_model": {"provider": "ollama", "model_name": "a-model"},
            "chip_text": None,
            "rebuild_scope": "enrichment" if stage_id == "enrichment" else None,
        }

    monkeypatch.setattr(
        "prep.services.pipeline_provenance.compute_stage_provenance", fake_prov
    )

    resp = client.get(f"/projects/{resolvable_project.id}/pipeline/status")

    assert resp.status_code == 200, resp.text[:300]

    stages = resp.json()["data"]["stages"]
    # An empty map is the endpoint's "still building" stub, not a real answer.
    assert isinstance(stages, dict), f"expected a stage map, got {type(stages).__name__}"
    assert stages, "expected a populated stage map, got the still-building stub"

    for stage_id, stage in stages.items():
        assert "provenance" in stage, f"missing provenance on stage {stage_id}"
        assert stage["provenance"]["state"] in VALID_PROVENANCE_STATES


def test_status_for_an_unresolvable_project_is_still_404(client):
    """The guard the old test hid behind, asserted directly instead.

    Without this, reintroducing the swallow-every-error behavior in the status
    cache would silently make the test above meaningless again.
    """
    _reset_status_cache_for_tests()
    resp = TestClient(app, raise_server_exceptions=False).get(
        "/projects/no-such-project-for-provenance/pipeline/status"
    )
    assert resp.status_code == 404
