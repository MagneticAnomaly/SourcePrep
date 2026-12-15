"""Whole-board editorial curator & consolidator (Pass 3.5) for Concepts.

Runs once per pipeline Stage 13 completion after Validate (Pass 3) filters out
hallucinations, unverified guesses, and leaf trivia. Given all validated
candidates together alongside the root Atlas and any system-seeded concepts, a
single LLM call merges fragmented subsystem facets into cohesive concepts,
scrubs internal phase/ticket jargon into plain engineering English, and ranks
up to the target concept budget.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from prep.services.concept_store import VALID_CATEGORIES
from prep.services.pipeline.holds import (
    HoldPausedError,
    hold_paused_for_llm,
    raise_hold_paused_for_llm,
)

from .concept_synthesizer import Grounding, _strip_fence, order_code_anchors_first
from .concept_validate_swarm import _clean_assertion_text
from .llm_client import LLMRequestAborted

logger = logging.getLogger(__name__)


@dataclass
class CurationReport:
    """Aggregate metrics from one whole-board editorial curation pass."""
    input_active: int = 0
    curated_active: int = 0
    merged_count: int = 0
    demoted_to_triage: int = 0
    dropped_leaf: int = 0
    fallback_used: bool = False
    saved: int = 0
    elapsed_seconds: float = 0.0


_JARGON_LEADING_RE = re.compile(
    r"^\s*(?:Phase\s+\d+[A-Za-z0-9_.-]*|Phase\s+[A-Z]\b|MEM-\d+|REAUTH-\d+)\s*[:-]?\s*",
    re.IGNORECASE,
)
_JARGON_PAREN_RE = re.compile(
    r"\s*\((?:Phase\s+[A-Za-z0-9_.-]+|REAUTH-\d+|MEM-\d+|T[123]|P\d+-\w+)\)",
    re.IGNORECASE,
)
_JARGON_PHRASE_RE = re.compile(
    r"\b(?:Phase\s+\d+[A-Za-z0-9_.-]*|Phase\s+[A-Z](?=\s+(?:soft|hard|cap|gate|limit|path|check|seed|swarm|pass)))\s+",
    re.IGNORECASE,
)


def _scrub_internal_jargon(text: str) -> str:
    """Remove leftover internal phase numbers or ticket IDs from curated text."""
    s = (text or "").strip()
    if not s:
        return ""
    s = _JARGON_PAREN_RE.sub("", s)
    s = _JARGON_LEADING_RE.sub("", s)
    s = _JARGON_PHRASE_RE.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    if s and s[0].islower():
        s = s[0].upper() + s[1:]
    return s


CURATOR_SYSTEM_PROMPT = """You are a Chief Architect & Technical Editor performing a whole-board curation pass over validated architectural concepts for a codebase.

Your job is to transform a list of separately validated candidates into the definitive, crystal-clear set of foundational concepts that a staff engineer or AI coding agent relies on from Day 1.

RULES (strict):
1. CONSOLIDATE FRAGMENTED SIBLINGS: When 2-4 validated candidates describe closely related facets of the SAME architectural mechanism (for example, multiple rate-limit adapter classes or separate helpers inside one pipeline mechanism), merge them into ONE cohesive concept citing all merged `source_ids`.
2. FILTER RESIDUAL LEAF TRIVIA: If any candidate describes an isolated UI page (404 route, debug toggle), auxiliary deploy secret wrapper, minor no-op shim, or trivial helper rather than system/subsystem architecture, omit it from `curated` and place its index in `dropped_leaf_ids`.
3. NO DUPLICATION OF SYSTEM CONCEPTS: Do NOT emit a concept that duplicates any item listed under `EXISTING SYSTEM-SEEDED CONCEPTS`. Fold overlapping nuances elsewhere or put duplicate IDs in `dropped_leaf_ids`.
4. PLAIN-ENGLISH / ZERO-JARGON CLARITY: Rewrite awkward academic phrasing and strip ALL internal phase numbers ("Phase 145", "Phase A soft cap", "Phase 25B"), ticket codes ("MEM-03", "REAUTH-1"), or team slang. Every title and paragraph must make immediate sense cold to an outsider.
5. STRICT GROUNDING: NEVER invent claims, symbols, or behaviors that are not supported by the cited `source_ids`. Every item in `curated` MUST list at least one valid integer index in `source_ids`.
6. INTENTIONAL RANKING & BUDGET: Order `curated` from the most foundational system-wide pillars (`core_pillar`) down to major subsystem invariants (`subsystem_rule`), keeping between the requested min and max count.

OUTPUT SCHEMA — strict JSON object ONLY, no markdown fences, no extra prose:
{
  "curated": [
    {
      "source_ids": [0, 3],
      "title": "<= 85 chars, plain jargon-free architectural statement",
      "category": "architecture | constraint | decision | tradeoff | security | technical | domain | pattern | product | process | epistemic | brand",
      "assertion": "<= 200 chars, concise declarative code invariant naming concrete modules/types (no shell commands)",
      "content": "2-4 crisp, self-contained sentences: (1) what the mechanism/boundary does, (2) why this design or tradeoff was chosen, and (3) what breaks or must be preserved when modifying these modules."
    }
  ],
  "dropped_leaf_ids": [5, 9]
}
"""


def build_curator_prompt(
    *,
    project_name: str,
    atlas_summary: str,
    segment_atlases: list[dict],
    active_candidates: list[dict],
    existing_system_concepts: list[str],
    target_min: int,
    target_max: int,
    window_tokens: Optional[int] = None,
) -> tuple[str, str]:
    """Build ``(system, user)`` prompt pair for Pass 3.5 editorial curation."""
    win = window_tokens or 0
    atlas_cap = None if win >= 250_000 else 6000
    seg_count_cap = len(segment_atlases) if win >= 250_000 else 6
    seg_char_cap = 4000 if win >= 250_000 else 600
    body_cap = 4000 if win >= 250_000 else 700

    parts: list[str] = []
    parts.append(f"PROJECT: {project_name or '(unnamed)'}")
    parts.append(f"TARGET CURATED ACTIVE COUNT: {target_min} to {target_max} concepts (fewer sharper pillars win over padding)")
    parts.append("")

    if atlas_summary:
        parts.append("SYSTEM ATLAS OVERVIEW:")
        parts.append(atlas_summary if atlas_cap is None else atlas_summary[:atlas_cap])
        parts.append("")

    if segment_atlases:
        shown_segs = segment_atlases[:seg_count_cap]
        parts.append(f"SUBSYSTEM SUMMARIES ({len(shown_segs)}):")
        for seg in shown_segs:
            parts.append(f"- {seg.get('name')} ({seg.get('file_count', 0)} files): {(seg.get('content') or '')[:seg_char_cap]}")
        parts.append("")

    if existing_system_concepts:
        parts.append("EXISTING SYSTEM-SEEDED CONCEPTS (already active — do NOT duplicate these):")
        for title in existing_system_concepts:
            parts.append(f"  - {title}")
        parts.append("")

    parts.append(f"VALIDATED CANDIDATE CONCEPTS ({len(active_candidates)} items, indexed 0..{len(active_candidates) - 1}):")
    for idx, c in enumerate(active_candidates):
        anchors = ", ".join((c.get("anchors") or [])[:5])
        parts.append(
            f"[{idx}] ({c.get('category', 'technical')} | altitude={c.get('altitude', 'subsystem_rule')} "
            f"| conf={float(c.get('confidence') or 0.65):.2f}) {c.get('title', '')}"
        )
        if anchors:
            parts.append(f"    anchors: {anchors}")
        if c.get("assertion"):
            parts.append(f"    invariant: {c['assertion']}")
        parts.append(f"    body: {(c.get('content') or '')[:body_cap]}")
    parts.append("")
    parts.append("EMIT STRICT JSON OBJECT ONLY.")
    return CURATOR_SYSTEM_PROMPT, "\n".join(parts)


def _parse_curator_payload(text: str) -> Optional[dict]:
    """Parse JSON object returned by the editorial curator LLM call."""
    if not text or not text.strip():
        return None
    raw = _strip_fence(text.strip()).strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            parsed = json.loads(raw[start:end + 1])
        except json.JSONDecodeError:
            return None
    if not isinstance(parsed, dict) or not isinstance(parsed.get("curated"), list):
        return None
    return parsed


def curate_validated_concepts(
    project_id: str,
    validated_items: list[dict],
    *,
    llm: Any,
    grounding: Grounding,
    idx_dir: Optional[Path] = None,
    replace_existing: bool = True,
    dry_run: bool = False,
) -> CurationReport:
    """Consolidate, scrub jargon from, and rank Validate's active survivors."""
    t0 = time.time()
    active_items = [dict(d) for d in validated_items if d.get("status") == "active"]
    triage_items = [dict(d) for d in validated_items if d.get("status") == "triage_pending"]
    archived_items = [dict(d) for d in validated_items if d.get("status") not in ("active", "triage_pending")]

    report = CurationReport(input_active=len(active_items))

    def _persist(dicts_to_save: list[dict]) -> int:
        if dry_run or not dicts_to_save:
            return 0
        try:
            from prep.services.concept_store import concept_store
            if replace_existing and hasattr(concept_store, "clear_generated"):
                concept_store.clear_generated(project_id, kind="concept")
            saved, _skipped = concept_store.save_many(project_id, dicts_to_save)
            return saved
        except Exception as e:
            logger.warning("[EditorialCurator] save_many failed: %s", e, exc_info=True)
            return 0

    if not active_items or llm is None:
        report.curated_active = len(active_items)
        report.saved = _persist(list(validated_items))
        report.elapsed_seconds = time.time() - t0
        return report

    existing_system_titles: list[str] = []
    try:
        from prep.services.concept_store import concept_store
        existing_rows = concept_store.list_concepts(project_id, kind="concept", include_archived=False)
        if isinstance(existing_rows, list):
            for row in existing_rows:
                if getattr(row, "provenance", None) == "system" or getattr(row, "user_edited", False):
                    if getattr(row, "title", None):
                        existing_system_titles.append(row.title)
    except Exception:
        pass

    is_small = (
        len(getattr(grounding, "file_centrality", {}) or {}) < 50
        and len(getattr(grounding, "module_summaries", []) or []) < 30
    )
    target_min, target_max = (6, 10) if is_small else (11, 18)

    from .prompt_budget import budget_for_client
    cur_budget = budget_for_client(llm, 8192)
    sys_prompt, user_prompt = build_curator_prompt(
        project_name=grounding.project_name,
        atlas_summary=grounding.atlas_summary,
        segment_atlases=list(getattr(grounding, "segment_atlases", []) or []),
        active_candidates=active_items,
        existing_system_concepts=existing_system_titles,
        target_min=target_min,
        target_max=target_max,
        window_tokens=cur_budget.window_tokens,
    )

    if dry_run:
        report.curated_active = min(len(active_items), target_max)
        report.elapsed_seconds = time.time() - t0
        return report

    parsed: Optional[dict] = None
    try:
        if hold_paused_for_llm(llm, project_id, logger):
            raise_hold_paused_for_llm(llm, project_id)
        abort_fn = getattr(llm, "_abort_requested", None)
        if callable(abort_fn) and abort_fn() is True:
            raise LLMRequestAborted("curate aborted before dispatch")
        text, _tokens = llm.generate(
            prompt=user_prompt,
            system=sys_prompt,
            json_mode=True,
            temperature=0.15,
            num_predict=max(6000, cur_budget.output_reserve),
            think=False,
        )
        parsed = _parse_curator_payload(text or "")
    except (HoldPausedError, LLMRequestAborted):
        raise
    except Exception as e:
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
        if isinstance(e, (PipelinePausedError, PipelineCancelledError)):
            raise
        logger.warning("[EditorialCurator] LLM curation failed (falling back): %s", e)

    curated_dicts: list[dict] = []
    used_source_ids: set[int] = set()
    n_active = len(active_items)

    if parsed is not None:
        raw_curated = parsed.get("curated") or []
        raw_dropped = parsed.get("dropped_leaf_ids") or []
        dropped_ids = {
            int(i) for i in raw_dropped
            if isinstance(i, int) and 0 <= i < n_active
        }

        for entry in raw_curated:
            if not isinstance(entry, dict):
                continue
            raw_sids = entry.get("source_ids") or []
            valid_sids = [
                int(i) for i in raw_sids
                if isinstance(i, int) and 0 <= i < n_active
            ]
            # Preserve order, drop duplicates within entry
            valid_sids = list(dict.fromkeys(valid_sids))
            if not valid_sids:
                continue

            title = _scrub_internal_jargon(str(entry.get("title") or ""))[:200]
            content = _scrub_internal_jargon(str(entry.get("content") or ""))[:4000]
            if not title or not content:
                continue

            cat_raw = str(entry.get("category") or "").strip().lower()
            category = (
                cat_raw if cat_raw in VALID_CATEGORIES
                else str(active_items[valid_sids[0]].get("category") or "technical")
            )
            merged_anchors: list[str] = []
            for sid in valid_sids:
                for anc in (active_items[sid].get("anchors") or []):
                    if anc not in merged_anchors:
                        merged_anchors.append(anc)
            ordered_anchors = list(order_code_anchors_first(merged_anchors))[:6]

            max_conf = max(
                float(active_items[sid].get("confidence") or 0.65)
                for sid in valid_sids
            )
            raw_assertion = str(entry.get("assertion") or "").strip()
            if not raw_assertion:
                raw_assertion = str(active_items[valid_sids[0]].get("assertion") or "")
            assertion = _clean_assertion_text(_scrub_internal_jargon(raw_assertion))

            curated_dicts.append({
                "title": title,
                "content": content,
                "category": category,
                "status": "active",
                "confidence": max_conf,
                "anchors": ordered_anchors,
                "kind": "concept",
                "assertion": assertion,
            })
            if len(valid_sids) > 1:
                report.merged_count += len(valid_sids) - 1
            used_source_ids.update(valid_sids)
            if len(curated_dicts) >= target_max:
                break

        dropped_ids -= used_source_ids
    else:
        dropped_ids = set()

    if not curated_dicts:
        report.fallback_used = True
        report.curated_active = len(active_items)
        final_dicts = list(validated_items)
    else:
        demoted_triage: list[dict] = []
        demoted_archived: list[dict] = []
        for idx, item in enumerate(active_items):
            if idx in used_source_ids:
                continue
            copy_item = dict(item)
            if idx in dropped_ids:
                copy_item["status"] = "archived"
                copy_item["confidence"] = 0.0
                demoted_archived.append(copy_item)
                report.dropped_leaf += 1
            else:
                copy_item["status"] = "triage_pending"
                copy_item["confidence"] = 0.30
                demoted_triage.append(copy_item)
                report.demoted_to_triage += 1

        report.curated_active = len(curated_dicts)
        final_dicts = curated_dicts + demoted_triage + triage_items + demoted_archived + archived_items

    report.saved = _persist(final_dicts)

    try:
        from prep.services.pipeline_telemetry import record_event
        record_event(
            idx_dir,
            "editorial_curator_complete",
            {
                "input_active": report.input_active,
                "curated_active": report.curated_active,
                "merged_count": report.merged_count,
                "demoted_to_triage": report.demoted_to_triage,
                "dropped_leaf": report.dropped_leaf,
                "fallback_used": report.fallback_used,
                "saved": report.saved,
                "elapsed_seconds": time.time() - t0,
            },
            stage="concepts",
            project_id=project_id,
        )
    except Exception:
        logger.debug("[EditorialCurator] telemetry record failed", exc_info=True)

    report.elapsed_seconds = time.time() - t0
    return report
