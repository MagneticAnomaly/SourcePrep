"""Phase 155I: a module whose synthesis answer cannot be read is asked for again.

Fifth run with Deep reasoning on ``subq-savant-1.4`` (2026-12-16). The model ended 4 of
54 module-synthesis turns with no answer text. The client sent each of them once more,
and 2 of the 4 came back empty a second time. The worker has a second request with a
smaller prompt, but it made that request only when the first one raised. An answer with
no JSON object in it went straight to "Unparseable response" and the module was lost:
52 of 54 synthesized, 2 files left in no module.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from prep.core.cluster import Cluster, ClusterSynthesizer
from prep.core.epistemic_score import EpistemicEntry

CLUSTER_LOG = "prep.core.cluster"
MODULE = json.dumps({"name": "Core", "summary": "Routes requests to handlers.", "architecture_layers": ["core"]})
MEMBERS = 14


class _SubqClient:
    """A 4M-window client that plays ``answers`` in order; an exception in the list is raised."""

    provider = "openai-compatible"
    model = "subq-savant-1.4"
    endpoint_id = "ep-subq-4m"
    endpoint_url = "https://api.subq.ai/v1"
    timeout = 600.0

    def __init__(self, answers: list[Any]) -> None:
        self.calls: list[dict[str, Any]] = []
        self._answers = list(answers)

    def generate(self, prompt: str = "", **kwargs: Any) -> tuple[str, int]:
        self.calls.append({"prompt": prompt, **kwargs})
        answer = self._answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer, 100


def _synthesize(tmp_path: Path, answers: list[Any]) -> tuple[Any, _SubqClient]:
    member_ids: list[str] = []
    epistemic: dict[str, EpistemicEntry] = {}
    for i in range(MEMBERS):
        rel = f"pkg/mod_{i:02d}.py"
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(f"def fn_{i}():\n    return {i}\n", encoding="utf-8")
        node_id = f"file:{rel}"
        member_ids.append(node_id)
        epistemic[node_id] = EpistemicEntry(
            node_id=node_id, extended_summary=f"Summary {i}", domain_tags=[], architecture_layer="unknown",
        )
    cluster = Cluster(cluster_id="cluster:core:1", primary_tag="core", member_node_ids=member_ids, all_tags={"core"})
    client = _SubqClient(answers)
    synthesizer = ClusterSynthesizer(client, tmp_path, project_id="p1", repo_root=tmp_path)
    module = synthesizer.synthesize_cluster_with_angle(
        cluster, epistemic, [], naming_guidance="be clear", analysis_angle="flow", naming_constraints=[],
    )
    return module, client


def _files_named(prompt: str) -> int:
    return sum(1 for i in range(MEMBERS) if f"pkg/mod_{i:02d}.py" in prompt)


class TestModuleAnswerWithNoJsonObject:
    def test_an_empty_answer_is_asked_for_again(self, tmp_path: Path):
        module, client = _synthesize(tmp_path, ["", MODULE])

        assert module is not None
        assert module.name == "Core"
        assert len(client.calls) == 2

    def test_prose_with_no_json_object_is_asked_for_again(self, tmp_path: Path):
        module, client = _synthesize(tmp_path, ["I could not settle on a name for this group.", MODULE])

        assert module is not None
        assert len(client.calls) == 2

    def test_the_second_request_is_the_smaller_prompt(self, tmp_path: Path):
        _module, client = _synthesize(tmp_path, ["", MODULE])

        first, second = (c["prompt"] for c in client.calls)
        assert _files_named(first) == MEMBERS
        assert _files_named(second) == 10
        assert "Member source implementations" in first
        assert "Member source implementations" not in second

    def test_the_answer_that_could_not_be_read_is_logged(self, tmp_path: Path, caplog: pytest.LogCaptureFixture):
        with caplog.at_level(logging.WARNING, logger=CLUSTER_LOG):
            _synthesize(tmp_path, ["", MODULE])

        messages = [r.getMessage() for r in caplog.records]
        assert any("cluster:core:1" in m and "no JSON object" in m and "0 characters" in m for m in messages)
        assert not any("Unparseable response" in m for m in messages)

    def test_two_answers_with_no_json_object_give_no_module(self, tmp_path: Path, caplog: pytest.LogCaptureFixture):
        with caplog.at_level(logging.WARNING, logger=CLUSTER_LOG):
            module, client = _synthesize(tmp_path, ["", ""])

        assert module is None
        assert len(client.calls) == 2
        assert any("Unparseable response for cluster:core:1" in r.getMessage() for r in caplog.records)

    def test_an_answer_with_a_json_object_is_asked_for_once(self, tmp_path: Path):
        module, client = _synthesize(tmp_path, [MODULE])

        assert module is not None
        assert len(client.calls) == 1

    def test_a_request_that_raised_is_still_asked_for_again(self, tmp_path: Path):
        module, client = _synthesize(tmp_path, [RuntimeError("HTTP 500"), MODULE])

        assert module is not None
        assert len(client.calls) == 2
