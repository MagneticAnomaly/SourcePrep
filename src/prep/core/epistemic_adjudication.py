"""Ontology-neutral epistemic triage and small-model adjudication engine.

Provides shared consolidation and contradiction-adjudication machinery (`H6`)
parameterized by domain profile packs (`Seam S2`) for both SourcePrep
architectural concepts and Epistemologie prose claims:

1. Short synthetic batch identifiers (`F1`, `O1`) replace long UUIDs/hashes to
   save tokens and avoid copy-corruption on small models.
2. Verbatim subject echo (`about` vs `existing_about`) forces explicit subject
   comparison before selecting a relationship, eliminating lookalike-name bugs.
3. Python pre-compares timestamps (`stated_after`) and injects
   `(stated after this assertion)` markers directly into prompts so small
   models never perform raw date arithmetic.
4. Threshold-free System-1 cross-checked triage (`relation`, `covers`,
   `touches`) settles unambiguous restatements or noise without per-model
   confidence tuning, escalating any disagreement to full adjudication.

Adapted under the MIT License from hindsight
(Copyright (c) 2025 Vectorize AI, Inc.).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from .content_sanitizer import sanitize_llm_input

logger = logging.getLogger(__name__)

__all__ = [
    "AdjudicationDomainProfile",
    "AdjudicationJudgment",
    "BatchAdjudicationResult",
    "CODE_CONCEPT_PROFILE",
    "EpistemicItem",
    "PROSE_CLAIM_PROFILE",
    "SyntheticIdTable",
    "TriageDecision",
    "adjudicate_assertions",
    "build_adjudication_system_prompt",
    "build_adjudication_user_prompt",
    "build_triage_prompt",
    "parse_adjudication_response",
    "parse_triage_verdict",
    "stated_after",
    "triage_assertion",
]

_VALID_EFFECTS = frozenset({"unrelated", "repeats", "supports", "refines", "contradicts", "supersedes"})
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


@dataclass(frozen=True)
class EpistemicItem:
    """Domain-neutral representation of a code concept or prose claim."""

    item_id: str
    statement: str
    subject: str = ""
    anchors: tuple[str, ...] = ()
    stated_at: str | int | float | datetime | None = None
    category: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AdjudicationDomainProfile:
    """Seam S2 domain resource configuring mission, exclusions, and hygiene rules."""

    name: str
    item_noun: str
    mission: str
    scope_exclusion_rule: str
    preserve_joiners: bool = False
    allow_noise_drop: bool = False


CODE_CONCEPT_PROFILE = AdjudicationDomainProfile(
    name="prep-code",
    item_noun="architectural concept or constraint",
    mission=(
        "Adjudicate whether newly extracted or paired codebase concepts repeat, "
        "refine, supersede, or genuinely contradict existing active architectural "
        "constraints anchored to overlapping modules."
    ),
    scope_exclusion_rule=(
        "Two constraints anchored to the same file that govern different facets "
        "(for example, logging format vs. retry backoff, or dev mode vs. production "
        "mode) are `unrelated`, NOT `contradicts`. Reserve `contradicts` for "
        "incompatible rules on the exact same subject and facet where neither "
        "explicitly supersedes the other."
    ),
    preserve_joiners=False,
    allow_noise_drop=False,
)

PROSE_CLAIM_PROFILE = AdjudicationDomainProfile(
    name="prep-prose",
    item_noun="document claim",
    mission=(
        "Adjudicate epistemic relationships across claims extracted from a living "
        "document corpus: identify genuine factual or normative contradictions, "
        "temporal supersessions, supporting restatements, and refinements."
    ),
    scope_exclusion_rule=(
        "Differences in scope, tier, optionality, hypothetical alternatives, or "
        "attributed author opinion are NOT `contradicts`. Reserve `contradicts` "
        "for claims asserting incompatible states about the exact same subject, "
        "facet, and applicability window."
    ),
    preserve_joiners=True,
    allow_noise_drop=True,
)


def _parse_timestamp(value: str | int | float | datetime | None) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)):
        if value <= 0:
            return None
        try:
            return datetime.fromtimestamp(float(value), tz=UTC)
        except (OSError, OverflowError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        try:
            return datetime.fromtimestamp(float(text), tz=UTC)
        except (OSError, OverflowError, ValueError):
            return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
    except ValueError:
        return None


def _format_timestamp(value: str | int | float | datetime | None) -> str | None:
    dt = _parse_timestamp(value)
    if dt is None:
        return None
    return dt.isoformat()


def stated_after(
    candidate_at: str | int | float | datetime | None,
    reference_at: str | int | float | datetime | None,
) -> bool:
    """Returns whether ``candidate_at`` is strictly more recent than ``reference_at``."""
    cand_dt = _parse_timestamp(candidate_at)
    ref_dt = _parse_timestamp(reference_at)
    return cand_dt is not None and ref_dt is not None and cand_dt > ref_dt


class SyntheticIdTable:
    """Bijective per-batch mapping between real item IDs and short synthetic tags (`F1`, `O1`)."""

    def __init__(self) -> None:
        self._probe_to_syn: dict[str, str] = {}
        self._syn_to_probe: dict[str, str] = {}
        self._existing_to_syn: dict[str, str] = {}
        self._syn_to_existing: dict[str, str] = {}

    def register_probe(self, real_id: str) -> str:
        """Assigns or returns a short `F<n>` identifier for an incoming assertion."""
        if real_id not in self._probe_to_syn:
            syn = f"F{len(self._probe_to_syn) + 1}"
            self._probe_to_syn[real_id] = syn
            self._syn_to_probe[syn] = real_id
        return self._probe_to_syn[real_id]

    def register_existing(self, real_id: str) -> str:
        """Assigns or returns a short `O<n>` identifier for an existing candidate."""
        if real_id not in self._existing_to_syn:
            syn = f"O{len(self._existing_to_syn) + 1}"
            self._existing_to_syn[real_id] = syn
            self._syn_to_existing[syn] = real_id
        return self._existing_to_syn[real_id]

    def resolve_probe(self, syn_id: str) -> str | None:
        """Maps a synthetic `F<n>` identifier back to its real item ID."""
        return self._syn_to_probe.get(syn_id.strip())

    def resolve_existing(self, syn_id: str) -> str | None:
        """Maps a synthetic `O<n>` identifier back to its real item ID."""
        return self._syn_to_existing.get(syn_id.strip())


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if not text:
        raise ValueError("Empty LLM response")
    fenced = _JSON_FENCE_RE.search(text)
    if fenced:
        text = fenced.group(1).strip()
    else:
        first = text.find("{")
        last = text.rfind("}")
        if first != -1 and last > first:
            text = text[first : last + 1]
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object at root")
    return parsed


# ── System-1 Cross-Checked Triage ────────────────────────────────────────────


@dataclass(frozen=True)
class TriageDecision:
    """Outcome of System-1 triage for one probe assertion against its candidates."""

    probe_id: str
    settled: bool
    outcome: str  # "restates" | "noise" | "escalate"
    matched_existing_id: str | None = None


def build_triage_prompt(
    probe: EpistemicItem,
    candidates: Sequence[EpistemicItem],
    *,
    profile: AdjudicationDomainProfile = PROSE_CLAIM_PROFILE,
) -> tuple[str, dict[str, str]]:
    """Builds a compact cross-checked System-1 triage prompt for a fast model.

    Returns ``(prompt_text, key_to_real_id)`` where candidate keys are ``o0``,
    ``o1``, ... up to 10 candidates.
    """
    capped = list(candidates[:10])
    key_map = {f"o{i}": c.item_id for i, c in enumerate(capped)}
    probe_clean = sanitize_llm_input(
        probe.statement,
        preserve_joiners=profile.preserve_joiners,
        escape_envelope_tags=True,
    )
    probe_date = _format_timestamp(probe.stated_at)
    cand_payload: dict[str, dict[str, Any]] = {}
    for i, c in enumerate(capped):
        key = f"o{i}"
        entry: dict[str, Any] = {
            "text": sanitize_llm_input(
                c.statement,
                preserve_joiners=profile.preserve_joiners,
                escape_envelope_tags=True,
            )
        }
        if c.subject:
            entry["subject"] = c.subject
        c_date = _format_timestamp(c.stated_at)
        if c_date:
            entry["stated_at"] = c_date
        if stated_after(c.stated_at, probe.stated_at):
            entry["stated_after_probe"] = True
        cand_payload[key] = entry

    state = {
        "probe": {
            "text": probe_clean,
            **({"subject": probe.subject} if probe.subject else {}),
            **({"stated_at": probe_date} if probe_date else {}),
        },
        "existing": cand_payload,
    }
    prompt = (
        f"Evaluate `probe` ({profile.item_noun}) against `existing` candidates.\n"
        "Answer every check consistently as one JSON object with keys:\n"
        '- "relation": one of "restates" (already stated for same subject), '
        '"new" (unrelated/new facet), "changes" (contradicts, supersedes, or refines an existing item), '
        'or "noise" (ephemeral chatter with no lasting assertion)\n'
        f'- "match": candidate key ({", ".join(key_map.keys())}) closest to `probe` on the same subject, or null\n'
        '- "covers": object mapping each candidate key to "yes" (already states everything in `probe`) or "no"\n'
        '- "touches": object mapping each candidate key to "yes" (`probe` contradicts, updates, or makes it more specific) or "no"\n\n'
        f"INPUT:\n{json.dumps(state, ensure_ascii=False)}\n\n"
        "Return JSON only."
    )
    return prompt, key_map


def parse_triage_verdict(
    probe: EpistemicItem,
    candidates: Sequence[EpistemicItem],
    raw_response: str,
    key_map: dict[str, str],
    *,
    profile: AdjudicationDomainProfile = PROSE_CLAIM_PROFILE,
) -> TriageDecision:
    """Cross-checks System-1 triage answers without confidence thresholds.

    Any disagreement between ``relation``, ``covers``, and ``touches`` escalates
    the item to full adjudication (`settled=False, outcome="escalate"`).
    """
    parsed = _extract_json_object(raw_response)
    relation = str(parsed.get("relation") or "").strip().lower()
    match_key = str(parsed.get("match") or "").strip().lower()
    raw_covers = parsed.get("covers")
    covers: dict[str, Any] = raw_covers if isinstance(raw_covers, dict) else {}
    raw_touches = parsed.get("touches")
    touches: dict[str, Any] = raw_touches if isinstance(raw_touches, dict) else {}

    cand_by_key = {f"o{i}": c for i, c in enumerate(list(candidates[:10]))}
    for key, cand in cand_by_key.items():
        if str(touches.get(key) or "").strip().lower() == "yes":
            if not stated_after(cand.stated_at, probe.stated_at):
                return TriageDecision(probe_id=probe.item_id, settled=False, outcome="escalate")

    if relation == "noise" and profile.allow_noise_drop:
        return TriageDecision(probe_id=probe.item_id, settled=True, outcome="noise")

    if relation == "restates":
        target_key = match_key if match_key in key_map else ("o0" if len(key_map) == 1 else "")
        if target_key and str(covers.get(target_key) or "").strip().lower() == "yes":
            return TriageDecision(
                probe_id=probe.item_id,
                settled=True,
                outcome="restates",
                matched_existing_id=key_map[target_key],
            )

    return TriageDecision(probe_id=probe.item_id, settled=False, outcome="escalate")


def triage_assertion(
    probe: EpistemicItem,
    candidates: Sequence[EpistemicItem],
    generate_fn: Callable[[str], str],
    *,
    profile: AdjudicationDomainProfile = PROSE_CLAIM_PROFILE,
) -> TriageDecision:
    """Runs System-1 triage for ``probe``; escalates cleanly on empty candidates or errors."""
    if not candidates:
        return TriageDecision(probe_id=probe.item_id, settled=False, outcome="escalate")
    prompt, key_map = build_triage_prompt(probe, candidates, profile=profile)
    try:
        raw = generate_fn(prompt)
        return parse_triage_verdict(probe, candidates, raw, key_map, profile=profile)
    except Exception as exc:
        logger.debug("Triage escalated %s after error: %s", probe.item_id, exc)
        return TriageDecision(probe_id=probe.item_id, settled=False, outcome="escalate")


# ── Small-Model Batch Adjudication ───────────────────────────────────────────


@dataclass(frozen=True)
class AdjudicationJudgment:
    """Resolved epistemic relationship between one probe assertion and one existing candidate."""

    probe_id: str
    existing_id: str
    probe_about: str
    existing_about: str
    effect: str  # "unrelated" | "repeats" | "supports" | "refines" | "contradicts" | "supersedes"
    existing_is_newer: bool
    winner_id: str
    explanation: str = ""


@dataclass
class BatchAdjudicationResult:
    """Parsed and ID-resolved judgments from an adjudication batch."""

    judgments: list[AdjudicationJudgment] = field(default_factory=list)
    duplicates_within_batch: dict[str, str] = field(default_factory=dict)


def build_adjudication_system_prompt(
    profile: AdjudicationDomainProfile = CODE_CONCEPT_PROFILE,
) -> str:
    """Returns a domain-cacheable system prompt tailored for small and frontier models."""
    return (
        f"You adjudicate epistemic relationships between {profile.item_noun}s.\n\n"
        "## TEMPORAL ORDERING\n"
        "Timestamps have already been compared for you. Any existing item marked "
        "`(stated after this assertion)` or `\"newer_than_probe\": true` is MORE RECENT "
        "than the probe assertion. Never reverse that temporal order, even if an older "
        "assertion uses words like 'current' or 'updated'.\n\n"
        "## SUBJECT PRECISION\n"
        "Copy each assertion's subject verbatim as written (`about` and `existing_about`). "
        "Lookalike names that differ by a word, character, or module path (for example, "
        "`ledger-sync` vs `ledger-sink`, `Phase 147` vs `Phase 151`) are DIFFERENT subjects "
        "and MUST be marked `\"unrelated\"`.\n\n"
        "## SCOPE & FACET RULE\n"
        f"{profile.scope_exclusion_rule}\n\n"
        "## ALLOWED EFFECTS\n"
        "- `\"unrelated\"`: different subject, or a different facet of the same subject.\n"
        "- `\"repeats\"`: states the exact same claim or rule already covered.\n"
        "- `\"supports\"`: provides independent corroborating evidence for the same claim.\n"
        "- `\"refines\"`: narrows or clarifies a vague detail without invalidating the existing statement.\n"
        "- `\"supersedes\"`: explicitly replaces an older design/claim (or is the older state replaced by one marked `(stated after this assertion)`).\n"
        "- `\"contradicts\"`: asserts an incompatible fact or rule on the exact same subject, facet, and scope.\n\n"
        "## OUTPUT FORMAT\n"
        "Return one JSON object:\n"
        "{\n"
        "  \"assertions\": [\n"
        "    {\n"
        "      \"probe_id\": \"F1\",\n"
        "      \"about\": \"verbatim subject from F1\",\n"
        "      \"judgments\": [\n"
        "        {\n"
        "          \"existing_id\": \"O1\",\n"
        "          \"existing_about\": \"verbatim subject from O1\",\n"
        "          \"effect\": \"unrelated|repeats|supports|refines|contradicts|supersedes\",\n"
        "          \"reason\": \"one short factual sentence\"\n"
        "        }\n"
        "      ],\n"
        "      \"same_as_probe\": null\n"
        "    }\n"
        "  ]\n"
        "}\n"
        "Judge every listed candidate for each probe assertion. Return JSON only."
    )


def build_adjudication_user_prompt(
    probes: Sequence[EpistemicItem],
    candidates_by_probe: Mapping[str, Sequence[EpistemicItem]],
    *,
    profile: AdjudicationDomainProfile = CODE_CONCEPT_PROFILE,
    id_table: SyntheticIdTable | None = None,
) -> tuple[str, SyntheticIdTable]:
    """Builds the per-batch user message with synthetic IDs (`F1`, `O1`) and precomputed temporal marks."""
    table = id_table if id_table is not None else SyntheticIdTable()

    # Sort probes oldest-first when timestamps exist, preserving input order on ties.
    indexed_probes = list(enumerate(probes))
    indexed_probes.sort(
        key=lambda pair: (
            _parse_timestamp(pair[1].stated_at) is None,
            _parse_timestamp(pair[1].stated_at) or datetime.min.replace(tzinfo=UTC),
            pair[0],
        )
    )
    ordered_probes = [item for _, item in indexed_probes]

    pooled_existing: dict[str, EpistemicItem] = {}
    probe_lines: list[str] = []

    for probe in ordered_probes:
        f_id = table.register_probe(probe.item_id)
        clean_stmt = sanitize_llm_input(
            probe.statement,
            preserve_joiners=profile.preserve_joiners,
            escape_envelope_tags=True,
        )
        ts_str = _format_timestamp(probe.stated_at)
        subj_prefix = f"[subject: {probe.subject}] " if probe.subject else ""
        ts_suffix = f" (stated_at={ts_str})" if ts_str else ""
        probe_lines.append(f"[{f_id}] {subj_prefix}{clean_stmt}{ts_suffix}")

        cands = candidates_by_probe.get(probe.item_id, ())
        cand_tags: list[str] = []
        for cand in cands:
            o_id = table.register_existing(cand.item_id)
            pooled_existing[o_id] = cand
            if stated_after(cand.stated_at, probe.stated_at):
                cand_tags.append(f"{o_id} (stated after this assertion)")
            else:
                cand_tags.append(o_id)
        if cand_tags:
            probe_lines.append(f"  candidate existing items: {', '.join(cand_tags)}")

    existing_entries: list[dict[str, Any]] = []
    for o_id, cand in pooled_existing.items():
        entry: dict[str, Any] = {
            "id": o_id,
            "text": sanitize_llm_input(
                cand.statement,
                preserve_joiners=profile.preserve_joiners,
                escape_envelope_tags=True,
            ),
        }
        if cand.subject:
            entry["subject"] = cand.subject
        if cand.anchors:
            entry["anchors"] = list(cand.anchors[:8])
        ts_str = _format_timestamp(cand.stated_at)
        if ts_str:
            entry["stated_at"] = ts_str
        if ordered_probes and all(
            stated_after(cand.stated_at, p.stated_at) for p in ordered_probes if p.stated_at is not None
        ) and any(p.stated_at is not None for p in ordered_probes):
            entry["newer_than_all_probes"] = True
        existing_entries.append(entry)

    user_prompt = (
        f"## MISSION\n\n{profile.mission}\n\n"
        "## INPUT\n\n"
        "### Probe assertions\n\n"
        + "\n".join(probe_lines)
        + "\n\n### Existing items\n\n"
        + json.dumps(existing_entries, ensure_ascii=False, indent=2)
    )
    return user_prompt, table


def parse_adjudication_response(
    raw_response: str,
    id_table: SyntheticIdTable,
    items_by_id: dict[str, EpistemicItem],
) -> BatchAdjudicationResult:
    """Parses the model's JSON response and resolves synthetic IDs and temporal winners."""
    parsed = _extract_json_object(raw_response)
    entries = parsed.get("assertions")
    if not isinstance(entries, list):
        raise ValueError("Adjudication JSON missing 'assertions' list")

    result = BatchAdjudicationResult()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        raw_f = str(entry.get("probe_id") or "")
        probe_real_id = id_table.resolve_probe(raw_f)
        if probe_real_id is None:
            continue
        probe_about = str(entry.get("about") or "").strip()

        same_as = entry.get("same_as_probe")
        if isinstance(same_as, str) and same_as.strip():
            target_probe = id_table.resolve_probe(same_as)
            if target_probe:
                result.duplicates_within_batch[probe_real_id] = target_probe

        judgments = entry.get("judgments")
        if not isinstance(judgments, list):
            continue

        probe_item = items_by_id.get(probe_real_id)
        for j in judgments:
            if not isinstance(j, dict):
                continue
            raw_o = str(j.get("existing_id") or "")
            existing_real_id = id_table.resolve_existing(raw_o)
            if existing_real_id is None or existing_real_id == probe_real_id:
                continue
            effect = str(j.get("effect") or "unrelated").strip().lower()
            if effect not in _VALID_EFFECTS:
                effect = "unrelated"
            existing_about = str(j.get("existing_about") or "").strip()
            reason = str(j.get("reason") or "").strip()

            existing_item = items_by_id.get(existing_real_id)
            existing_newer = bool(
                probe_item is not None
                and existing_item is not None
                and stated_after(existing_item.stated_at, probe_item.stated_at)
            )
            probe_newer = bool(
                probe_item is not None
                and existing_item is not None
                and stated_after(probe_item.stated_at, existing_item.stated_at)
            )

            if existing_newer:
                winner_id = existing_real_id
            elif probe_newer:
                winner_id = probe_real_id
            else:
                # Deterministic tie-breaker: existing canonical item holds until overturned.
                winner_id = existing_real_id

            result.judgments.append(
                AdjudicationJudgment(
                    probe_id=probe_real_id,
                    existing_id=existing_real_id,
                    probe_about=probe_about,
                    existing_about=existing_about,
                    effect=effect,
                    existing_is_newer=existing_newer,
                    winner_id=winner_id,
                    explanation=reason,
                )
            )
    return result


def adjudicate_assertions(
    probes: Sequence[EpistemicItem],
    candidates_by_probe: Mapping[str, Sequence[EpistemicItem]],
    generate_fn: Callable[[str, str], str],
    *,
    profile: AdjudicationDomainProfile = CODE_CONCEPT_PROFILE,
    triage_fn: Callable[[str], str] | None = None,
) -> BatchAdjudicationResult:
    """Runs optional System-1 triage followed by small-model batch adjudication.

    ``generate_fn(system_prompt, user_prompt) -> raw_json_str`` abstracts over
    ``LLMClient`` or custom test harnesses.
    """
    if not probes:
        return BatchAdjudicationResult()

    items_by_id: dict[str, EpistemicItem] = {p.item_id: p for p in probes}
    for cand_list in candidates_by_probe.values():
        for c in cand_list:
            items_by_id[c.item_id] = c

    settled_judgments: list[AdjudicationJudgment] = []
    escalated_probes: list[EpistemicItem] = []

    if triage_fn is not None:
        for probe in probes:
            cands = candidates_by_probe.get(probe.item_id, ())
            decision = triage_assertion(probe, cands, triage_fn, profile=profile)
            if decision.settled and decision.outcome == "restates" and decision.matched_existing_id:
                existing_item = items_by_id.get(decision.matched_existing_id)
                settled_judgments.append(
                    AdjudicationJudgment(
                        probe_id=probe.item_id,
                        existing_id=decision.matched_existing_id,
                        probe_about=probe.subject,
                        existing_about=existing_item.subject if existing_item else "",
                        effect="repeats",
                        existing_is_newer=bool(
                            existing_item and stated_after(existing_item.stated_at, probe.stated_at)
                        ),
                        winner_id=decision.matched_existing_id,
                        explanation="Settled by cross-checked System-1 triage as restatement.",
                    )
                )
            elif decision.settled and decision.outcome == "noise":
                continue
            else:
                escalated_probes.append(probe)
    else:
        escalated_probes = list(probes)

    active_probes = [p for p in escalated_probes if candidates_by_probe.get(p.item_id)]
    if not active_probes:
        return BatchAdjudicationResult(judgments=settled_judgments)

    system_prompt = build_adjudication_system_prompt(profile)
    user_prompt, id_table = build_adjudication_user_prompt(
        active_probes,
        candidates_by_probe,
        profile=profile,
    )
    raw = generate_fn(system_prompt, user_prompt)
    batch_result = parse_adjudication_response(raw, id_table, items_by_id)
    batch_result.judgments = [*settled_judgments, *batch_result.judgments]
    return batch_result
