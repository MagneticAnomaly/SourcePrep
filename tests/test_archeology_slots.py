"""Archeology slot/task registration and the assignment presets (plan O6)."""
from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

import prep.server as server
from prep.core.archeology import TASK_PROTOCOL, TASK_REDTEAM, TASK_SUBSYSTEM
from prep.server import app


# ── slot and task registration ───────────────────────────────────────

def test_every_archeology_task_maps_to_a_frontier_slot():
    from prep.server import TASK_TO_SLOT
    assert TASK_TO_SLOT[TASK_SUBSYSTEM] == "frontier_archeology"
    assert TASK_TO_SLOT[TASK_PROTOCOL] == "frontier_archeology_coordinator"
    assert TASK_TO_SLOT[TASK_REDTEAM] == "frontier_archeology_coordinator"


def test_frontier_slots_never_fall_back_to_the_small_model():
    """A frontier task must refuse rather than run quietly on a small model."""
    from prep.server import _SLOT_FALLBACK_TO_SMALL
    assert "frontier_archeology" not in _SLOT_FALLBACK_TO_SMALL
    assert "frontier_archeology_coordinator" not in _SLOT_FALLBACK_TO_SMALL


def test_archeology_tasks_get_the_long_timeout():
    from prep.server import _LONG_TIMEOUT_TASKS
    assert {TASK_SUBSYSTEM, TASK_PROTOCOL, TASK_REDTEAM} <= _LONG_TIMEOUT_TASKS


def test_unconfigured_frontier_slot_resolves_to_none(monkeypatch):
    monkeypatch.setattr(server, "_load_ui_config", lambda: {"llm_config": {}})
    assert server._get_llm_client_for_task(TASK_SUBSYSTEM) is None


def test_sidebar_shows_both_frontier_slots():
    import re
    from pathlib import Path
    src = Path(server.__file__).parent / "api" / "routers" / "llm.py"
    block = re.search(r"_SIDEBAR_SLOTS = \{(.*?)\}", src.read_text(), re.S).group(1)
    assert "frontier_archeology" in block
    assert "frontier_archeology_coordinator" in block


# ── assignment presets ───────────────────────────────────────────────

@pytest.fixture
def cfg_client(monkeypatch):
    state = {"llm_config": {"assignment_mode": "mapped", "assignment_blocks": [
        {"id": "user-1", "endpoint_id": "ep-local", "model": "m-a",
         "tasks": ["catalogue", "group_reasoning"]},
        {"id": "user-2", "endpoint_id": "ep-local", "model": "m-b",
         "tasks": ["inferred_edges"]},
    ]}}
    monkeypatch.setattr(server, "_load_ui_config", lambda: copy.deepcopy(state))
    monkeypatch.setattr(server, "_save_ui_config", lambda c: state.update(copy.deepcopy(c)))
    return TestClient(app), state


FRONTIER = {
    "preset": "frontier",
    "worker_endpoint_id": "ep-worker", "worker_model": "worker-model",
    "coordinator_endpoint_id": "ep-coord", "coordinator_model": "coord-model",
}


def _apply(client, body):
    r = client.post("/llm/assignment-presets/apply", json=body)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_frontier_routes_worker_and_coordinator_tasks(cfg_client):
    client, _state = cfg_client
    d = _apply(client, FRONTIER)
    by_task = {t: b for b in d["assignment_blocks"] for t in b["tasks"]}
    assert by_task[TASK_SUBSYSTEM]["endpoint_id"] == "ep-worker"
    assert by_task[TASK_PROTOCOL]["endpoint_id"] == "ep-coord"
    assert by_task[TASK_REDTEAM]["endpoint_id"] == "ep-coord"
    for task in ("group_reasoning", "clustering", "atlas", "concepts", "audit"):
        assert by_task[task]["endpoint_id"] == "ep-coord"
    assert d["active_preset"] == "frontier"


def test_frontier_takes_a_managed_task_off_the_user_block(cfg_client):
    """The first block owning a task wins, so it must live in exactly one."""
    client, _state = cfg_client
    d = _apply(client, FRONTIER)
    owners = [b["id"] for b in d["assignment_blocks"] if "group_reasoning" in b["tasks"]]
    assert owners == ["preset-frontier-coordinator"]
    user1 = next(b for b in d["assignment_blocks"] if b["id"] == "user-1")
    assert user1["tasks"] == ["catalogue"]  # unmanaged task untouched


def test_frontier_then_standard_restores_the_original_blocks(cfg_client):
    client, state = cfg_client
    before = copy.deepcopy(state["llm_config"]["assignment_blocks"])
    _apply(client, FRONTIER)
    after = _apply(client, {"preset": "standard"})
    assert after["assignment_blocks"] == before
    assert after["active_preset"] == "standard"
    assert "_preset_backup" not in state["llm_config"]


def test_applying_frontier_twice_does_not_clobber_the_backup(cfg_client):
    client, state = cfg_client
    before = copy.deepcopy(state["llm_config"]["assignment_blocks"])
    _apply(client, FRONTIER)
    _apply(client, FRONTIER)
    assert _apply(client, {"preset": "standard"})["assignment_blocks"] == before


def test_frontier_does_not_duplicate_its_own_blocks(cfg_client):
    client, _state = cfg_client
    _apply(client, FRONTIER)
    d = _apply(client, FRONTIER)
    ids = [b["id"] for b in d["assignment_blocks"]]
    assert len(ids) == len(set(ids))


def test_frontier_requires_both_endpoints(cfg_client):
    client, _state = cfg_client
    r = client.post("/llm/assignment-presets/apply",
                    json={"preset": "frontier", "worker_endpoint_id": "ep-worker"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "PRESET_ENDPOINT_REQUIRED"


def test_an_unknown_preset_is_rejected(cfg_client):
    client, _state = cfg_client
    r = client.post("/llm/assignment-presets/apply", json={"preset": "turbo"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_PRESET"


def test_standard_without_a_backup_just_strips_preset_blocks(cfg_client):
    client, state = cfg_client
    state["llm_config"]["assignment_blocks"].append(
        {"id": "preset-frontier-worker", "endpoint_id": "x", "model": "y", "tasks": []})
    d = _apply(client, {"preset": "standard"})
    assert [b["id"] for b in d["assignment_blocks"]] == ["user-1", "user-2"]


def test_preset_resolves_a_real_client_for_the_archeology_worker(cfg_client, monkeypatch):
    """End to end: the preset's blocks are what the task resolver reads."""
    client, state = cfg_client
    state["llm_config"]["saved_endpoints"] = [
        {"id": "ep-worker", "url": "http://localhost:11434", "provider": "ollama"},
        {"id": "ep-coord", "url": "http://localhost:11434", "provider": "ollama"},
    ]
    _apply(client, FRONTIER)
    monkeypatch.setattr(server, "_load_ui_config", lambda: copy.deepcopy(state))
    worker = server._get_llm_client_for_task(TASK_SUBSYSTEM)
    coordinator = server._get_llm_client_for_task(TASK_PROTOCOL)
    assert worker is not None and worker.endpoint_id == "ep-worker"
    assert coordinator is not None and coordinator.endpoint_id == "ep-coord"
    assert worker.timeout == 600.0  # a million-token call needs the long timeout


def test_standard_preserves_edits_made_while_the_preset_was_active(cfg_client):
    """`standard` is a precise undo, not a snapshot restore.

    Restoring a whole snapshot would silently discard anything the user
    changed in their own blocks while the preset was on.
    """
    client, state = cfg_client
    _apply(client, FRONTIER)
    # The user edits their own block while frontier is active.
    user1 = next(b for b in state["llm_config"]["assignment_blocks"] if b["id"] == "user-1")
    user1["tasks"].append("search_intent")
    state["llm_config"]["assignment_blocks"].append(
        {"id": "user-3", "endpoint_id": "ep-local", "model": "m-c", "tasks": ["deepening"]})

    d = _apply(client, {"preset": "standard"})
    by_id = {b["id"]: b for b in d["assignment_blocks"]}
    assert "search_intent" in by_id["user-1"]["tasks"]      # the edit survived
    assert "group_reasoning" in by_id["user-1"]["tasks"]    # the preset gave it back
    assert "user-3" in by_id                                # the new block survived
    assert not any(b["id"].startswith("preset-") for b in d["assignment_blocks"])


def test_restored_task_returns_to_its_original_position(cfg_client):
    client, state = cfg_client
    state["llm_config"]["assignment_blocks"][0]["tasks"] = ["group_reasoning", "catalogue"]
    _apply(client, FRONTIER)
    d = _apply(client, {"preset": "standard"})
    user1 = next(b for b in d["assignment_blocks"] if b["id"] == "user-1")
    assert user1["tasks"] == ["group_reasoning", "catalogue"]


def test_standard_tolerates_a_block_deleted_while_the_preset_was_active(cfg_client):
    client, state = cfg_client
    _apply(client, FRONTIER)
    state["llm_config"]["assignment_blocks"] = [
        b for b in state["llm_config"]["assignment_blocks"] if b["id"] != "user-1"
    ]
    d = _apply(client, {"preset": "standard"})
    assert [b["id"] for b in d["assignment_blocks"]] == ["user-2"]
