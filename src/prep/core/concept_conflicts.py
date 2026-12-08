"""Concept conflict detection and semantic adjudication for Prep.

Provides two layers:
1. ``detect_conflicts(concepts)``: deterministic anchor-overlap candidate
   generator identifying active ``constraint`` and ``architecture`` concepts
   that share file anchors (fast, zero-LLM).
2. ``adjudicate_conflicts(concepts, ...)``: semantic adjudication over the
   shared-anchor candidates via ``prep.core.epistemic_adjudication``
   (short synthetic IDs, verbatim subject echo, and Python-precomputed temporal
   ordering), filtering out co-located concepts covering distinct facets and
   distinguishing genuine contradictions from temporal supersessions.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .epistemic_adjudication import (
    CODE_CONCEPT_PROFILE,
    EpistemicItem,
    adjudicate_assertions,
)

logger = logging.getLogger(__name__)

_CONFLICTING_CATEGORIES = frozenset({"constraint", "architecture"})
_ACTIONABLE_CONFLICT_EFFECTS = frozenset({"contradicts", "supersedes"})


@dataclass
class ConceptConflict:
    """Represents a potential or semantically adjudicated conflict between two concepts."""

    concept_a_id: str
    concept_a_title: str
    concept_b_id: str
    concept_b_title: str
    shared_anchors: list[str]
    winner_id: str
    relation: str = "potential_conflict"
    explanation: str = ""
    adjudicated: bool = False


def detect_conflicts(concepts: list[dict[str, Any]]) -> list[ConceptConflict]:
    """Finds active constraint/architecture concepts sharing one or more file anchors."""
    active = [
        c
        for c in concepts
        if c.get("status") == "active" and c.get("category", "") in _CONFLICTING_CATEGORIES
    ]

    conflicts: list[ConceptConflict] = []
    seen_pairs: set[frozenset[str]] = set()

    for i, a in enumerate(active):
        anchors_a = set(a.get("anchors", []))
        if not anchors_a:
            continue

        for b in active[i + 1 :]:
            anchors_b = set(b.get("anchors", []))
            shared = anchors_a & anchors_b
            if not shared:
                continue

            pair_key = frozenset({a["id"], b["id"]})
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)

            a_time = a.get("created_at", 0)
            b_time = b.get("created_at", 0)
            winner_id = a["id"] if a_time <= b_time else b["id"]

            conflicts.append(
                ConceptConflict(
                    concept_a_id=a["id"],
                    concept_a_title=a.get("title", ""),
                    concept_b_id=b["id"],
                    concept_b_title=b.get("title", ""),
                    shared_anchors=sorted(shared),
                    winner_id=winner_id,
                )
            )

    return conflicts


def _concept_to_epistemic_item(concept: dict[str, Any]) -> EpistemicItem:
    title = str(concept.get("title") or "").strip()
    body = str(concept.get("description") or concept.get("rationale") or concept.get("content") or "").strip()
    statement = f"{title}: {body}" if title and body else (title or body)
    anchors = tuple(str(a) for a in (concept.get("anchors") or []) if a)
    subject = title or (anchors[0] if anchors else str(concept["id"]))
    stated_at = concept.get("updated_at") or concept.get("created_at")
    return EpistemicItem(
        item_id=str(concept["id"]),
        subject=subject,
        statement=statement,
        anchors=anchors,
        stated_at=stated_at,
        category=str(concept.get("category") or ""),
    )


def adjudicate_conflicts(
    concepts: list[dict[str, Any]],
    *,
    generate_fn: Callable[[str, str], str] | None = None,
    llm_client: Any | None = None,
    triage_fn: Callable[[str], str] | None = None,
    include_superseded: bool = True,
) -> list[ConceptConflict]:
    """Adjudicates shared-anchor candidate pairs with the universal epistemic engine.

    Uses ``detect_conflicts(concepts)`` as the graph candidate generator so only
    anchor-overlapping active concepts are sent to the model. Falls back to
    heuristic ``detect_conflicts`` results if neither ``generate_fn`` nor
    ``llm_client`` is supplied or if the model call fails.
    """
    candidates = detect_conflicts(concepts)
    if not candidates:
        return []

    if generate_fn is None and llm_client is not None:
        def _client_generate(system_prompt: str, user_prompt: str) -> str:
            out = llm_client.generate(user_prompt, system=system_prompt)
            return str(out[0]) if isinstance(out, tuple) else str(out)

        generate_fn = _client_generate

    if generate_fn is None:
        return candidates

    by_id = {str(c["id"]): c for c in concepts if "id" in c}
    items_by_id = {cid: _concept_to_epistemic_item(c) for cid, c in by_id.items()}

    probes: list[EpistemicItem] = []
    seen_probes: set[str] = set()
    candidates_by_probe: dict[str, list[EpistemicItem]] = {}
    candidate_pair_map: dict[tuple[str, str], ConceptConflict] = {}

    for cand in candidates:
        a_item = items_by_id.get(cand.concept_a_id)
        b_item = items_by_id.get(cand.concept_b_id)
        if a_item is None or b_item is None:
            continue
        # Treat concept_b as the probe evaluated against concept_a.
        if b_item.item_id not in seen_probes:
            probes.append(b_item)
            seen_probes.add(b_item.item_id)
        candidates_by_probe.setdefault(b_item.item_id, []).append(a_item)
        candidate_pair_map[(b_item.item_id, a_item.item_id)] = cand

    try:
        batch = adjudicate_assertions(
            probes,
            candidates_by_probe,
            generate_fn,
            profile=CODE_CONCEPT_PROFILE,
            triage_fn=triage_fn,
        )
    except Exception as exc:
        logger.warning("Concept conflict semantic adjudication failed; returning heuristic candidates: %s", exc)
        return candidates

    allowed_effects = _ACTIONABLE_CONFLICT_EFFECTS if include_superseded else frozenset({"contradicts"})
    confirmed: list[ConceptConflict] = []
    for judgment in batch.judgments:
        base = candidate_pair_map.get((judgment.probe_id, judgment.existing_id))
        if base is None or judgment.effect not in allowed_effects:
            continue
        confirmed.append(
            ConceptConflict(
                concept_a_id=base.concept_a_id,
                concept_a_title=base.concept_a_title,
                concept_b_id=base.concept_b_id,
                concept_b_title=base.concept_b_title,
                shared_anchors=base.shared_anchors,
                winner_id=judgment.winner_id,
                relation=judgment.effect,
                explanation=judgment.explanation,
                adjudicated=True,
            )
        )
    return confirmed
