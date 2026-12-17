"""Batched enrichment answers that leave cross references out (frozen SubQ run, 2026-12-16).

``docs/Phase155_UltraLongContextScaling/14_BLIND_PAIR_JUDGMENT_2026-12-16.md`` counts 19
of the SubQ run's 48 rows as enrichment wrote them with no cross reference, against none of
the baseline's 88. All 19 come from two requests of that run:

* The answer for 32 code files (the files a 33-file answer had left out) has no
  ``cross_references`` and no ``design_patterns`` in any row. 12 of its rows were not
  rewritten by deepening afterwards.
* The answer for 17 documents has no ``cross_references``, no ``decision_chains`` and no
  ``doc_status`` in any row. 7 of its rows were not rewritten.

In the ten other captures 1 of 448 rows as enrichment wrote them has no cross reference
and every document row has the other two, and a replay of the same document request has
all three on 17 of 17 rows (``probes/doc_batch_replay``). The answer schema required six
fields and left these optional, and nothing looked at an answer that came back without
them.

No request leaves the machine. Every test replaces the client's HTTP session.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from prep.core.batch_prompts import (
    EPISTEMIC_CODE_REQUIRED_FIELDS,
    EPISTEMIC_DOC_REQUIRED_FIELDS,
    build_batched_epistemic_code_prompt,
    build_batched_epistemic_doc_prompt,
    get_structured_schema,
)
from prep.core.epistemic_enrichment import (
    CROSS_REFERENCE_CHECK_MIN_ROWS,
    CROSS_REFERENCE_CHECK_MIN_SHARE,
)
from prep.core.llm_client import LLMRequestAborted
from tests.test_p155h_cut_batch_answers import (
    ENRICH_LOG,
    _code_nodes,
    _complete,
    _doc_tier,
    _files_asked,
    _forget_learned_parameters,  # noqa: F401  (autouse fixture)
    _messages,
    _Resp,
    _rows_for,
    _Tier,
)

# What the two answers of the frozen run left out of every row.
LEFT_OUT = ("cross_references", "decision_chains", "design_patterns", "doc_status")


def _without_them(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in row.items() if k not in LEFT_OUT} for row in rows]


def _refs(tier: _Tier, n: int) -> list[Any]:
    return tier.rows[tier.nodes[n - 1]["id"]].cross_references or []


# ── The schema ──────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("stage", ["epistemic_code", "epistemic_doc"])
def test_every_field_of_an_entry_is_required(stage: str) -> None:
    entry = get_structured_schema(stage)["properties"]["results"]["items"]
    assert sorted(entry["required"]) == sorted(entry["properties"])


def test_the_fields_the_code_answer_left_out_are_required() -> None:
    assert {"cross_references", "design_patterns"} <= set(EPISTEMIC_CODE_REQUIRED_FIELDS)


def test_the_fields_the_document_answer_left_out_are_required() -> None:
    assert {"cross_references", "decision_chains", "doc_status"} <= set(EPISTEMIC_DOC_REQUIRED_FIELDS)


def test_the_code_prompt_asks_for_every_required_field() -> None:
    prompt = build_batched_epistemic_code_prompt([{"file_path": "src/a.py"}])
    assert [f for f in EPISTEMIC_CODE_REQUIRED_FIELDS if f'"{f}"' not in prompt] == []


def test_the_document_prompt_asks_for_every_required_field() -> None:
    prompt = build_batched_epistemic_doc_prompt([{"file_path": "docs/A.md"}])
    assert [f for f in EPISTEMIC_DOC_REQUIRED_FIELDS if f'"{f}"' not in prompt] == []


@pytest.mark.parametrize("kind", ["doc", "code"])
def test_the_request_is_sent_with_the_schema_that_requires_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    tier = _doc_tier(tmp_path, monkeypatch, 2) if kind == "doc" else _Tier(tmp_path, monkeypatch, _code_nodes(tmp_path, 2))
    tier.answer_with([_complete(_rows_for(tier, [1, 2]))])

    tier.run()

    sent = tier.sent[0]["response_format"]["json_schema"]
    assert sent["schema"] == get_structured_schema(f"epistemic_{kind}")
    assert "cross_references" in sent["schema"]["properties"]["results"]["items"]["required"]


# ── The enricher: an answer that came back without them ─────────────────────────────────


class TestAnAnswerWithoutCrossReferences:
    def test_the_thresholds_these_tests_assume(self):
        assert CROSS_REFERENCE_CHECK_MIN_ROWS == 8
        assert CROSS_REFERENCE_CHECK_MIN_SHARE == 0.25

    def test_its_files_are_asked_for_again(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        everything = list(range(1, 9))
        tier.answer_with([
            _complete(_without_them(_rows_for(tier, everything))),
            _complete(_rows_for(tier, everything, note="second answer")),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (8, 0)
        assert len(tier.sent) == 2
        assert all(_refs(tier, n) for n in everything)
        assert tier.summary(5) == "Summary of docs/GUIDE_05.md from the second answer."

    def test_the_second_answer_brings_the_other_fields_too(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        everything = list(range(1, 9))
        tier.answer_with([
            _complete(_without_them(_rows_for(tier, everything))),
            _complete(_rows_for(tier, everything, note="second answer")),
        ])

        tier.run()

        assert all(tier.rows[node["id"]].decision_chains for node in tier.nodes)

    def test_the_second_request_names_only_the_files_without(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _complete(_rows_for(tier, [1]) + _without_them(_rows_for(tier, [2, 3, 4, 5, 6, 7, 8]))),
            _complete(_rows_for(tier, [2, 3, 4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        tier.run()

        assert _files_asked(tier.sent[1]) == tier.paths[1:]
        assert tier.summary(1) == "Summary of docs/GUIDE_01.md from the first answer."
        assert tier.summary(2) == "Summary of docs/GUIDE_02.md from the second answer."

    def test_a_row_is_replaced_only_by_one_that_has_them(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        everything = list(range(1, 9))
        second = _rows_for(tier, everything, note="second answer")
        tier.answer_with([
            _complete(_without_them(_rows_for(tier, everything))),
            _complete(second[:4] + _without_them(second[4:])),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (8, 0)
        assert tier.summary(4) == "Summary of docs/GUIDE_04.md from the second answer."
        assert tier.summary(5) == "Summary of docs/GUIDE_05.md from the first answer."
        assert not _refs(tier, 5)

    def test_a_file_the_second_answer_leaves_out_keeps_its_row(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        everything = list(range(1, 9))
        tier.answer_with([
            _complete(_without_them(_rows_for(tier, everything))),
            _complete(_rows_for(tier, [1, 2, 3], note="second answer")),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (8, 0)
        assert tier.summary(8) == "Summary of docs/GUIDE_08.md from the first answer."

    def test_it_is_asked_for_once_only(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        everything = list(range(1, 9))
        tier.answer_with([
            _complete(_without_them(_rows_for(tier, everything))),
            _complete(_without_them(_rows_for(tier, everything, note="second answer"))),
            _complete(_rows_for(tier, everything, note="third answer")),
        ])

        tier.run()

        assert len(tier.sent) == 2
        assert (tier.done, tier.failed) == (8, 0)

    def test_an_answer_with_them_in_a_quarter_of_its_rows_is_sent_once(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _complete(_rows_for(tier, [1, 2]) + _without_them(_rows_for(tier, [3, 4, 5, 6, 7, 8]))),
        ])

        tier.run()

        assert len(tier.sent) == 1
        assert (tier.done, tier.failed) == (8, 0)

    def test_an_answer_for_a_few_files_is_sent_once(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 7)
        tier.answer_with([_complete(_without_them(_rows_for(tier, list(range(1, 8)))))])

        tier.run()

        assert len(tier.sent) == 1
        assert (tier.done, tier.failed) == (7, 0)

    def test_a_request_that_fails_keeps_the_rows_and_halves_nothing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        everything = list(range(1, 9))
        tier.answer_with([
            _complete(_without_them(_rows_for(tier, everything))),
            _Resp(400, {"error": {"message": "bad request"}}),
        ])

        with caplog.at_level(logging.WARNING, logger=ENRICH_LOG):
            tier.run()

        assert len(tier.sent) == 2
        assert (tier.done, tier.failed) == (8, 0)
        assert tier.summary(8) == "Summary of docs/GUIDE_08.md from the first answer."
        assert [m for m in _messages(caplog) if "request for cross references failed" in m]

    def test_a_stage_told_to_stop_is_not_held_up(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([_complete(_without_them(_rows_for(tier, list(range(1, 9)))))])
        sent = tier.sent
        first = tier.client._session.post

        def _post(url: str, **kw: Any) -> Any:
            if sent:
                raise LLMRequestAborted("the stage was stopped")
            return first(url, **kw)

        monkeypatch.setattr(tier.client._session, "post", _post)

        with pytest.raises(LLMRequestAborted):
            tier.run()

    def test_the_log_says_how_many_rows_had_them_and_names_the_files(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([
            _complete(_rows_for(tier, [1]) + _without_them(_rows_for(tier, [2, 3, 4, 5, 6, 7, 8]))),
            _complete(_rows_for(tier, [2, 3, 4, 5, 6, 7, 8], note="second answer", renumber=True)),
        ])

        with caplog.at_level(logging.INFO, logger=ENRICH_LOG):
            tier.run()

        asked = next(m for m in _messages(caplog) if "cross reference in" in m)
        assert "1 of 8 rows" in asked
        assert "docs/GUIDE_02.md" in asked and "docs/GUIDE_01.md" not in asked
        assert [m for m in _messages(caplog) if "7 of 7 rows have a cross reference after asking again" in m]

    def test_a_complete_answer_logs_nothing_about_them(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog):
        tier = _doc_tier(tmp_path, monkeypatch, 8)
        tier.answer_with([_complete(_rows_for(tier, list(range(1, 9))))])

        with caplog.at_level(logging.INFO, logger=ENRICH_LOG):
            tier.run()

        assert not [m for m in _messages(caplog) if "cross reference" in m]

    def test_code_files_are_asked_for_again_too(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        tier = _Tier(tmp_path, monkeypatch, _code_nodes(tmp_path, 9))
        everything = list(range(1, 10))
        tier.answer_with([
            _complete(_without_them(_rows_for(tier, everything))),
            _complete(_rows_for(tier, everything, note="second answer")),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (9, 0)
        assert len(tier.sent) == 2
        assert all(_refs(tier, n) for n in everything)

    def test_the_frozen_runs_code_batch(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        # One row of 33 came back, then the other 32 with no cross reference in any.
        tier = _Tier(tmp_path, monkeypatch, _code_nodes(tmp_path, 33))
        rest = list(range(2, 34))
        tier.answer_with([
            _complete(_rows_for(tier, [1])),
            _complete(_without_them(_rows_for(tier, rest, note="second answer", renumber=True))),
            _complete(_rows_for(tier, rest, note="third answer", renumber=True)),
        ])

        tier.run()

        assert (tier.done, tier.failed) == (33, 0)
        assert [len(_files_asked(body)) for body in tier.sent] == [33, 32, 32]
        assert _files_asked(tier.sent[2]) == tier.paths[1:]
        assert all(_refs(tier, n) for n in range(1, 34))
        assert tier.summary(1) == "Summary of src/part_01.py from the first answer."
        assert tier.summary(33) == "Summary of src/part_33.py from the third answer."
