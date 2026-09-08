"""H4.3 (plan O8) — synthesis runs on incremental group-reasoning runs.

Before this, ``trace_swarm_synthesis.json`` was written only on the swarm
path, so after a full rebuild every incremental run left the artifact
describing a tree that no longer existed.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from prep.core.group_reasoning import GroupReasoningEngine
from prep.core.swarm_registry import get_swarm_entry, get_swarm_tier, is_frontier

SYNTHESIS_FILE = "trace_swarm_synthesis.json"


# ── registry (frontier flag + get_swarm_entry) ───────────────────────

def test_get_swarm_entry_matches_provider_and_substring():
    entry = get_swarm_entry("anthropic", "claude-opus-4-20260101")
    assert entry is not None and entry["contains"] == "opus"
    assert get_swarm_entry("anthropic", "no-such-model") is None
    assert get_swarm_entry("not-a-provider", "claude-opus-4") is None


def test_every_registry_entry_declares_frontier():
    from prep.core.swarm_registry import _cached_registry
    for entry in _cached_registry()["models"]:
        assert isinstance(entry.get("frontier"), bool), entry.get("id")


def test_is_frontier_reads_the_flag():
    assert is_frontier("anthropic", "claude-opus-4") is True   # tier: coordinator
    assert is_frontier("ollama", "kimi-k2.5") is False         # tier: both
    assert is_frontier("ollama", "not-listed") is False


def test_get_swarm_tier_still_works_through_the_new_helper():
    assert get_swarm_tier("ollama", "kimi-k2.5").can_coordinate
    assert not get_swarm_tier("ollama", "not-listed").can_coordinate


# ── incremental synthesis ────────────────────────────────────────────

@pytest.fixture
def reasoner(tmp_path: Path) -> GroupReasoningEngine:
    idx = tmp_path / "idx"
    idx.mkdir()
    llm = MagicMock()
    llm.model, llm.provider = "worker-model", "ollama"
    r = GroupReasoningEngine.__new__(GroupReasoningEngine)
    r.index_dir = idx
    r.llm = llm
    r.project_id = "p1"
    return r


def _entry(gid, *, members=2, insight=None):
    from prep.core.group_reasoning import GroupReasoningEntry
    return GroupReasoningEntry(
        group_id=gid,
        member_node_ids=[f"file:{gid}/f{i}.py" for i in range(members)],
        pattern=f"pattern {gid}",
        data_flow=f"flow {gid}",
        coupling_risks=[f"risk {gid}"],
        blast_radius=[f"file:{gid}/f0.py"],
        architectural_insight=insight if insight is not None else f"group {gid}",
    )


def _coordinator(text='{"cross_group_patterns": ["shared config loader"]}'):
    c = MagicMock()
    c.model, c.provider = "coord-model", "anthropic"
    c.generate.return_value = (text, 250)
    return c


def test_synthesis_is_written_over_every_group(reasoner):
    coord = _coordinator()
    entries = {"g1": _entry("g1"), "g2": _entry("g2")}
    assert reasoner._synthesize_incremental(entries, coord) is True

    artifact = json.loads((reasoner.index_dir / SYNTHESIS_FILE).read_text())
    assert artifact["synthesis"]["cross_group_patterns"] == ["shared config loader"]
    assert artifact["groups_analyzed"] == 2
    assert artifact["stage"] == "group_reasoning_incremental"
    # reuse ∪ new: both groups reach the coordinator, not just the stale one
    prompt = coord.generate.call_args[0][0]
    assert "group g1" in prompt and "group g2" in prompt


def test_synthesis_failure_leaves_the_previous_artifact_alone(reasoner):
    (reasoner.index_dir / SYNTHESIS_FILE).write_text('{"stage": "previous"}')
    coord = _coordinator()
    coord.generate.side_effect = RuntimeError("endpoint down")
    assert reasoner._synthesize_incremental({"g1": _entry("g1")}, coord) is False
    assert json.loads((reasoner.index_dir / SYNTHESIS_FILE).read_text())["stage"] == "previous"


def test_unparseable_synthesis_is_not_written(reasoner):
    assert reasoner._synthesize_incremental({"g1": _entry("g1")}, _coordinator("not json")) is False
    assert not (reasoner.index_dir / SYNTHESIS_FILE).exists()


def test_empty_synthesis_object_is_not_written(reasoner):
    assert reasoner._synthesize_incremental({"g1": _entry("g1")}, _coordinator("{}")) is False
    assert not (reasoner.index_dir / SYNTHESIS_FILE).exists()


def test_no_groups_means_no_call(reasoner):
    coord = _coordinator()
    assert reasoner._synthesize_incremental({}, coord) is False
    coord.generate.assert_not_called()


def test_coordinator_client_is_resolved_once(reasoner, monkeypatch):
    from prep.services.pipeline.workers import WorkerFactory
    calls = []

    def fake():
        calls.append(1)
        return _coordinator()

    monkeypatch.setattr(WorkerFactory, "_get_coordinator_llm_client", staticmethod(fake))
    assert reasoner._coordinator_client() is reasoner._coordinator_client()
    assert len(calls) == 1


def test_an_unresolvable_coordinator_is_none(reasoner, monkeypatch):
    from prep.services.pipeline.workers import WorkerFactory

    def boom():
        raise RuntimeError("no coordinator configured")

    monkeypatch.setattr(WorkerFactory, "_get_coordinator_llm_client", staticmethod(boom))
    assert reasoner._coordinator_client() is None


# ── the prompt stays inside a context window ─────────────────────────

def test_the_projection_drops_file_lists_and_clips_free_text(reasoner):
    view = reasoner._synthesis_view(_entry("g1", members=400, insight="x" * 5_000))
    assert "member_node_ids" not in view and "blast_radius" not in view
    assert view["file_count"] == 400
    assert len(view["architectural_insight"]) <= 400
    assert view["architectural_insight"].endswith("…")


def test_a_huge_repository_does_not_blow_the_prompt(reasoner):
    """The full to_dict of a few hundred groups is hundreds of kilobytes."""
    from prep.core.group_reasoning import SYNTHESIS_ENTRIES_MAX_CHARS
    coord = _coordinator()
    entries = {f"g{i:03d}": _entry(f"g{i:03d}", members=300, insight="y" * 5_000)
               for i in range(400)}
    assert reasoner._synthesize_incremental(entries, coord) is True
    prompt = coord.generate.call_args[0][0]
    assert len(prompt) < SYNTHESIS_ENTRIES_MAX_CHARS + 5_000
    assert "further group(s) not shown" in prompt
    # The artifact still records the true total, not the number that fitted.
    artifact = json.loads((reasoner.index_dir / SYNTHESIS_FILE).read_text())
    assert artifact["groups_analyzed"] == 400


def test_a_hold_pause_propagates_instead_of_being_swallowed(reasoner, monkeypatch):
    """A pause must stop the run, not be downgraded to 'synthesis failed'."""
    import prep.core.group_reasoning as gr

    monkeypatch.setattr(gr, "hold_paused_for_llm", lambda *a, **k: True)

    def boom(*a, **k):
        raise gr.HoldPausedError("p1", "ep-coord")

    monkeypatch.setattr(gr, "raise_hold_paused_for_llm", boom)
    with pytest.raises(gr.HoldPausedError):
        reasoner._synthesize_incremental({"g1": _entry("g1")}, _coordinator())


def test_the_dispatch_is_skipped_entirely_while_held(reasoner, monkeypatch):
    import prep.core.group_reasoning as gr
    monkeypatch.setattr(gr, "hold_paused_for_llm", lambda *a, **k: True)

    def boom(*a, **k):
        raise gr.HoldPausedError("p1", "ep-coord")

    monkeypatch.setattr(gr, "raise_hold_paused_for_llm", boom)
    coord = _coordinator()
    with pytest.raises(gr.HoldPausedError):
        reasoner._synthesize_incremental({"g1": _entry("g1")}, coord)
    coord.generate.assert_not_called()
