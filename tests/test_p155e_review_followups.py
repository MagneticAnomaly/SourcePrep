"""Phase 155E Post-Review Follow-Up Tests (05_REVIEW_OF_03_HANDOFF_2026-12-15 R3–R8)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def isolated_client(tmp_path: Path):
    import prep.server as server
    import prep.services.project_helpers as ph
    from prep.core.project_registry import ProjectRegistry, project_index_dir
    from prep.server import app

    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    server._registry = reg
    ph._registry = reg
    server._project_indexes.clear()
    server._project_trace_indexes.clear()
    client = TestClient(app)

    repo = tmp_path / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "app.py").write_text("def hello():\n    return 1\n", encoding="utf-8")
    res = client.post("/projects", json={"path": str(repo), "name": "followup", "mode": "embedded"})
    assert res.status_code == 200
    pid = str(res.json()["data"]["project"]["id"])
    proj = ph.require_project(pid)
    idx_dir = Path(project_index_dir(proj))
    idx_dir.mkdir(parents=True, exist_ok=True)
    return client, pid, repo, idx_dir


# ── R3: Destroy routes pre-flight & rollback fence ──────────────────────


@pytest.mark.parametrize(
    "endpoint,clear_antibodies_expected",
    [
        ("/projects/{pid}/atlas/destroy", False),
        ("/projects/{pid}/group-reasoning/destroy", False),
        ("/projects/{pid}/deep-enrichment/destroy", True),
    ],
)
def test_destroy_routes_preflight_blocks_before_barrier_or_antibody_wipe(
    isolated_client, monkeypatch, endpoint, clear_antibodies_expected,
):
    import prep.server as server
    from prep.services.antibody_store import antibody_store
    from prep.services.pipeline.recovery import _RESET_BARRIER_FILENAME
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    client, pid, _repo, idx_dir = isolated_client
    barrier_file = idx_dir / _RESET_BARRIER_FILENAME
    (idx_dir / "atlas.json").write_text("{}", encoding="utf-8")
    (idx_dir / "trace_group_reasoning.jsonl").write_text("{}\n", encoding="utf-8")
    (idx_dir / "trace_epistemic.jsonl").write_text("{}\n", encoding="utf-8")
    (idx_dir / "trace_nodes.jsonl").write_text('{"id":"n1"}\n', encoding="utf-8")

    clear_calls: list[str] = []
    monkeypatch.setattr(antibody_store, "clear_project", lambda p: clear_calls.append(p) or 1)

    # 1) Live pipeline run -> 409 PIPELINE_RUNNING, no barrier, no antibody wipe
    monkeypatch.setattr(server, "_is_project_trace_building", lambda _pid: True)
    r_run = client.delete(endpoint.format(pid=pid))
    assert r_run.status_code == 409
    assert r_run.json()["error"]["code"] == "PIPELINE_RUNNING"
    assert not barrier_file.exists()
    assert clear_calls == []

    # 2) Rollback fence held -> 409 REBUILD_ROLLBACK_IN_PROGRESS, no barrier, no antibody wipe
    monkeypatch.setattr(server, "_is_project_trace_building", lambda _pid: False)
    monkeypatch.setattr(pipeline_orchestrator, "rollback_in_progress", lambda _pid: True)
    r_rb = client.delete(endpoint.format(pid=pid))
    assert r_rb.status_code == 409
    assert r_rb.json()["error"]["code"] == "REBUILD_ROLLBACK_IN_PROGRESS"
    assert not barrier_file.exists()
    assert clear_calls == []

    # 3) Idle -> 200, writes barrier, clears antibodies only when expected, leaves trace_nodes intact
    monkeypatch.setattr(pipeline_orchestrator, "rollback_in_progress", lambda _pid: False)
    r_ok = client.delete(endpoint.format(pid=pid))
    assert r_ok.status_code == 200
    assert barrier_file.exists()
    assert (idx_dir / "trace_nodes.jsonl").exists()
    if clear_antibodies_expected:
        assert clear_calls == [pid]
    else:
        assert clear_calls == []


# ── R4: Budget start gate surfaces reason as 403 BUDGET_EXCEEDED ─────────


def test_budget_start_gate_returns_403_with_reason_across_pipeline_routes(isolated_client, monkeypatch):
    from prep.core.budget_enforcement import BudgetStatus
    from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine
    from prep.services.pipeline_orchestrator import pipeline_orchestrator

    client, pid, _repo, _idx_dir = isolated_client
    reason_msg = "Monthly cost cap $100 exceeded"

    monkeypatch.setattr(
        "prep.core.budget_enforcement.check_budget",
        lambda **_kw: BudgetStatus(allowed=False, reason=reason_msg),
    )
    monkeypatch.setattr(pipeline_orchestrator, "_locality_gate_blocks", lambda _pid, _g: False)

    # /pipeline/all skips past up-to-date fast_sync onto deep_enrichment -> budget gate refuses
    monkeypatch.setattr(pipeline_orchestrator, "run_fast_sync", lambda _pid, force_from_start=False: False)
    r_all = client.post(f"/projects/{pid}/pipeline/all")
    assert r_all.status_code == 403
    assert r_all.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert reason_msg in r_all.json()["error"]["message"]

    r_deep = client.post(f"/projects/{pid}/pipeline/deep")
    assert r_deep.status_code == 403
    assert r_deep.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert reason_msg in r_deep.json()["error"]["message"]

    r_fin = client.post(f"/projects/{pid}/pipeline/finalize")
    assert r_fin.status_code == 403
    assert r_fin.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert reason_msg in r_fin.json()["error"]["message"]

    r_solo = client.post(f"/projects/{pid}/pipeline/stages/atlas/run")
    assert r_solo.status_code == 403
    assert r_solo.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert reason_msg in r_solo.json()["error"]["message"]

    # /pipeline/resume with a paused finalize group
    with pipeline_orchestrator._lock:
        sm = PipelineGroupStateMachine(pid, "finalize", ["atlas", "rules", "concepts", "audit", "antibodies"])
        sm.transition(Event.START)
        sm.transition(Event.PAUSE)
        sm.transition(Event.STAGE_FLUSHED)
        pipeline_orchestrator._runs[(pid, "finalize")] = sm
    try:
        r_res = client.post(f"/projects/{pid}/pipeline/resume", json={"group": "finalize"})
        assert r_res.status_code == 403
        assert r_res.json()["error"]["code"] == "BUDGET_EXCEEDED"
        assert reason_msg in r_res.json()["error"]["message"]
    finally:
        with pipeline_orchestrator._lock:
            pipeline_orchestrator._runs.pop((pid, "finalize"), None)


# ── R6 & R7 & 2.6 #3: Per-model 2D token isolation, 429-only refund, mixed cost ──


def test_scheduler_per_model_2d_buckets_isolate_concurrent_models(monkeypatch):
    from prep.services.pipeline.scheduler import PipelineScheduler

    endpoints = [
        {"id": "subq", "provider": "openai-compatible", "url": "https://api.subq.ai/v1", "cloud_concurrency": 0},
    ]
    monkeypatch.setattr(
        "prep.services.settings_store.settings.get",
        lambda key, default=None: {"saved_endpoints": endpoints} if key == "llm_config" else default,
    )
    sched = PipelineScheduler()
    clock = {"now": 5000.0}
    sched._now = lambda: clock["now"]  # type: ignore[method-assign]
    sched.sync_endpoint_concurrency()

    # Configure Savant with 5M/5M and unannotated-model with None/None on same node
    sched.configure_node_token_limits(
        "cloud:subq",
        max_concurrent_input_tokens=5_000_000,
        input_tpm_limit=5_000_000,
        model="subq-savant-1.4",
        overwrite=True,
    )
    sched.configure_node_token_limits(
        "cloud:subq",
        max_concurrent_input_tokens=None,
        input_tpm_limit=None,
        model="unannotated-model",
        overwrite=True,
    )

    # Savant takes 3M; unannotated-model running concurrently does NOT wipe or pollute Savant's limits
    t_sav1 = sched.acquire_request("cloud:subq", timeout=0.1, estimated_input_tokens=3_000_000, model="subq-savant-1.4")
    t_unann = sched.acquire_request("cloud:subq", timeout=0.1, estimated_input_tokens=4_000_000, model="unannotated-model")
    assert t_sav1 is not None and t_unann is not None

    # Second 3M Savant request must block (3M + 3M > 5M), while unannotated-model's 4M proceeds freely
    assert sched.acquire_request("cloud:subq", timeout=0.05, estimated_input_tokens=3_000_000, model="subq-savant-1.4") is None
    st = sched.status()["nodes"]["cloud:subq"]
    assert st["in_flight_input_tokens"] == 3_000_000
    assert st["max_concurrent_input_tokens"] == 5_000_000
    assert st["input_tpm_limit"] == 5_000_000

    sched.release_request(t_sav1)
    sched.release_request(t_unann)


def test_llm_client_refunds_tpm_only_on_429_not_5xx(monkeypatch):
    from prep.core.llm_client import LLMClient
    from prep.services.pipeline.scheduler import pipeline_scheduler

    refund_calls: list[bool] = []
    monkeypatch.setattr(pipeline_scheduler, "release_request", lambda _tok, refund_tpm=False: refund_calls.append(bool(refund_tpm)))

    class FakeResp:
        def __init__(self, status_code: int):
            self.status_code = status_code
            self.headers = {}
            self.text = ""

        def close(self):
            pass

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

    client = LLMClient("https://api.subq.ai/v1", "subq-savant-1.4", provider="openai-compatible", endpoint_id="ep-subq")
    monkeypatch.setattr(client, "_acquire_gate_token", lambda *a, **kw: ("cloud:ep-subq", 99))
    monkeypatch.setattr("prep.core.cloud_retry.CloudRetryPolicy.sleep", lambda self, _d, abort=None: True)

    client._thread_local.gate_lease = SimpleNamespace(
        node_id="cloud:ep-subq", token=("cloud:ep-subq", 1), strict=True, estimated_input_tokens=1000, model="subq-savant-1.4",
    )
    seq_429 = iter([FakeResp(429), FakeResp(200)])
    client._cloud_request_with_retries(lambda: next(seq_429))
    assert refund_calls[-1] is True

    refund_calls.clear()
    client._thread_local.gate_lease = SimpleNamespace(
        node_id="cloud:ep-subq", token=("cloud:ep-subq", 2), strict=True, estimated_input_tokens=1000, model="subq-savant-1.4",
    )
    seq_503 = iter([FakeResp(503), FakeResp(200)])
    client._cloud_request_with_retries(lambda: next(seq_503))
    assert refund_calls[-1] is False


def test_mixed_exact_and_unpriced_audit_rows_do_not_drop_unpriced_cost(tmp_path):
    from prep.core.audit_log import AuditLog
    from prep.core.cost_estimation import estimate_usage_cost

    log = AuditLog()
    log.init(tmp_path / "audit.db")
    log.record(
        "llm_api_call",
        "priced row",
        project_id="p1",
        model="gpt-4.1",
        provider="openai",
        tokens=10_000,
        cost_usd=0.05,
    )
    log.record(
        "llm_api_call",
        "legacy unpriced row",
        project_id="p1",
        model="gpt-4.1",
        provider="openai",
        tokens=1_000_000,
    )
    usage = log.get_token_usage(project_id="p1")
    assert usage["unpriced_tokens_by_model"]["gpt-4.1"] == 1_000_000
    est = estimate_usage_cost(usage)
    # Exact $0.05 + heuristic cost on 1M unpriced gpt-4.1 tokens ($3.20 at 80/20 of $2/$8)
    assert est["by_model"]["gpt-4.1"] > 0.05
    assert est["total_estimated_cost_usd"] == pytest.approx(0.05 + 3.20, abs=0.01)
