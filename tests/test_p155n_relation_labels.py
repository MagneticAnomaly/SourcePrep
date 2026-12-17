"""Phase 155 review: relation labels for a test and an import.

The code-file enrichment prompts offered four relation labels
(documented_by, configured_by, built_by, references) and none for a test or
an import. In the frozen Labor Ethics baseline, 18 links between a test and
the module it tests were filed as documented_by, and the blind reviewers
marked them wrong. Enrichment and deepening both build code rows from these
two prompts.

The doc-file prompts offered the same code-side labels, which read backwards
from a document's side: in the saved runs a guide was "documented_by" the
code it describes and SECURITY.md "configured_by" the config it explains.
Doc rows get their own labels.

These tests pin the labels the code and doc prompts offer, the direction each
label reads in, and that a label passes through the answer schema and storage
unchanged.
"""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest

from prep.core.batch_prompts import (
    build_batched_epistemic_code_prompt,
    build_batched_epistemic_doc_prompt,
    get_structured_schema,
)
from prep.core.epistemic_enrichment import EPISTEMIC_CODE_PROMPT, EPISTEMIC_DOC_PROMPT
from prep.core.epistemic_score import EpistemicEntry

ADDED = {"imports", "tests", "tested_by"}
KEPT = {"documented_by", "configured_by", "built_by", "references"}

_ITEM = {
    "file_path": "tests/test_campaign_pack.mjs",
    "language": "javascript",
    "pass1_summary": "Tests the campaign pack validator.",
    "pass1_role": "test",
    "neighbor_context": "(none)",
    "source_excerpt": "import { checkCampaignPack } from '../public/campaign.js';",
}


def _single_file_prompt() -> str:
    return EPISTEMIC_CODE_PROMPT.format(**_ITEM)


def _batched_prompt() -> str:
    return build_batched_epistemic_code_prompt([dict(_ITEM)])


PROMPTS: dict[str, Callable[[], str]] = {
    "single_file": _single_file_prompt,
    "batched": _batched_prompt,
}


def _offered(prompt: str) -> list[str]:
    """The relation labels the prompt's answer template offers, in order."""
    found = re.findall(r'"relationship": "([^"]+)"', prompt)
    assert len(found) == 1, found
    return found[0].split("|")


@pytest.mark.parametrize("name", PROMPTS)
def test_code_prompt_offers_labels_for_a_test_and_an_import(name: str) -> None:
    assert ADDED <= set(_offered(PROMPTS[name]()))


@pytest.mark.parametrize("name", PROMPTS)
def test_code_prompt_keeps_the_four_earlier_labels(name: str) -> None:
    assert KEPT <= set(_offered(PROMPTS[name]()))


@pytest.mark.parametrize("name", PROMPTS)
def test_catch_all_label_is_offered_last(name: str) -> None:
    assert _offered(PROMPTS[name]())[-1] == "references"


def test_both_code_prompts_offer_the_same_labels_in_the_same_order() -> None:
    assert _offered(_single_file_prompt()) == _offered(_batched_prompt())


@pytest.mark.parametrize("name", PROMPTS)
def test_code_prompt_says_which_way_each_label_reads(name: str) -> None:
    """A test row points at its module, a module row points at its test: the
    prompt has to say which label fits which side."""
    prompt = PROMPTS[name]()
    assert "relationship reads from this file to the target" in prompt
    assert "imports: this file imports the target" in prompt
    assert "tests: this file is a test of the target" in prompt
    assert "tested_by: the target is a test of this file" in prompt


def test_answer_schema_accepts_any_label() -> None:
    """The structured-output schema leaves the label free, so a label the
    prompt adds needs no schema change and a label outside the list is kept."""
    schema = get_structured_schema("epistemic_code")
    item = schema["properties"]["results"]["items"]
    relationship = item["properties"]["cross_references"]["items"]["properties"]["relationship"]
    assert relationship == {"type": "string"}


@pytest.mark.parametrize("label", sorted(ADDED | {"consumed_by"}))
def test_stored_row_keeps_the_label(label: str) -> None:
    row = {
        "node_id": "file:tests/test_campaign_pack.mjs",
        "extended_summary": "s",
        "domain_tags": [],
        "architecture_layer": "testing",
        "cross_references": [
            {"target": "public/campaign.js", "relationship": label, "context": "module under test"}
        ],
    }
    assert EpistemicEntry.from_dict(row).to_dict()["cross_references"] == row["cross_references"]


# Doc rows

DOC_LABELS = ["documents", "built_by", "references"]

_DOC_ITEM = {
    "file_path": "docs/AI_GUIDE.md",
    "section_names": "Region packs, Campaign packs",
    "pass1_summary": "Guide to the region and campaign pack contracts.",
    "pass1_doc_type": "guide",
    "pass1_doc_status": "active",
    "file_refs": "public/region.js, public/campaign.js",
    "link_targets": "(none)",
    "neighbor_context": "(none)",
    "content_excerpt": "public/region.js owns checkPack() and the schemaVersion 3 contract.",
}


def _single_doc_prompt() -> str:
    return EPISTEMIC_DOC_PROMPT.format(**_DOC_ITEM)


def _batched_doc_prompt() -> str:
    return build_batched_epistemic_doc_prompt([dict(_DOC_ITEM)])


DOC_PROMPTS: dict[str, Callable[[], str]] = {
    "single_doc": _single_doc_prompt,
    "batched_doc": _batched_doc_prompt,
}


@pytest.mark.parametrize("name", DOC_PROMPTS)
def test_doc_prompt_offers_doc_side_labels(name: str) -> None:
    assert _offered(DOC_PROMPTS[name]()) == DOC_LABELS


@pytest.mark.parametrize("name", DOC_PROMPTS)
def test_doc_prompt_drops_labels_that_read_backwards_from_a_document(name: str) -> None:
    offered = set(_offered(DOC_PROMPTS[name]()))
    assert not offered & {"documented_by", "configured_by", "imports", "tests", "tested_by"}


@pytest.mark.parametrize("name", DOC_PROMPTS)
def test_doc_prompt_says_which_way_each_label_reads(name: str) -> None:
    prompt = DOC_PROMPTS[name]()
    assert "relationship reads from this document to the target" in prompt
    assert "documents: this document describes the target" in prompt
    assert "built_by: the target generates this document" in prompt


def test_code_and_doc_prompts_offer_different_labels() -> None:
    assert _offered(_single_file_prompt()) != _offered(_single_doc_prompt())


def test_doc_answer_schema_accepts_any_label() -> None:
    schema = get_structured_schema("epistemic_doc")
    item = schema["properties"]["results"]["items"]
    relationship = item["properties"]["cross_references"]["items"]["properties"]["relationship"]
    assert relationship == {"type": "string"}
