"""Phase 125c T2b — per-worker prompt assembly for the Generate swarm.

Composes T2a's deterministic helpers (scope, doc-tier, rationale filter)
with the existing ``concept_synthesizer.load_grounding`` output and the
Phase 125c T1 ``docs_grounding.json`` to produce per-worker payloads
and the ``(system, user)`` prompt strings that SwarmOrchestrator's
worker_fn will hand to the LLM.

This module is **pure** — no LLM, no I/O. T2c will plug it into
SwarmOrchestrator and replace the current single-call synthesizer.

See ``docs/Phase125c_QualityCheckedConceptSwarm/README.md`` §3.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from prep.core.concept_synthesizer import SYNTH_SYSTEM_PROMPT, Grounding

from .concept_generate_grounding import (
    WorkerScope,
    filter_rationale_by_scope,
    tier_docs_grounding,
)
from .docs_grounding import DiscoveredDoc, DocsGrounding


# ── Per-worker payload ──────────────────────────────────────────────


@dataclass
class WorkerPayload:
    """Everything one Generate worker receives in its prompt.

    Composed from the shared ``Grounding`` (atlas/audit/spaghetti/
    antibodies) plus per-scope filtering of rationale and tiered
    inclusion of planning docs.
    """
    scope: WorkerScope
    project_name: str
    atlas_summary: str = ""
    atlas_segments: list[dict] = field(default_factory=list)
    segment_atlases: list[dict] = field(default_factory=list)
    # Phase 125c post-scrutiny: audit_findings deliberately NOT passed
    # to Generate (it was producing bug-description-shaped "concepts"
    # like "X causes Y desync"). Validate still consults audit per-anchor
    # for counter-evidence. See `build_worker_payload`.
    spaghetti_hotspots: list[dict] = field(default_factory=list)
    antibody_patterns: list[dict] = field(default_factory=list)
    full_doc_excerpts: list[DiscoveredDoc] = field(default_factory=list)
    doc_headings_only: list[DiscoveredDoc] = field(default_factory=list)
    rationale_in_scope: list[dict] = field(default_factory=list)
    top_hub_files: list[dict] = field(default_factory=list)
    module_summaries: list[dict] = field(default_factory=list)
    # Investigation 2026-08-22 (A) + Overhaul: meaningful source slices
    source_slices: dict[str, str] = field(default_factory=dict)


def build_worker_payload(
    scope: WorkerScope,
    *,
    grounding: Grounding,
    docs: DocsGrounding,
    full_threshold: float = 0.5,
    headings_threshold: float = 0.3,
) -> WorkerPayload:
    """Compose a per-worker payload from shared grounding + per-scope filter.

    The shared grounding (atlas, audit, spaghetti, antibodies) is passed
    through unchanged — every worker sees the full picture there because
    it's small and high-signal. Rationale is filtered to the worker's
    scope categories; docs are split into full-text vs headings-only
    tiers by score threshold.
    """
    full_docs, headings_docs = tier_docs_grounding(
        docs.docs,
        full_threshold=full_threshold,
        headings_threshold=headings_threshold,
    )
    rationale = filter_rationale_by_scope(
        grounding.rationale_clusters, scope,
    )
    return WorkerPayload(
        scope=scope,
        project_name=grounding.project_name,
        atlas_summary=grounding.atlas_summary,
        atlas_segments=list(grounding.segments),
        segment_atlases=list(getattr(grounding, "segment_atlases", [])),
        # audit_findings DELIBERATELY OMITTED — see WorkerPayload docstring.
        spaghetti_hotspots=list(grounding.spaghetti_hotspots),
        antibody_patterns=list(grounding.antibody_patterns),
        full_doc_excerpts=full_docs,
        doc_headings_only=headings_docs,
        rationale_in_scope=rationale,
        top_hub_files=list(getattr(grounding, "top_hub_files", [])),
        module_summaries=list(getattr(grounding, "module_summaries", [])),
        # Investigation 2026-08-22 (A)
        source_slices=dict(getattr(grounding, "source_slices", {})),
    )


# ── Prompt builders ─────────────────────────────────────────────────


_GENERATE_SYSTEM_HEADER = """You are one worker in a parallel concept-extraction
swarm. Other workers cover different category dimensions of the same codebase.
Emit ONLY concepts whose `category` falls within your assigned dimension —
the synthesizer downstream will merge cross-dimension findings.

"""


def build_generate_system_prompt(scope: WorkerScope) -> str:
    """Return the system prompt for one Generate worker.

    Reuses the Phase 125b ``SYNTH_SYSTEM_PROMPT`` (T3 rubric, banned
    outputs, hostile-reviewer pass — all the calibration research
    from Phase 125 T3) and prefixes a short scope orientation.
    """
    cats = ", ".join(scope.categories)
    scope_block = (
        _GENERATE_SYSTEM_HEADER
        + f"YOUR ASSIGNED DIMENSION: {scope.label}\n"
        + f"CATEGORIES IN SCOPE: {cats}\n\n"
    )
    return scope_block + SYNTH_SYSTEM_PROMPT


def _format_doc_excerpt(d: DiscoveredDoc) -> str:
    headings = ", ".join(d.headings[:6])
    head_line = f"  headings: {headings}\n" if headings else ""
    return (
        f"## {d.path}  (score={d.score:.2f}, in_links={d.in_link_count})\n"
        f"{head_line}"
        f"  excerpt:\n{d.excerpt}\n"
    )


def _format_doc_headings_only(d: DiscoveredDoc) -> str:
    headings = ", ".join(d.headings[:8]) if d.headings else "(no headings)"
    return f"  - {d.path}  ({headings})"


def _format_rationale_row(r: dict) -> str:
    title = (r.get("title") or "")[:90]
    category = r.get("category", "?")
    anchors = (r.get("anchors") or [])[:3]
    content = (r.get("content") or "")[:200]
    a_str = ", ".join(anchors)
    if content:
        return f"  - [{category}] {title}\n    anchors: {a_str}\n    {content}"
    return f"  - [{category}] {title}  ({a_str})"


def build_generate_user_prompt(payload: WorkerPayload) -> str:
    """Return the user prompt for one Generate worker."""
    parts: list[str] = []
    parts.append(f"PROJECT: {payload.project_name or '(unnamed)'}")
    parts.append(
        f"YOUR DIMENSION: {payload.scope.label}  "
        f"(emit ONLY categories: {', '.join(payload.scope.categories)})"
    )
    parts.append("")

    if payload.atlas_summary:
        parts.append("SYSTEM ATLAS & ARCHITECTURE OVERVIEW:")
        parts.append(payload.atlas_summary)
        parts.append("")

    if payload.segment_atlases:
        parts.append(f"SUBSYSTEM ARCHITECTURE ATLASES ({min(len(payload.segment_atlases), 8)}):")
        for seg in payload.segment_atlases[:8]:
            parts.append(f"### {seg.get('name')} ({seg.get('file_count', 0)} files)")
            parts.append((seg.get("content") or "")[:2000])
        parts.append("")
    elif payload.atlas_segments:
        parts.append(f"ATLAS SEGMENTS ({len(payload.atlas_segments)}):")
        for s in payload.atlas_segments:
            tags = ", ".join(s.get("domain_tags") or [])
            parts.append(
                f"  - {s.get('name')} ({s.get('file_count')} files) [{tags}]"
            )
        parts.append("")

    if payload.top_hub_files:
        parts.append(
            "STRUCTURAL GRAVITATIONAL HUBS (from trace dependency graph — anchor "
            "system concepts around these core modules, not peripheral leaf files):"
        )
        for hub in payload.top_hub_files[:20]:
            parts.append(
                f"  - {hub.get('path')}  [imported across {hub.get('importing_subsystems', 0)} "
                f"subsystems, in_degree={hub.get('in_degree', 0)}, out_degree={hub.get('out_degree', 0)}]"
            )
        parts.append("")

    if payload.full_doc_excerpts:
        parts.append(
            f"PLANNING DOCS — FULL EXCERPTS ({len(payload.full_doc_excerpts)} "
            f"top by score):"
        )
        for d in payload.full_doc_excerpts:
            parts.append(_format_doc_excerpt(d))
        parts.append("")

    if payload.doc_headings_only:
        parts.append(
            f"PLANNING DOCS — HEADINGS ONLY ({len(payload.doc_headings_only)} "
            f"borderline; ask follow-up if relevant):"
        )
        for d in payload.doc_headings_only:
            parts.append(_format_doc_headings_only(d))
        parts.append("")

    if payload.module_summaries:
        parts.append(
            f"CODE MODULES & ARCHITECTURE ({min(len(payload.module_summaries), 40)} of "
            f"{len(payload.module_summaries)} subsystems, ranked by dependency centrality):"
        )
        for ms in payload.module_summaries[:40]:
            mfiles = ", ".join(ms.get("files") or [])
            subsys = ms.get("importing_subsystems", 0)
            indeg = ms.get("in_degree", 0)
            hub_tag = f" [fan-in: {subsys} subsystems, in={indeg}]" if (subsys or indeg) else ""
            flow = f" | flow: {ms['data_flow']}" if ms.get("data_flow") else ""
            parts.append(
                f"  - {ms.get('name')}{hub_tag} [{mfiles}]: {ms.get('summary')}{flow}"
            )
        parts.append("")

    if payload.rationale_in_scope:
        parts.append(
            f"MODULE RATIONALE IN YOUR DIMENSION "
            f"({len(payload.rationale_in_scope)} cluster reps):"
        )
        parts.append(
            "Synthesize and lift abstraction across subsystems — do NOT echo "
            "single-file rationale items or isolated helper details."
        )
        for r in payload.rationale_in_scope:
            parts.append(_format_rationale_row(r))
        parts.append("")

    # NOTE: audit_findings are deliberately omitted from Generate's
    # user prompt (see WorkerPayload docstring). They live in the audit
    # surface; including them here caused Generate to emit bug-description
    # -shaped "concepts" instead of cross-cutting design intent.

    if payload.spaghetti_hotspots:
        parts.append(
            f"SPAGHETTI HOTSPOTS (top {len(payload.spaghetti_hotspots)}):"
        )
        for h in payload.spaghetti_hotspots:
            extra = " [circular]" if h.get("in_circular") else ""
            parts.append(
                f"  - {h.get('file_path')}  score={h.get('score')} "
                f"({h.get('severity')}){extra}"
            )
        parts.append("")

    if payload.antibody_patterns:
        parts.append(
            f"ANTIBODY-ELIGIBLE PATTERNS ({len(payload.antibody_patterns)}):"
        )
        for a in payload.antibody_patterns:
            parts.append(
                f"  - [{a.get('severity','?')}] {a.get('name')}"
            )
        parts.append("")

    # Investigation 2026-08-22 (A) + Overhaul: prioritize source slices
    # anchored by this worker's in-scope rationales first, then fill with
    # other project source slices so every worker inspects real implementation code.
    if payload.source_slices:
        hub_slice_keys: list[str] = []
        for hub in payload.top_hub_files:
            hp = hub.get("path", "")
            if hp in payload.source_slices and hp not in hub_slice_keys:
                hub_slice_keys.append(hp)
                if len(hub_slice_keys) >= 15:
                    break
        in_scope_anchors: list[str] = []
        for r in payload.rationale_in_scope:
            for a in (r.get("anchors") or []):
                if a in payload.source_slices and a not in hub_slice_keys and a not in in_scope_anchors:
                    in_scope_anchors.append(a)
        ordered_keys = hub_slice_keys + in_scope_anchors[:18] + [
            k for k in payload.source_slices
            if k not in hub_slice_keys and k not in in_scope_anchors[:18]
        ]
        shown_keys = ordered_keys[:32]
        parts.append(
            f"SOURCE CODE SLICES ({len(shown_keys)} of {len(payload.source_slices)} files, "
            "hub declarations + key implementation lines):"
        )
        for path in shown_keys:
            parts.append(f"--- {path} ---")
            parts.append(payload.source_slices[path][:1500])
        parts.append("")

    parts.append(
        "EMIT JSON ARRAY ONLY. 0-15 concepts. Each MUST have category in "
        f"your scope ({', '.join(payload.scope.categories)}). Empty "
        "array [] is acceptable — padding is failure."
    )
    return "\n".join(parts)


def build_worker_prompt(payload: WorkerPayload) -> tuple[str, str]:
    """Return ``(system, user)`` prompts for one Generate worker."""
    return (
        build_generate_system_prompt(payload.scope),
        build_generate_user_prompt(payload),
    )
