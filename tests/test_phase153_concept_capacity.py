"""Phase 153 (E, finding 9): how the Concepts stage fans out.

On an adaptive cloud endpoint every Generate category and every Validate
candidate is submitted at once and the scheduler's per-request gate
throttles what is in flight, so the queue behind the gate is what drives
discovery. The draft sized each pool from one read of the endpoint's
capacity: a pool no wider than the gate never queues at it, and Auto never
moved (and an unreadable capacity meant 12 threads, or a hard-coded 5).

Every other endpoint keeps the fan-out it had: Generate on three scopes
and three threads, Validate on five.

The ``_concepts_fanout`` tests use a real scheduler with endpoints saved in
the real settings store, and the end-to-end ones a real ``LLMClient``
through the real gate with only its HTTP step replaced.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any
from unittest.mock import patch

import pytest

from prep.core.concept_generate_swarm import (
    _GEN_SWARM_MANIFEST_FILENAME,
    invalidate_generate_manifest,
    synthesize_concepts_swarm,
)
from prep.core.concept_synthesizer import Grounding, SynthesizedConcept
from prep.core.concept_validate_swarm import validate_concepts_swarm
from prep.core.docs_grounding import DocsGrounding
from prep.core.llm_client import LLMClient, LLMRequestAborted
from prep.services.concept_store import VALID_CATEGORIES
from prep.services.pipeline import scheduler as sched_mod
from prep.services.pipeline.scheduler import PipelineScheduler
from prep.services.pipeline.stages import StageId
from prep.services.pipeline.workers import WorkerFactory

VERDICT = json.dumps({
    "verdict": "T2", "rationale": "supported",
    "counter_evidence": "none", "falsification": "inspect anchor",
})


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


class GatedLLM(LLMClient):
    """A real client whose HTTP step is replaced: it takes ``latency``
    seconds, answers ``response`` and reports a success, all inside the
    real ``generate()`` and so behind the real request gate."""

    def __init__(self, endpoint: dict, response: str, latency: float = 0.01) -> None:
        super().__init__(endpoint["url"], "m", provider=endpoint["provider"],
                         endpoint_id=endpoint["id"])
        self._response = response
        self._latency = latency
        self._count_lock = threading.Lock()
        self.calls = 0
        self.active = 0
        self.peak = 0
        # When set, no call answers until it returns True: lets a test
        # hold the first answers until every worker has reached the gate,
        # so the queue it is about does not depend on thread start-up.
        self.hold_until: Any = None

    def _generate_internal(self, **kwargs: Any):
        with self._count_lock:
            self.calls += 1
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            deadline = time.monotonic() + 10
            while self.hold_until is not None and not self.hold_until():
                assert time.monotonic() < deadline, "the expected queue never formed"
                time.sleep(0.001)
            self.hold_until = None
            time.sleep(self._latency)
            self._record_throughput(headers={}, status=200)
            return self._response, 1
        finally:
            with self._count_lock:
                self.active -= 1


def _candidates(count: int) -> list[SynthesizedConcept]:
    return [
        SynthesizedConcept(
            title=f"Concept {i}", content="grounded", category="technical",
            tier="T2", tier_pairwise="closer_to_lower", anchors=(f"src/{i}.py",),
        )
        for i in range(count)
    ]


def _generate(llm: Any, tmp_path, **kwargs: Any):
    with patch("prep.services.concept_store.concept_store") as store, patch(
        "prep.core.concept_generate_swarm.load_grounding",
        return_value=Grounding(project_name="test"),
    ), patch(
        "prep.core.concept_generate_swarm.load_or_build_docs_grounding",
        return_value=DocsGrounding(version=1, generated_at=0, docs=[]),
    ):
        store.save_many.return_value = (0, 0)
        return synthesize_concepts_swarm(
            "p", llm=llm, idx_dir=tmp_path, project_root=tmp_path,
            project_name="test", save=False, **kwargs,
        )


def _validate(llm: Any, candidates: list[SynthesizedConcept], tmp_path, **kwargs: Any):
    with patch("prep.services.concept_store.concept_store") as store:
        store.save_many.side_effect = lambda project, rows: (len(rows), 0)
        report = validate_concepts_swarm(
            "p", candidates=candidates, llm=llm, grounding=Grounding(),
            docs=DocsGrounding(version=1, generated_at=0, docs=[]),
            idx_dir=tmp_path, **kwargs,
        )
        saved_rows = [row for call in store.save_many.call_args_list for row in call.args[1]]
    return report, saved_rows


# ── The swarms themselves ───────────────────────────────────────────


def test_generate_all_categories_with_bounded_executor(tmp_path) -> None:
    llm = BlockingLLM("[]", release_at=4)
    report = _generate(llm, tmp_path, swarm_size=10, max_workers=4)
    assert report.worker_count == len(VALID_CATEGORIES) == 12
    assert report.effective_max_workers == 4
    assert llm.peak == 4
    assert llm.calls == 12


def test_validate_exceeds_five_when_capacity_allows(tmp_path) -> None:
    llm = BlockingLLM(VERDICT, release_at=8)
    report, _rows = _validate(llm, _candidates(8), tmp_path, max_workers=8)
    assert report.effective_max_workers == 8
    assert llm.peak == 8
    assert llm.calls == 8


# ── Which fan-out an endpoint gets: real scheduler, real settings ───


def _fanout(saved_endpoints, monkeypatch, endpoints: list[dict], provider: str,
            model: str, endpoint_id: str):
    saved_endpoints(endpoints)
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
    endpoint = next(ep for ep in endpoints if ep["id"] == endpoint_id)
    client = LLMClient(endpoint["url"], model, provider=provider, endpoint_id=endpoint_id)
    node = sched.resolve_node_for_model(provider, model, endpoint_id)
    assert sched.acquire("proj", StageId.CONCEPTS, node)
    return WorkerFactory._concepts_fanout(client)


def _ollama(cloud_c: int, local_c: int = 1) -> list[dict]:
    return [{"id": "oll", "provider": "ollama", "url": "http://localhost:11434",
             "local_concurrency": local_c, "cloud_concurrency": cloud_c}]


@pytest.mark.parametrize("name,endpoints,provider,model,endpoint_id", [
    ("Ollama Cloud Max", _ollama(10), "ollama", "kimi-k2.5:cloud", "oll"),
    ("Ollama Cloud Pro", _ollama(3), "ollama", "kimi-k2.5:cloud", "oll"),
    ("Ollama Cloud Free", _ollama(1), "ollama", "kimi-k2.5:cloud", "oll"),
    ("Ollama Cloud Free, cloud-pattern model", _ollama(1, 4), "ollama", "kimi-k2:1t-cloud", "oll"),
    ("local Ollama, 1", _ollama(3, 1), "ollama", "llama3:8b", "oll"),
    ("local Ollama, 4", _ollama(3, 4), "ollama", "llama3:8b", "oll"),
    ("LM Studio", [{"id": "lms", "provider": "lm-studio", "url": "http://localhost:1234",
                    "local_concurrency": 1}], "lm-studio", "qwen-local", "lms"),
    ("compatible on localhost", [{"id": "lms", "provider": "openai-compatible",
                                  "url": "http://localhost:1234/v1", "local_concurrency": 1,
                                  "cloud_concurrency": 0}],
     "openai-compatible", "qwen-local", "lms"),
    ("compatible on a LAN name", [{"id": "box", "provider": "openai-compatible",
                                   "url": "http://gpu-box.lan:8000/v1", "local_concurrency": 2,
                                   "cloud_concurrency": 0}],
     "openai-compatible", "qwen-local", "box"),
], ids=lambda value: value if isinstance(value, str) and " " in value else None)
def test_ollama_and_local_endpoints_keep_three_and_five(
    saved_endpoints, monkeypatch, tmp_path, name, endpoints, provider, model, endpoint_id,
) -> None:
    """Reviewer probe (concepts sizing): on the draft, Ollama Cloud Max got
    Validate on 10 threads, Ollama Cloud Free got Generate on 1 thread,
    and a local model with ``local_concurrency=1`` a pool of 1. All of
    them were 3 and 5 before."""
    swarm_size, gen_threads, val_threads = _fanout(
        saved_endpoints, monkeypatch, endpoints, provider, model, endpoint_id,
    )
    assert (swarm_size, gen_threads, val_threads) == (3, None, None)

    # And what those arguments make the swarms do is the old fan-out.
    llm = BlockingLLM("[]", release_at=3)
    gen = _generate(llm, tmp_path, swarm_size=swarm_size, max_workers=gen_threads)
    assert (gen.worker_count, gen.effective_max_workers, llm.peak) == (3, 3, 3)
    val_llm = BlockingLLM(VERDICT, release_at=5)
    val, _rows = _validate(val_llm, _candidates(40), tmp_path)
    assert (val.effective_max_workers, val_llm.peak) == (5, 5)


@pytest.mark.parametrize("endpoint", [
    {"id": "r", "provider": "openai-compatible", "url": "https://openrouter.ai/api/v1",
     "cloud_concurrency": 0},
    {"id": "r", "provider": "openai-compatible", "url": "https://openrouter.ai/api/v1",
     "cloud_concurrency": 2},
    {"id": "k", "provider": "openai-compatible", "url": "https://api.moonshot.ai/v1",
     "cloud_concurrency": 10},
    {"id": "g", "provider": "google", "url": "https://generativelanguage.googleapis.com",
     "cloud_concurrency": 10},
    {"id": "o", "provider": "openai", "url": "https://api.openai.com/v1", "cloud_concurrency": 0},
    {"id": "a", "provider": "anthropic", "url": "https://api.anthropic.com",
     "cloud_concurrency": 0},
], ids=lambda e: f"{e['provider']}@{e['cloud_concurrency']}")
def test_adaptive_endpoints_submit_every_task(saved_endpoints, monkeypatch, endpoint) -> None:
    """Per-category Generate and per-candidate Validate, whatever the
    ceiling. The thread bound is a resource guard, the same for all."""
    fanout = _fanout(saved_endpoints, monkeypatch, [endpoint], endpoint["provider"],
                     "m", endpoint["id"])
    assert fanout == (10, WorkerFactory._CONCEPTS_MAX_THREADS,
                      WorkerFactory._CONCEPTS_MAX_THREADS)
    assert WorkerFactory._CONCEPTS_MAX_THREADS >= len(VALID_CATEGORIES)


def test_fanout_without_a_client_or_a_slot_is_the_old_one() -> None:
    assert WorkerFactory._concepts_fanout(None) == (3, None, None)
    orphan = LLMClient("http://localhost:11434", "llama3:8b", provider="ollama")
    assert WorkerFactory._concepts_fanout(orphan) == (3, None, None)


# ── End to end on an adaptive endpoint: the gate throttles, demand
#    drives discovery ──────────────────────────────────────────────────


@pytest.fixture
def adaptive_llm(saved_endpoints, monkeypatch):
    def _make(ceiling: int, response: str, latency: float = 0.01):
        endpoint = {"id": "r", "provider": "openai-compatible",
                    "url": "https://openrouter.ai/api/v1", "cloud_concurrency": ceiling}
        saved_endpoints([endpoint])
        sched = PipelineScheduler()
        sched.sync_endpoint_concurrency()
        monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)
        llm = GatedLLM(endpoint, response, latency)
        return sched, sched._slots["cloud:r"], llm
    return _make


def test_generate_on_auto_is_throttled_by_the_gate_and_grows_it(adaptive_llm, tmp_path) -> None:
    """Reviewer probe P6 at the stage: twelve categories behind a limit of
    five. In flight never exceeds the limit, and the seven that queue are
    the demand that moves it."""
    sched, slot, llm = adaptive_llm(0, "[]")
    swarm_size, gen_threads, _val = WorkerFactory._concepts_fanout(llm)
    # Five in flight, the other seven queued at the gate, before any answers.
    llm.hold_until = lambda: slot.waiting_requests == 7

    report = _generate(llm, tmp_path, swarm_size=swarm_size, max_workers=gen_threads)

    assert report.worker_count == 12 and llm.calls == 12
    assert report.effective_max_workers == 12, "one thread per category"
    assert not report.failed_workers
    assert llm.peak <= slot.current_limit
    assert slot.current_limit == 6, "5 -> 6: one round of successes with a queue"
    assert slot.in_flight_requests == 0 and slot.waiting_requests == 0


def test_validate_on_auto_discovers_under_sustained_demand(adaptive_llm, tmp_path) -> None:
    sched, slot, llm = adaptive_llm(0, VERDICT, latency=0.004)
    _size, _gen, val_threads = WorkerFactory._concepts_fanout(llm)

    report, rows = _validate(llm, _candidates(120), tmp_path, max_workers=val_threads)

    assert llm.calls == 120 and len(rows) == 120
    assert report.effective_max_workers == WorkerFactory._CONCEPTS_MAX_THREADS
    assert report.unvalidated == 0
    assert slot.current_limit > 5, "the queue behind the gate grew the limit"
    assert llm.peak <= slot.current_limit
    assert slot.current_limit <= WorkerFactory._CONCEPTS_MAX_THREADS, (
        "never past the load the stage really showed"
    )


@pytest.mark.parametrize("ceiling", [1, 2, 4])
def test_custom_ceiling_holds_in_flight_through_both_swarms(adaptive_llm, tmp_path, ceiling) -> None:
    """Custom N is a promise about requests in flight, not a pool size:
    all twelve categories and all thirty candidates run, N at a time."""
    sched, slot, llm = adaptive_llm(ceiling, "[]", latency=0.003)
    swarm_size, gen_threads, val_threads = WorkerFactory._concepts_fanout(llm)

    gen = _generate(llm, tmp_path, swarm_size=swarm_size, max_workers=gen_threads)
    assert gen.worker_count == 12 and not gen.failed_workers

    llm._response = VERDICT
    val, rows = _validate(llm, _candidates(30), tmp_path, max_workers=val_threads)
    assert len(rows) == 30

    assert llm.calls == 42
    assert llm.peak <= ceiling
    assert slot.current_limit <= ceiling


# ── Timeouts and aborts keep what finished ──────────────────────────


class SlowAfter:
    """Answers the first ``fast`` calls at once; the rest block until
    ``release`` is set."""

    def __init__(self, response: str, fast: int) -> None:
        self.response = response
        self.fast = fast
        self.calls = 0
        self.lock = threading.Lock()
        self.release = threading.Event()

    def generate(self, **kwargs):
        with self.lock:
            self.calls += 1
            mine = self.calls
        if mine > self.fast:
            self.release.wait(10)
        return self.response, 1


def test_validate_timeout_keeps_the_verdicts_that_came_back(tmp_path) -> None:
    """With one worker thread and forty candidates, ``as_completed`` timed
    out inside a ``with ThreadPoolExecutor`` block: the block's exit ran
    every queued call to completion and then the timeout was raised, so
    every verdict was thrown away. Generate hands candidates over unsaved,
    so all forty were lost."""
    llm = SlowAfter(VERDICT, fast=3)
    started = time.monotonic()
    report, rows = _validate(
        llm, _candidates(40), tmp_path, max_workers=1, total_timeout_s=0.3,
    )
    elapsed = time.monotonic() - started
    llm.release.set()

    assert report.timed_out is True
    assert len(rows) == 3, "the three verdicts that came back are saved"
    assert {row["status"] for row in rows} == {"active"}
    assert report.unvalidated == 37
    assert report.parse_failures == 0, "an unreached candidate is not a rejected one"
    assert llm.calls <= 5, "the queue was not drained"
    assert elapsed < 5


def test_validate_does_not_archive_candidates_it_was_stopped_before_reaching(tmp_path) -> None:
    class Stopped:
        calls = 0

        def generate(self, **kwargs):
            Stopped.calls += 1
            if Stopped.calls > 2:
                raise LLMRequestAborted("pipeline cancelled")
            return VERDICT, 1

    report, rows = _validate(Stopped(), _candidates(6), tmp_path, max_workers=1)
    assert len(rows) == 2
    assert report.unvalidated == 4
    assert report.archived == 0


def test_generate_timeout_keeps_finished_scopes_and_does_not_mark_itself_fresh(tmp_path) -> None:
    candidate = json.dumps({"concepts": []})
    llm = SlowAfter(candidate, fast=2)
    started = time.monotonic()
    report = _generate(llm, tmp_path, swarm_size=3, total_timeout_s=0.3)
    llm.release.set()

    assert report.timed_out is True
    assert len(report.failed_workers) == 1
    assert len(report.candidates_emitted_per_scope) == 2
    assert time.monotonic() - started < 5
    assert not (tmp_path / _GEN_SWARM_MANIFEST_FILENAME).exists()


def test_a_worker_still_at_the_gate_when_the_swarm_gives_up_sends_nothing(
    adaptive_llm, tmp_path,
) -> None:
    """Stragglers blocked at the gate stop there. Their answers would be
    discarded, and on providers that count failed and abandoned requests
    they would still cost quota."""
    sched, slot, llm = adaptive_llm(1, VERDICT, latency=0.4)
    # Hold the first answer until the other five are queued behind it.
    llm.hold_until = lambda: slot.waiting_requests == 5
    report, rows = _validate(
        llm, _candidates(6), tmp_path, max_workers=6, total_timeout_s=0.6,
    )
    assert report.timed_out is True
    deadline = time.monotonic() + 5
    while slot.in_flight_requests or slot.waiting_requests:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    # Six candidates, one lease, 0.4 s a call, 0.6 s allowed: the first
    # finishes, the second is in flight when the swarm gives up, and the
    # four still at the gate must not send.
    assert llm.calls <= 2, "the workers queued behind never sent"
    assert len(rows) + report.unvalidated == 6
    assert report.unvalidated >= 4


def test_invalidating_the_manifest_makes_the_next_run_generate_again(tmp_path) -> None:
    manifest = tmp_path / _GEN_SWARM_MANIFEST_FILENAME
    manifest.write_text("{}")
    invalidate_generate_manifest(tmp_path)
    assert not manifest.exists()
    invalidate_generate_manifest(tmp_path)      # already gone: no error
    invalidate_generate_manifest(None)


@pytest.mark.parametrize("stop_after,marks_fresh", [(3, True), (1, False)])
def test_generate_stopped_by_an_abort_does_not_mark_itself_fresh(
    tmp_path, monkeypatch, stop_after, marks_fresh,
) -> None:
    """A run cut short by a cancel or a hold produced some scopes and not
    others. Written as fresh, the missing ones would never be generated.
    The control (nothing aborted) shows the same run does mark itself."""
    from prep.core import concept_generate_swarm as gen_mod

    # One candidate per axis, so whichever scope gets an answer keeps one.
    answer = json.dumps([
        {"title": f"Grounded {category}", "content": "A long enough grounded statement.",
         "category": category, "tier": "T2", "tier_pairwise": "closer_to_lower",
         "anchors": [f"src/{category}.py"], "counter_evidence": "none",
         "falsification": "inspect"}
        for category in ("architecture", "security", "technical")
    ])
    written: list[dict] = []
    monkeypatch.setattr(gen_mod, "_rationale_fingerprint", lambda project_id: (1, 1.0))
    monkeypatch.setattr(
        gen_mod, "_write_gen_swarm_manifest", lambda idx_dir, payload: written.append(payload),
    )

    class StoppedPartway:
        def __init__(self) -> None:
            self.calls = 0
            self.lock = threading.Lock()

        def generate(self, **kwargs):
            with self.lock:
                self.calls += 1
                mine = self.calls
            if mine > stop_after:
                raise LLMRequestAborted("pipeline cancelled")
            return answer, 1

    report = _generate(StoppedPartway(), tmp_path, swarm_size=3, force=True)

    assert report.candidates_after_dedup >= 1
    assert report.aborted_workers == 3 - stop_after
    assert len(report.failed_workers) == 3 - stop_after
    assert bool(written) is marks_fresh


def test_blocker3_concepts_worker_abort_paths_raise_and_invalidate_manifest(
    saved_endpoints, monkeypatch, tmp_path,
) -> None:
    """Blocker 3: driving the real WorkerFactory._concepts_worker through
    pre-cancel, soft-hold, pause, and mid-run cancel raises HoldPausedError /
    PipelinePausedError / PipelineCancelledError, invalidates the generate
    manifest so resume re-runs, and never returns completed."""
    from types import SimpleNamespace
    from prep.services.cancellation import (
        CancellationToken,
        PipelineCancelledError,
        PipelinePausedError,
    )
    from prep.services.pipeline.holds import HoldPausedError

    ep = {
        "id": "router",
        "provider": "openai-compatible",
        "url": "https://openrouter.ai/api/v1",
        "cloud_concurrency": 1,
    }
    saved_endpoints([ep])
    sched = PipelineScheduler()
    sched.sync_endpoint_concurrency()
    monkeypatch.setattr(sched_mod, "pipeline_scheduler", sched)

    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    proj = SimpleNamespace(id="proj", name="test", path=str(tmp_path))
    monkeypatch.setattr("prep.services.project_helpers.require_project", lambda pid: proj)
    monkeypatch.setattr("prep.core.project_registry.project_index_dir", lambda p: str(idx_dir))

    gen_payload = json.dumps([
        {"title": f"Concept {i}", "content": "A grounded concept description.",
         "category": "technical", "tier": "T2", "tier_pairwise": "closer_to_lower",
         "anchors": [f"src/{i}.py"], "counter_evidence": "none", "falsification": "check"}
        for i in range(6)
    ])

    class ScriptedAdaptiveLLM(GatedLLM):
        def __init__(self, on_val_call) -> None:
            super().__init__(ep, gen_payload, latency=0.005)
            self._on_val_call = on_val_call
            self.val_calls = 0

        def _generate_internal(self, **kwargs: Any):
            with self._count_lock:
                self.calls += 1
            prompt = kwargs.get("prompt", "")
            if "Concept 0" in prompt or "Concept " in prompt:
                with self._count_lock:
                    self.val_calls += 1
                    n = self.val_calls
                self._on_val_call(n)
                return VERDICT, 1
            return gen_payload, 1

    def _run_case(mode: str, expected_exc: type[BaseException]) -> int:
        token = CancellationToken()
        sched._holds.clear()
        manifest = idx_dir / _GEN_SWARM_MANIFEST_FILENAME
        manifest.write_text("{}")
        seed_calls = 0

        def _on_val(n: int) -> None:
            if n == 1:
                if mode == "hold":
                    sched.set_hold(
                        "proj", "cloud:router",
                        reason="soft_hold", set_by_project="other",
                    )
                elif mode == "pause":
                    token.pause()
                elif mode == "cancel_mid":
                    token.cancel()

        llm = ScriptedAdaptiveLLM(_on_val)
        if mode == "pre_cancel":
            token.cancel()

        def _fake_seed(*a, **kw):
            nonlocal seed_calls
            seed_calls += 1
            return {"concepts_created": 0, "questions_created": 0}

        monkeypatch.setattr(WorkerFactory, "_get_llm_client_for_task", staticmethod(lambda task, *a, **kw: llm))
        monkeypatch.setattr("prep.core.concept_seeder.seed_concepts", _fake_seed)
        with patch("prep.services.concept_store.concept_store") as store, patch(
            "prep.core.concept_generate_swarm.load_grounding",
            return_value=Grounding(project_name="test"),
        ), patch(
            "prep.core.concept_generate_swarm.load_or_build_docs_grounding",
            return_value=DocsGrounding(version=1, generated_at=0, docs=[]),
        ):
            store.get_stats.return_value = {"module_rationale_count": 0, "total": 0}
            store.save_many.return_value = (1, 0)
            slot = SimpleNamespace(cancel_token=token)
            worker = WorkerFactory._concepts_worker("proj")
            with pytest.raises(expected_exc):
                worker(slot, lambda *a, **kw: None)

        assert not manifest.exists(), f"{mode}: manifest must be invalidated"
        return llm.calls + seed_calls

    assert _run_case("pre_cancel", PipelineCancelledError) == 0
    _run_case("hold", HoldPausedError)
    _run_case("pause", PipelinePausedError)
    _run_case("cancel_mid", PipelineCancelledError)


def test_minor2_editorial_curator_reraises_abort_without_fallback_persist(tmp_path) -> None:
    """Review Minor 2: curate_validated_concepts must re-raise LLMRequestAborted
    rather than catching Exception and writing uncurated fallback concepts."""
    from prep.core.concept_editorial_curator import curate_validated_concepts

    class AbortingCuratorLLM:
        def generate(self, **kwargs: Any):
            raise LLMRequestAborted("cancelled during curation")

    with patch("prep.services.concept_store.concept_store") as store:
        with pytest.raises(LLMRequestAborted):
            curate_validated_concepts(
                "proj",
                validated_items=[{"title": "C1", "content": "desc", "category": "technical",
                                  "tier": "T2", "status": "active", "confidence": 0.8,
                                  "anchors": ["src/a.py"]}],
                llm=AbortingCuratorLLM(),
                grounding=Grounding(project_name="test"),
                idx_dir=tmp_path,
            )
        store.clear_generated.assert_not_called()
        store.save_many.assert_not_called()
