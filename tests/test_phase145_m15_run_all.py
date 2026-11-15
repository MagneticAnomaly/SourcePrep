"""Phase 145 M1.5 — /pipeline/all says why it did not start.

Before 2026-10-16 every refusal came back as 409 PIPELINE_ALREADY_RUNNING,
including "everything is up to date" with nothing running (evidence E28,
FINDING_pipeline-stops-at-group-boundaries).
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import prep.services.project_helpers as ph
from prep.server import app
from prep.services.pipeline.orchestrator import PipelineStart
from prep.services.pipeline_orchestrator import pipeline_orchestrator


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(ph, "require_project_writable", lambda pid: None)
    # Unregistered ids read as archived ("locked"); these tests use fakes.
    monkeypatch.setattr(ph, "get_project_activity_status", lambda pid: "active")
    return TestClient(app)


def _post_all(client: TestClient, result: PipelineStart):
    with patch.object(pipeline_orchestrator, "start_pipeline", return_value=result):
        return client.post("/projects/p/pipeline/all")


def test_up_to_date_through_the_real_continuation(client: TestClient) -> None:
    """No mock on start_pipeline: every group no-ops, nothing is running."""
    with patch.object(pipeline_orchestrator, "run_fast_sync", return_value=False), \
         patch.object(pipeline_orchestrator, "run_deep_enrichment", return_value=False), \
         patch.object(pipeline_orchestrator, "run_finalize", return_value=False):
        res = client.post("/projects/p-m15-idle/pipeline/all")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PIPELINE_UP_TO_DATE"


def test_started_reports_the_first_group(client: TestClient) -> None:
    res = _post_all(client, PipelineStart("started", "finalize"))
    assert res.status_code == 200
    assert res.json()["data"] == {"started": True, "group": "all", "first_group": "finalize"}


def test_running_is_already_running(client: TestClient) -> None:
    res = _post_all(client, PipelineStart("running", "deep_enrichment"))
    assert res.status_code == 409
    body = res.json()["error"]
    assert body["code"] == "PIPELINE_ALREADY_RUNNING"
    assert "Deep Enrichment" in body["message"]


def test_paused_says_resume(client: TestClient) -> None:
    res = _post_all(client, PipelineStart("paused", "finalize"))
    assert res.status_code == 409
    body = res.json()["error"]
    assert body["code"] == "PIPELINE_PAUSED"
    assert "Resume" in body["message"]


def test_locality_refusal_is_403(client: TestClient) -> None:
    res = _post_all(client, PipelineStart("refused", "deep_enrichment", "Refusing deep_enrichment: x"))
    assert res.status_code == 403
    body = res.json()["error"]
    assert body["code"] == "MODEL_LOCALITY_BLOCKED"
    assert body["message"] == "Refusing deep_enrichment: x"


def test_rebuild_uses_the_same_labels(client: TestClient) -> None:
    with patch.object(pipeline_orchestrator, "start_pipeline",
                      return_value=PipelineStart("paused", "fast_sync")) as sp, \
         patch("prep.services.pipeline.recovery.write_reset_barrier"), \
         patch("prep.services.pipeline.recovery.clear_reset_barrier"):
        res = client.post("/projects/p/pipeline/rebuild")
    sp.assert_called_once_with("p", force_from_start=True)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PIPELINE_PAUSED"
