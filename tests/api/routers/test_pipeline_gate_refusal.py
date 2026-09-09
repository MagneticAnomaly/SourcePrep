"""A locality refusal must reach the API caller as itself, not as a 409 lie.

Live check on 2026-09-09: the orchestrator refused deep enrichment for a
local-only project and logged all four offending slots -- but the HTTP
response was 409 PIPELINE_UP_TO_DATE, "all stages complete, try Force Reset".
The route only knew that run_deep_enrichment returned False, and every False
looked like "nothing to do". An operator following that advice would reset
their pipeline for no reason and never learn what actually happened.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from prep.server import app

REASON = (
    "Refusing deep_enrichment: this project requires models that run on this "
    "machine. 1 configured slot(s) cannot be proven local: large_model"
)


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def refusing_orchestrator(monkeypatch):
    monkeypatch.setattr(
        "prep.services.project_helpers.require_project_writable", lambda _pid: None
    )
    # The resume route resolves the project through prep.server._require_project.
    monkeypatch.setattr("prep.server._require_project", lambda _pid: None)
    orch = MagicMock()
    orch.run_deep_enrichment.return_value = False
    orch.run_finalize.return_value = False
    orch.run_single_stage.return_value = False
    orch.status.return_value = {}
    orch.consume_gate_refusal.return_value = REASON
    monkeypatch.setattr("prep.services.pipeline_orchestrator.pipeline_orchestrator", orch)
    return orch


def _assert_blocked(resp):
    assert resp.status_code == 403, resp.text[:300]
    body = resp.json()
    assert body["error"]["code"] == "MODEL_LOCALITY_BLOCKED"
    assert "cannot be proven local" in body["error"]["message"]


def test_deep_enrichment_refusal_is_reported_as_itself(client, refusing_orchestrator):
    _assert_blocked(client.post("/projects/p1/pipeline/deep", json={}))


def test_finalize_refusal_is_reported_as_itself(client, refusing_orchestrator):
    _assert_blocked(client.post("/projects/p1/pipeline/finalize", json={}))


def test_single_stage_refusal_is_reported_as_itself(client, refusing_orchestrator):
    _assert_blocked(client.post("/projects/p1/pipeline/stages/atlas/run", json={}))


def test_without_a_refusal_the_existing_diagnosis_still_applies(client, refusing_orchestrator):
    """The new branch must not swallow the other reasons a start returns False."""
    refusing_orchestrator.consume_gate_refusal.return_value = None
    resp = client.post("/projects/p1/pipeline/deep", json={})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "PIPELINE_UP_TO_DATE"


def test_resume_refusal_is_reported_as_itself(client, refusing_orchestrator):
    """swap_model pauses and resumes to pick up a new model config."""
    refusing_orchestrator.resume_paused.return_value = False
    _assert_blocked(
        client.post("/projects/p1/pipeline/resume", json={"group": "deep_enrichment"})
    )
