"""H4.4 (plan S5) — the group-reasoning stage records what it did.

The engine has always logged "N groups total, N to analyze, N reused" and
whether it took the swarm path, then thrown the numbers away. A user asking
"did that stage actually do anything, or did it reuse everything?" had only
the log to go on.
"""
from __future__ import annotations

from prep.core.stage_manifest import StageManifest, create_stage_manifest


def test_the_manifest_carries_a_run_report_field():
    m = create_stage_manifest(stage_id="group_reasoning", run_id="r1", project_id="p1")
    assert m.group_reasoning is None  # absent until a run fills it


def test_the_report_round_trips_through_the_manifest():
    m = StageManifest(
        stage_id="group_reasoning",
        group_reasoning={"total": 166, "analyzed": 12, "reused": 154,
                         "swarm": False, "synthesised": True},
    )
    d = m.to_dict() if hasattr(m, "to_dict") else m.__dict__
    assert d["group_reasoning"]["reused"] == 154
    assert d["group_reasoning"]["swarm"] is False


def test_the_orchestrator_maps_every_field_the_engine_returns():
    """Pin the mapping: the engine's keys and the manifest's must not drift."""
    import inspect
    from prep.services.pipeline import orchestrator as orch

    src = inspect.getsource(orch.PipelineOrchestrator._write_stage_manifest_and_update_run)
    for engine_key in ("total_groups", "analyzed", "reused", "swarm", "synthesised"):
        assert engine_key in src, f"{engine_key} is not carried onto the manifest"
    assert "StageId.GROUP_REASONING" in src


def test_to_dict_has_an_explicit_field_list_that_must_be_kept_in_step():
    """Adding a dataclass field is not enough — to_dict enumerates its keys.

    A field added to StageManifest without a matching line in to_dict is
    silently dropped on write, which is how this one nearly shipped.
    """
    import inspect
    from prep.core import stage_manifest

    src = inspect.getsource(stage_manifest.StageManifest.to_dict)
    assert 'd["group_reasoning"] = self.group_reasoning' in src


def test_an_absent_report_is_omitted_rather_than_written_as_null():
    m = StageManifest(stage_id="group_reasoning")
    assert "group_reasoning" not in m.to_dict()
