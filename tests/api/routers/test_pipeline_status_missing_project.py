"""A status request for a project that does not exist must stay a 404.

The stale-while-refresh cache added in 2026-08-26 swallowed every builder
exception and fell through to the endpoint's "still building" stub. That
turned the 404 for an unknown project into a 200 whose payload also claimed
`any_running: true` -- a dashboard polling a mistyped project id would show a
phantom run forever, and the error that would have explained it was logged at
debug level and discarded.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from prep.api.routers.pipeline import _reset_status_cache_for_tests
from prep.server import app


def test_status_for_a_missing_project_is_not_a_fake_running_stub():
    _reset_status_cache_for_tests()
    client = TestClient(app, raise_server_exceptions=False)

    resp = client.get("/projects/definitely-not-a-real-project-id/pipeline/status")

    assert resp.status_code == 404, (
        f"expected 404 for an unknown project, got {resp.status_code} "
        f"with body {resp.text[:200]}"
    )
