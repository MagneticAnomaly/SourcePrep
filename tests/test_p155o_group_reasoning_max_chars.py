"""Phase 155O: group_reasoning max_chars scaling, cut-answer retry, and batched cross-ref guidance."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from prep.core.batch_prompts import (
    build_batched_epistemic_code_prompt,
    build_batched_epistemic_doc_prompt,
)
from prep.core.epistemic_score import EpistemicEntry
from prep.core.group_reasoning import GroupReasoningEngine


class _FakeLLM:
    """Minimal stub LLMClient for GroupReasoningEngine unit tests."""

    def __init__(
        self,
        *,
        model: str = "subq-savant-1.4",
        provider: str = "openai-compatible",
        endpoint_url: str = "https://api.subq.ai/v1",
        responses: list[tuple[str, dict]] | None = None,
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
            text, meta = self._responses.pop(0)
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
