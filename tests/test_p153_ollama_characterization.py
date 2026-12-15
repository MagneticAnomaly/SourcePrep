"""Phase 153 (D): Ollama and local servers schedule exactly as before.

Rule 1 of the phase: Ollama is done. Ollama Cloud (a fixed plan ceiling,
never lowered by a rejection, snapped by a plan change), local Ollama, LM
Studio and local OpenAI-compatible servers must behave as they did on the
commit before the Phase 153 draft, in every path.

``tests/p153_characterize.py`` runs the same scenarios against any tree.
``tests/fixtures/p153_ollama_baseline.json`` is its output on that base
commit (``cb6a353e~1``); this test is its output now. They must be equal:
every slot's limit, floor, mode, capacity, ceiling and history after every
step, every routing decision and every budget.

On the draft (``cb6a353e``) 188 values differed. Among them: local-model
failures no longer reached ``local:`` slots (review finding 6), the report
path raised ``RuntimeError: cannot release un-acquired lock`` on every
Ollama call (finding 7), a URL edit reset the cloud slot and logged an
``auto_transition`` (finding 6), and a self-hosted OpenAI-compatible server
on a LAN name was scheduled as a cloud endpoint on Auto (finding 3).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests import p153_characterize

_BASELINE = Path(__file__).parent / "fixtures" / "p153_ollama_baseline.json"


def _differences(expected: Any, actual: Any, path: str = "") -> list[str]:
    if isinstance(expected, dict) and isinstance(actual, dict):
        out: list[str] = []
        for key in sorted(set(expected) | set(actual)):
            out += _differences(
                expected.get(key, "<absent>"), actual.get(key, "<absent>"),
                f"{path}/{key}",
            )
        return out
    if expected != actual:
        return [f"{path}: base {expected!r}, now {actual!r}"]
    return []


@pytest.fixture(scope="module")
def baseline() -> dict:
    return json.loads(_BASELINE.read_text())


@pytest.fixture
def observed() -> dict:
    # Round-trip through JSON so tuples and keys compare as the file's do.
    return json.loads(json.dumps(p153_characterize.run_scenarios(), default=str))


def test_every_scenario_matches_the_base_commit(baseline, observed) -> None:
    differences = _differences(baseline, observed)
    assert not differences, (
        f"{len(differences)} value(s) differ from the base commit:\n  "
        + "\n  ".join(differences[:40])
    )


def test_the_baseline_covers_what_it_claims(baseline) -> None:
    """Guard the fixture itself: it must still hold the cases the phase
    promises, or an emptied file would make the test above pass."""
    for plan in (1, 3, 10):
        for local_c in (1, 4):
            scenario = baseline[f"ollama plan={plan} local={local_c}"]
            # Ollama Cloud: the plan is the capacity before and after
            # rejections with the slot full.
            assert scenario["initial"]["cloud:oll"]["cap"] == plan
            assert scenario["gate_admitted"] == plan
            assert scenario["after_5_rejections_cloud_model"]["cloud:oll"]["cap"] == plan
            # Local Ollama: a local model's timeouts reach the local slot.
            assert scenario["after_3_timeouts_local_model"]["local:oll"]["cur"] == 1
            assert scenario["after_12_successes_local_model"]["local:oll"]["cur"] == local_c
            assert scenario["stage_node_local_model"] == "local:oll"
            assert scenario["stage_node_cloud_model"] == "cloud:oll"
    changes = baseline["settings changes"]
    assert changes["plan_10_to_3"]["cloud:oll"]["cap"] == 3
    assert changes["plan_1_to_10_and_url_edit"]["cloud:oll"]["cap"] == 10
    # A URL edit alone adds no history event to either slot.
    assert changes["url_edit"]["cloud:oll"]["history"] == \
        changes["plan_10_to_3"]["cloud:oll"]["history"]
    compatible = [key for key in baseline if key.startswith("compatible ")]
    assert len(compatible) == 13
    for key in compatible:
        assert baseline[key]["stage_node"] == "local:lan", key
        assert baseline[key]["slots"]["local:lan"]["cap"] == 2, key
    for c in (8, 10, 16):
        assert baseline[f"compatible cloud_c={c}"]["slots"]["cloud:lan"]["cap"] == 5
        assert baseline[f"lm_studio cloud_c={c}"]["slots"]["cloud:lms"]["cap"] == 5
    assert baseline["lm_studio"]["stage_node"] == "local:lms"
    assert baseline["ollama_com"]["warns_without_plan"] is True


def test_ollama_response_headers_are_never_read(saved_endpoints, monkeypatch) -> None:
    """Header-family parsing is for adaptive endpoints. Whatever a
    fixed-plan or local slot's responses carry, the scheduler does not ask."""
    from prep.services.pipeline import scheduler as sched_mod

    saved_endpoints([p153_characterize.OLLAMA])
    sched = sched_mod.PipelineScheduler()
    sched.load_from_settings()
    asked: list[Any] = []
    monkeypatch.setattr(
        sched_mod, "predict_saturation",
        lambda *args, **kwargs: asked.append(args),
    )
    exhausted = {"x-ratelimit-limit-requests": "10", "x-ratelimit-remaining-requests": "0"}
    for node in ("cloud:oll", "local:oll"):
        sched.record_throughput_for_provider(
            "ollama", "kimi-k2.5:cloud", headers=exhausted, status=200, node_id=node,
        )
    assert asked == []
    assert sched._slots["cloud:oll"].saw_predictive_headers is False
