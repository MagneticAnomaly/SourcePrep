"""Phase 155O: group_reasoning max_chars scaling, cut-answer retry, and batched cross-ref guidance.

The second half of the file covers what the retry must not cost. A swarm worker that asks
twice takes twice as long, and the fan-out aborts when no group completes for its stall
window, which fails the stage. A second request can also fail, or come back worse than the
first. ``tests/test_p155o_batch_cross_references.py`` has the enrichment side.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from prep.core.batch_prompts import (
    build_batched_epistemic_code_prompt,
    build_batched_epistemic_doc_prompt,
)
from prep.core.epistemic_score import EpistemicEntry
from prep.core.group_reasoning import (
    GROUP_ANSWER_MAX_CHARS_CEILING,
    LARGE_WINDOW_STALL_TIMEOUT_S,
    LARGE_WINDOW_WALL_FLOOR_S,
    GroupReasoningEngine,
)
from prep.core.llm_client import LLMRequestAborted
from prep.services.pipeline.holds import HoldPausedError


class _FakeLLM:
    """Minimal stub LLMClient for GroupReasoningEngine unit tests."""

    def __init__(
        self,
        *,
        model: str = "subq-savant-1.4",
        provider: str = "openai-compatible",
        endpoint_url: str = "https://api.subq.ai/v1",
        responses: list[tuple[str, dict] | BaseException] | None = None,
    ) -> None:
        self.model = model
        self.provider = provider
        self.endpoint_url = endpoint_url
        self.endpoint_id = None
        self._responses = list(responses or [])
        self.calls: list[dict] = []
        self.last_response_meta: dict = {}

    def generate(self, prompt: str, **kwargs):
        self.calls.append({"prompt": prompt, **kwargs})
        if self._responses:
            response = self._responses.pop(0)
            if isinstance(response, BaseException):
                raise response
            text, meta = response
        else:
            text, meta = (
                json.dumps(
                    {
                        "pattern": "layered",
                        "data_flow": "a -> b",
                        "coupling_risks": [],
                        "blast_radius": ["a.py"],
                        "architectural_insight": "clean",
                    }
                ),
                {"finish_reason": "stop", "provider": self.provider},
            )
        self.last_response_meta = meta
        return text, 100


def _sample_inputs():
    epistemic = {
        "file:a.py": EpistemicEntry(
            node_id="file:a.py",
            extended_summary="Module A",
            domain_tags=["core"],
            architecture_layer="business_logic",
            subsystem="core",
            design_patterns=[],
            cross_references=[],
            tech_debt=[],
            staleness_risk="low",
            epistemic_confidence=0.9,
        ),
        "file:b.py": EpistemicEntry(
            node_id="file:b.py",
            extended_summary="Module B",
            domain_tags=["core"],
            architecture_layer="business_logic",
            subsystem="core",
            design_patterns=[],
            cross_references=[],
            tech_debt=[],
            staleness_risk="low",
            epistemic_confidence=0.9,
        ),
    }
    edges = [{"source": "file:a.py", "target": "file:b.py", "kind": "imports"}]
    return ["file:a.py", "file:b.py"], epistemic, edges


def _run_method(engine: GroupReasoningEngine, angled: bool):
    members, epistemic, edges = _sample_inputs()
    if angled:
        return engine.analyze_group_with_angle(
            "g1", members, epistemic, edges, "boundaries", ["coupling"],
        )
    return engine.analyze_group("g1", members, epistemic, edges)


@pytest.mark.parametrize("angled", [False, True])
@pytest.mark.parametrize(
    "model,provider,endpoint_url",
    [
        ("qwen3:8b-unknown-test", "ollama", "http://localhost:11434"),
        ("test-unlisted-model", "openai-compatible", "https://example.com/v1"),
    ],
)
def test_small_or_unknown_window_keeps_8k_max_chars(
    tmp_path: Path, angled: bool, model: str, provider: str, endpoint_url: str,
) -> None:
    llm = _FakeLLM(model=model, provider=provider, endpoint_url=endpoint_url)
    engine = GroupReasoningEngine(llm=llm, index_dir=tmp_path)
    with patch("prep.core.group_reasoning.hold_paused_for_llm", return_value=False):
        entry = _run_method(engine, angled)
    assert entry is not None
    assert len(llm.calls) == 1
    assert llm.calls[0]["max_chars"] == 8_000


@pytest.mark.parametrize("angled", [False, True])
def test_4m_window_scales_max_chars_above_8k(tmp_path: Path, angled: bool) -> None:
    llm = _FakeLLM(
        model="subq-savant-1.4",
        provider="openai-compatible",
        endpoint_url="https://api.subq.ai/v1",
    )
    engine = GroupReasoningEngine(llm=llm, index_dir=tmp_path)
    with patch("prep.core.group_reasoning.hold_paused_for_llm", return_value=False):
        entry = _run_method(engine, angled)
    assert entry is not None
    assert len(llm.calls) == 1
    assert llm.calls[0]["max_chars"] == 96_000
    assert llm.calls[0]["num_predict"] == 65_536


@pytest.mark.parametrize("angled", [False, True])
@pytest.mark.parametrize("finish_reason", ["max_chars", "length"])
def test_cut_answer_retries_once_with_doubled_limits(
    tmp_path: Path, angled: bool, finish_reason: str,
) -> None:
    good_json = json.dumps(
        {
            "pattern": "hub-and-spoke",
            "data_flow": "complete flow",
            "coupling_risks": ["r1"],
            "blast_radius": ["a.py", "b.py"],
            "architectural_insight": "full answer",
        }
    )
    llm = _FakeLLM(
        model="qwen3:8b-unknown-test",
        provider="ollama",
        endpoint_url="http://localhost:11434",
        responses=[
            ('{"pattern": "hub', {"finish_reason": finish_reason, "provider": "ollama"}),
            (good_json, {"finish_reason": "stop", "provider": "ollama"}),
        ],
    )
    engine = GroupReasoningEngine(llm=llm, index_dir=tmp_path)
    with patch("prep.core.group_reasoning.hold_paused_for_llm", return_value=False):
        entry = _run_method(engine, angled)

    assert entry is not None
    assert entry.architectural_insight == "full answer"
    assert len(llm.calls) == 2
    assert llm.calls[1]["num_predict"] == llm.calls[0]["num_predict"] * 2
    assert llm.calls[1]["max_chars"] == llm.calls[0]["max_chars"] * 2


@pytest.mark.parametrize("angled", [False, True])
def test_cut_answer_stops_after_second_attempt(tmp_path: Path, angled: bool) -> None:
    llm = _FakeLLM(
        model="qwen3:8b-unknown-test",
        provider="ollama",
        endpoint_url="http://localhost:11434",
        responses=[
            ('{"pattern": "one', {"finish_reason": "max_chars", "provider": "ollama"}),
            ('{"pattern": "two', {"finish_reason": "max_chars", "provider": "ollama"}),
        ],
    )
    engine = GroupReasoningEngine(llm=llm, index_dir=tmp_path)
    with patch("prep.core.group_reasoning.hold_paused_for_llm", return_value=False):
        _run_method(engine, angled)

    assert len(llm.calls) == 2


def test_batched_epistemic_prompts_include_cross_reference_discipline() -> None:
    doc_prompt = build_batched_epistemic_doc_prompt(
        [
            {
                "file_path": "docs/ARCH.md",
                "section_names": "Overview",
                "pass1_summary": "Architecture notes",
                "pass1_doc_type": "reference",
                "pass1_doc_status": "active",
                "file_refs": "src/prep/server.py",
                "link_targets": "docs/CLI.md",
                "neighbor_context": "(none)",
                "content_excerpt": "See src/prep/server.py",
            }
        ]
    )
    assert "- cross_references:" in doc_prompt
    assert "concrete cross-references" in doc_prompt

    code_prompt = build_batched_epistemic_code_prompt(
        [
            {
                "file_path": "src/a.py",
                "language": "python",
                "pass1_summary": "Module A",
                "pass1_role": "core",
                "neighbor_context": "(none)",
                "source_excerpt": "import b",
            }
        ]
    )
    assert "concrete imports, tests, configs, or docs" in code_prompt


# ── What asking twice must not cost ─────────────────────────────────────────────────────

SMALL = {"model": "qwen3:8b-unknown-test", "provider": "ollama", "endpoint_url": "http://localhost:11434"}
SUBQ = {"model": "subq-savant-1.4", "provider": "openai-compatible", "endpoint_url": "https://api.subq.ai/v1"}
STOPPED = {"finish_reason": "stop"}

# The shape of the frozen SubQ run's group answer: stopped inside blast_radius, before
# architectural_insight was written.
CUT_ANSWER = (
    '{"pattern": "sync compiler", "data_flow": "packs are compiled to static files", '
    '"coupling_risks": ["suite counts disagree"], "blast_radius": ["public/region.js'
)


def _whole_answer(insight: str = "whole answer") -> str:
    return json.dumps({
        "pattern": "sync compiler",
        "data_flow": "packs are compiled to static files",
        "coupling_risks": ["suite counts disagree"],
        "blast_radius": ["public/region.js", "public/app.js"],
        "architectural_insight": insight,
    })


def _engine(tmp_path: Path, llm: _FakeLLM) -> GroupReasoningEngine:
    return GroupReasoningEngine(llm=llm, index_dir=tmp_path)


def _analyze(tmp_path: Path, llm: _FakeLLM, angled: bool):
    with patch("prep.core.group_reasoning.hold_paused_for_llm", return_value=False):
        return _run_method(_engine(tmp_path, llm), angled)


@pytest.mark.parametrize("angled", [False, True])
def test_a_second_request_that_fails_keeps_the_cut_answer(tmp_path: Path, angled: bool) -> None:
    llm = _FakeLLM(**SMALL, responses=[(CUT_ANSWER, {"finish_reason": "max_chars"}), RuntimeError("HTTP 500")])

    entry = _analyze(tmp_path, llm, angled)

    assert len(llm.calls) == 2
    assert entry is not None
    assert entry.pattern == "sync compiler"
    assert entry.coupling_risks == ["suite counts disagree"]


@pytest.mark.parametrize("angled", [False, True])
def test_a_stage_told_to_stop_during_the_second_request_stops(tmp_path: Path, angled: bool) -> None:
    llm = _FakeLLM(
        **SMALL,
        responses=[(CUT_ANSWER, {"finish_reason": "max_chars"}), LLMRequestAborted("the stage was stopped")],
    )

    with pytest.raises(LLMRequestAborted):
        _analyze(tmp_path, llm, angled)


@pytest.mark.parametrize("angled", [False, True])
@pytest.mark.parametrize("held_at", [1, 2])
def test_a_hold_stops_the_group_before_the_request_it_precedes(
    tmp_path: Path, angled: bool, held_at: int,
) -> None:
    """The requests are sent inside a ``try`` that catches ``Exception``; a hold is not one
    of the failures that try turns into "no row" or "keep the cut answer"."""
    llm = _FakeLLM(**SMALL, responses=[(CUT_ANSWER, {"finish_reason": "max_chars"})])
    held = [n == held_at for n in (1, 2)]

    with patch("prep.core.group_reasoning.hold_paused_for_llm", side_effect=held):
        with pytest.raises(HoldPausedError):
            _run_method(_engine(tmp_path, llm), angled)

    assert len(llm.calls) == held_at - 1


def test_a_first_request_that_fails_gives_no_row(tmp_path: Path) -> None:
    llm = _FakeLLM(**SMALL, responses=[RuntimeError("HTTP 500")])

    assert _analyze(tmp_path, llm, angled=False) is None
    assert len(llm.calls) == 1


def test_an_empty_second_answer_keeps_the_cut_answer(tmp_path: Path) -> None:
    llm = _FakeLLM(**SMALL, responses=[(CUT_ANSWER, {"finish_reason": "length"}), ("", STOPPED)])

    entry = _analyze(tmp_path, llm, angled=False)

    assert entry is not None
    assert entry.pattern == "sync compiler"


def test_of_two_cut_answers_the_longer_is_kept(tmp_path: Path) -> None:
    shorter = CUT_ANSWER[: CUT_ANSWER.index(', "coupling_risks"')]
    llm = _FakeLLM(
        **SMALL,
        responses=[(CUT_ANSWER, {"finish_reason": "max_chars"}), (shorter, {"finish_reason": "max_chars"})],
    )

    entry = _analyze(tmp_path, llm, angled=False)

    assert entry is not None
    assert entry.coupling_risks == ["suite counts disagree"]


def test_a_second_answer_that_is_whole_replaces_a_longer_cut_one(tmp_path: Path) -> None:
    padded = CUT_ANSWER + "x" * 500
    llm = _FakeLLM(**SMALL, responses=[(padded, {"finish_reason": "max_chars"}), (_whole_answer(), STOPPED)])

    entry = _analyze(tmp_path, llm, angled=False)

    assert entry is not None
    assert entry.architectural_insight == "whole answer"


@pytest.mark.parametrize("finish_reason", ["max_chars", "length"])
def test_on_a_large_window_a_cut_answer_gets_no_more_room(tmp_path: Path, finish_reason: str) -> None:
    # 96,000 characters is five times what a row keeps: an answer cut there ran away.
    llm = _FakeLLM(**SUBQ, responses=[(CUT_ANSWER, {"finish_reason": finish_reason}), (_whole_answer(), STOPPED)])

    entry = _analyze(tmp_path, llm, angled=True)

    assert entry is not None and entry.architectural_insight == "whole answer"
    assert [c["max_chars"] for c in llm.calls] == [GROUP_ANSWER_MAX_CHARS_CEILING] * 2
    assert [c["num_predict"] for c in llm.calls] == [65_536, 65_536]


def test_no_window_gets_more_than_the_ceiling_after_a_cut(tmp_path: Path) -> None:
    engine = _engine(tmp_path, _FakeLLM(**SMALL))
    limits = engine._group_output_limits(1_000)

    for _ in range(6):
        limits = limits.after_a_cut()

    assert limits.max_chars == GROUP_ANSWER_MAX_CHARS_CEILING


def test_on_a_large_window_the_context_size_covers_the_larger_reserve(tmp_path: Path) -> None:
    llm = _FakeLLM(**SUBQ)

    _analyze(tmp_path, llm, angled=False)

    call = llm.calls[0]
    assert call["num_predict"] == 65_536
    assert call["num_ctx"] >= len(call["prompt"]) // 4 + call["num_predict"]


@pytest.mark.parametrize("is_cloud,usual", [(True, 180.0), (False, 300.0)])
def test_the_swarm_waits_longer_for_a_group_on_a_large_window(tmp_path: Path, is_cloud: bool, usual: float) -> None:
    assert _engine(tmp_path, _FakeLLM(**SMALL))._swarm_stall_timeout_s(is_cloud) == usual
    assert _engine(tmp_path, _FakeLLM(**SUBQ))._swarm_stall_timeout_s(is_cloud) == LARGE_WINDOW_STALL_TIMEOUT_S


@pytest.mark.parametrize(
    "llm_kwargs,is_cloud,expected,total",
    [
        (SMALL, False, 300.0, 1800.0),
        (SMALL, True, 180.0, 900.0),
        (SUBQ, True, LARGE_WINDOW_STALL_TIMEOUT_S, LARGE_WINDOW_WALL_FLOOR_S),
    ],
)
def test_the_swarm_is_started_with_that_wait_and_total(
    tmp_path: Path, llm_kwargs: dict[str, str], is_cloud: bool, expected: float, total: float,
) -> None:
    """One group, so the total is the floor: the usual one, or the large window's."""
    started: list[dict[str, Any]] = []

    class _Swarm:
        def __init__(self, **kwargs: Any) -> None:
            started.append(kwargs)

        def execute(self, **kwargs: Any) -> None:
            return None

    llm = _FakeLLM(**llm_kwargs)
    engine = _engine(tmp_path, llm)
    members, epistemic, edges = _sample_inputs()
    with (
        patch("prep.core.group_reasoning.SwarmOrchestrator", _Swarm),
        patch("prep.core.group_reasoning.WorkerFactory._get_coordinator_llm_client", return_value=llm),
        patch("prep.core.llm_client._is_cloud_endpoint", return_value=is_cloud),
    ):
        assert engine._run_swarm([("g1", members)], epistemic, edges) == {}

    assert [s["worker_timeout_s"] for s in started] == [expected]
    assert [s["max_wall_time_s"] for s in started] == [total]


def test_a_large_window_allows_a_group_asked_twice_at_the_measured_rate() -> None:
    """94 s for 8,000 characters is the slowest request measured; see the constants' comment."""
    one_request = GROUP_ANSWER_MAX_CHARS_CEILING / 8_000 * 94

    assert LARGE_WINDOW_STALL_TIMEOUT_S >= 2 * one_request
    assert LARGE_WINDOW_WALL_FLOOR_S > LARGE_WINDOW_STALL_TIMEOUT_S
