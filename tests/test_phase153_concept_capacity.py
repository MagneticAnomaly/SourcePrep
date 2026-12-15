"""Phase 153: concept semantic scopes and executor capacity are independent."""
from __future__ import annotations

import json
import threading
from unittest.mock import MagicMock, patch

from prep.core.concept_generate_swarm import synthesize_concepts_swarm
from prep.core.concept_synthesizer import Grounding, SynthesizedConcept
from prep.core.concept_validate_swarm import validate_concepts_swarm
from prep.core.docs_grounding import DocsGrounding
from prep.services.concept_store import VALID_CATEGORIES
from prep.services.pipeline.workers import WorkerFactory


class BlockingLLM:
    def __init__(self, response: str, release_at: int) -> None:
        self.response = response
        self.release_at = release_at
        self.lock = threading.Lock()
        self.active = 0
        self.peak = 0
        self.calls = 0
        self.release = threading.Event()
        self.released = False

    def generate(self, **kwargs):
        with self.lock:
            self.active += 1
            self.calls += 1
            self.peak = max(self.peak, self.active)
            if self.peak >= self.release_at and not self.released:
                self.released = True
                self.release.set()
        if not self.release.wait(2):
            raise TimeoutError("test workers did not overlap")
        with self.lock:
            self.active -= 1
        return self.response, 10


def test_generate_all_categories_with_bounded_executor(tmp_path) -> None:
    llm = BlockingLLM("[]", release_at=4)
    with patch("prep.services.concept_store.concept_store") as store, patch(
        "prep.core.concept_generate_swarm.load_grounding",
        return_value=Grounding(project_name="test"),
    ), patch(
        "prep.core.concept_generate_swarm.load_or_build_docs_grounding",
        return_value=DocsGrounding(version=1, generated_at=0, docs=[]),
    ):
        store.save_many.return_value = (0, 0)
        report = synthesize_concepts_swarm(
            "p", llm=llm, swarm_size=10, max_workers=4,
            idx_dir=tmp_path, project_root=tmp_path, project_name="test",
            save=False,
        )
    assert report.worker_count == len(VALID_CATEGORIES) == 12
    assert report.effective_max_workers == 4
    assert llm.peak == 4
    assert llm.calls == 12


def test_validate_exceeds_five_when_capacity_allows(tmp_path) -> None:
    llm = BlockingLLM(json.dumps({
        "verdict": "T2", "rationale": "supported",
        "counter_evidence": "none", "falsification": "inspect anchor",
    }), release_at=8)
    candidates = [
        SynthesizedConcept(
            title=f"Concept {i}", content="grounded", category="technical",
            tier="T2", tier_pairwise="closer_to_lower", anchors=(f"src/{i}.py",),
        )
        for i in range(8)
    ]
    with patch("prep.services.concept_store.concept_store") as store:
        store.save_many.return_value = (8, 0)
        report = validate_concepts_swarm(
            "p", candidates=candidates, llm=llm, grounding=Grounding(),
            docs=DocsGrounding(version=1, generated_at=0, docs=[]),
            idx_dir=tmp_path, max_workers=8,
        )
    assert report.effective_max_workers == 8
    assert llm.peak == 8
    assert llm.calls == 8


def test_concepts_preserves_explicit_capacity_of_two() -> None:
    llm = MagicMock(provider="openai-compatible", model="test", endpoint_id="router")
    with patch("prep.services.pipeline.scheduler.pipeline_scheduler") as sched:
        sched.full_budget_for_swarm.return_value = None
        sched.capacity_for_endpoint.return_value = 2
        assert WorkerFactory._concepts_capacity(llm, "p") == 2
        sched.capacity_for_endpoint.assert_called_once_with("router", cloud=True)


def test_concepts_capacity_unavailable_uses_caller_fallback() -> None:
    llm = MagicMock(provider="anthropic", model="test", endpoint_id="claude")
    with patch("prep.services.pipeline.scheduler.pipeline_scheduler") as sched:
        sched.full_budget_for_swarm.return_value = None
        sched.capacity_for_endpoint.return_value = None
        assert WorkerFactory._concepts_capacity(llm, "p") is None
