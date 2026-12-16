"""Phase 125b — cross-cutting concept synthesizer.

Single-LLM-call synthesis that LIFTS ABSTRACTION from the per-module
rationale layer (the ~1,500-3,000 entries the swarm seeder produces)
to a small, curated, agent-actionable concept layer (~30-100).

The synthesizer's input is rich grounding from every upstream
artifact in the pipeline:

  * Atlas (modules, hubs, cross-cutting concerns)
  * Audit findings (top critical / warning)
  * Spaghetti hotspots (high-severity files)
  * Antibody-eligible patterns (already-derived constraints)
  * Clustered module rationale representatives (top-N by member count)
  * T2 markdown links (top docs by mention count — ADR / phase
    decision evidence)

A concept synthesized here:

  * spans MULTIPLE modules or files
  * captures a constraint, decision, or tradeoff that's NOT obvious
    from reading code
  * is action-shaping for an AI agent working on this codebase
  * is one of ≤100 across an entire project
  * is stored with ``kind='concept'`` (vs ``kind='module_rationale'``)

Public API:

    synthesize_concepts(project_id, llm=None) → SynthesisReport
        Reads all upstream artifacts, builds the prompt, calls the
        LLM once, parses the JSON array, saves with kind='concept'.

Pure-function helpers (testable without an LLM):

    build_synthesis_prompt(grounding) → (system, user)
    parse_synthesis_response(text) → list[SynthesizedConcept]
"""
from __future__ import annotations

import json
import logging
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────
# Tier mapping (matches Phase 125 T3 research)
# ──────────────────────────────────────────────────────────────────────

TIER_TO_CONFIDENCE: dict[str, float] = {
    "T1": 0.30,
    "T2": 0.65,
    "T3": 0.92,
}
VALID_TIERS = frozenset(TIER_TO_CONFIDENCE.keys())
VALID_PAIRWISE = frozenset({"closer_to_lower", "closer_to_higher"})

# Hard cap on synthesizer output. The LLM is instructed to stay
# within ~30-100, but we enforce a ceiling defensively. If the
# model returns more, we keep the highest-tier-first.
MAX_SYNTHESIZED_CONCEPTS = 150


# ──────────────────────────────────────────────────────────────────────
# Data classes
# ──────────────────────────────────────────────────────────────────────

@dataclass
class SynthesizedConcept:
    """One cross-cutting concept emerged from synthesis."""
    title: str
    content: str
    category: str
    tier: str                    # T1 | T2 | T3
    tier_pairwise: str           # closer_to_lower | closer_to_higher
    anchors: tuple[str, ...]     # files / docs that ground the claim
    counter_evidence: str = ""
    falsification: str = ""
    refined_content: str = ""    # may differ from content; preferred when set
    parse_warnings: tuple[str, ...] = ()

    @property
    def confidence(self) -> float:
        return TIER_TO_CONFIDENCE.get(self.tier, 0.0)

    def to_save_dict(self) -> dict[str, Any]:
        """Convert to the dict shape concept_store.save_many expects.

        Phase 125b: synthesizer is itself the quality gate. The LLM has
        already evaluated each item against the T1/T2/T3 rubric (anchored,
        cross-cutting, falsifiable). T2 and T3 are confident enough to
        surface as 'active' immediately; T1 stays 'seed' as a candidate
        for future review.
        """
        status = "active" if self.tier in ("T2", "T3") else "seed"
        return {
            "title": self.title[:200],
            "content": (self.refined_content or self.content)[:4000],
            "category": self.category,
            "status": status,
            "confidence": self.confidence,
            "anchors": list(self.anchors),
            "kind": "concept",
            "assertion": self.falsification or "",
        }


@dataclass
class SynthesisReport:
    """Aggregate output of one synthesis run."""
    project_id: str = ""
    concepts: list[SynthesizedConcept] = field(default_factory=list)
    total_emitted: int = 0
    saved: int = 0
    skipped: int = 0
    parse_failure: bool = False
    grounding_summary: dict[str, int] = field(default_factory=dict)
    elapsed_seconds: float = 0.0
    dry_run: bool = False


# ──────────────────────────────────────────────────────────────────────
# Grounding loader — pulls every upstream artifact
# ──────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class FileCentrality:
    """Structural centrality of a source file in trace dependency graphs."""
    in_degree: int = 0
    out_degree: int = 0
    importing_subsystems: int = 0

    @property
    def is_isolated_leaf(self) -> bool:
        return self.in_degree == 0 and self.out_degree == 0


@dataclass
class Grounding:
    """All inputs the synthesizer needs in a single struct."""
    project_name: str = ""
    atlas_summary: str = ""
    segments: list[dict] = field(default_factory=list)
    segment_atlases: list[dict] = field(default_factory=list)
    audit_findings: list[dict] = field(default_factory=list)
    spaghetti_hotspots: list[dict] = field(default_factory=list)
    antibody_patterns: list[dict] = field(default_factory=list)
    rationale_clusters: list[dict] = field(default_factory=list)
    top_md_docs: list[dict] = field(default_factory=list)
    file_centrality: dict[str, FileCentrality] = field(default_factory=dict)
    top_hub_files: list[dict] = field(default_factory=list)
    # Code module summaries from trace_modules.jsonl so Generate sees every
    # code subsystem even when per-module rationale is sparse or doc-skewed.
    module_summaries: list[dict] = field(default_factory=list)
    # Investigation 2026-08-22 (A) + Overhaul: meaningful source code slices
    # for anchor and module files so workers see declarations, docstrings,
    # and key implementation lines rather than only import headers.
    source_slices: dict[str, str] = field(default_factory=dict)


_DOC_ANCHOR_EXTS = (".md", ".markdown", ".rst", ".txt")
_ARCHIVED_SEGMENT_NAMES = frozenset({
    "archive", "archived", "deprecated", "legacy", "old",
    "vendor", "third_party", "node_modules", "__snapshots__",
    "ownerfixtures",
})
_PHASE_SEGMENT_RE = re.compile(r"^phase[_-]?(\d+)\b", re.IGNORECASE)


def is_archived_or_fixture_anchor(path_str: str) -> bool:
    """True when a repo-relative path lives inside an archive, legacy, vendor,
    or eval-corpus snapshot directory that should not generate project concepts.
    """
    norm = clean_anchor_path(path_str).replace("\\", "/")
    if not norm:
        return False
    low = norm.lower()
    if low.startswith(("tests/eval/real_repos/", "results/")):
        return True
    parts = [p for p in low.split("/") if p]
    for seg in parts[:-1]:
        if seg in _ARCHIVED_SEGMENT_NAMES:
            return True
        if seg.endswith(("-old", "_old", "-deprecated", "_deprecated", "-archive", "_archive")):
            return True
    return False


_GRAPH_DEPENDENCY_EDGE_KINDS = frozenset({
    "imports", "calls", "inherits", "implements", "references",
})
_ENTRYPOINT_BASENAME_STEMS = frozenset({
    "main", "server", "cli", "app", "index", "__init__", "stages", "orchestrator",
    "pipeline_orchestrator",
})


def _node_id_to_file_path(nid: str) -> str:
    """Extract repo-relative file path from a trace graph node ID."""
    if not isinstance(nid, str):
        return ""
    if nid.startswith("file:"):
        return clean_anchor_path(nid[5:])
    if nid.startswith("sym:") and "@" in nid:
        rest = nid.split("@", 1)[1]
        return clean_anchor_path(rest.rsplit(":", 1)[0])
    return ""


def _is_test_caller_path(path_str: str) -> bool:
    low = (path_str or "").replace("\\", "/").lower()
    if low.startswith("tests/") or "/tests/" in low or "/__tests__/" in low:
        return True
    name = low.rsplit("/", 1)[-1]
    return ".test." in name or ".spec." in name or name.startswith("test_")


def compute_file_centrality(idx_dir: Path) -> dict[str, FileCentrality]:
    """Compute non-test dependency fan-in, fan-out, and cross-subsystem fan-in
    across ``trace_edges.jsonl`` and ``trace_inferred_edges.jsonl``.
    """
    in_files: dict[str, set[str]] = defaultdict(set)
    out_files: dict[str, set[str]] = defaultdict(set)
    in_subsys: dict[str, set[str]] = defaultdict(set)
    all_files: set[str] = set()

    for fname, filter_kinds in (
        ("trace_edges.jsonl", True),
        ("trace_inferred_edges.jsonl", False),
    ):
        ep = idx_dir / fname
        if not ep.is_file():
            continue
        try:
            with ep.open(encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    if filter_kinds and '"contains"' in ln:
                        continue
                    s_ln = ln.strip()
                    if not s_ln:
                        continue
                    try:
                        edge = json.loads(s_ln)
                    except json.JSONDecodeError:
                        continue
                    if filter_kinds and edge.get("kind") not in _GRAPH_DEPENDENCY_EDGE_KINDS:
                        continue
                    sf = _node_id_to_file_path(edge.get("source", ""))
                    tf = _node_id_to_file_path(edge.get("target", ""))
                    if not sf or not tf or sf == tf:
                        continue
                    if is_doc_anchor_path(sf) or is_doc_anchor_path(tf):
                        continue
                    if is_archived_or_fixture_anchor(sf) or is_archived_or_fixture_anchor(tf):
                        continue
                    all_files.add(sf)
                    all_files.add(tf)
                    out_files[sf].add(tf)
                    if not _is_test_caller_path(sf):
                        in_files[tf].add(sf)
                        sb_s = _code_subsystem_bucket(sf)
                        sb_t = _code_subsystem_bucket(tf)
                        if sb_s != sb_t:
                            in_subsys[tf].add(sb_s)
        except OSError:
            continue

    return {
        fp: FileCentrality(
            in_degree=len(in_files[fp]),
            out_degree=len(out_files[fp]),
            importing_subsystems=len(in_subsys[fp]),
        )
        for fp in all_files
    }


def _code_subsystem_bucket(path_str: str) -> str:
    """Group source files into balanced subsystem buckets for monorepos and
    nested Python/TypeScript package layouts (e.g. ``src/prep/core`` or
    ``halbert_core/halbert_core/persona`` instead of collapsing the entire
    codebase into a single ``src/prep`` bucket).
    """
    norm = clean_anchor_path(path_str).replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return "_unanchored"
    if len(parts) == 1:
        return parts[0]
    if parts[0] == "src" and len(parts) >= 4 and parts[2] == "services":
        return "/".join(parts[:4])
    if parts[0] == "src" and len(parts) >= 3:
        return "/".join(parts[:3])
    if parts[0] == parts[1] and len(parts) >= 3:
        return "/".join(parts[:3])
    return "/".join(parts[:2])
_STRUCTURAL_LINE_RE = re.compile(
    r"^\s*(?:"
    r"///|//\s*MARK:|#\s*MARK:|\"\"\"|'''|"
    r"(?:public\s+|private\s+|internal\s+|fileprivate\s+|open\s+|final\s+|static\s+|async\s+|export\s+)*"
    r"(?:protocol|class|struct|enum|extension|actor|func|def|interface|type|trait|impl|mod|fn)\b|"
    r"@router\.|@[A-Za-z_][A-Za-z0-9_]*|"
    r".*\b(?:dlopen|dlsym|signal\(|SIGINT|SIGTERM|Timer\.scheduledTimer|CBCentralManager|IOService|AudioObject)\b"
    r")"
)
_IMPORT_LINE_RE = re.compile(r"^\s*(?:import\s+|from\s+\S+\s+import\s+|using\s+|#include\s+)")


def clean_anchor_path(raw_anchor: str) -> str:
    """Strip inline quote suffixes, line anchors, or './' prefixes from an anchor."""
    s = (raw_anchor or "").strip()
    if not s:
        return ""
    if ": " in s:
        s = s.split(": ", 1)[0].strip()
    if "#" in s:
        s = s.split("#", 1)[0].strip()
    if s.startswith("./"):
        s = s[2:]
    return s


def is_doc_anchor_path(path_str: str) -> bool:
    """True when an anchor points to prose documentation rather than code."""
    norm = clean_anchor_path(path_str).replace("\\", "/")
    low = norm.lower()
    if low.endswith(_DOC_ANCHOR_EXTS):
        return True
    if low.endswith("/") and low.startswith(("docs/", "documentation/")):
        return True
    if low.startswith(("docs/", "documentation/")) and not low.endswith((
        ".py", ".ts", ".tsx", ".js", ".jsx", ".swift", ".rs", ".go", ".sh",
    )):
        return True
    return False


def order_code_anchors_first(anchors: Iterable[str]) -> tuple[str, ...]:
    """Clean, deduplicate, and stably place source-code anchors before doc anchors."""
    cleaned: list[str] = []
    for raw in anchors:
        if not isinstance(raw, str):
            continue
        ca = clean_anchor_path(raw)
        if ca and ca not in cleaned:
            cleaned.append(ca)
    code_first = sorted(cleaned, key=lambda p: 1 if is_doc_anchor_path(p) else 0)
    return tuple(code_first)


def extract_meaningful_code_slice(
    file_path: Path,
    *,
    max_lines: int = 45,
    max_chars: int = 2200,
    focus_terms: Iterable[str] = (),
) -> str:
    """Extract high-signal declarations, docstrings, and term-matched windows
    from a source file instead of burning the slice budget on import headers.
    """
    try:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    lines = text.splitlines()
    non_empty = [ln for ln in lines if ln.strip()]
    if len(non_empty) <= max_lines:
        return "\n".join(non_empty)[:max_chars]

    selected_indices: set[int] = set()

    terms = [
        t.strip() for t in focus_terms
        if isinstance(t, str) and len(t.strip()) >= 3
    ]
    if terms:
        terms_lower = [t.lower() for t in terms[:15]]
        match_centers: list[int] = []
        for idx, ln in enumerate(lines):
            low = ln.lower()
            if any(tl in low for tl in terms_lower):
                if not match_centers or (idx - match_centers[-1]) >= 8:
                    match_centers.append(idx)
                if len(match_centers) >= 4:
                    break
        for center in match_centers:
            lo = max(0, center - 6)
            hi = min(len(lines), center + 9)
            for k in range(lo, hi):
                if lines[k].strip():
                    selected_indices.add(k)

    imports_kept = 0
    for idx, ln in enumerate(lines):
        if len(selected_indices) >= max_lines:
            break
        stripped = ln.strip()
        if not stripped:
            continue
        if _IMPORT_LINE_RE.match(ln):
            if imports_kept < 3:
                selected_indices.add(idx)
                imports_kept += 1
            continue
        if idx < 12 and (stripped.startswith(("//", "#", '"""', "'''", "/*")) or not imports_kept):
            selected_indices.add(idx)
            continue
        if _STRUCTURAL_LINE_RE.match(ln):
            selected_indices.add(idx)
            added_body = 0
            for nxt in range(idx + 1, min(len(lines), idx + 5)):
                if lines[nxt].strip() and not _IMPORT_LINE_RE.match(lines[nxt]):
                    selected_indices.add(nxt)
                    added_body += 1
                    if added_body >= 2 or len(selected_indices) >= max_lines:
                        break

    if len(selected_indices) < min(15, len(non_empty)):
        for idx, ln in enumerate(lines):
            if len(selected_indices) >= max_lines:
                break
            if ln.strip() and not _IMPORT_LINE_RE.match(ln):
                selected_indices.add(idx)

    ordered = sorted(selected_indices)[:max_lines]
    out_lines: list[str] = []
    prev_idx = -1
    total_chars = 0
    for idx in ordered:
        if prev_idx >= 0 and idx > prev_idx + 1:
            out_lines.append("  ...")
        ln = lines[idx]
        if total_chars + len(ln) + 1 > max_chars:
            break
        out_lines.append(ln)
        total_chars += len(ln) + 1
        prev_idx = idx
    return "\n".join(out_lines)


def load_grounding(
    project_id: str,
    *,
    idx_dir: Path,
    project_name: str = "",
    project_root: Optional[Path] = None,
    rationale_top_n: int = 200,
    audit_top_n: int = 12,
    spaghetti_top_n: int = 10,
    docs_top_n: int = 10,
    source_slice_max: int = 44,
    source_slice_lines: int = 45,
    window_tokens: Optional[int] = None,
) -> Grounding:
    """Load every upstream artifact into a single struct for synthesis.

    Investigation 2026-08-22 (A): now also loads ±``source_slice_lines``
    line source code slices for anchor files referenced by rationale
    clusters, so workers can verify their assertions against real code.
    Requires ``project_root`` to resolve relative anchor paths.
    """
    win = window_tokens or 0
    if win >= 3_500_000:
        rationale_top_n = max(rationale_top_n, 1500)
        audit_top_n = max(audit_top_n, 120)
        spaghetti_top_n = max(spaghetti_top_n, 80)
        docs_top_n = max(docs_top_n, 80)
        source_slice_max = max(source_slice_max, 300)
        source_slice_lines = max(source_slice_lines, 400)
        atlas_chars, arch_chars = 160_000, 24_000
        seg_limit, seg_content_chars, manifest_seg_limit = 100, 24_000, 100
        hub_cap, ab_cap = 250, 80
        mod_sum_chars, mod_df_chars, mod_files_cap = 3_500, 2_000, 120
    elif win >= 1_000_000:
        rationale_top_n = max(rationale_top_n, 1000)
        audit_top_n = max(audit_top_n, 80)
        spaghetti_top_n = max(spaghetti_top_n, 60)
        docs_top_n = max(docs_top_n, 60)
        source_slice_max = max(source_slice_max, 180)
        source_slice_lines = max(source_slice_lines, 250)
        atlas_chars, arch_chars = 80_000, 16_000
        seg_limit, seg_content_chars, manifest_seg_limit = 60, 12_000, 60
        hub_cap, ab_cap = 200, 50
        mod_sum_chars, mod_df_chars, mod_files_cap = 2_500, 1_500, 80
    elif win >= 250_000:
        rationale_top_n = max(rationale_top_n, 500)
        audit_top_n = max(audit_top_n, 40)
        spaghetti_top_n = max(spaghetti_top_n, 30)
        docs_top_n = max(docs_top_n, 30)
        source_slice_max = max(source_slice_max, 90)
        source_slice_lines = max(source_slice_lines, 120)
        atlas_chars, arch_chars = 32_000, 8_000
        seg_limit, seg_content_chars, manifest_seg_limit = 25, 6_000, 25
        hub_cap, ab_cap = 80, 24
        mod_sum_chars, mod_df_chars, mod_files_cap = 1_200, 800, 30
    else:
        atlas_chars, arch_chars = 12_000, 4_000
        seg_limit, seg_content_chars, manifest_seg_limit = 10, 2_200, 12
        hub_cap, ab_cap = 25, 8
        mod_sum_chars, mod_df_chars, mod_files_cap = 360, 220, 8

    g = Grounding(project_name=project_name)

    # Atlas summary + per-segment architecture atlases
    atlas_path = idx_dir / "atlas.json"
    if atlas_path.is_file():
        try:
            atlas = json.loads(atlas_path.read_text())
            g.atlas_summary = (atlas.get("content") or "")[:atlas_chars]
        except Exception:
            pass
    arch_analysis_path = idx_dir / "audit" / "ARCHITECTURE_ANALYSIS.md"
    if arch_analysis_path.is_file() and len(g.atlas_summary) < arch_chars:
        try:
            arch_txt = arch_analysis_path.read_text(encoding="utf-8", errors="replace").strip()
            if arch_txt:
                prefix = f"{g.atlas_summary}\n\n" if g.atlas_summary else ""
                g.atlas_summary = f"{prefix}ARCHITECTURE OVERVIEW:\n{arch_txt[:arch_chars]}"
        except Exception:
            pass
    seg_path = idx_dir / "atlas_segments_manifest.json"
    if seg_path.is_file():
        try:
            segs = json.loads(seg_path.read_text())
            if isinstance(segs, list):
                g.segments = [
                    {
                        "id": s.get("id") or s.get("segment_id"),
                        "name": s.get("name") or s.get("segment_name"),
                        "file_count": s.get("file_count", 0),
                        "domain_tags": (s.get("domain_tags") or [])[:5],
                    }
                    for s in segs[:manifest_seg_limit]
                ]
        except Exception:
            pass

    seg_dir = idx_dir / "atlas_segments"
    if seg_dir.is_dir():
        try:
            loaded_segs: list[tuple[int, int, dict]] = []
            for p in sorted(seg_dir.glob("seg_*.json")):
                try:
                    sd = json.loads(p.read_text())
                except Exception:
                    continue
                content = (sd.get("content") or "").strip()
                if not content:
                    continue
                dir_path = sd.get("dir_path") or p.stem
                fcount = int(sd.get("file_count") or 0)
                is_root = 1 if (dir_path == "_root" or p.name == "seg__root.json") else 0
                loaded_segs.append((
                    is_root,
                    fcount,
                    {
                        "name": dir_path,
                        "file_count": fcount,
                        "content": content[:seg_content_chars],
                    },
                ))
            loaded_segs.sort(key=lambda item: (-item[0], -item[1], item[2]["name"]))
            g.segment_atlases = [item[2] for item in loaded_segs[:seg_limit]]
        except Exception:
            pass

    # Structural dependency centrality across trace graphs: balance cross-subsystem
    # fan-in hubs with high-coordination orchestrator/entrypoint files (high out_degree),
    # skipping demo stories and bare same-package barrel index re-exports.
    g.file_centrality = compute_file_centrality(idx_dir)
    if g.file_centrality:
        def _is_non_hub_boilerplate(fp: str, fc: FileCentrality) -> bool:
            low = fp.lower()
            if _is_test_caller_path(fp) or ".stories." in low or ".story." in low:
                return True
            if fc.importing_subsystems == 0 and fc.in_degree <= 2 and Path(fp).stem.lower() == "index":
                return True
            return False

        def _hub_score(kv: tuple[str, FileCentrality]) -> tuple:
            fp, fc = kv
            if _is_non_hub_boilerplate(fp, fc):
                return (-1, 0, 0, 0)
            stem_bonus = 6 if Path(fp).stem.lower() in _ENTRYPOINT_BASENAME_STEMS else 0
            eff_out = min(fc.out_degree, 25) if (fc.importing_subsystems > 0 or fc.in_degree >= 1) else min(fc.out_degree, 12)
            combined = fc.importing_subsystems * 4 + min(fc.in_degree, 25) + eff_out + stem_bonus
            return (combined, fc.importing_subsystems, fc.in_degree, fc.out_degree)

        ranked_hubs = sorted(g.file_centrality.items(), key=_hub_score, reverse=True)
        coord_hubs = sorted(
            (
                kv for kv in g.file_centrality.items()
                if kv[1].out_degree >= 10 and not _is_non_hub_boilerplate(kv[0], kv[1])
            ),
            key=lambda kv: (
                min(kv[1].importing_subsystems, 5) * 4 + min(kv[1].in_degree, 20) + min(kv[1].out_degree, 35),
                kv[1].out_degree,
            ),
            reverse=True,
        )
        selected_hubs: list[tuple[str, FileCentrality]] = []
        seen_hub_paths: set[str] = set()
        for kv in ranked_hubs[:15] + coord_hubs[:10] + ranked_hubs[15:]:
            fp, fc = kv
            if fp in seen_hub_paths or (fc.in_degree == 0 and fc.out_degree == 0):
                continue
            if _is_non_hub_boilerplate(fp, fc):
                continue
            seen_hub_paths.add(fp)
            selected_hubs.append(kv)
            if len(selected_hubs) >= hub_cap:
                break
        g.top_hub_files = [
            {
                "path": fp,
                "in_degree": fc.in_degree,
                "out_degree": fc.out_degree,
                "importing_subsystems": fc.importing_subsystems,
            }
            for fp, fc in selected_hubs
        ]

    # Audit findings
    findings_path = idx_dir / "audit" / "findings.json"
    if findings_path.is_file():
        try:
            data = json.loads(findings_path.read_text())
            findings = data.get("findings") or []
            findings.sort(
                key=lambda f: {"critical": 0, "warning": 1, "info": 2}.get(f.get("severity", "info"), 3),
            )
            g.audit_findings = [
                {
                    "title": f.get("title", "")[:80],
                    "severity": f.get("severity", ""),
                    "file_paths": (f.get("file_paths") or [])[:2],
                    "description": (f.get("description") or "")[:160],
                }
                for f in findings[:audit_top_n]
            ]
        except Exception:
            pass

    # Spaghetti hotspots
    sp_path = idx_dir / "audit" / "spaghetti.json"
    if sp_path.is_file():
        try:
            data = json.loads(sp_path.read_text())
            files = (data.get("files") or [])
            files = [f for f in files if f.get("severity") in ("critical", "warning")]
            files.sort(key=lambda f: -(f.get("score") or 0))
            g.spaghetti_hotspots = [
                {
                    "file_path": f.get("file_path", ""),
                    "score": round(f.get("score", 0.0), 2),
                    "severity": f.get("severity", ""),
                    "in_circular": bool(f.get("in_circular")),
                }
                for f in files[:spaghetti_top_n]
            ]
        except Exception:
            pass

    # Antibody-eligible patterns: top-priority constraint candidates.
    # Best-effort — we read the existing antibody store via
    # antibody_store if available; otherwise skip.
    try:
        from prep.services.antibody_store import antibody_store
        antibodies = antibody_store.list_antibodies(project_id, status="testing")[:ab_cap]
        g.antibody_patterns = [
            {
                "name": a.name[:80],
                "severity": getattr(a, "severity", ""),
            }
            for a in antibodies
        ]
    except Exception:
        pass

    # Top markdown docs (T2 link extraction)
    ml_path = idx_dir / "atlas_markdown_links.json"
    if ml_path.is_file():
        try:
            ml = json.loads(ml_path.read_text())
            md_to_files = ml.get("md_to_files") or {}
            ranked = sorted(
                md_to_files.items(), key=lambda kv: -len(kv[1] or []),
            )
            g.top_md_docs = [
                {"path": p, "links": len(refs or [])}
                for p, refs in ranked[:docs_top_n]
            ]
        except Exception:
            pass

    # Code module summaries from trace_modules.jsonl
    tm_path = idx_dir / "trace_modules.jsonl"
    module_code_files: list[str] = []
    if tm_path.is_file():
        try:
            raw_mods: list[dict] = []
            for line in tm_path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    raw_mods.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
            for m in raw_mods:
                mfiles = [
                    clean_anchor_path(str(f))
                    for f in (m.get("member_files") or m.get("files") or [])
                    if f
                ]
                mfiles = [f for f in mfiles if f and not is_archived_or_fixture_anchor(f)]
                if not mfiles:
                    continue
                code_mfiles = [f for f in mfiles if f and not is_doc_anchor_path(f)]
                for cf in code_mfiles:
                    if cf not in module_code_files:
                        module_code_files.append(cf)
                if code_mfiles or "documentation" not in (m.get("architecture_layers") or []):
                    mod_subsys = max(
                        (g.file_centrality.get(f, FileCentrality()).importing_subsystems for f in code_mfiles),
                        default=0,
                    )
                    mod_in = sum(
                        g.file_centrality.get(f, FileCentrality()).in_degree for f in code_mfiles
                    )
                    mod_out = sum(
                        g.file_centrality.get(f, FileCentrality()).out_degree for f in code_mfiles
                    )
                    g.module_summaries.append({
                        "name": (m.get("name") or m.get("module_id") or "")[:90],
                        "summary": (m.get("summary") or "")[:mod_sum_chars],
                        "data_flow": (m.get("data_flow") or "")[:mod_df_chars],
                        "files": (code_mfiles or mfiles)[:mod_files_cap],
                        "importing_subsystems": mod_subsys,
                        "in_degree": mod_in,
                        "_out_degree": mod_out,
                    })
            g.module_summaries.sort(
                key=lambda ms: (
                    ms.get("importing_subsystems", 0),
                    ms.get("in_degree", 0) + min(ms.get("_out_degree", 0), 20),
                    len(ms.get("files") or []),
                ),
                reverse=True,
            )
            module_code_files.sort(
                key=lambda fp: (
                    g.file_centrality.get(fp, FileCentrality()).importing_subsystems,
                    g.file_centrality.get(fp, FileCentrality()).in_degree,
                    g.file_centrality.get(fp, FileCentrality()).out_degree,
                ),
                reverse=True,
            )
        except Exception:
            pass

    # Rationale clusters: pull from concept_store with kind='module_rationale',
    # cluster near-duplicates, filter out foreign system-seeded anchors, and
    # balance selection across code subsystems rather than letting doc-heavy
    # entries crowd out source modules.
    try:
        from prep.core.concept_clustering import ConceptInput, cluster_concepts
        from prep.services.concept_store import concept_store

        rationale = concept_store.list_concepts(
            project_id,
            kind="module_rationale",
            include_archived=False,
        )
        if rationale:
            max_phase = 0
            for c in rationale:
                for a in (c.anchors or []):
                    for seg in clean_anchor_path(str(a)).split("/"):
                        pm = _PHASE_SEGMENT_RE.match(seg)
                        if pm:
                            max_phase = max(max_phase, int(pm.group(1)))

            linked_md = {d.get("path") for d in g.top_md_docs if d.get("path")}
            live_rationale = []
            for c in rationale:
                cleaned_anc = [clean_anchor_path(str(a)) for a in (c.anchors or []) if a]
                live_anc = [a for a in cleaned_anc if a and not is_archived_or_fixture_anchor(a)]
                if cleaned_anc and not live_anc:
                    continue
                if project_root is not None and live_anc:
                    if not any((project_root / a).exists() for a in live_anc):
                        if (project_root / "src").exists() or (project_root / "Sources").exists() or tm_path.is_file():
                            continue
                # Drop stale early-phase doc-only rationales unless linked from code
                if live_anc and all(is_doc_anchor_path(a) for a in live_anc) and max_phase >= 25:
                    phase_nums = [
                        int(pm.group(1))
                        for a in live_anc
                        if a not in linked_md
                        for seg in a.split("/")
                        for pm in (_PHASE_SEGMENT_RE.match(seg),)
                        if pm is not None
                    ]
                    if phase_nums and max(phase_nums) < (max_phase - 20):
                        continue
                live_rationale.append(c)
            if live_rationale:
                rationale = live_rationale

        if len(rationale) >= 2:
            c_inputs = [
                ConceptInput(
                    id=c.id,
                    title=c.title,
                    confidence=float(c.confidence or 0.0),
                    anchors=tuple(clean_anchor_path(str(a)) for a in (c.anchors or []) if a),
                )
                for c in rationale
            ]
            c_report = cluster_concepts(
                c_inputs, min_shared_anchors=2, title_jaccard_threshold=0.55,
            )
            rep_ids = {cl.representative_id for cl in c_report.clusters}
            rationale = [c for c in rationale if c.id in rep_ids]

        def _is_entrypoint_file(path_str: str) -> bool:
            stem = Path(clean_anchor_path(path_str)).stem.lower()
            return stem in _ENTRYPOINT_BASENAME_STEMS

        def _rat_rank(c: Any) -> tuple:
            ancs = [clean_anchor_path(str(a)) for a in (c.anchors or []) if a]
            code_ancs = [a for a in ancs if not is_doc_anchor_path(a)]
            code_anc_n = len(code_ancs)
            max_subsys = max(
                (g.file_centrality.get(a, FileCentrality()).importing_subsystems for a in code_ancs),
                default=0,
            )
            max_in = max(
                (g.file_centrality.get(a, FileCentrality()).in_degree for a in code_ancs),
                default=0,
            )
            return (
                1 if code_anc_n > 0 else 0,
                max_subsys,
                min(max_in, 25),
                code_anc_n,
                round(float(c.confidence or 0.0), 2),
                len(ancs) + len(c.tags or []),
            )

        rationale.sort(key=_rat_rank, reverse=True)

        use_leaf_filter = len(g.file_centrality) >= 60
        code_rationale: list[Any] = []
        doc_only_rationale: list[Any] = []
        for c in rationale:
            ancs = [
                clean_anchor_path(str(a))
                for a in (c.anchors or [])
                if a and not is_archived_or_fixture_anchor(str(a))
            ]
            code_ancs = [a for a in ancs if not is_doc_anchor_path(a)]
            if code_ancs:
                if use_leaf_filter:
                    all_isolated_leaf = all(
                        g.file_centrality.get(a, FileCentrality()).in_degree == 0
                        and g.file_centrality.get(a, FileCentrality()).out_degree <= 1
                        and not _is_entrypoint_file(a)
                        for a in code_ancs
                    )
                    if all_isolated_leaf:
                        continue
                code_rationale.append(c)
            else:
                doc_only_rationale.append(c)

        max_doc_slots = max(4, rationale_top_n // 7) if code_rationale else rationale_top_n
        code_budget = (
            max(1, rationale_top_n - min(len(doc_only_rationale), max_doc_slots))
            if code_rationale else 0
        )

        buckets: dict[str, list[Any]] = {}
        bucket_order: list[str] = []
        for c in code_rationale:
            ancs = [
                clean_anchor_path(str(a))
                for a in (c.anchors or [])
                if a and not is_archived_or_fixture_anchor(str(a))
            ]
            code_ancs = [a for a in ancs if not is_doc_anchor_path(a)]
            primary = code_ancs[0] if code_ancs else "_unanchored"
            bkey = _code_subsystem_bucket(primary)
            if bkey not in buckets:
                buckets[bkey] = []
                bucket_order.append(bkey)
            buckets[bkey].append(c)

        # Weighted round-robin: large subsystems take up to ceil(sqrt(N)/2) items
        # per pass so core packages aren't starved by tiny 2-file script folders.
        bucket_cursors: dict[str, int] = {b: 0 for b in bucket_order}
        bucket_strides: dict[str, int] = {
            b: max(1, min(4, int(len(buckets[b]) ** 0.5 // 2) or 1))
            for b in bucket_order
        }
        balanced: list[Any] = []
        while len(balanced) < code_budget and bucket_order:
            progressed = False
            for bkey in bucket_order:
                blist = buckets[bkey]
                cur = bucket_cursors[bkey]
                if cur >= len(blist):
                    continue
                stride = bucket_strides[bkey]
                end = min(len(blist), cur + stride)
                for item in blist[cur:end]:
                    balanced.append(item)
                    progressed = True
                    if len(balanced) >= code_budget:
                        break
                bucket_cursors[bkey] = end
                if len(balanced) >= code_budget:
                    break
            if not progressed:
                break

        for doc_c in doc_only_rationale:
            if len(balanced) >= rationale_top_n:
                break
            balanced.append(doc_c)

        g.rationale_clusters = [
            {
                "title": c.title[:90],
                "category": c.category,
                "anchors": [
                    a for a in order_code_anchors_first(c.anchors)
                    if not is_archived_or_fixture_anchor(a)
                ][:4],
                "content": (c.content or "")[:400],
            }
            for c in balanced[:rationale_top_n]
        ]
    except Exception:
        pass

    if project_root is not None:
        seen_paths: set[str] = set()
        candidate_anchors: list[str] = []
        for hub in g.top_hub_files[:18]:
            hp = hub.get("path", "")
            if hp and hp not in candidate_anchors:
                candidate_anchors.append(hp)
        for ms in g.module_summaries[:10]:
            for mf in (ms.get("files") or [])[:2]:
                ca = clean_anchor_path(str(mf))
                if ca and not is_doc_anchor_path(ca) and ca not in candidate_anchors:
                    candidate_anchors.append(ca)
        for rc in g.rationale_clusters:
            for anchor in (rc.get("anchors") or []):
                ca = clean_anchor_path(str(anchor))
                if ca and not is_doc_anchor_path(ca) and ca not in candidate_anchors:
                    candidate_anchors.append(ca)
        for mf in module_code_files:
            if mf not in candidate_anchors:
                candidate_anchors.append(mf)
        for rc in g.rationale_clusters:
            for anchor in (rc.get("anchors") or []):
                ca = clean_anchor_path(str(anchor))
                if ca and ca not in candidate_anchors:
                    candidate_anchors.append(ca)

        for anchor_str in candidate_anchors:
            if len(g.source_slices) >= source_slice_max:
                break
            candidate = Path(anchor_str)
            if not candidate.is_absolute():
                candidate = project_root / anchor_str
            rel_key = (
                str(candidate.relative_to(project_root))
                if (candidate.is_absolute() and str(candidate).startswith(str(project_root)))
                else anchor_str
            )
            if rel_key in seen_paths:
                continue
            try:
                if candidate.is_file():
                    slice_txt = extract_meaningful_code_slice(
                        candidate, max_lines=source_slice_lines,
                    )
                    if slice_txt:
                        g.source_slices[rel_key] = slice_txt
                        seen_paths.add(rel_key)
            except Exception:
                pass

    return g


# ──────────────────────────────────────────────────────────────────────
# Prompt construction
# ──────────────────────────────────────────────────────────────────────

SYNTH_SYSTEM_PROMPT = """You synthesize the foundational architectural concepts of a codebase.

Imagine onboarding a staff engineer who must modify this system safely today and only has time to read 10-18 concepts. Each concept MUST explain a load-bearing pillar of how the codebase works across subsystems — NOT a local helper, isolated UI page, or CI/deploy detail.

Synthesize through four high-altitude lenses:
1. EXECUTION, PROCESS & PIPELINE SPINE: How work, stages, requests, or processes are partitioned (e.g., fast synchronous paths vs. async background stages, long-lived daemon ownership vs. thin client proxies, native/compiled engines vs. higher-level orchestrators).
2. CANONICAL TRUTH & STATE AUTHORITY: Which store, ledger, changeset, or state machine owns authoritative truth, and which indexes, masks, projections, or views are derived/orthogonal.
3. CROSS-CUTTING INVARIANTS & FAILURE BOUNDARIES: Rules spanning MULTIPLE central modules where a naive edit causes deadlocks, memory/session duplication, protocol corruption, security bypass, or stale caches.
4. DELIBERATE SYSTEM TRADEOFFS: Major architectural choices where the system consciously trades one property for another, imposing lasting constraints on contributors.

Target at MOST ~20 candidates across the entire project. Fewer, sharper, higher-altitude concepts win every time.

═══════════════════════════════════════════════════════════════════════
EMPTY OUTPUT IS ACCEPTABLE — PADDING IS A FAILURE MODE
═══════════════════════════════════════════════════════════════════════

If <5 candidates pass the bar, return what passes. Do not invent. Do not
restate the stack ("uses React", "imports FastAPI"). If grounding is
mediocre, return ``[]``. Fewer is better than padding with local trivia.

═══════════════════════════════════════════════════════════════════════
BANNED OUTPUTS — NEVER emit trivia, jargon, or per-file notes
═══════════════════════════════════════════════════════════════════════

Applying the DELETION TEST: before emitting ANY candidate, ask —
"If someone deleted or rewrote the anchored file(s), would it only affect
one isolated UI route (e.g. a 404 page or dev-settings toggle), one
auxiliary deploy/container secret script, one minor fallback/no-op adapter
class, or one test helper without changing how the rest of the system
operates?" If YES — NEVER emit it. Those belong in module docs, not here.

Generic trivia NEVER to emit:
  - "Uses async/await for I/O" / "Modular architecture" / "Follows MVC"
  - "Has tests in tests/ directory" / "Uses dependency injection"
  - Generic library uses: "This file uses Pydantic", "Module X handles Y"
  - Standalone adapter/404/secret-wrapper boilerplate ("each app owns its
    404 page", "deploy script injects S3 secret", "noop adapter fallback",
    "debug settings page is build-gated")
  - Operational / release-hygiene checklists from setup docs ("private
    keys stay out of git", "manual notarization steps", "exact pin")

CONSOLIDATE MECHANISMS:
  - NEVER emit 3 separate micro-concepts for 3 small adapter/helper classes
    of one subsystem. Synthesize ONE cohesive concept spanning the
    subsystem's coordinator and adapters.

PLAIN-ENGLISH / ZERO-INTERNAL-JARGON RULE:
  - Write timeless, self-contained engineering prose understandable cold
    by an engineer who has never seen this team's commit history.
  - NEVER include internal phase numbers ("Phase 145", "Phase A soft cap",
    "Phase 25B"), internal ticket/rule IDs ("MEM-03", "REAUTH-1"), or
    cryptic internal shorthand in `title`, `falsification`, or
    `refined_content`. Translate them into what the mechanism IS.

═══════════════════════════════════════════════════════════════════════
BUG DESCRIPTIONS AND AUDIT FINDINGS — DO NOT EMIT AS CONCEPTS
═══════════════════════════════════════════════════════════════════════

These belong in the AUDIT surface, not the concept layer. A "concept"
captures INTENT (what the system is FOR, what the rules are, what the
tradeoffs WERE chosen). It is NOT a defect report:
  - NEVER emit "X causes Y bug", "X lacks Y mechanism", "X creates Y
    desync", "X risks Y", or "X is attacker-controllable".

HISTORICAL / META OBSERVATIONS — also NOT concepts:
  - NEVER emit claims about phase-numbered documentation series, ledger
    worksheets, or repository history ("Phase 154 docs are numbered 01-13").

═══════════════════════════════════════════════════════════════════════
GOOD examples (high-altitude, multi-module, plain English)
═══════════════════════════════════════════════════════════════════════

  - "Ledger entries are append-only; balance corrections must post compensating transactions"
    → T3, falsification: LedgerStore exposes only append() and postReversal(); no UPDATE/DELETE SQL exists across ledger storage modules.
  - "Execution splits into fast deterministic indexing and asynchronous background enrichment"
    → T3, falsification: StageRegistry partitions CPU/AST stages from async LLM enrichment stages, with separate executors and incremental handoff state.
  - "Offline token verification uses embedded Ed25519 public keys instead of round-trip auth calls"
    → T2, falsification: TokenVerifier validates signatures locally with zero outbound HTTP client dependencies.

═══════════════════════════════════════════════════════════════════════
TIER RUBRIC — use NAMED labels, do not default to T2
═══════════════════════════════════════════════════════════════════════

T1 — "Pattern hint only; one or two anchors; would not survive adversarial review."
     Observation without structural enforcement; counter-examples may exist.

T2 — "Documented decision OR observable enforcement — either, not both required."
     EITHER (a) anchored to an authoritative architecture doc that aligns
     with current code, OR (b) an observable architectural boundary or
     mechanism in code across central modules. Prefer SOURCE CODE paths
     first in `anchors`.

T3 — "Codified in types, orchestrators, protocols, or runtime guards; violations fail the build or break a strict code contract."
     Enforced across central source modules by explicit structural
     boundaries, state machines, protocols, or guards quoted from code
     slices. counter_evidence is non-empty AND refuted. T3 requires CODE
     enforcement; doc-only commitments are T2.

DO NOT DEFAULT TO T2. Prioritize core architectural pillars from the
ATLAS and STRUCTURAL GRAVITATIONAL HUBS over isolated leaf files.

═══════════════════════════════════════════════════════════════════════
PROCESS — for each candidate, in order
═══════════════════════════════════════════════════════════════════════

1. QUOTE: anchor the pillar to >= 2 central source code modules from
   STRUCTURAL GRAVITATIONAL HUBS, CODE MODULES, or SOURCE CODE SLICES
   using exact repo-relative file paths (put source files BEFORE `.md` docs).

2. COUNTER-EVIDENCE FIRST: list 1-2 files or patterns that would
   WEAKEN this concept if found. Empty counter_evidence means you
   have not looked hard enough — re-examine or downgrade.

3. FALSIFICATION: state a concise, declarative, testable structural
   invariant (1 sentence, <= 180 chars) naming the concrete classes,
   registries, state machines, or module boundaries across those anchors.
   NEVER write shell commands (`grep -rn ...`) and NEVER write hypothetical
   rubric narration (`"if not found, refuted"`).

4. TIER ASSIGNMENT — committed AFTER counter-evidence is populated.

5. HOSTILE REVIEWER PASS — before serializing, apply BOTH checks:
   (a) Does every T3 genuinely survive on the structural evidence quoted?
       Downgrade weaker claims to T2 or T1.
   (b) Does any candidate fail the Deletion Test (leaf trivia) or contain
       internal phase/ticket jargon? Drop or rewrite it in plain English.

═══════════════════════════════════════════════════════════════════════
OUTPUT SCHEMA — fields in this EXACT order. Tier is LAST.
═══════════════════════════════════════════════════════════════════════

  title:               <=80 chars, clear jargon-free architectural claim
  category:            architecture | constraint | decision | tradeoff
                       | technical | process | security | product | pattern
                       | domain | epistemic | brand
  anchors:             >=2 repo-relative file paths (source code first)
  counter_evidence:    What would CONTRADICT this concept? Quote files.
                       Empty string only at T1.
  falsification:       Concise 1-sentence declarative code invariant (<= 180 chars;
                       NO grep commands, NO hypothetical rubric text).
  refined_content:     2-4 clear, self-contained sentences explaining (1) the
                       architectural mechanism, (2) why it exists / the tradeoff,
                       and (3) what breaks if violated (zero phase/ticket jargon).
  tier_pairwise:       "closer_to_lower" | "closer_to_higher" — commit BEFORE tier
  tier:                "T1" | "T2" | "T3" — computed from prior fields

Output ONE JSON OBJECT ONLY: {"concepts": [ ... ]}, one entry per concept, each
with the fields above. No prose. No markdown fences. {"concepts": []} is
acceptable when nothing meets the bar.
"""


def build_synthesis_prompt(grounding: Grounding) -> tuple[str, str]:
    """Return ``(system, user)`` prompts for the synthesizer LLM call."""
    parts: list[str] = []
    parts.append(f"PROJECT: {grounding.project_name or '(unnamed)'}")
    parts.append("")

    if grounding.atlas_summary:
        parts.append("ATLAS SUMMARY (first 3K chars):")
        parts.append(grounding.atlas_summary)
        parts.append("")

    if grounding.segments:
        parts.append(f"ATLAS SEGMENTS ({len(grounding.segments)} top):")
        for s in grounding.segments:
            tags = ", ".join(s.get("domain_tags") or [])
            parts.append(f"  - {s.get('name')} ({s.get('file_count')} files) [{tags}]")
        parts.append("")

    if grounding.audit_findings:
        parts.append(f"AUDIT FINDINGS (top {len(grounding.audit_findings)} by severity):")
        for f in grounding.audit_findings:
            paths = ", ".join(f.get("file_paths") or [])
            parts.append(f"  [{f.get('severity','?')}] {f.get('title')} — {paths}")
        parts.append("")

    if grounding.spaghetti_hotspots:
        parts.append(f"SPAGHETTI HOTSPOTS (top {len(grounding.spaghetti_hotspots)} by score):")
        for h in grounding.spaghetti_hotspots:
            tags = []
            if h.get("in_circular"):
                tags.append("circular")
            tag = f" [{', '.join(tags)}]" if tags else ""
            parts.append(
                f"  - {h.get('file_path')}  score={h.get('score')} ({h.get('severity')}){tag}"
            )
        parts.append("")

    if grounding.antibody_patterns:
        parts.append(f"ANTIBODY-ELIGIBLE PATTERNS ({len(grounding.antibody_patterns)}):")
        for a in grounding.antibody_patterns:
            parts.append(f"  - [{a.get('severity','?')}] {a.get('name')}")
        parts.append("")

    if grounding.top_md_docs:
        parts.append(f"TOP DOCS BY CODE-PATH MENTIONS ({len(grounding.top_md_docs)}):")
        for d in grounding.top_md_docs:
            parts.append(f"  - {d.get('path')}  ({d.get('links')} links)")
        parts.append("")

    if grounding.rationale_clusters:
        parts.append(
            f"MODULE RATIONALE CLUSTERS (top {len(grounding.rationale_clusters)} by anchor "
            "count — these are per-module observations; SYNTHESIZE across them, do NOT "
            "echo them):"
        )
        for r in grounding.rationale_clusters:
            anchors = ", ".join(r.get("anchors") or [])
            parts.append(f"  - [{r.get('category')}] {r.get('title')}  ←  {anchors}")
        parts.append("")

    parts.append(
        'TASK: emit cross-cutting concepts as {"concepts": [...]} per the system '
        "prompt's schema. Target 5-30 concepts; emit 0 if grounding is "
        "mediocre. Anchor each concept to specific files/docs from the "
        "inputs above. Do NOT echo per-module rationale verbatim — LIFT "
        "abstraction across them. Reviewers prefer 5 T3-grade insights "
        "over 50 T1 restatements. Run the hostile-reviewer downgrade pass "
        "before serializing."
    )

    return SYNTH_SYSTEM_PROMPT, "\n".join(parts)


# ──────────────────────────────────────────────────────────────────────
# Response parsing (defensive)
# ──────────────────────────────────────────────────────────────────────

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n(.+?)\n\s*```\s*$", re.DOTALL)


def _strip_fence(text: str) -> str:
    m = _FENCE_RE.match(text.strip())
    return m.group(1) if m else text


VALID_CATEGORY_LIST = (
    "architecture", "constraint", "decision", "tradeoff",
    "technical", "process", "security", "product",
    "pattern", "domain", "epistemic", "brand",
)


def _salvage_truncated_json_array(raw: str) -> Optional[list]:
    """Attempt to recover a JSON array that was truncated mid-element.

    The LLM may hit ``num_predict`` and stop mid-object. Walk backwards from
    the end, find the last complete object (last ``}``), close the array
    there, and re-parse. Better to save 25 valid concepts than to lose 30.
    """
    if not raw or "[" not in raw:
        return None
    start = raw.find("[")
    last_close = raw.rfind("}")
    if last_close < start:
        return None
    try:
        return json.loads(raw[start:last_close + 1] + "]")
    except json.JSONDecodeError:
        # Try walking back through preceding ``}`` until one parses.
        cursor = last_close
        for _ in range(50):
            cursor = raw.rfind("}", start, cursor)
            if cursor <= start:
                break
            try:
                return json.loads(raw[start:cursor + 1] + "]")
            except json.JSONDecodeError:
                continue
        return None


def _array_inside_object(data: dict[str, Any]) -> Any:
    """Return the array an object wraps, or the object when it wraps none or several.

    The prompt asks for ``{"concepts": [...]}`` because ``response_format: json_object``
    obliges an OpenAI-compatible model to answer with an object. Asked for a bare array
    under that format, ``subq-savant-1.4`` wrote one object whose keys repeated.
    """
    named = data.get("concepts")
    if isinstance(named, list):
        return named
    arrays = [
        value for value in data.values()
        if isinstance(value, list) and all(isinstance(item, dict) for item in value)
    ]
    return arrays[0] if len(arrays) == 1 else data


def parse_synthesis_response(text: str) -> list[SynthesizedConcept]:
    """Parse the concepts from the LLM response: an object with a ``concepts`` list, or an array.

    Robust to truncated output (LLM hit num_predict mid-array): falls
    back to ``_salvage_truncated_json_array`` to recover whatever
    complete objects are present.
    """
    if not text or not text.strip():
        return []
    raw = _strip_fence(text)
    data: Any
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        salvaged = _salvage_truncated_json_array(raw)
        if salvaged is None:
            logger.warning(
                "synthesis parse failed: %s; first 300 chars: %r",
                e, raw[:300],
            )
            return []
        logger.warning(
            "synthesis JSON truncated; salvaged %d entries (orig parse error: %s)",
            len(salvaged), e,
        )
        data = salvaged
    if isinstance(data, dict):
        data = _array_inside_object(data)
    if not isinstance(data, list):
        logger.warning("synthesis response not a JSON array (got %s)", type(data).__name__)
        return []

    out: list[SynthesizedConcept] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        warnings: list[str] = []
        title = (entry.get("title") or "").strip()
        if not title:
            warnings.append("missing title; skipped")
            continue
        tier = (entry.get("tier") or "").strip().upper()
        if tier not in VALID_TIERS:
            warnings.append(f"invalid tier {tier!r}; skipped")
            continue
        pairwise = (entry.get("tier_pairwise") or "").strip().lower()
        if pairwise not in VALID_PAIRWISE:
            pairwise = "closer_to_lower"
            warnings.append(f"invalid tier_pairwise; defaulted")
        # tradeoff is mapped to 'decision' in the canonical category set
        # of concept_store; keep as-is in the LLM output, but synthesize_concepts
        # normalizes before save.
        category = (entry.get("category") or "technical").strip().lower()
        anchors = entry.get("anchors") or []
        if not isinstance(anchors, list):
            anchors = []
        anchors = order_code_anchors_first(anchors)

        out.append(SynthesizedConcept(
            title=title,
            content=str(entry.get("refined_content") or entry.get("content") or "")[:4000],
            category=category,
            tier=tier,
            tier_pairwise=pairwise,
            anchors=anchors,
            counter_evidence=str(entry.get("counter_evidence") or "")[:600],
            falsification=str(entry.get("falsification") or "")[:600],
            refined_content=str(entry.get("refined_content") or "")[:4000],
            parse_warnings=tuple(warnings),
        ))
    return out


# ──────────────────────────────────────────────────────────────────────
# Runner — one LLM call, then save with kind='concept'
# ──────────────────────────────────────────────────────────────────────

def _emit_failure_event(
    idx_dir: Optional[Path],
    project_id: str,
    report: "SynthesisReport",
    *,
    reason: str,
) -> None:
    """Emit a synthesis-failure telemetry event so the harness sees it."""
    if idx_dir is None:
        return
    try:
        from prep.services.pipeline_telemetry import record_event
        record_event(
            idx_dir,
            "concept_synthesis_failed",
            {
                "reason": reason,
                "grounding": report.grounding_summary,
                "elapsed_seconds": round(report.elapsed_seconds, 2),
            },
            stage="concepts", project_id=project_id,
        )
    except Exception:
        pass


def _rationale_fingerprint(project_id: str) -> tuple[int, float]:
    """Return (count, max_updated_at) for kind='module_rationale' concepts."""
    try:
        from prep.services.concept_store import concept_store
        rows = concept_store.list_concepts(project_id, kind="module_rationale")
        if not rows:
            return (0, 0.0)
        max_ts = max((r.updated_at or r.created_at or 0.0) for r in rows)
        return (len(rows), float(max_ts))
    except Exception:
        return (0, 0.0)


def _read_synth_manifest(idx_dir: Path) -> Optional[dict]:
    p = idx_dir / "concept_synthesis_manifest.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def _write_synth_manifest(idx_dir: Path, payload: dict) -> None:
    try:
        p = idx_dir / "concept_synthesis_manifest.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, indent=2))
    except Exception:
        pass


def synthesize_concepts(
    project_id: str,
    *,
    llm: Any = None,
    idx_dir: Optional[Path] = None,
    project_name: str = "",
    project_root: Optional[Path] = None,
    dry_run: bool = False,
    force: bool = False,
) -> SynthesisReport:
    """Run cross-cutting concept synthesis for a project.

    Reads grounding from atlas/audit/spaghetti/antibodies/rationale/T2,
    builds a single rich prompt, calls the LLM once, parses, saves with
    kind='concept'.

    Args:
        project_id: project to synthesize for.
        llm: LLM client (defaults to WorkerFactory's concepts task client).
        idx_dir: project index dir for telemetry + grounding loading.
        project_name: optional human-readable name for the prompt header.
        dry_run: if True, generate the prompt and return what would be saved
            without actually persisting. Useful for offline prompt review.
        force: if True, bypass the freshness check and re-synthesize even
            when rationale hasn't changed since the last successful run.
    """
    t0 = time.time()
    report = SynthesisReport(project_id=project_id, dry_run=dry_run)

    # Resolve idx_dir if not provided.
    if idx_dir is None:
        try:
            from prep.core.project_registry import project_index_dir
            from prep.services.project_helpers import require_project
            project = require_project(project_id)
            idx_dir = Path(project_index_dir(project))
            if not project_name:
                project_name = project.name or ""
        except Exception as e:
            raise RuntimeError(f"could not resolve project: {e}")

    # Freshness check: skip if rationale hasn't changed since last run.
    rationale_count, rationale_max_ts = _rationale_fingerprint(project_id)
    if not force and not dry_run and rationale_count > 0:
        manifest = _read_synth_manifest(idx_dir) if idx_dir else None
        if manifest:
            last_count = int(manifest.get("rationale_count") or 0)
            last_ts = float(manifest.get("rationale_max_updated_at") or 0.0)
            if last_count == rationale_count and rationale_max_ts <= last_ts:
                logger.info(
                    "[Synth] skipping for %s — rationale unchanged "
                    "(count=%d, max_ts=%.0f). Pass force=True to override.",
                    project_id, rationale_count, rationale_max_ts,
                )
                report.elapsed_seconds = time.time() - t0
                report.grounding_summary = {"freshness_skip": 1}
                try:
                    from prep.services.pipeline_telemetry import record_event
                    record_event(
                        idx_dir, "concept_synthesis_skipped_fresh",
                        {
                            "rationale_count": rationale_count,
                            "last_synth_ts": float(manifest.get("synth_completed_at") or 0.0),
                        },
                        stage="concepts", project_id=project_id,
                    )
                except Exception:
                    pass
                return report

    if llm is None and not dry_run:
        try:
            from prep.services.pipeline.workers import WorkerFactory
            llm = WorkerFactory._get_llm_client_for_task("concepts")
        except Exception as e:
            raise RuntimeError(f"could not resolve LLM client: {e}")

    synth_budget = None
    if llm is not None:
        try:
            from .prompt_budget import budget_for_client
            synth_budget = budget_for_client(llm, 5000)
        except Exception:
            synth_budget = None
    synth_win = getattr(synth_budget, "window_tokens", None) if synth_budget is not None else None

    grounding = load_grounding(
        project_id, idx_dir=idx_dir, project_name=project_name,
        project_root=project_root,
        window_tokens=synth_win,
    )
    report.grounding_summary = {
        "audit_findings": len(grounding.audit_findings),
        "spaghetti_hotspots": len(grounding.spaghetti_hotspots),
        "antibody_patterns": len(grounding.antibody_patterns),
        "rationale_clusters": len(grounding.rationale_clusters),
        "top_md_docs": len(grounding.top_md_docs),
        "atlas_segments": len(grounding.segments),
    }

    system, user = build_synthesis_prompt(grounding)

    if dry_run:
        logger.info(
            "[Synth/dry-run] %d-char prompt; would call LLM with grounding: %s",
            len(system) + len(user), report.grounding_summary,
        )
        report.elapsed_seconds = time.time() - t0
        return report

    num_predict = 5000
    num_ctx = None
    if synth_budget is not None and (synth_budget.window_tokens or 0) >= 250_000:
        from prep.core.context_config import PipelineTask, compute_optimal_settings
        prompt_tokens = max(1, int((len(system) + len(user)) / max(1.0, synth_budget.chars_per_token)))
        opt_pred, num_ctx, _ = compute_optimal_settings(
            task=PipelineTask.GROUP_REASONING,
            prompt_tokens=prompt_tokens,
            model=getattr(llm, "model", ""),
            think=False,
            endpoint_id=getattr(llm, "endpoint_id", None),
            provider=getattr(llm, "provider", ""),
            endpoint_url=str(getattr(llm, "endpoint_url", "") or ""),
        )
        num_predict = max(5000, opt_pred, getattr(synth_budget, "output_reserve", 5000))

    try:
        gen_kw: dict[str, Any] = {
            "prompt": user,
            "system": system,
            "json_mode": True,
            "temperature": 0.1,
            "num_predict": num_predict,
            "think": False,
        }
        if num_ctx is not None:
            gen_kw["num_ctx"] = num_ctx
        text, _tokens = llm.generate(**gen_kw)
    except Exception as e:
        from prep.core.llm_client import LLMRequestAborted
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
        from prep.services.pipeline.holds import HoldPausedError
        if isinstance(e, (HoldPausedError, PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
            raise
        logger.warning("synthesis LLM call failed: %s", e, exc_info=True)
        report.parse_failure = True
        report.elapsed_seconds = time.time() - t0
        _emit_failure_event(idx_dir, project_id, report, reason=f"llm_call_failed: {e}")
        return report

    parsed = parse_synthesis_response(text or "")
    if not parsed:
        report.parse_failure = True
        report.elapsed_seconds = time.time() - t0
        _emit_failure_event(idx_dir, project_id, report, reason="parse_failed_or_empty")
        return report

    # Cap defensively + sort by tier descending so the most important
    # concepts win if the cap fires.
    parsed.sort(key=lambda c: TIER_TO_CONFIDENCE.get(c.tier, 0), reverse=True)
    if len(parsed) > MAX_SYNTHESIZED_CONCEPTS:
        logger.warning(
            "synthesis emitted %d concepts; capping to %d (highest tier first)",
            len(parsed), MAX_SYNTHESIZED_CONCEPTS,
        )
        parsed = parsed[:MAX_SYNTHESIZED_CONCEPTS]

    report.concepts = parsed
    report.total_emitted = len(parsed)

    # Persist with kind='concept'
    try:
        from prep.services.concept_store import concept_store
        save_dicts = [c.to_save_dict() for c in parsed]
        saved, skipped = concept_store.save_many(project_id, save_dicts)
        report.saved = saved
        report.skipped = skipped
    except Exception as e:
        logger.warning("synthesis save_many failed: %s", e, exc_info=True)

    # Telemetry
    try:
        from prep.services.pipeline_telemetry import record_event
        tier_dist: dict[str, int] = {}
        for c in parsed:
            tier_dist[c.tier] = tier_dist.get(c.tier, 0) + 1
        record_event(
            idx_dir,
            "concept_synthesis_complete",
            {
                "total_emitted": report.total_emitted,
                "saved": report.saved,
                "skipped": report.skipped,
                "grounding": report.grounding_summary,
                "tier_distribution": tier_dist,
                "elapsed_seconds": round(time.time() - t0, 2),
            },
            stage="concepts", project_id=project_id,
        )
    except Exception:
        pass

    report.elapsed_seconds = time.time() - t0
    logger.info(
        "[Synth] project=%s emitted=%d saved=%d (tiers: %s) in %.1fs",
        project_id, report.total_emitted, report.saved,
        sorted(set(c.tier for c in parsed)),
        report.elapsed_seconds,
    )

    # Write manifest so the next run can skip if rationale is unchanged.
    if idx_dir is not None and report.saved > 0:
        _write_synth_manifest(idx_dir, {
            "rationale_count": rationale_count,
            "rationale_max_updated_at": rationale_max_ts,
            "synth_completed_at": time.time(),
            "saved": report.saved,
            "total_emitted": report.total_emitted,
        })

    return report
