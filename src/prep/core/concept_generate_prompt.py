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


def build_generate_system_prompt(
    scope: WorkerScope,
    *,
    include_scope: bool = True,
) -> str:
    """Return the cache-first system prompt for one Generate worker.

    When ``include_scope=False`` (used by the Generate swarm runner), the system
    prompt is strictly worker-invariant so the provider KV cache can match
    through ``system`` AND into ``build_generate_shared_prefix`` in ``user``
    (where ``YOUR DIMENSION`` and ``CATEGORIES`` appear at the suffix).
    """
    if not include_scope:
        return SYNTH_SYSTEM_PROMPT + "\n\n" + _GENERATE_SYSTEM_HEADER.rstrip() + "\n"
    cats = ", ".join(scope.categories)
    scope_block = (
        "\n\n"
        + _GENERATE_SYSTEM_HEADER
        + f"YOUR ASSIGNED DIMENSION: {scope.label}\n"
        + f"CATEGORIES IN SCOPE: {cats}\n"
    )
    return SYNTH_SYSTEM_PROMPT + scope_block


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


def _format_rationale_row(r: dict, *, content_max_chars: int = 200) -> str:
    title = (r.get("title") or "")[:90]
    category = r.get("category", "?")
    anchors = (r.get("anchors") or [])[:3]
    content = (r.get("content") or "")[:content_max_chars]
    a_str = ", ".join(anchors)
    if content:
        return f"  - [{category}] {title}\n    anchors: {a_str}\n    {content}"
    return f"  - [{category}] {title}  ({a_str})"


def build_generate_shared_prefix(
    payload: WorkerPayload,
    *,
    window_tokens: int | None = None,
) -> str:
    """Build the worker-invariant shared grounding prefix for KV-cache reuse.

    Every worker in the same Generate swarm run sees byte-identical bytes here.
    Per-worker dimension instructions and filtered rationale rows are appended
    afterward by ``build_generate_user_prompt``.
    """
    win = window_tokens or 0
    if win >= 1_000_000:
        max_seg_atlases, seg_atlas_chars = len(payload.segment_atlases), 24_000
        max_hubs = 150
        max_modules = len(payload.module_summaries)
        max_src_files, max_src_chars = 250, 16_000
    elif win >= 250_000:
        max_seg_atlases, seg_atlas_chars = 24, 6_000
        max_hubs = 50
        max_modules = 150
        max_src_files, max_src_chars = 80, 4_000
    else:
        max_seg_atlases, seg_atlas_chars = 8, 2_000
        max_hubs = 20
        max_modules = 40
        max_src_files, max_src_chars = 32, 1_500

    parts: list[str] = []
    parts.append(f"PROJECT: {payload.project_name or '(unnamed)'}")
    parts.append("")

    if payload.atlas_summary:
        parts.append("SYSTEM ATLAS & ARCHITECTURE OVERVIEW:")
        parts.append(payload.atlas_summary)
        parts.append("")

    if payload.segment_atlases:
        shown_segs = payload.segment_atlases[:max_seg_atlases]
        parts.append(f"SUBSYSTEM ARCHITECTURE ATLASES ({len(shown_segs)}):")
        for seg in shown_segs:
            parts.append(f"### {seg.get('name')} ({seg.get('file_count', 0)} files)")
            parts.append((seg.get("content") or "")[:seg_atlas_chars])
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
        for hub in payload.top_hub_files[:max_hubs]:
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
        shown_mods = payload.module_summaries[:max_modules]
        parts.append(
            f"CODE MODULES & ARCHITECTURE ({len(shown_mods)} of "
            f"{len(payload.module_summaries)} subsystems, ranked by dependency centrality):"
        )
        for ms in shown_mods:
            mfiles = ", ".join(ms.get("files") or [])
            subsys = ms.get("importing_subsystems", 0)
            indeg = ms.get("in_degree", 0)
            hub_tag = f" [fan-in: {subsys} subsystems, in={indeg}]" if (subsys or indeg) else ""
            flow = f" | flow: {ms['data_flow']}" if ms.get("data_flow") else ""
            parts.append(
                f"  - {ms.get('name')}{hub_tag} [{mfiles}]: {ms.get('summary')}{flow}"
            )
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

    # Deterministic worker-invariant source-slice ordering: hubs first, then sorted remaining keys.
    if payload.source_slices:
        hub_slice_keys: list[str] = []
        for hub in payload.top_hub_files:
            hp = hub.get("path", "")
            if hp in payload.source_slices and hp not in hub_slice_keys:
                hub_slice_keys.append(hp)
        remaining_keys = sorted(
            k for k in payload.source_slices if k not in set(hub_slice_keys)
        )
        ordered_keys = hub_slice_keys + remaining_keys
        total_src_cap = int((window_tokens or 131_072) * 4 * 0.45)
        shown_keys: list[str] = []
        used_src_chars = 0
        for path in ordered_keys[:max_src_files]:
            excerpt = payload.source_slices[path][:max_src_chars]
            if shown_keys and used_src_chars + len(excerpt) > total_src_cap:
                break
            shown_keys.append(path)
            used_src_chars += len(excerpt)
        parts.append(
            f"SOURCE CODE SLICES ({len(shown_keys)} of {len(payload.source_slices)} files, "
            "hub declarations + key implementation lines):"
        )
        for path in shown_keys:
            parts.append(f"--- {path} ---")
            parts.append(payload.source_slices[path][:max_src_chars])
        parts.append("")

    return "\n".join(parts)


def build_generate_user_prompt(
    payload: WorkerPayload,
    *,
    window_tokens: int | None = None,
) -> str:
    """Return the cache-first user prompt for one Generate worker."""
    parts: list[str] = [build_generate_shared_prefix(payload, window_tokens=window_tokens)]

    parts.append(
        f"YOUR DIMENSION: {payload.scope.label}  "
        f"(emit ONLY categories: {', '.join(payload.scope.categories)})"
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
        win = window_tokens or 0
        row_chars = 2000 if win >= 1_000_000 else (800 if win >= 250_000 else 200)
        for r in payload.rationale_in_scope:
            parts.append(_format_rationale_row(r, content_max_chars=row_chars))
        parts.append("")

    parts.append(
        'EMIT ONE JSON OBJECT ONLY: {"concepts": [...]}. 0-15 concepts. Each MUST have '
        f"category in your scope ({', '.join(payload.scope.categories)}). An empty "
        "list is acceptable — padding is failure."
    )
    return "\n".join(parts)


def build_worker_prompt(
    payload: WorkerPayload,
    *,
    window_tokens: int | None = None,
    include_scope_in_system: bool = True,
) -> tuple[str, str]:
    """Return ``(system, user)`` prompts for one Generate worker."""
    return (
        build_generate_system_prompt(payload.scope, include_scope=include_scope_in_system),
        build_generate_user_prompt(payload, window_tokens=window_tokens),
    )
