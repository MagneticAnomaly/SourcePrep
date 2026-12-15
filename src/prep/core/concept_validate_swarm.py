"""Phase 125c T3b — the Validate swarm runner.

Takes the deduped candidate-concept list from Generate (or a fresh
load from concept_store) and runs one Validate worker per concept in
parallel, each fact-checking the candidate against the grounding rows
whose anchors overlap with the candidate's anchors.

Output: per-candidate (final_tier, final_status) via the
``reconcile_tier`` rule from T3a. Concepts are saved via
``concept_store.save_many`` with the reconciled status, so:

    T3 / T2 → status='active'        (auto-accept)
    T1      → status='triage_pending' (queue for human review)
    REJECT  → status='archived'        (hallucination / unsupported)

REJECT and the Validate-wins-on-downgrade rule together replace 125b's
synthesizer-self-tier-mapping behavior with an actual quality check.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FuturesTimeoutError
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

from .concept_synthesizer import (
    FileCentrality,
    Grounding,
    SynthesizedConcept,
    TIER_TO_CONFIDENCE,
    clean_anchor_path,
    extract_meaningful_code_slice,
    is_archived_or_fixture_anchor,
    is_doc_anchor_path,
    order_code_anchors_first,
)
from .concept_validate_prompt import (
    VALIDATE_SYSTEM_PROMPT,
    ValidationVerdict,
    build_validate_prompt,
    parse_verdict_response,
    reconcile_tier,
)
from .docs_grounding import DocsGrounding

logger = logging.getLogger(__name__)


DEFAULT_PER_WORKER_TIMEOUT_S = 180.0
DEFAULT_TOTAL_TIMEOUT_S = 900.0
DEFAULT_MAX_PARALLEL_WORKERS = 5


@dataclass
class ValidateSwarmReport:
    """Aggregate output of one Validate swarm run."""
    project_id: str = ""
    input_count: int = 0
    verdict_distribution: dict[str, int] = field(default_factory=dict)
    activated: int = 0
    triaged: int = 0
    archived: int = 0
    parse_failures: int = 0
    failed_workers: int = 0
    saved: int = 0
    effective_max_workers: int = 0
    # Candidates no worker reached: the swarm gave up at
    # ``total_timeout_s``, or the call was aborted (pipeline cancelled or
    # held). They have no verdict, so they are neither promoted nor
    # archived: nothing is saved for them, and the caller makes the next
    # run generate and validate again.
    unvalidated: int = 0
    aborted_workers: int = 0
    timed_out: bool = False
    elapsed_seconds: float = 0.0
    validated_items: list[dict] = field(default_factory=list)


_IDENTIFIER_RE = re.compile(
    r"`([A-Za-z_][A-Za-z0-9_./:-]{2,50})`"
    r"|\b([A-Z][a-z0-9]+(?:[A-Z][A-Za-z0-9]+)+)\b"
    r"|\b([a-z][A-Za-z0-9]+(?:[A-Z][A-Za-z0-9]+)+)\b"
    r"|\b([a-z_][a-z0-9_]{3,40})\b"
    r"|\b(SIGINT|SIGTERM|dlopen|dlsym|CoreAudio|CoreBluetooth|CoreMIDI|IOKit|DDC)\b"
)
_GENERIC_IDENT_STOP = frozenset({
    "this", "that", "with", "from", "into", "when", "where", "which",
    "their", "there", "these", "those", "because", "rather", "than",
    "only", "must", "never", "always", "should", "would", "could",
    "code", "file", "files", "module", "modules", "system", "project",
    "concept", "claim", "refuted", "grep", "search", "verify", "check",
    "confirm", "exists", "absent", "present", "pattern", "architecture",
    "constraint", "decision", "tradeoff", "technical", "security",
    "true", "false", "none", "null", "string", "array", "object",
    "function", "method", "class", "struct", "protocol", "implementation",
})
_RAW_GREP_PREFIX_RE = re.compile(
    r"^\s*(?:run\s+)?`?(?:rg|grep)\b[^—\n]*(?:—|--|\.\s+(?:if|any|confirm|verify))",
    re.IGNORECASE,
)


def _extract_candidate_identifiers(cand: SynthesizedConcept) -> list[str]:
    """Extract code identifiers and domain symbols mentioned in a candidate."""
    blob = " ".join([
        cand.title or "",
        cand.refined_content or cand.content or "",
        cand.falsification or "",
        cand.counter_evidence or "",
    ])
    found: list[str] = []
    for m in _IDENTIFIER_RE.finditer(blob):
        tok = next((g for g in m.groups() if g), "")
        tok = tok.strip("`()[]{}:.,")
        if "/" in tok or tok.endswith((".py", ".swift", ".ts", ".tsx", ".js", ".md")):
            continue
        if len(tok) < 3 or tok.lower() in _GENERIC_IDENT_STOP:
            continue
        if tok not in found:
            found.append(tok)
        if len(found) >= 14:
            break
    return found


def _verify_candidate_against_source(
    cand: SynthesizedConcept,
    project_root: Path,
    identifiers: list[str],
    centrality_map: Optional[dict[str, FileCentrality]] = None,
) -> str:
    """Deterministically verify anchor existence and identifier presence on disk."""
    lines: list[str] = []
    existing_files: list[tuple[str, Path]] = []
    missing_anchors: list[str] = []
    for raw_anc in cand.anchors:
        anc = clean_anchor_path(raw_anc)
        if not anc:
            continue
        fp = project_root / anc
        if fp.exists():
            if fp.is_file():
                existing_files.append((anc, fp))
            elif fp.is_dir():
                lines.append(f"- anchor `{anc}`: directory exists")
        else:
            missing_anchors.append(anc)

    if missing_anchors:
        lines.append(f"- MISSING anchors on disk: {', '.join(missing_anchors)}")
    if existing_files:
        lines.append(
            "- verified anchors on disk: "
            + ", ".join(rel for rel, _ in existing_files[:6])
        )

    for rel, fp in existing_files[:6]:
        if is_doc_anchor_path(rel):
            continue
        try:
            txt = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        hit_summaries: list[str] = []
        zero_terms: list[str] = []
        for ident in identifiers[:10]:
            cnt = txt.count(ident)
            if cnt == 0:
                cnt_ci = txt.lower().count(ident.lower())
                if cnt_ci > 0:
                    hit_summaries.append(f"{ident}~{cnt_ci}")
                else:
                    zero_terms.append(ident)
            else:
                hit_summaries.append(f"{ident}={cnt}")
        detail = f"matches({', '.join(hit_summaries[:6])})" if hit_summaries else "matches(none)"
        if zero_terms:
            detail += f"; absent({', '.join(zero_terms[:4])})"
        cent_note = ""
        if centrality_map:
            fc = centrality_map.get(rel, FileCentrality())
            if fc.is_isolated_leaf:
                cent_note = " [ISOLATED LEAF: in_degree=0, out_degree=0]"
            elif fc.importing_subsystems >= 3 or fc.in_degree >= 5:
                cent_note = (
                    f" [CORE HUB: imported across {fc.importing_subsystems} subsystems, "
                    f"in_degree={fc.in_degree}, out_degree={fc.out_degree}]"
                )
            else:
                cent_note = (
                    f" [graph: importing_subsystems={fc.importing_subsystems}, "
                    f"in_degree={fc.in_degree}, out_degree={fc.out_degree}]"
                )
        lines.append(f"- `{rel}` ({len(txt.splitlines())} lines){cent_note}: {detail}")

    return "\n".join(lines)


def _verify_candidate_graph_edges(
    cand: SynthesizedConcept,
    parser_edges: dict,
    inferred_edges: dict,
) -> str:
    """Verify physical graph edges among a candidate's code anchors via Reflexion."""
    if not parser_edges and not inferred_edges:
        return ""
    code_anchors: list[str] = []
    for raw_anc in order_code_anchors_first(cand.anchors):
        anc = clean_anchor_path(raw_anc)
        if anc and not is_doc_anchor_path(anc) and anc not in code_anchors:
            code_anchors.append(anc)
    if len(code_anchors) < 2:
        return ""

    verified_hits: list[str] = []
    inferred_hits: list[str] = []
    for i, src in enumerate(code_anchors):
        for j, tgt in enumerate(code_anchors):
            if i == j:
                continue
            pk = parser_edges.get((src, tgt))
            if pk:
                verified_hits.append(f"{src} -> {tgt} ({', '.join(sorted(pk))})")
                continue
            ik = inferred_edges.get((src, tgt))
            if ik:
                inferred_hits.append(f"{src} -> {tgt} ({', '.join(sorted(ik))})")

    lines: list[str] = []
    if verified_hits:
        lines.append("- verified parser edges between anchors: " + "; ".join(verified_hits[:6]))
    if inferred_hits:
        lines.append("- inferred graph edges between anchors: " + "; ".join(inferred_hits[:6]))
    if not verified_hits and not inferred_hits:
        lines.append("- graph note: no direct parser/inferred edges between listed code anchors")
    return "\n".join(lines)


_BOILERPLATE_ANCHOR_NAMES = frozenset({
    "code_signing.md", "sparkle_setup.md", "appcast.xml", "appcast-template.xml",
    "changelog.md", "contributing.md", "license", "license.md", "security.md",
})
_PHASE_PATH_RE = re.compile(r"(?:^|/)phase[_-]?\d+", re.IGNORECASE)
_META_DOC_TITLE_RE = re.compile(
    r"(?:^phase\s+\d+\b|verification\s+ledger|numbered\s+document\s+series|"
    r"evidence\s+corpus|document-don't-fix|calibration\s+worksheet)",
    re.IGNORECASE,
)
_APP_CODE_EXTS = (
    ".swift", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".rs", ".go", ".kt", ".kts", ".java", ".c", ".cc", ".cpp", ".h", ".hpp",
    ".cs", ".rb", ".php", ".dart", ".scala", ".zig", ".ex", ".exs", ".lua",
)


def _is_release_ceremony_boilerplate(cand: SynthesizedConcept) -> bool:
    """True when a candidate only anchors to archived/legacy snapshots or has zero
    application code anchors and only restates release/signing setup checklists.
    """
    cleaned = [clean_anchor_path(a) for a in cand.anchors if clean_anchor_path(a)]
    if not cleaned:
        return False
    if all(is_archived_or_fixture_anchor(a) for a in cleaned):
        return True
    if any(a.lower().endswith(_APP_CODE_EXTS) for a in cleaned):
        return False
    basenames = {Path(a).name.lower() for a in cleaned}
    if basenames and basenames.issubset(_BOILERPLATE_ANCHOR_NAMES | {"build-dmg.sh"}):
        return True
    if all(is_doc_anchor_path(a) for a in cleaned):
        if _META_DOC_TITLE_RE.search(cand.title or ""):
            return True
        if (
            cand.category in ("process", "epistemic", "brand")
            and all(_PHASE_PATH_RE.search(a) for a in cleaned)
        ):
            return True
    blob = f"{cand.title} {cand.refined_content or cand.content}".lower()
    if basenames == {"package.swift"} and any(
        kw in blob for kw in ("pinned to exact", "pinned to an exact", "exact version")
    ):
        return True
    return False


_NEGATIVE_BOUNDARY_TITLE_WORDS = (
    "no ", "not ", "never", "without", "rather than", "instead of",
    "isolated", "separate", "projection", "stateless", "avoid", "forbid",
    "exclude", "omit", "drop", "reject",
)
_PURE_ABSENCE_VERB_RE = re.compile(
    r"(?:\b(?:contains?|declares?|defines?|implements?|exposes?|has|have)\s+no\b"
    r"|\bwithout\s+any\s+[A-Za-z0-9_-]+\s+(?:field|mechanism|guard|check|classification|tier|allowlist|entry)\b"
    r"|\bno\s+source-code\s+artifact\b)",
    re.IGNORECASE,
)
_BYPASS_SECOND_CLAUSE_RE = re.compile(
    r"(?:\bwithout\s+(?:invoking|calling|routing|going\s+through)\b"
    r"|\bbypass(?:es|ing)?\b"
    r"|\bcalls?\s+\S+\s+.*\bdirectly\b"
    r"|\bexists?\s+only\s+as\s+prose\b"
    r"|\bonly\s+documented\b)",
    re.IGNORECASE,
)


def _falsification_refutes_positive_claim(
    cand: SynthesizedConcept,
    verdict: Optional[ValidationVerdict],
) -> bool:
    """True when a candidate makes a positive code-mechanism claim in its title,
    yet Validate's own falsification sentence asserts that the anchor files
    lack that mechanism (or bypass it directly).
    """
    if verdict is None or verdict.verdict not in ("T2", "T3"):
        return False
    fals = (verdict.falsification or "").strip()
    if not fals:
        return False
    if re.search(r"\bno\s+source-code\s+artifact\b|\bexists?\s+only\s+as\s+prose\b", fals, re.IGNORECASE):
        cleaned_ancs = [clean_anchor_path(a) for a in cand.anchors if clean_anchor_path(a)]
        if any(not is_doc_anchor_path(a) for a in cleaned_ancs) or cand.tier == "T3":
            return True
    title_l = (cand.title or "").lower()
    if any(w in title_l for w in _NEGATIVE_BOUNDARY_TITLE_WORDS):
        return False
    clauses = [c.strip() for c in fals.split(";") if c.strip()]
    first_clause = clauses[0]
    if not _PURE_ABSENCE_VERB_RE.search(first_clause):
        return False
    if len(clauses) > 1:
        rest = "; ".join(clauses[1:])
        return bool(_BYPASS_SECOND_CLAUSE_RE.search(rest))
    # Single clause: if it also affirms a positive mechanism verb, keep it.
    if re.search(
        r"\band\s+(?:references?|uses?|calls?|dispatches?|routes?|returns?|blocks?|stores?)\b",
        first_clause,
        re.IGNORECASE,
    ):
        return False
    return True


def _is_isolated_leaf_trivia(
    cand: SynthesizedConcept,
    grounding: Grounding,
) -> bool:
    """True on large indexed repos when every code anchor of a candidate is a
    zero-fan-in, zero-fan-out isolated leaf file (e.g. 404 routes or deploy shims).
    """
    cmap = getattr(grounding, "file_centrality", None) or {}
    if len(cmap) < 60:
        return False
    cleaned = [clean_anchor_path(a) for a in cand.anchors if clean_anchor_path(a)]
    code_anchors = [a for a in cleaned if not is_doc_anchor_path(a)]
    if not code_anchors:
        return False
    return all(cmap.get(a, FileCentrality()).is_isolated_leaf for a in code_anchors)


def _clean_assertion_text(raw: str) -> str:
    """Strip raw hypothetical shell-command wrappers if the LLM still emits them,
    while preserving concise declarative assertions untouched.
    """
    s = (raw or "").strip().strip("_")
    if not s:
        return ""
    if _RAW_GREP_PREFIX_RE.match(s) or s.lower().startswith(("grep ", "run `grep", "run grep", "rg ")):
        # If there is a clause after 'confirm'/'verify' describing the invariant, rescue it;
        # otherwise drop the raw shell script so MCP doesn't print unexecuted grep commands.
        m = re.search(r"\b(?:confirm|verify)\s+(?:that\s+)?(.+?)(?:\.|$)", s, re.IGNORECASE)
        if m:
            rescued = m.group(1).strip()
            if rescued and not rescued.lower().startswith("whether "):
                return rescued[0].upper() + rescued[1:] + "."
        return ""
    if any(phrase in s.lower() for phrase in (
        "without grounding",
        "since grounding is empty",
        "not in grounding, so this falsification",
    )):
        return ""
    return s[:300]


def validate_concepts_swarm(
    project_id: str,
    candidates: list[SynthesizedConcept],
    *,
    llm: Any,
    grounding: Grounding,
    docs: DocsGrounding,
    idx_dir: Optional[Path] = None,
    project_root: Optional[Path] = None,
    replace_existing: bool = False,
    save: bool = True,
    per_worker_timeout_s: float = DEFAULT_PER_WORKER_TIMEOUT_S,
    total_timeout_s: float = DEFAULT_TOTAL_TIMEOUT_S,
    max_workers: int = DEFAULT_MAX_PARALLEL_WORKERS,
    dry_run: bool = False,
) -> ValidateSwarmReport:
    """Run the Validate swarm over Generate's candidates and persist verdicts."""
    t0 = time.time()
    report = ValidateSwarmReport(project_id=project_id, input_count=len(candidates))

    if not candidates:
        report.elapsed_seconds = time.time() - t0
        return report

    # Merge grounding.rationale_clusters with full store rationale rows (if
    # concept_store is initialized and returns real rows) so Validate never
    # starves on anchors outside the top-N Generate sample.
    from .prompt_budget import budget_for_client
    val_budget = budget_for_client(llm, 2048) if llm is not None else None
    val_win = (getattr(val_budget, "window_tokens", None) or 0) if val_budget is not None else 0
    rationale_clip = 1600 if val_win >= 1_000_000 else (800 if val_win >= 250_000 else 400)

    all_rationale: list[dict] = list(grounding.rationale_clusters)
    if project_root is not None:
        try:
            from prep.services.concept_store import concept_store as _cs
            full_rows = _cs.list_concepts(
                project_id, kind="module_rationale", include_archived=False,
            )
            if isinstance(full_rows, list) and full_rows:
                seen_titles = {r.get("title") for r in all_rationale}
                for row in full_rows:
                    if getattr(row, "title", None) not in seen_titles:
                        all_rationale.append({
                            "title": row.title[:90],
                            "category": row.category,
                            "anchors": [clean_anchor_path(str(a)) for a in (row.anchors or [])],
                            "content": (row.content or "")[:rationale_clip],
                        })
        except Exception:
            pass

    # Build per-candidate grounding + deterministic code verification tuples.
    parser_edges: dict = {}
    inferred_edges: dict = {}
    if idx_dir is not None:
        try:
            from prep.core.archeology.reflexion_verifier import index_edges
            from prep.core.trace.loaders import load_all_build_edges
            raw_edges = load_all_build_edges(idx_dir)
            parser_edges = index_edges(raw_edges, inferred=False)
            inferred_edges = index_edges(raw_edges, inferred=True)
        except Exception:
            parser_edges = {}
            inferred_edges = {}

    if val_win >= 1_000_000:
        max_anc_files, slice_lines, slice_chars, doc_chars = 25, 2000, 40_000, 25_000
    elif val_win >= 250_000:
        max_anc_files, slice_lines, slice_chars, doc_chars = 12, 300, 12_000, 8_000
    else:
        max_anc_files, slice_lines, slice_chars, doc_chars = 5, 50, 2_000, 1_200
    evidence_char_budget = max(
        16_000,
        int(((getattr(val_budget, "input_budget_chars", None) or 64_000)) * 0.70),
    )

    pre_built: list[tuple[SynthesizedConcept, list[dict], list[dict], list[dict], list[dict], str]] = []
    for cand in candidates:
        cand_anchors = {clean_anchor_path(a) for a in cand.anchors if clean_anchor_path(a)}
        related_rationale = [
            r for r in all_rationale
            if cand_anchors.intersection({
                clean_anchor_path(str(a)) for a in (r.get("anchors") or [])
            })
        ][:12]
        related_docs = [
            {"path": d.path, "excerpt": d.excerpt}
            for d in docs.docs
            if clean_anchor_path(d.path) in cand_anchors
        ]
        related_audit = [
            f for f in grounding.audit_findings
            if cand_anchors.intersection({
                clean_anchor_path(str(a)) for a in (f.get("file_paths") or [])
            })
        ]

        related_sources: list[dict] = []
        verification_summary = ""
        evidence_used = 0

        if project_root is not None and project_root.is_dir():
            idents = _extract_candidate_identifiers(cand)
            verification_summary = _verify_candidate_against_source(
                cand, project_root, idents,
                centrality_map=getattr(grounding, "file_centrality", None),
            )
            indexed_doc_paths = {clean_anchor_path(d.path) for d in docs.docs}
            for raw_anc in order_code_anchors_first(cand.anchors):
                fp = project_root / raw_anc
                if not fp.is_file():
                    continue
                if is_doc_anchor_path(raw_anc):
                    if raw_anc not in indexed_doc_paths:
                        try:
                            doc_txt = fp.read_text(encoding="utf-8", errors="replace")[:doc_chars]
                            if evidence_used + len(doc_txt) <= evidence_char_budget or not related_docs:
                                related_docs.append({"path": raw_anc, "excerpt": doc_txt})
                                evidence_used += len(doc_txt)
                        except OSError:
                            pass
                else:
                    code_slice = extract_meaningful_code_slice(
                        fp, max_lines=slice_lines, max_chars=slice_chars, focus_terms=idents,
                    )
                    if code_slice and (evidence_used + len(code_slice) <= evidence_char_budget or not related_sources):
                        related_sources.append({"path": raw_anc, "excerpt": code_slice})
                        evidence_used += len(code_slice)
                if len(related_sources) >= max_anc_files:
                    break

        graph_notes = _verify_candidate_graph_edges(cand, parser_edges, inferred_edges)
        if graph_notes:
            verification_summary = (
                f"{verification_summary}\n{graph_notes}"
                if verification_summary
                else graph_notes
            )

        pre_built.append((
            cand, related_rationale, related_docs, related_audit,
            related_sources, verification_summary,
        ))

    if dry_run:
        for cand, rr, rd, ra, rs, _sv in pre_built:
            logger.info(
                "[ValSwarm/dry-run] candidate=%r related_sources=%d "
                "related_rationale=%d related_docs=%d related_audit=%d",
                cand.title[:60], len(rs), len(rr), len(rd), len(ra),
            )
        report.elapsed_seconds = time.time() - t0
        return report

    # Fan out — one worker per candidate. ``max_workers`` bounds threads,
    # not provider concurrency: the scheduler's per-request gate decides
    # how many calls are in flight.
    from .llm_client import LLMRequestAborted

    verdicts: dict[int, Optional[ValidationVerdict]] = {}
    unreached: set[int] = set()
    pool_size = min(max_workers, len(pre_built))
    report.effective_max_workers = pool_size
    gave_up = threading.Event()
    abort_fn = getattr(llm, "_abort_requested", None)
    if callable(abort_fn) and abort_fn() is True:
        report.unvalidated = len(pre_built)
        report.aborted_workers = len(pre_built)
        report.elapsed_seconds = time.time() - t0
        return report

    from .prefix_gate import PrefixCacheGate, make_cache_key
    shared_prefix = ""
    if pool_size > 1 and val_win >= 250_000:
        sp_parts: list[str] = ["SHARED PROJECT ARCHITECTURE (cache prefix across Validate workers)", "-" * 60]
        if getattr(grounding, "atlas_summary", ""):
            sp_parts.append(f"Atlas summary:\n{grounding.atlas_summary[:16_000]}")
        if getattr(grounding, "module_summaries", None):
            sp_parts.append("Modules:")
            for ms in (grounding.module_summaries or [])[:80]:
                sp_parts.append(f"- {ms.get('name', '?')}: {(ms.get('summary') or '')[:300]}")
        if getattr(grounding, "top_hub_files", None):
            hub_str = ", ".join(h.get("path", "") for h in (grounding.top_hub_files or [])[:50] if h.get("path"))
            if hub_str:
                sp_parts.append(f"Top hub files: {hub_str}")
        if len(sp_parts) > 2:
            shared_prefix = "\n".join(sp_parts)

    val_cache_key = make_cache_key("concept_val", project_id, VALIDATE_SYSTEM_PROMPT + "\n" + shared_prefix)
    prefix_gate = (
        PrefixCacheGate(
            enabled=(pool_size > 1 and len(shared_prefix) >= 8_000),
            abort_check=abort_fn if callable(abort_fn) else None,
        )
        if shared_prefix
        else None
    )

    pool = ThreadPoolExecutor(max_workers=pool_size)
    try:
        future_to_idx = {
            pool.submit(
                _validate_one,
                llm=llm, candidate=cand,
                related_rationale=rr,
                related_doc_excerpts=rd,
                related_audit_findings=ra,
                related_source_excerpts=rs,
                source_verification=sv,
                timeout_s=per_worker_timeout_s,
                gave_up=gave_up,
                cache_key=val_cache_key,
                shared_prefix=shared_prefix,
                prefix_gate=prefix_gate,
                max_source_chars=slice_chars,
                max_doc_chars=doc_chars,
            ): i
            for i, (cand, rr, rd, ra, rs, sv) in enumerate(pre_built)
        }
        try:
            for fut in as_completed(future_to_idx, timeout=total_timeout_s):
                i = future_to_idx[fut]
                try:
                    verdicts[i] = fut.result()
                except LLMRequestAborted:
                    unreached.add(i)
                    report.aborted_workers += 1
                    if callable(abort_fn) and abort_fn():
                        gave_up.set()
                except Exception as e:
                    from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                    from prep.services.pipeline.holds import HoldPausedError
                    if isinstance(e, (HoldPausedError, PipelinePausedError, PipelineCancelledError)):
                        gave_up.set()
                        raise
                    logger.warning(
                        "[ValSwarm] worker %d failed: %s",
                        i, e,
                    )
                    verdicts[i] = None
                    report.failed_workers += 1
        except FuturesTimeoutError:
            # Keep the verdicts that came back. Leaving a ``with`` block
            # here used to wait for every queued worker and then raise:
            # each call was paid for, every verdict thrown away, and since
            # Generate hands its candidates over unsaved, all of them lost.
            report.timed_out = True
            gave_up.set()
            unreached.update(
                i for f, i in future_to_idx.items() if not f.done()
            )
            logger.warning(
                "[ValSwarm] gave up after %.0fs with %d of %d candidates "
                "unvalidated",
                total_timeout_s, len(unreached), len(pre_built),
            )
    finally:
        pool.shutdown(wait=not (report.timed_out or report.aborted_workers > 0), cancel_futures=True)
    report.unvalidated = len(unreached)

    # Reconcile + assemble save_dicts.
    save_dicts: list[dict] = []
    for i, (cand, _rr, _rd, _ra, _rs, _sv) in enumerate(pre_built):
        if i in unreached:
            continue
        v = verdicts.get(i)
        if _is_release_ceremony_boilerplate(cand) or _is_isolated_leaf_trivia(cand, grounding):
            final_tier, final_status = "REJECT", "archived"
            verdict_label = "REJECT"
        elif v is None:
            # Validation failed for this candidate. Default conservative:
            # archive — better to drop than auto-promote unverified output.
            report.parse_failures += 1
            final_tier, final_status = "REJECT", "archived"
            verdict_label = "PARSE_FAILED"
        elif v.altitude == "leaf_detail":
            final_tier, final_status = "REJECT", "archived"
            verdict_label = "REJECT"
        else:
            effective_verdict = v.verdict
            if _falsification_refutes_positive_claim(cand, v):
                effective_verdict = "T1"
            final_tier, final_status = reconcile_tier(cand.tier, effective_verdict)
            verdict_label = effective_verdict
        report.verdict_distribution[verdict_label] = (
            report.verdict_distribution.get(verdict_label, 0) + 1
        )
        if final_status == "active":
            report.activated += 1
        elif final_status == "triage_pending":
            report.triaged += 1
        elif final_status == "archived":
            report.archived += 1
        save_dicts.append(_to_save_dict(cand, final_tier, final_status, v))

    report.validated_items = list(save_dicts)

    # Persist via the existing concept_store.save_many path unless chaining into curator.
    if save and save_dicts:
        try:
            from prep.services.concept_store import concept_store
            if replace_existing and hasattr(concept_store, "clear_generated"):
                concept_store.clear_generated(project_id, kind="concept")
            saved, _skipped = concept_store.save_many(project_id, save_dicts)
            report.saved = saved
        except Exception as e:
            logger.warning("[ValSwarm] save_many failed: %s", e, exc_info=True)

    # Telemetry.
    try:
        from prep.services.pipeline_telemetry import record_event
        record_event(
            idx_dir,
            "validate_swarm_complete",
            {
                "input_count": report.input_count,
                "effective_max_workers": report.effective_max_workers,
                "verdict_distribution": dict(report.verdict_distribution),
                "activated": report.activated,
                "triaged": report.triaged,
                "archived": report.archived,
                "parse_failures": report.parse_failures,
                "failed_workers": report.failed_workers,
                "unvalidated": report.unvalidated,
                "timed_out": report.timed_out,
                "elapsed_seconds": time.time() - t0,
            },
            stage="concepts", project_id=project_id,
        )
    except Exception:
        logger.debug("[ValSwarm] telemetry record failed", exc_info=True)

    report.elapsed_seconds = time.time() - t0
    return report


def _validate_one(
    *,
    llm: Any,
    candidate: SynthesizedConcept,
    related_rationale: Iterable[dict],
    related_doc_excerpts: Iterable[dict],
    related_audit_findings: Iterable[dict],
    related_source_excerpts: Iterable[dict] = (),
    source_verification: str = "",
    timeout_s: float,  # noqa: ARG001 — caller-side timeout via as_completed
    gave_up: threading.Event | None = None,
    cache_key: Optional[str] = None,
    shared_prefix: str = "",
    prefix_gate: Optional[Any] = None,
    max_source_chars: Optional[int] = None,
    max_doc_chars: Optional[int] = None,
) -> Optional[ValidationVerdict]:
    """One LLM call → one ValidationVerdict (or None on parse failure).

    ``gave_up`` is set when the swarm stops waiting for stragglers. A
    worker that has not sent its request by then does not send it.
    """
    from .llm_client import LLMRequestAborted, thread_abort_scope
    from .prefix_gate import call_llm_with_cache

    if gave_up is not None and gave_up.is_set():
        raise LLMRequestAborted("validate swarm gave up before this worker started")
    abort_fn = getattr(llm, "_abort_requested", None)
    if callable(abort_fn) and abort_fn() is True:
        raise LLMRequestAborted("validate swarm aborted before this worker started")
    system, user = build_validate_prompt(
        candidate=candidate,
        related_rationale=related_rationale,
        related_doc_excerpts=related_doc_excerpts,
        related_audit_findings=related_audit_findings,
        related_source_excerpts=related_source_excerpts,
        source_verification=source_verification,
        shared_prefix=shared_prefix,
        max_source_chars=max_source_chars,
        max_doc_chars=max_doc_chars,
    )
    from .prompt_budget import budget_for_client
    val_out_reserve = max(1500, budget_for_client(llm, 2048).output_reserve)
    is_leader = prefix_gate.claim_leader() if prefix_gate is not None else False
    if prefix_gate is not None and not is_leader:
        prefix_gate.wait_for_warm()
    try:
        with thread_abort_scope(llm, gave_up.is_set if gave_up is not None else bool):
            text, _tokens = call_llm_with_cache(
                llm,
                prompt=user,
                system=system,
                json_mode=True,
                temperature=0.1,
                num_predict=val_out_reserve,
                think=False,
                prompt_cache_key=cache_key,
                on_first_chunk=prefix_gate.mark_warm if (prefix_gate is not None and is_leader) else None,
            )
    finally:
        if prefix_gate is not None and is_leader:
            prefix_gate.mark_warm()
    return parse_verdict_response(text or "")


def _to_save_dict(
    candidate: SynthesizedConcept,
    final_tier: str,
    final_status: str,
    verdict: Optional[ValidationVerdict],
) -> dict:
    """Build the dict shape concept_store.save_many expects."""
    if final_tier == "REJECT":
        confidence = 0.0
    else:
        confidence = TIER_TO_CONFIDENCE.get(final_tier, 0.0)
    falsification = (verdict.falsification if verdict else "") or candidate.falsification
    content = candidate.refined_content or candidate.content
    altitude = verdict.altitude if verdict else "leaf_detail"
    return {
        "title": candidate.title[:200],
        "content": content[:4000],
        "category": candidate.category,
        "status": final_status,
        "confidence": confidence,
        "anchors": list(order_code_anchors_first(candidate.anchors)),
        "kind": "concept",
        "assertion": _clean_assertion_text(falsification),
        "altitude": altitude,
    }
