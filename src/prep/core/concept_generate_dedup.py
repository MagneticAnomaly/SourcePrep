"""Phase 125c T2c.1 — helpers for the Generate swarm.

Two pieces:
- ``load_or_build_docs_grounding`` — reads ``docs_grounding.json`` if
  present, otherwise builds it on the fly. Generate workers call this
  to get their planning-doc grounding.
- ``dedupe_swarm_outputs`` — when N workers each emit candidate
  concepts, two workers may produce near-duplicates (same anchors,
  similar titles). This pass clusters by anchor-overlap (reusing
  ``concept_clustering.cluster_concepts``) and picks the highest-tier
  representative per cluster.

Pure(ish) — ``load_or_build_docs_grounding`` does I/O; ``dedupe`` is
deterministic. No LLM calls anywhere.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable, Optional

from .concept_clustering import (
    ConceptInput,
    cluster_concepts,
)
from .concept_synthesizer import (
    TIER_TO_CONFIDENCE,
    SynthesizedConcept,
)
from .docs_grounding import (
    DocsGrounding,
    build_docs_grounding,
    scale_docs_grounding_params,
    write_docs_grounding,
)

logger = logging.getLogger(__name__)


# ── Docs grounding loader ───────────────────────────────────────────


def load_or_build_docs_grounding(
    project_id: str,
    *,
    idx_dir: Path,
    project_root: Path,
    rebuild_if_missing: bool = True,
    force_rebuild: bool = False,
    top_n: Optional[int] = None,
    excerpt_chars: Optional[int] = None,
    window_tokens: Optional[int] = None,
) -> DocsGrounding:
    """Read ``<idx_dir>/docs_grounding.json`` or build it.

    The file is the T1 output. Generate workers depend on it for
    rich planning-doc grounding. Rebuilds automatically when
    ``force_rebuild=True``, when ``atlas_markdown_links.json`` is
    newer than ``docs_grounding.json`` on disk, or when the requested
    ``(top_n, excerpt_chars)`` budget exceeds the cached snapshot.
    """
    eff_top_n, eff_excerpt_chars = scale_docs_grounding_params(
        top_n=top_n, excerpt_chars=excerpt_chars, window_tokens=window_tokens,
    )
    out_path = idx_dir / "docs_grounding.json"
    links_path = idx_dir / "atlas_markdown_links.json"
    stale_vs_links = False
    if out_path.is_file() and links_path.is_file():
        try:
            stale_vs_links = links_path.stat().st_mtime > out_path.stat().st_mtime
        except OSError:
            stale_vs_links = False

    if out_path.is_file() and not force_rebuild and not stale_vs_links:
        try:
            import json
            data = json.loads(out_path.read_text(encoding="utf-8"))
            cached = _from_dict(data)
            if cached.top_n >= eff_top_n and cached.excerpt_chars >= eff_excerpt_chars:
                if cached.top_n == eff_top_n and cached.excerpt_chars == eff_excerpt_chars:
                    return cached
                from prep.core.docs_grounding import DiscoveredDoc
                trimmed_docs = [
                    DiscoveredDoc(
                        path=d.path,
                        score=d.score,
                        signals=d.signals,
                        in_link_count=d.in_link_count,
                        size_bytes=d.size_bytes,
                        excerpt=(d.excerpt or "")[:eff_excerpt_chars],
                        headings=d.headings,
                    )
                    for d in cached.docs[:eff_top_n]
                ]
                return DocsGrounding(
                    version=cached.version,
                    generated_at=cached.generated_at,
                    docs=trimmed_docs,
                    total_candidates_considered=cached.total_candidates_considered,
                    selected_count=len(trimmed_docs),
                    top_n=eff_top_n,
                    excerpt_chars=eff_excerpt_chars,
                )
        except (OSError, ValueError) as e:
            logger.warning(
                "docs_grounding.json present but unreadable (%s); rebuilding",
                e,
            )

    if not rebuild_if_missing:
        return DocsGrounding()

    grounding = build_docs_grounding(
        project_id,
        project_root=project_root,
        idx_dir=idx_dir,
        top_n=eff_top_n,
        excerpt_chars=eff_excerpt_chars,
        window_tokens=window_tokens,
    )
    try:
        write_docs_grounding(grounding, idx_dir)
    except OSError as e:
        logger.warning("could not write docs_grounding.json: %s", e)
    return grounding


def _from_dict(data: dict) -> DocsGrounding:
    """Reconstruct DocsGrounding from its serialized JSON form."""
    from .docs_grounding import DiscoveredDoc
    docs = []
    for d in data.get("docs", []):
        docs.append(DiscoveredDoc(
            path=d.get("path", ""),
            score=float(d.get("score") or 0.0),
            signals=tuple(d.get("signals") or []),
            in_link_count=int(d.get("in_link_count") or 0),
            size_bytes=int(d.get("size_bytes") or 0),
            excerpt=d.get("excerpt", ""),
            headings=tuple(d.get("headings") or []),
        ))
    return DocsGrounding(
        version=int(data.get("version") or 1),
        generated_at=float(data.get("generated_at") or 0.0),
        docs=docs,
        total_candidates_considered=int(data.get("total_candidates_considered") or 0),
        selected_count=int(data.get("selected_count") or len(docs)),
        top_n=int(data.get("top_n") or 30),
        excerpt_chars=int(data.get("excerpt_chars") or 3000),
    )


# ── Cross-worker dedup ──────────────────────────────────────────────


_DOC_EXTENSIONS = (".md", ".markdown", ".rst", ".txt")


def _clean_anchor_for_dedup(raw: str) -> str:
    """Normalize an anchor string by stripping inline quotes or line suffixes."""
    s = (raw or "").strip()
    if ": " in s:
        s = s.split(": ", 1)[0].strip()
    if "#" in s:
        s = s.split("#", 1)[0].strip()
    if s.startswith("./"):
        s = s[2:]
    return s


def _is_doc_anchor(path_str: str) -> bool:
    low = path_str.lower()
    return low.endswith(_DOC_EXTENSIONS)


def _merge_cluster_anchors(
    winner: SynthesizedConcept,
    members: list[SynthesizedConcept],
    max_anchors: int = 6,
) -> tuple[str, ...]:
    """Preserve all winner anchors while absorbing additional code anchors
    from merged sibling concepts so cross-worker dedup never drops code grounding.
    """
    seen: list[str] = []
    for a in winner.anchors:
        ca = _clean_anchor_for_dedup(a)
        if ca and ca not in seen:
            seen.append(ca)
    for m in members:
        if m is winner:
            continue
        for a in m.anchors:
            ca = _clean_anchor_for_dedup(a)
            if ca and ca not in seen and not _is_doc_anchor(ca):
                seen.append(ca)
                if len(seen) >= max_anchors:
                    break
        if len(seen) >= max_anchors:
            break
    return tuple(seen) if seen else winner.anchors


def dedupe_swarm_outputs(
    concepts: Iterable[SynthesizedConcept],
    *,
    min_shared_anchors: int = 2,
    title_jaccard_threshold: float = 0.6,
) -> list[SynthesizedConcept]:
    """Collapse near-duplicates that two workers produced independently.

    Combines ``concept_clustering.cluster_concepts`` (shared-anchor +
    high-Jaccard title clustering) with a cross-category paraphrase check
    so two category workers emitting the same underlying invariant with
    paraphrased titles and 1 shared anchor collapse cleanly into the
    strongest representative.
    """
    from dataclasses import replace as _dc_replace
    from .concept_clustering import _jaccard, _tokenize, _UnionFind

    items = list(concepts)
    if len(items) < 2:
        return items

    # Sort deterministically before clustering so tie-breaks never depend
    # on ThreadPoolExecutor completion order.
    indexed_items = list(enumerate(items))
    cleaned_anchors = [
        tuple(
            ca for ca in (_clean_anchor_for_dedup(a) for a in c.anchors) if ca
        )
        for c in items
    ]

    inputs = [
        ConceptInput(
            id=str(i),
            title=c.title,
            confidence=TIER_TO_CONFIDENCE.get(c.tier, 0.0),
            anchors=cleaned_anchors[i],
        )
        for i, c in indexed_items
    ]
    report = cluster_concepts(
        inputs,
        min_shared_anchors=min_shared_anchors,
        title_jaccard_threshold=title_jaccard_threshold,
    )

    uf = _UnionFind([str(i) for i in range(len(items))])
    for cluster in report.clusters:
        for sid in cluster.shadow_ids:
            uf.union(cluster.representative_id, sid)

    # Second pass: catch cross-worker paraphrases that share >=1 anchor with
    # moderate title/body overlap, or have very high title+body token overlap.
    extra_stop = frozenset({"content", "concept", "codebase", "project", "system", "module", "file", "files"})

    def _stem_set(tokens: frozenset[str]) -> frozenset[str]:
        out_s: set[str] = set()
        for tok in tokens:
            if tok in extra_stop:
                continue
            if len(tok) >= 5 and tok.endswith("s") and not tok.endswith("ss"):
                out_s.add(tok[:-1])
            else:
                out_s.add(tok)
        return frozenset(out_s)

    title_tokens = [_stem_set(_tokenize(c.title)) for c in items]
    body_tokens = [
        _stem_set(_tokenize(c.title) | _tokenize(c.refined_content or c.content))
        for c in items
    ]
    anchor_sets = [frozenset(a) for a in cleaned_anchors]
    code_anchor_sets = [
        frozenset(a for a in anc if not _is_doc_anchor(a))
        for anc in cleaned_anchors
    ]

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if uf.find(str(i)) == uf.find(str(j)):
                continue
            shared_all = len(anchor_sets[i] & anchor_sets[j])
            shared_code = len(code_anchor_sets[i] & code_anchor_sets[j])
            t_jac = _jaccard(title_tokens[i], title_tokens[j])
            b_jac = _jaccard(body_tokens[i], body_tokens[j])
            is_dup = False
            # Single-file cap: multiple single-anchor candidates pointing exclusively
            # to the exact same file belong in module_rationale, not N project concepts.
            if (
                len(cleaned_anchors[i]) == 1
                and len(cleaned_anchors[j]) == 1
                and cleaned_anchors[i] == cleaned_anchors[j]
            ):
                is_dup = True
            elif shared_code >= 1 and (t_jac >= 0.28 or b_jac >= 0.36):
                is_dup = True
            elif shared_all >= 1 and (t_jac >= 0.32 or (t_jac >= 0.20 and b_jac >= 0.38)):
                is_dup = True
            elif t_jac >= 0.52 or (t_jac >= 0.36 and b_jac >= 0.45):
                is_dup = True
            if is_dup:
                uf.union(str(i), str(j))

    _CATEGORY_PRIORITY: dict[str, int] = {
        "constraint": 4,
        "architecture": 4,
        "security": 3,
        "decision": 2,
        "tradeoff": 2,
        "technical": 1,
        "pattern": 1,
        "domain": 1,
        "product": 1,
        "process": 0,
        "epistemic": 0,
        "brand": 0,
    }

    shadows: set[int] = set()
    merged_replacements: dict[int, SynthesizedConcept] = {}
    for comp_ids in uf.components().values():
        if len(comp_ids) < 2:
            continue
        idxs = [int(mid) for mid in comp_ids]
        winner_idx = max(
            idxs,
            key=lambda k: (
                TIER_TO_CONFIDENCE.get(items[k].tier, 0.0),
                len(code_anchor_sets[k]),
                len(items[k].anchors),
                _CATEGORY_PRIORITY.get(items[k].category, 0),
                len(items[k].title),
                items[k].title,
            ),
        )
        cluster_members = [items[k] for k in idxs]
        merged_anchors = _merge_cluster_anchors(items[winner_idx], cluster_members)
        best_structural = max(
            cluster_members,
            key=lambda m: _CATEGORY_PRIORITY.get(m.category, 0),
        )
        new_category = items[winner_idx].category
        if (
            _CATEGORY_PRIORITY.get(new_category, 0) <= 1
            and _CATEGORY_PRIORITY.get(best_structural.category, 0) >= 3
        ):
            new_category = best_structural.category
        if (
            merged_anchors != items[winner_idx].anchors
            or new_category != items[winner_idx].category
        ):
            merged_replacements[winner_idx] = _dc_replace(
                items[winner_idx],
                anchors=merged_anchors,
                category=new_category,
            )
        for k in idxs:
            if k != winner_idx:
                shadows.add(k)

    out: list[SynthesizedConcept] = []
    for i, c in enumerate(items):
        if i in shadows:
            continue
        out.append(merged_replacements.get(i, c))
    return out
