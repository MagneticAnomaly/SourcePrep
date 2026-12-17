"""
Epistemic Enrichment Engine for Prep (Pass 2).

Uses a 14b model to deeply enrich each trace node with contextual
understanding: domain tags, architecture layer, subsystem, design
patterns, cross-references, tech debt signals, and epistemic confidence.

Processes nodes in reverse-topological order (leaf files first) so
that each node's neighbors already have enriched summaries when it's
processed. Inspired by RepoAgent's bottom-up documentation strategy.

See docs/Phase22_trace-epistomology/PATH_FORWARD.md Sprint 4.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait
from datetime import datetime, timezone
from pathlib import Path
from prep.core.context_config import PipelineTask, compute_optimal_settings
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .augmenter import AugmentationEntry
from .batch_prompts import (
    CODE_RELATIONSHIP_CHOICES,
    CODE_RELATIONSHIP_GUIDANCE,
    DOC_RELATIONSHIP_CHOICES,
    DOC_RELATIONSHIP_GUIDANCE,
)
from .llm_client import LLMClient, LLMRequestAborted, _get_llm_concurrency, _parse_confidence, _parse_json_response
from .epistemic_score import EpistemicEntry, EpistemicScore, compute_epistemic_score
from prep.core.llm_client import TASK_MAX_CHARS, batched_max_chars
from prep.services.pipeline.holds import HoldAwareMixin, HoldPausedError
from prep.services.pipeline.workers.base import Worker

logger = logging.getLogger(__name__)

# ── Valid values ─────────────────────────────────────────────────────

VALID_ARCHITECTURE_LAYERS = frozenset({
    "presentation", "business_logic", "data", "infrastructure",
    "configuration", "testing", "documentation", "build", "unknown",
})

VALID_DOMAIN_TAGS = None  # free-form, validated by LLM

# A single-file answer with none of these is not an enrichment answer.
_ANSWER_FIELDS = frozenset({
    "extended_summary", "domain_tags", "architecture_layer", "subsystem",
    "design_patterns", "cross_references", "tech_debt", "staleness_risk",
})



# Output tokens a batched request reserves for each document. The document entries
# deepseek-v4-pro wrote for Labor Ethics average 713 tokens and the SubQ model's 620 to
# 700; at 600 a file both baselines' answers for 17 documents stopped at the limit.
DOC_ENTRY_OUTPUT_TOKENS = 1_200


# A batched answer with rows for at least this many files, fewer than a quarter of them
# with a cross reference, left the field out of the whole answer. The files are asked for
# once more. In the frozen SubQ run (2026-12-16) two answers came back that way, for 32
# code files and for 17 documents: none of their 19 rows that deepening left alone has a
# cross reference. In the ten other captures 1 of 448 such rows lacks one, and a replay
# of the same document request has them on all 17. A smaller answer is left alone, since
# a few files with nothing to point at are not evidence of that.
CROSS_REFERENCE_CHECK_MIN_ROWS = 8
CROSS_REFERENCE_CHECK_MIN_SHARE = 0.25


def _ends_inside_an_entry(text: str) -> bool:
    """True when a batched answer stops part way through one of its entries.

    The entries are the members of a top-level array, or of the array an outer object
    holds. An answer that stops between two entries, or after its last one, ends outside.
    """
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        return False
    start = min(starts)
    depth = 0
    in_string = False
    escape = False
    for ch in text[start:]:
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
    return in_string or depth > (1 if text[start] == "[" else 2)


def _name_files(items: list[dict[str, Any]], positions: list[int], limit: int = 20) -> str:
    """The paths of ``items`` at ``positions``, the first ``limit`` of them spelled out."""
    names = [str(items[i].get("file_path", "?")) for i in positions]
    if len(names) <= limit:
        return ", ".join(names)
    return ", ".join(names[:limit]) + f" and {len(names) - limit} more"


# ── Prompt templates ─────────────────────────────────────────────────

EPISTEMIC_SYSTEM = """You are an expert software architect performing deep analysis of a codebase.
You produce structured, accurate analysis grounded in the actual code and documentation.
You MUST respond with valid JSON only. No markdown, no explanation outside the JSON."""

EPISTEMIC_CODE_PROMPT = """Perform deep epistemic analysis of this code file.

File: {file_path}
Language: {language}

Pass 1 summary: {pass1_summary}
Pass 1 role: {pass1_role}

Neighbor context (already-enriched files this file connects to):
{neighbor_context}

Source excerpt:
```
{source_excerpt}
```

Respond with this exact JSON format:
{{"extended_summary": "2-4 sentence detailed description of this file's purpose, behavior, and significance in the codebase",
"domain_tags": ["tag1", "tag2"],
"architecture_layer": "business_logic",
"subsystem": "name-of-subsystem",
"design_patterns": ["singleton", "observer"],
"cross_references": [
  {{"target": "path/of/target", "relationship": "<relationship choices>", "context": "why this reference exists"}}
],
"tech_debt": [
  {{"item": "concise issue name", "severity": "low|medium|high", "context": "specific file location or pattern"}}
],
"staleness_risk": "low|medium|high — how likely is this file's understanding to become stale",
"epistemic_confidence": 0.85}}

Where architecture_layer is one of: presentation, business_logic, data, infrastructure, configuration, testing, documentation, build, unknown
domain_tags: 1-4 descriptive tags for the domain this file operates in (e.g. "monetization", "auth", "ui", "data-persistence")
subsystem: the logical subsystem this file belongs to (e.g. "ad-framework", "user-auth", "trace-engine")
design_patterns: any notable patterns used (empty list if none)
cross_references: each entry is an object with target (file path), relationship, context (one short sentence).
  <relationship guidance>
  Targets may be docs OR other source files — both are useful. Empty list if no meaningful refs.
tech_debt: each entry is an object with item (short name), severity, context (specific location).
  Include both explicit markers (TODO/FIXME) AND substantive architectural concerns observed in the source.
  Empty list only when neither exists. Do not invent issues to fill the list.

JSON response:""".replace(
    "<relationship choices>", CODE_RELATIONSHIP_CHOICES
).replace(
    "<relationship guidance>", CODE_RELATIONSHIP_GUIDANCE
)

EPISTEMIC_DOC_PROMPT = """Perform deep epistemic analysis of this documentation file.

File: {file_path}
Sections: {section_names}

Pass 1 summary: {pass1_summary}
Pass 1 doc_type: {pass1_doc_type}
Pass 1 doc_status: {pass1_doc_status}

File references extracted by static analysis: {file_refs}
Link targets: {link_targets}

Neighbor context (enriched files this doc references):
{neighbor_context}

Content excerpt:
```
{content_excerpt}
```

Respond with this exact JSON format:
{{"extended_summary": "2-4 sentence detailed description of what this document covers, its relationship to the codebase, and its current relevance",
"domain_tags": ["tag1", "tag2"],
"architecture_layer": "documentation",
"subsystem": "name-of-subsystem-this-doc-covers",
"doc_type": "design_spec",
"doc_status": "active",
"decision_chains": [
  {{"decision": "one-line decision statement", "rationale": "2-3 sentence justification anchored in this doc", "tradeoffs": "acknowledged cost or alternative considered"}}
],
"cross_references": [
  {{"target": "src/path.py", "relationship": "<relationship choices>", "context": "why this reference exists"}}
],
"tech_debt": [
  {{"item": "concise issue name", "severity": "low|medium|high", "context": "specific text location or pattern"}}
],
"staleness_risk": "low|medium|high",
"epistemic_confidence": 0.85}}

Where doc_type is one of: research, design_spec, plan, guide, reference, changelog, readme, todo, status, analysis, overview
Where doc_status is one of: active, completed, shelved, superseded, draft, stale

doc_status reconciliation: You are given `Pass 1 doc_status` as input. PRESERVE it unless the content
excerpt explicitly contradicts the Pass 1 verdict (e.g., Pass 1 said "active" but the doc is empty,
a stub, or explicitly marked deprecated). If you change `doc_status`, explain why in `extended_summary`.

decision_chains: each entry is an object with decision/rationale/tradeoffs anchored in the doc body.
  Do not invent decisions to fill the list; emit [] when no substantive decisions are documented.
cross_references: each entry is an object with target (file path), relationship, context (one short sentence).
  <relationship guidance>
tech_debt: each entry is an object with item/severity/context. Include both explicit markers and
  substantive issues observed in the doc (broken refs, contradictions, stale content). Do not invent.

JSON response:""".replace(
    "<relationship choices>", DOC_RELATIONSHIP_CHOICES
).replace(
    "<relationship guidance>", DOC_RELATIONSHIP_GUIDANCE
)


# ── Profile-keyed epistemic prompts (T-S2.2) ────────────────────────
#
# prose_docs (reference corpus) and system_config (host config) get
# reference/config-flavored epistemic prompts instead of the project-doc
# EPISTEMIC_DOC_PROMPT. The REFDOC prompt ships dormant in v1 (prose_docs
# enrichment is off in the matrix, T-S1.2) and activates when the matrix
# entry flips. The CONFIG prompt is live immediately (system_config
# enrichment on). code → EPISTEMIC_CODE_PROMPT / EPISTEMIC_DOC_PROMPT.

EPISTEMIC_REFDOC_PROMPT = """Perform deep epistemic analysis of this reference document.

File: {file_path}
Sections: {section_names}

Pass 1 summary: {pass1_summary}
Pass 1 doc_type: {pass1_doc_type}

SEE ALSO / cross-reference targets: {cross_refs}
Commands / topics mentioned: {commands}

Neighbor context (enriched docs this one cross-references):
{neighbor_context}

Content excerpt:
```
{content_excerpt}
```

Respond with this exact JSON format:
{{"extended_summary": "2-4 sentence description of what this reference covers, which commands/topics it documents, and which platform it targets",
"domain_tags": ["storage", "platform:linux", "auth", "package-mgmt"],
"architecture_layer": "documentation",
"subsystem": "topic-area-or-package-family",
"doc_type": "man_page",
"cross_references": [
  {{"target": "see_also_target.1", "relationship": "references", "context": "what this cross-ref points to"}}
],
"staleness_risk": "low|medium|high",
"epistemic_confidence": 0.85}}

Where doc_type is one of: man_page, handbook_chapter, guide, formula, faq, reference
domain_tags: 1-6 tags — include one platform tag (platform:linux / platform:macos /
  platform:bsd / platform:common) and topic tags (storage, network, auth, package-mgmt,
  shell, filesystem, …). Reference docs have no lifecycle status and no decision chains;
  do not emit doc_status or decision_chains.

JSON response:"""


EPISTEMIC_CONFIG_PROMPT = """Perform deep epistemic analysis of this system configuration file.

File: {file_path}
Sections / directive blocks: {section_names}

Pass 1 summary: {pass1_summary}
Pass 1 role: {pass1_role}

Neighbor context (sibling config files this one relates to):
{neighbor_context}

Content excerpt:
```
{content_excerpt}
```

Respond with this exact JSON format:
{{"extended_summary": "2-4 sentence description of what this config controls, which service/daemon it configures, the resources it governs, effective-value notes, and security sensitivity",
"domain_tags": ["auth", "config:network", "config:storage"],
"architecture_layer": "configuration",
"subsystem": "service-or-daemon-name",
"cross_references": [
  {{"target": "sibling/config/path", "relationship": "conflicts|overrides|includes|enables", "context": "how this file interacts with the sibling — directive conflict, drop-in override, include chain"}}
],
"tech_debt": [
  {{"item": "security sensitivity or misconfiguration risk", "severity": "low|medium|high", "context": "the specific directive or value and its blast radius"}}
],
"staleness_risk": "low|medium|high",
"epistemic_confidence": 0.85}}

architecture_layer is "configuration".
domain_tags: 1-6 tags — service family (auth, network, storage, …) plus what the
  config governs (config:network, config:mounts, …). Config files have no doc_type or
  decision_chains; do not emit them. Use tech_debt for security/sensitivity notes
  (insecure defaults, broad permissions, secrets in plaintext) — empty list if none.

JSON response:"""

def topological_sort_files(
    file_nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Sort file nodes in reverse-topological order (leaves first).

    Uses Kahn's algorithm on the dependency graph formed by import/reference
    edges between file nodes. Files with no outbound dependencies (leaf files
    like utilities, configs) are processed first, so their enriched summaries
    are available when dependent files are processed.

    Falls back to original order for nodes in cycles.
    """
    file_ids = {n["id"] for n in file_nodes}
    file_by_id = {n["id"]: n for n in file_nodes}

    # Build adjacency: source depends on target (imports/references target)
    dependents: Dict[str, Set[str]] = defaultdict(set)  # target → set of sources that depend on it
    dependencies: Dict[str, int] = {fid: 0 for fid in file_ids}

    for e in edges:
        src, tgt = e.get("source", ""), e.get("target", "")
        kind = e.get("kind", "")
        if kind in ("imports", "references", "links_to", "inferred"):
            if src in file_ids and tgt in file_ids and src != tgt:
                dependents[tgt].add(src)
                dependencies[src] = dependencies.get(src, 0) + 1

    # Kahn's algorithm: start with nodes that have no dependencies (leaves)
    queue = deque(fid for fid, dep_count in dependencies.items() if dep_count == 0)
    result: List[Dict[str, Any]] = []

    while queue:
        node_id = queue.popleft()
        if node_id in file_by_id:
            result.append(file_by_id[node_id])
        for dependent in dependents.get(node_id, set()):
            dependencies[dependent] -= 1
            if dependencies[dependent] == 0:
                queue.append(dependent)

    # Add any remaining nodes (cycles) at the end
    processed = {n["id"] for n in result}
    for node in file_nodes:
        if node["id"] not in processed:
            result.append(node)

    return result


def topological_sort_into_tiers(
    file_nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> List[List[Dict[str, Any]]]:
    """Sort file nodes into dependency tiers for batched enrichment.

    Returns a list of tiers, where each tier is a list of nodes that can
    be processed in parallel (they only depend on nodes in earlier tiers).

    Tier 0: leaf files (no outbound dependencies)
    Tier 1: files that only depend on tier-0 files
    Tier N: files that depend on tiers 0..N-1

    Nodes in cycles are appended as a final tier.
    """
    file_ids = {n["id"] for n in file_nodes}
    file_by_id = {n["id"]: n for n in file_nodes}

    # Build adjacency: source depends on target
    dependents: Dict[str, Set[str]] = defaultdict(set)
    dependencies: Dict[str, int] = {fid: 0 for fid in file_ids}

    for e in edges:
        src, tgt = e.get("source", ""), e.get("target", "")
        kind = e.get("kind", "")
        if kind in ("imports", "references", "links_to", "inferred"):
            if src in file_ids and tgt in file_ids and src != tgt:
                dependents[tgt].add(src)
                dependencies[src] = dependencies.get(src, 0) + 1

    # Modified Kahn's: collect nodes level by level
    tiers: List[List[Dict[str, Any]]] = []
    current_queue = [fid for fid, dep in dependencies.items() if dep == 0]

    while current_queue:
        tier = [file_by_id[fid] for fid in current_queue if fid in file_by_id]
        if tier:
            tiers.append(tier)

        next_queue: List[str] = []
        for node_id in current_queue:
            for dependent in dependents.get(node_id, set()):
                dependencies[dependent] -= 1
                if dependencies[dependent] == 0:
                    next_queue.append(dependent)
        current_queue = next_queue

    # Remaining nodes (cycles) as a final tier
    processed = {n["id"] for tier in tiers for n in tier}
    cycle_nodes = [n for n in file_nodes if n["id"] not in processed]
    if cycle_nodes:
        tiers.append(cycle_nodes)

    return tiers


# ── Enrichment engine ────────────────────────────────────────────────

class EpistemicEnricher(HoldAwareMixin, Worker):
    """Pass 2 enrichment engine using a 14b model.

    Processes nodes in reverse-topological order, building up contextual
    understanding from leaves to roots.
    """

    def __init__(
        self,
        llm: LLMClient,
        repo_root: Path,
        index_dir: Path,
        batch_profile: Optional["BatchProfile"] = None,
        project_id: Optional[str] = None,
    ):
        self.llm = llm
        self.repo_root = repo_root
        self.index_dir = index_dir
        self._batch_profile = batch_profile
        # Phase 127: project_id lets us check soft-holds before each LLM
        # dispatch.  None is acceptable (the hold check becomes a no-op
        # because no project-keyed hold can match an empty project id).
        self.project_id = project_id
        self.epistemic_path = index_dir / "trace_epistemic.jsonl"
        self.epistemic_manifest_path = index_dir / "trace_epistemic_manifest.json"

    def load_existing(self) -> Dict[str, EpistemicEntry]:
        """Load existing epistemic entries."""
        entries: Dict[str, EpistemicEntry] = {}
        if self.epistemic_path.exists():
            with open(self.epistemic_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            d = json.loads(line)
                            entry = EpistemicEntry.from_dict(d)
                            entries[entry.node_id] = entry
                        except (json.JSONDecodeError, KeyError):
                            continue
        return entries

    def load_augmentations(self) -> Dict[str, Dict[str, Any]]:
        """Load Pass 1 augmentations as dicts."""
        aug_path = self.index_dir / "trace_augmented.jsonl"
        entries: Dict[str, Dict[str, Any]] = {}
        if aug_path.exists():
            with open(aug_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            d = json.loads(line)
                            entries[d["node_id"]] = d
                        except (json.JSONDecodeError, KeyError):
                            continue
        return entries

    def load_trace_nodes(self) -> List[Dict[str, Any]]:
        """Load trace nodes, filtering any that the current policy excludes."""
        from prep.core.trace.loaders import load_filtered_trace_nodes

        return load_filtered_trace_nodes(
            index_dir=self.index_dir,
            repo_root=Path(self.repo_root),
            warn_label="epistemic_enrichment.load_trace_nodes",
        )

    def load_trace_edges(self) -> List[Dict[str, Any]]:
        """Load trace edges (structural + inferred)."""
        edges: List[Dict[str, Any]] = []
        for fname in ("trace_edges.jsonl", "trace_inferred_edges.jsonl"):
            path = self.index_dir / fname
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            edges.append(json.loads(line))
        return edges

    def _window_code_limits(self) -> Tuple[int, int, int, int]:
        """Return (code_max_lines, max_neighbors, per_item_chars, window_tokens) scaled to LLM window."""
        try:
            from prep.core.prompt_budget import budget_for_client
            b = budget_for_client(self.llm, 4096) if self.llm is not None else None
            win = (getattr(b, "window_tokens", None) or 0) if b is not None else 0
            in_chars = (getattr(b, "input_budget_chars", None) or 32_000) if b is not None else 32_000
        except Exception:
            win = 0
            in_chars = 32_000
        if win >= 1_000_000:
            return 4000, 100, max(8_000, int(in_chars * 0.25)), win
        if win >= 200_000:
            return 600, 40, max(8_000, int(in_chars * 0.25)), win
        return 150, 8, 8_000, win

    def _max_extended_summary_chars(self) -> int:
        """Scale stored extended_summary cap with model context window while keeping <250K unchanged."""
        win = self._window_code_limits()[3]
        if win >= 1_000_000:
            return 4000
        if win >= 250_000:
            return 2500
        return 1000

    def _neighbor_file_paths(
        self,
        node_id: str,
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        max_neighbors: Optional[int] = None,
    ) -> List[str]:
        """Return ordered neighbor file paths for *node_id*."""
        if max_neighbors is None:
            max_neighbors = self._window_code_limits()[1]
        neighbor_ids: Set[str] = set()
        for e in edges:
            if e.get("source") == node_id:
                neighbor_ids.add(e["target"])
            elif e.get("target") == node_id:
                neighbor_ids.add(e["source"])
        edge_counts: Dict[str, int] = {}
        for e in edges:
            s, t = e.get("source", ""), e.get("target", "")
            if s in neighbor_ids:
                edge_counts[s] = edge_counts.get(s, 0) + 1
            if t in neighbor_ids:
                edge_counts[t] = edge_counts.get(t, 0) + 1
        file_neighbors = sorted(
            (nid for nid in neighbor_ids if nid.startswith("file:") and nid in nodes_by_id),
            key=lambda nid: (-edge_counts.get(nid, 0), nodes_by_id.get(nid, {}).get("file_path", nid)),
        )
        return [
            str(nodes_by_id.get(nid, {}).get("file_path", ""))
            for nid in file_neighbors[:max_neighbors]
            if nodes_by_id.get(nid, {}).get("file_path")
        ]

    def _get_neighbor_context(
        self,
        node_id: str,
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        augmentations: Dict[str, Dict[str, Any]],
        epistemic_entries: Dict[str, EpistemicEntry],
        max_neighbors: Optional[int] = None,
    ) -> str:
        """Build a context string from enriched neighbors."""
        if max_neighbors is None:
            max_neighbors = self._window_code_limits()[1]
        neighbor_ids: Set[str] = set()
        for e in edges:
            if e.get("source") == node_id:
                neighbor_ids.add(e["target"])
            elif e.get("target") == node_id:
                neighbor_ids.add(e["source"])

        # Deterministic neighbor ordering: highest edge count first, then path
        edge_counts: Dict[str, int] = {}
        for e in edges:
            s, t = e.get("source", ""), e.get("target", "")
            if s in neighbor_ids:
                edge_counts[s] = edge_counts.get(s, 0) + 1
            if t in neighbor_ids:
                edge_counts[t] = edge_counts.get(t, 0) + 1

        file_neighbors = sorted(
            (nid for nid in neighbor_ids if nid.startswith("file:") and nid in nodes_by_id),
            key=lambda nid: (-edge_counts.get(nid, 0), nodes_by_id.get(nid, {}).get("file_path", nid)),
        )

        if not file_neighbors:
            return "(no enriched neighbors)"

        parts: List[str] = []
        for nid in file_neighbors[:max_neighbors]:
            node = nodes_by_id.get(nid, {})
            fp = node.get("file_path", nid)

            # Prefer epistemic extended_summary, fall back to augmentation summary
            if nid in epistemic_entries:
                ep = epistemic_entries[nid]
                summary = ep.extended_summary or "(enriched, no summary)"
                tags = ", ".join(ep.domain_tags) if ep.domain_tags else ""
                parts.append(f"- {fp}: {summary}" + (f" [{tags}]" if tags else ""))
            elif nid in augmentations:
                aug = augmentations[nid]
                summary = aug.get("summary", "(augmented, no summary)")
                parts.append(f"- {fp}: {summary} (Pass 1 only)")
            else:
                parts.append(f"- {fp}: (not yet augmented)")

        return "\n".join(parts)

    def _get_file_excerpt(self, file_path: str, max_lines: int = 150) -> str:
        """Read file excerpt for the 14b prompt."""
        try:
            full_path = self.repo_root / file_path
            if not full_path.exists():
                return ""
            text = full_path.read_text(encoding="utf-8", errors="ignore")
            lines = text.splitlines()[:max_lines]
            return "\n".join(lines)
        except Exception:
            return ""

    def _get_section_names(
        self,
        node_id: str,
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> List[str]:
        """Get section names for a file node."""
        names = []
        for e in edges:
            if e.get("source") == node_id and e.get("kind") == "contains":
                target = nodes_by_id.get(e["target"])
                if target and target.get("kind") == "section":
                    names.append(target.get("name", ""))
        return names

    def _get_reference_paths(
        self,
        node_id: str,
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> Tuple[List[str], List[str]]:
        """Get file refs and link targets for a node."""
        file_refs: List[str] = []
        link_targets: List[str] = []
        for e in edges:
            if e.get("source") == node_id:
                target = nodes_by_id.get(e["target"])
                if not target:
                    continue
                fp = target.get("file_path", "")
                if e.get("kind") == "references":
                    file_refs.append(fp)
                elif e.get("kind") == "links_to":
                    link_targets.append(fp)
        return file_refs, link_targets

    def _needs_enrichment(
        self,
        node: Dict[str, Any],
        existing: Dict[str, EpistemicEntry],
        augmentations: Dict[str, Dict[str, Any]],
    ) -> bool:
        """Check if a file node needs (re-)enrichment.

        Phase 134: staleness is determined by the changeset, not by comparing
        manifest file hashes. A node needs enrichment if:
        - it has no existing epistemic entry yet, OR
        - its file_path is in changeset.modified (re-enrichment needed).
        Files in changeset.unchanged have trusted prior enrichments.
        """
        node_id = node["id"]
        # Must have a Pass 1 augmentation
        if node_id not in augmentations:
            return False
        # Not yet enriched
        if node_id not in existing:
            return True
        # Phase 134: a node is stale iff its file_path is in changeset.modified.
        # We use self.should_process() (the Worker contract) which returns True
        # for files in added | modified. At this point node_id IS in existing
        # (we returned True above for the not-yet-enriched case), so the only
        # files that reach here are ones that had a prior enrichment entry.
        # For those, we re-enrich if and only if the file was modified this run.
        file_path = node.get("file_path", "")
        if not file_path:
            return False  # symbol-level node, no file gate
        # T-S1.3: per-scope profile gate — a file whose profile disables
        # enrichment never needs (re-)enrichment. Returning False here (rather
        # than letting it through to the enricher loop, which would skip it
        # anyway) keeps it out of the pending set, so _expected_total is not
        # inflated by gate-rejected files (T-S1.0 touchpoint 1).
        gate = getattr(self, "profile_gate", None)
        if gate is not None and not gate.allows(file_path):
            return False
        cs = self._resolve_changeset()
        if cs is None:
            return False  # defensive — no changeset means unknown state, skip
        return file_path in cs.modified

    def get_pending_nodes(self, trace_idx: Any = None) -> List[Dict[str, Any]]:
        """Get a list of file nodes that need enrichment.
        Args:
            trace_idx: Optional trace index (ignored, uses disk loading for accuracy).
        """
        nodes = self.load_trace_nodes()
        file_nodes = [n for n in nodes if n.get("kind") == "file"]
        if not file_nodes:
            return []
            
        existing = self.load_existing()
        augmentations = self.load_augmentations()

        pending_nodes = []
        for node in file_nodes:
            if self._needs_enrichment(node, existing, augmentations):
                pending_nodes.append(node)
                
        return pending_nodes

    def enrich_node(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        augmentations: Dict[str, Dict[str, Any]],
        epistemic_entries: Dict[str, EpistemicEntry],
    ) -> Optional[EpistemicEntry]:
        """Enrich a single file node with the 14b model."""
        file_path = node.get("file_path", "")
        node_id = node["id"]
        aug = augmentations.get(node_id, {})
        is_markdown = node.get("language") == "markdown" or file_path.endswith((".md", ".markdown"))

        # Build neighbor context
        neighbor_context = self._get_neighbor_context(
            node_id, edges, nodes_by_id, augmentations, epistemic_entries
        )

        # T-S2.2: profile-keyed prompt selection. prose_docs → reference-doc
        # epistemic prompt, system_config → config epistemic prompt, code (or
        # no gate) → legacy is_markdown / code dispatch. REFDOC ships dormant
        # in v1 (prose_docs enrichment off in the matrix); CONFIG is live.
        profile = self._profile_for_file(file_path)
        if profile == "prose_docs":
            return self._enrich_refdoc(node, edges, nodes_by_id, aug, neighbor_context)
        if profile == "system_config":
            return self._enrich_config(node, edges, nodes_by_id, aug, neighbor_context)

        neighbor_paths = (
            self._neighbor_file_paths(node_id, edges, nodes_by_id)
            if (not is_markdown and self._window_code_limits()[3] >= 250_000)
            else None
        )
        if is_markdown:
            return self._enrich_doc(node, edges, nodes_by_id, aug, neighbor_context)
        else:
            return self._enrich_code(node, aug, neighbor_context, neighbor_paths=neighbor_paths)

    def _enrich_code(
        self,
        node: Dict[str, Any],
        aug: Dict[str, Any],
        neighbor_context: str,
        *,
        neighbor_paths: Optional[List[str]] = None,
    ) -> Optional[EpistemicEntry]:
        """Enrich a code file."""
        file_path = node.get("file_path", "")
        code_max_lines, _max_neighbors, per_item_chars, win = self._window_code_limits()
        source = self._get_file_excerpt(file_path, max_lines=code_max_lines)
        if not source:
            return None
        if win >= 200_000 and len(source) > per_item_chars:
            source = source[:per_item_chars]

        full_neighbor_ctx = neighbor_context
        if win >= 250_000 and self.repo_root is not None and self.repo_root.is_dir():
            cand_paths = list(neighbor_paths or [])
            if not cand_paths and neighbor_context and neighbor_context != "(no enriched neighbors)":
                for line in neighbor_context.splitlines():
                    if line.startswith("- ") and ": " in line:
                        p = line[2:].split(": ", 1)[0].strip()
                        if p and p != file_path and p not in cand_paths:
                            cand_paths.append(p)
            cand_paths = [p for p in cand_paths if p != file_path]
            if cand_paths:
                from prep.core.source_bundle import build_budgeted_source_bundle
                max_nb_chars = min(120_000 if win >= 1_000_000 else 32_000, max(8_000, per_item_chars))
                nb_bundle, _inc = build_budgeted_source_bundle(
                    self.repo_root, cand_paths, max_total_chars=max_nb_chars, max_chars_per_file=12_000,
                )
                if nb_bundle:
                    full_neighbor_ctx = f"{neighbor_context}\n\nNeighbor source excerpts (line-numbered):\n{nb_bundle}"

        prompt = EPISTEMIC_CODE_PROMPT.format(
            file_path=file_path,
            language=node.get("language", "unknown"),
            pass1_summary=aug.get("summary", "(none)"),
            pass1_role=aug.get("role", "unknown"),
            neighbor_context=full_neighbor_ctx,
            source_excerpt=source,
        )

        return self._call_and_parse(node["id"], file_path, prompt)

    def _enrich_doc(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        aug: Dict[str, Any],
        neighbor_context: str,
    ) -> Optional[EpistemicEntry]:
        """Enrich a documentation file."""
        file_path = node.get("file_path", "")
        # Increased from 200 to 2000 lines to capture larger scope concepts
        content = self._get_file_excerpt(file_path, max_lines=3000)
        if not content:
            return None

        section_names = self._get_section_names(node["id"], edges, nodes_by_id)
        file_refs, link_targets = self._get_reference_paths(node["id"], edges, nodes_by_id)

        prompt = EPISTEMIC_DOC_PROMPT.format(
            file_path=file_path,
            section_names=", ".join(section_names[:20]) or "(none)",
            pass1_summary=aug.get("summary", "(none)"),
            pass1_doc_type=aug.get("doc_type", "unknown"),
            pass1_doc_status=aug.get("doc_status", "unknown"),
            file_refs=", ".join(file_refs[:15]) or "(none)",
            link_targets=", ".join(link_targets[:15]) or "(none)",
            neighbor_context=neighbor_context,
            content_excerpt=content,
        )

        return self._call_and_parse(node["id"], file_path, prompt, is_doc=True)

    def _profile_for_file(self, file_path: str) -> str:
        """Resolve the pipeline profile for *file_path* (T-S2.2). Uses the
        injected ProfileGate; returns ``"code"`` when absent so non-worker
        callers and unscoped projects keep the legacy doc/code split."""
        gate = getattr(self, "profile_gate", None)
        if gate is None:
            return "code"
        try:
            return gate.profile_for_path(file_path)
        except Exception:  # pragma: no cover - gate must never break enrichment
            logger.debug("profile resolution failed for %s", file_path, exc_info=True)
            return "code"

    def _enrich_refdoc(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        aug: Dict[str, Any],
        neighbor_context: str,
    ) -> Optional[EpistemicEntry]:
        """Enrich a reference-doc file (prose_docs profile) with the REFDOC
        epistemic prompt: topic domain tags, platform, command coverage; no
        decision_chains or doc_status. (T-S2.2)"""
        file_path = node.get("file_path", "")
        content = self._get_file_excerpt(file_path, max_lines=3000)
        if not content:
            return None

        section_names = self._get_section_names(node["id"], edges, nodes_by_id)
        file_refs, link_targets = self._get_reference_paths(node["id"], edges, nodes_by_id)
        # SEE ALSO / cross-refs: union of backtick-mentioned targets + links.
        cross_refs = list(dict.fromkeys(file_refs + link_targets))

        prompt = EPISTEMIC_REFDOC_PROMPT.format(
            file_path=file_path,
            section_names=", ".join(section_names[:20]) or "(none)",
            pass1_summary=aug.get("summary", "(none)"),
            pass1_doc_type=aug.get("doc_type", "unknown"),
            cross_refs=", ".join(cross_refs[:15]) or "(none)",
            commands=", ".join(file_refs[:15]) or "(none)",
            neighbor_context=neighbor_context,
            content_excerpt=content,
        )
        # is_doc=True records doc_type; the REFDOC prompt omits doc_status and
        # decision_chains, so those stay None (no lifecycle for reference docs).
        return self._call_and_parse(node["id"], file_path, prompt, is_doc=True)

    def _enrich_config(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        aug: Dict[str, Any],
        neighbor_context: str,
    ) -> Optional[EpistemicEntry]:
        """Enrich a system-config file (system_config profile) with the
        CONFIG epistemic prompt: controlled resources, conflicts with
        siblings, effective-value notes, security sensitivity. (T-S2.2)"""
        file_path = node.get("file_path", "")
        cfg_max_lines, _, per_item_chars, win = self._window_code_limits()
        content = self._get_file_excerpt(file_path, max_lines=cfg_max_lines)
        if not content:
            return None
        if win >= 200_000 and len(content) > per_item_chars:
            content = content[:per_item_chars]

        section_names = self._get_section_names(node["id"], edges, nodes_by_id)

        prompt = EPISTEMIC_CONFIG_PROMPT.format(
            file_path=file_path,
            section_names=", ".join(section_names[:20]) or "(none)",
            pass1_summary=aug.get("summary", "(none)"),
            pass1_role=aug.get("role", "config"),
            neighbor_context=neighbor_context,
            content_excerpt=content,
        )
        # is_doc=False: config entries carry no doc_type/decision_chains.
        return self._call_and_parse(node["id"], file_path, prompt, is_doc=False)

    def _call_and_parse(
        self,
        node_id: str,
        file_path: str,
        prompt: str,
        is_doc: bool = False,
    ) -> Optional[EpistemicEntry]:
        """Call the deep reasoning LLM and parse the response into an EpistemicEntry."""
        import time as _time
        from .prompt_budget import budget_for_client

        raw_ep_id = getattr(self.llm, "endpoint_id", None)
        ep_id = raw_ep_id if isinstance(raw_ep_id, str) and raw_ep_id else None
        ep_url = str(getattr(self.llm, "endpoint_url", "") or "")
        budget = budget_for_client(self.llm, 2048)

        # Scale max prompt guard with the model's input budget instead of 200K ceiling
        _MAX_PROMPT_CHARS = max(200_000, budget.input_budget_chars)
        if len(prompt) > _MAX_PROMPT_CHARS:
            logger.warning(
                "[Epistemic] Skipping %s — prompt too large (%d chars > %d limit). "
                "Likely a minified bundle; exclude it via exclude_globs.",
                file_path, len(prompt), _MAX_PROMPT_CHARS,
            )
            return None

        _call_start = _time.monotonic()
        logger.info("[Epistemic] Sending LLM call for: %s (prompt=%d chars)", file_path, len(prompt))
        try:
            # json_mode=False: thinking models (qwen3.5, deepseek-r1, etc.)
            # return empty responses when Ollama's format:json is forced.
            # Our _parse_json_response already handles JSON extraction from
            # free-text output, including <think> tags and markdown fences.
            prompt_tokens = max(1, int(len(prompt) / max(1.0, budget.chars_per_token)))
            num_predict, num_ctx, warnings = compute_optimal_settings(
                task=PipelineTask.EPISTEMIC,
                prompt_tokens=prompt_tokens,
                model=self.llm.model,
                think=False,
                endpoint_id=ep_id,
                provider=self.llm.provider,
                endpoint_url=ep_url,
            )

            from .llm_client import answer_was_cut

            max_chars = TASK_MAX_CHARS["epistemic"]
            for attempt in (1, 2):
                # Phase 127: respect soft-holds.  If this (project, endpoint)
                # is held (exclusive on another project, or swarm window
                # draining ours), raise HoldPausedError.  In-flight calls
                # finish naturally; ``run()`` catches the exception, logs
                # once, and breaks the loop so the caller can checkpoint
                # and resume on the next run.  Raising (not returning None)
                # disambiguates transient pause from permanent failure so
                # held workers do NOT trip circuit breakers.
                if self._hold_paused():
                    self._raise_hold_paused()

                text, tokens = self.llm.generate(
                    prompt, system=EPISTEMIC_SYSTEM, num_predict=num_predict, num_ctx=num_ctx,
                    json_mode=False, think=False,
                    max_chars=max_chars,
                )
                _call_elapsed = _time.monotonic() - _call_start
                logger.info("[Epistemic] LLM responded for %s in %.1fs (%d tokens)", file_path, _call_elapsed, tokens)
                meta = getattr(self.llm, "last_response_meta", None)
                if not (isinstance(meta, dict) and answer_was_cut(meta)):
                    break
                # The parser closes a cut answer by hand. The row that makes has no tech_debt,
                # no staleness_risk and the default confidence, and it would replace the
                # fuller row the file has. So ask once more with twice the room.
                if attempt == 2:
                    logger.warning(
                        "Deep reasoning answer for %s was cut again after %d characters; saving no row",
                        file_path, len(text),
                    )
                    return None
                if num_ctx:
                    num_ctx += num_predict
                num_predict, max_chars = 2 * num_predict, 2 * max_chars
                logger.warning(
                    "Deep reasoning answer for %s was cut after %d characters; asking again with an "
                    "output limit of %d tokens and %d characters",
                    file_path, len(text), num_predict, max_chars,
                )
        except HoldPausedError:
            # Phase 127: pause is not a failure — bubble up to ``run()``.
            raise
        except Exception as e:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                raise
            _call_elapsed = _time.monotonic() - _call_start
            logger.warning("Deep reasoning LLM call failed for %s after %.1fs: %s", file_path, _call_elapsed, e)
            return None

        parsed = _parse_json_response(text)
        if parsed is None:
            logger.warning("Failed to parse deep reasoning response for %s — raw: %.200s", file_path, text)
            return None
        if not isinstance(parsed, dict) or not (_ANSWER_FIELDS & parsed.keys()):
            # Usually a nested object recovered from a cut answer. A row built from it would
            # be empty and would replace a fuller one.
            found = sorted(parsed)[:6] if isinstance(parsed, dict) else type(parsed).__name__
            logger.warning(
                "Deep reasoning answer for %s has none of the row's fields (got %s); saving no row",
                file_path, found,
            )
            return None

        # Validate architecture_layer
        arch = parsed.get("architecture_layer", "unknown")
        if arch not in VALID_ARCHITECTURE_LAYERS:
            arch = "unknown"

        max_sum_chars = self._max_extended_summary_chars()
        entry = EpistemicEntry(
            node_id=node_id,
            extended_summary=str(parsed.get("extended_summary", ""))[:max_sum_chars],
            domain_tags=[str(t) for t in parsed.get("domain_tags", [])][:6],
            architecture_layer=arch,
            subsystem=parsed.get("subsystem"),
            design_patterns=parsed.get("design_patterns"),
            cross_references=parsed.get("cross_references"),
            tech_debt=parsed.get("tech_debt"),
            staleness_risk=parsed.get("staleness_risk"),
            epistemic_confidence=_parse_confidence(parsed.get("epistemic_confidence"), 0.5),
            pass_number=2,
            enriched_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model,
        )

        # Doc-specific fields
        if is_doc:
            entry.doc_type = parsed.get("doc_type")
            entry.doc_status = parsed.get("doc_status")
            entry.decision_chains = parsed.get("decision_chains")

        return entry

    def _batch_answer_rows(
        self, items: list[dict[str, Any]], text: str,
    ) -> tuple[list[dict[str, Any] | None], bool, str]:
        """Match one batched answer to ``items``: ``(rows, cut, text)``.

        ``rows`` has ``None`` for a file the answer has no usable entry for. ``cut`` says
        the answer stopped before the model was done. It is read from the client's last
        response, so this runs on the thread that made the request, before another one.
        """
        from .batch_strategy import BatchedResponseParser
        from .llm_client import answer_was_cut
        from .prompt_budget import match_batch_results_by_id

        meta = getattr(self.llm, "last_response_meta", None)
        cut = isinstance(meta, dict) and answer_was_cut(meta)
        parsed = BatchedResponseParser.parse(text, expected_count=len(items))
        if cut and parsed and _ends_inside_an_entry(text):
            # Closing the JSON by hand keeps whatever part of the last entry was written.
            parsed = parsed[:-1]
        rows = match_batch_results_by_id(items, parsed, path_key="file")
        usable = [r if isinstance(r, dict) and (_ANSWER_FIELDS & r.keys()) else None for r in rows]
        return usable, cut, text

    def _rows_asking_again(
        self,
        kind: str,
        items: list[dict[str, Any]],
        ask: Callable[..., tuple[list[dict[str, Any] | None], bool, str]],
    ) -> list[dict[str, Any] | None]:
        """Rows for ``items`` from one batched request, and from one more for the files left out.

        The second request names only the files with no row and gets the allowance for
        that many files. It does not get more after a cut: the cut answer of SubQ run 4
        was a runaway, and a larger limit would have let it run further. A file with no
        row after the second request stays ``None`` and is counted as failed by the caller.

        The rows then go through ``_rows_with_cross_references``, which may make one more
        request: three for a batch at most.
        """
        rows, cut, text = ask(items)
        missing = [i for i, row in enumerate(rows) if row is None]
        if not missing:
            return self._rows_with_cross_references(kind, items, rows, ask)
        logger.warning(
            "Batched epistemic %s answer has rows for %d of %d files%s; asking again for %d: %s. "
            "The answer is %d characters and ends: %r",
            kind, len(items) - len(missing), len(items),
            " (the answer was cut)" if cut else "",
            len(missing), _name_files(items, missing),
            len(text), text.rstrip()[-160:],
        )
        again, _cut, _text = ask([items[i] for i in missing])
        for slot, row in zip(missing, again, strict=True):
            rows[slot] = row
        still = [i for i in missing if rows[i] is None]
        if still:
            logger.warning(
                "Batched epistemic %s: no row after asking again for %d of %d files: %s",
                kind, len(still), len(items), _name_files(items, still),
            )
        return self._rows_with_cross_references(kind, items, rows, ask)

    def _rows_with_cross_references(
        self,
        kind: str,
        items: list[dict[str, Any]],
        rows: list[dict[str, Any] | None],
        ask: Callable[..., tuple[list[dict[str, Any] | None], bool, str]],
    ) -> list[dict[str, Any] | None]:
        """``rows``, after one more request for the files of an answer that left cross references out.

        The request is made when the rows almost all lack them (see
        ``CROSS_REFERENCE_CHECK_MIN_ROWS``), and names only the files whose row has none.
        A row from it replaces the earlier one only when it has a cross reference, so no
        file loses its row. When the request fails the rows stay as they are: the caller
        halves a batch on an error, which would ask for every file again.
        """
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError

        answered = [i for i, row in enumerate(rows) if row is not None]
        bare = [i for i in answered if not (rows[i] or {}).get("cross_references")]
        with_refs = len(answered) - len(bare)
        if (
            len(answered) < CROSS_REFERENCE_CHECK_MIN_ROWS
            or with_refs >= CROSS_REFERENCE_CHECK_MIN_SHARE * len(answered)
        ):
            return rows
        logger.warning(
            "Batched epistemic %s answer has a cross reference in %d of %d rows; asking again "
            "for the %d without: %s",
            kind, with_refs, len(answered), len(bare), _name_files(items, bare),
        )
        try:
            again, _cut, _text = ask([items[i] for i in bare])
        except (HoldPausedError, PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
            raise
        except Exception as exc:
            logger.warning(
                "Batched epistemic %s: the request for cross references failed (%s); keeping "
                "the %d rows without them",
                kind, exc, len(bare),
            )
            return rows
        gained = 0
        for slot, row in zip(bare, again, strict=True):
            if row is not None and row.get("cross_references"):
                rows[slot] = row
                gained += 1
        logger.info(
            "Batched epistemic %s: %d of %d rows have a cross reference after asking again",
            kind, gained, len(bare),
        )
        return rows

    def _enrich_tier_batched(
        self,
        tier_nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        augmentations: Dict[str, Dict[str, Any]],
        enriched: Dict[str, EpistemicEntry],
        code_batch_size: int,
        doc_batch_size: int,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        current_progress: int = 0,
        total_progress: int = 0,
        cancel_token: Optional[Any] = None,
        progress_baseline: int = 0,
    ) -> Tuple[int, int]:
        """Enrich a single tier of nodes using batched LLM calls.

        All nodes in a tier are independent (they only depend on earlier
        tiers), so they can be batched together.

        Returns (done_count, failed_count).
        """
        from .batch_prompts import (
            BATCHED_EPISTEMIC_CODE_SYSTEM,
            BATCHED_EPISTEMIC_DOC_SYSTEM,
            build_batched_epistemic_code_prompt,
            build_batched_epistemic_doc_prompt,
            get_structured_schema,
        )
        done = 0
        failed = 0

        code_schema = get_structured_schema("epistemic_code")
        doc_schema = get_structured_schema("epistemic_doc")

        # Phase 53: 3-way classification replaces binary is_md split
        from .content_class import ContentClass, classify_nodes

        classified = classify_nodes(tier_nodes)
        code_nodes = classified.get(ContentClass.STRUCTURED_CODE, [])
        # Both structured docs and narrative get doc enrichment path,
        # but narrative gets reduced excerpt size (handled in payload build below)
        doc_nodes = (
            classified.get(ContentClass.STRUCTURED_DOCS, [])
            + classified.get(ContentClass.UNSTRUCTURED_NARRATIVE, [])
        )
        # Track which nodes are narrative for excerpt size adjustment
        _narrative_ids = {
            n["id"] for n in classified.get(ContentClass.UNSTRUCTURED_NARRATIVE, [])
        }

        from .batch_profiles import get_batch_concurrency
        from .model_capabilities import resolve_caps
        from .prompt_budget import (
            budget_for_client,
            clamp_batch_num_predict,
            output_bounded_max_items,
            pack_batches_by_budget,
        )

        raw_ep_id = getattr(self.llm, "endpoint_id", None)
        ep_id = raw_ep_id if isinstance(raw_ep_id, str) and raw_ep_id else None
        _concurrency = get_batch_concurrency(
            self.llm.provider, model=self.llm.model, endpoint_id=ep_id,
        )
        ep_url = str(getattr(self.llm, "endpoint_url", "") or "")
        caps = resolve_caps(
            ep_id, self.llm.model, provider=self.llm.provider, endpoint_url=ep_url,
        )
        budget = budget_for_client(self.llm, 4096)

        win = budget.window_tokens or 0
        code_max_lines = 4000 if win >= 1_000_000 else (600 if win >= 200_000 else 150)
        max_neighbors_cap = 100 if win >= 1_000_000 else (40 if win >= 200_000 else 8)
        per_item_char_cap = max(8_000, int(budget.input_budget_chars * 0.25))
        max_sum_chars = self._max_extended_summary_chars()
        out_bound_code = output_bounded_max_items(
            caps, 550, fallback_items=code_batch_size, hard_cap=max(code_batch_size, 50),
        )
        eff_code_max_items = (
            out_bound_code
            if (win >= 250_000 and caps.max_output and caps.max_output > 0)
            else (
                min(code_batch_size, out_bound_code)
                if (caps.max_output and caps.max_output > 0)
                else code_batch_size
            )
        )

        from .prefix_gate import PrefixCacheGate, call_llm_with_cache, make_cache_key
        shared_tree_prefix = ""
        if win >= 250_000 and _concurrency > 1:
            all_fps = sorted(
                n.get("file_path", "")
                for n in nodes_by_id.values()
                if n.get("kind") == "file" and n.get("file_path")
            )
            if all_fps:
                tree_cap = min(80_000 if win >= 1_000_000 else 24_000, int(budget.input_budget_chars * 0.10))
                tree_lines: List[str] = ["--- REPOSITORY FILE TREE (shared context) ---"]
                used_tree = len(tree_lines[0])
                for p_tree in all_fps:
                    line = f"- {p_tree}"
                    if used_tree + len(line) + 1 > tree_cap:
                        break
                    tree_lines.append(line)
                    used_tree += len(line) + 1
                shared_tree_prefix = "\n".join(tree_lines)
        ep_cache_key = (
            make_cache_key("epistemic", self.project_id or "proj", shared_tree_prefix)
            if shared_tree_prefix
            else None
        )
        abort_fn = getattr(self.llm, "_abort_requested", None)
        ep_gate = (
            PrefixCacheGate(
                enabled=len(shared_tree_prefix) >= 8_000,
                abort_check=abort_fn if callable(abort_fn) else None,
            )
            if shared_tree_prefix
            else None
        )
        tree_tokens = max(0, int(len(shared_tree_prefix) / max(1.0, budget.chars_per_token)))

        # Build code items, then pack strictly inside budget.input_budget
        code_items_all = []
        for node in code_nodes:
            fp = node.get("file_path", "")
            nid = node["id"]
            aug = augmentations.get(nid, {})
            neighbor_ctx = self._get_neighbor_context(
                nid, edges, nodes_by_id, augmentations, enriched,
                max_neighbors=max_neighbors_cap,
            )
            excerpt = self._get_file_excerpt(fp, max_lines=code_max_lines)[:per_item_char_cap]
            code_items_all.append({
                "file_path": fp,
                "language": node.get("language", "unknown"),
                "pass1_summary": aug.get("summary", "(none)"),
                "pass1_role": aug.get("role", "unknown"),
                "neighbor_context": neighbor_ctx,
                "source_excerpt": excerpt,
                "_node": node,
                "_node_id": nid,
            })

        code_batches = pack_batches_by_budget(
            code_items_all,
            lambda it: max(
                60,
                int((len(it["source_excerpt"]) + len(it["neighbor_context"]) + len(it["pass1_summary"]) + 300) / max(1.0, budget.chars_per_token)),
            ),
            input_budget=budget.input_budget,
            fixed_overhead_tokens=tree_tokens + 2000,
            max_items=eff_code_max_items,
        )

        def _ask_code(items):
            prompt = build_batched_epistemic_code_prompt(items, shared_prefix=shared_tree_prefix)
            prompt_tokens = max(1, int(len(prompt) / max(1.0, budget.chars_per_token)))
            num_predict, _num_ctx, warnings = compute_optimal_settings(
                task=PipelineTask.EPISTEMIC,
                prompt_tokens=prompt_tokens,
                model=self.llm.model,
                think=False,
                endpoint_id=ep_id,
                provider=self.llm.provider,
                endpoint_url=ep_url,
            )
            num_predict = clamp_batch_num_predict(
                num_predict, caps, per_item_tokens=600, item_count=len(items),
            )
            from prep.core.context_config import compute_num_ctx
            num_ctx = compute_num_ctx(
                prompt_tokens,
                num_predict,
                self.llm.model,
                endpoint_id=ep_id,
                provider=self.llm.provider,
                endpoint_url=ep_url,
                context_window=budget.window_tokens,
            )

            if self._hold_paused():
                self._raise_hold_paused()

            is_leader = ep_gate.claim_leader() if ep_gate is not None else False
            if ep_gate is not None and not is_leader:
                ep_gate.wait_for_warm()
            try:
                text, tokens = call_llm_with_cache(
                    self.llm,
                    prompt,
                    system=BATCHED_EPISTEMIC_CODE_SYSTEM,
                    num_predict=num_predict,
                    num_ctx=num_ctx,
                    response_schema=code_schema,
                    think=False,
                    max_chars=batched_max_chars("epistemic", len(items)),
                    prompt_cache_key=ep_cache_key,
                    on_first_chunk=ep_gate.mark_warm if (ep_gate is not None and is_leader) else None,
                )
            finally:
                if ep_gate is not None and is_leader:
                    ep_gate.mark_warm()
            return self._batch_answer_rows(items, text)

        def _dispatch_code_call(items: list[dict[str, Any]]) -> list[dict[str, Any] | None]:
            return self._rows_asking_again("code", items, _ask_code)

        def _call_code_batch(items):
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            try:
                return _dispatch_code_call(items)
            except (HoldPausedError, PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
                raise
            except Exception as e:
                if len(items) > 1:
                    mid = len(items) // 2
                    logger.warning(
                        "Batched epistemic code failed for %d items (%s) — halving into %d + %d",
                        len(items), e, mid, len(items) - mid,
                    )
                    combined: List[Any] = []
                    for half in (items[:mid], items[mid:]):
                        try:
                            combined.extend(_dispatch_code_call(half))
                        except (HoldPausedError, PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
                            raise
                        except Exception as sub_e:
                            logger.warning("Halved epistemic code batch (%d) failed: %s", len(half), sub_e)
                            combined.extend([None] * len(half))
                    return combined
                logger.warning("Batched epistemic code failed for %d items: %s", len(items), e)
                return []

        def _iter_batch_results(batches, call_batch, kind):
            """Yield ``(items, results)`` per batch: in order for concurrency 1
            (avoids thread accumulation), as they complete otherwise.

            The iterator owns the stop on a pause or cancel. Sequentially it
            calls no batch once the token is set. Concurrently it cancels the
            batches not yet started and yields those already in flight: the
            pool waits for them anyway, so their LLM calls are not wasted.
            Before, the consumer's ``break`` closed the generator inside the
            ``with`` block, whose ``shutdown(wait=True)`` ran every submitted
            batch and dropped the results (Phase 145 P1 review)."""
            if _concurrency <= 1 or len(batches) <= 1:
                for batch_items in batches:
                    if cancel_token and cancel_token.is_cancelled:
                        return
                    try:
                        yield batch_items, call_batch(batch_items)
                    except HoldPausedError:
                        # Phase 127: bubble up so run() can checkpoint.
                        raise
                    except Exception as e:
                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                        if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                            if cancel_token:
                                cancel_token.raise_if_cancelled()
                            raise
                        logger.warning("%s batch failed: %s", kind, e)
                        yield batch_items, []
                return
            not_run = object()

            def call_unless_stopped(items):
                # A worker thread that frees up after the stop still takes a
                # queued batch before the shutdown below can cancel it: it
                # makes no LLM call then.
                if cancel_token and cancel_token.is_cancelled:
                    return not_run
                return call_batch(items)

            with ThreadPoolExecutor(max_workers=min(_concurrency, len(batches))) as pool:
                fmap = {pool.submit(call_unless_stopped, items): items for items in batches}
                pending = set(fmap)
                stopping = False
                while pending:
                    # Wake at least every 0.5 s to look at the token, so a
                    # pause cancels the queued batches promptly.
                    finished, pending = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
                    if not stopping and cancel_token and cancel_token.is_cancelled:
                        stopping = True
                        pool.shutdown(wait=False, cancel_futures=True)
                    for future in finished:
                        if future.cancelled():
                            continue
                        batch_items = fmap[future]
                        if future.exception() is None and future.result() is not_run:
                            continue
                        try:
                            yield batch_items, future.result()
                        except HoldPausedError:
                            # Phase 127: bubble up so run() can checkpoint.
                            raise
                        except Exception as e:
                            from prep.core.llm_client import LLMRequestAborted
                            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                if cancel_token:
                                    cancel_token.raise_if_cancelled()
                                raise
                            logger.warning("%s batch future failed: %s", kind, e)
                            yield batch_items, []

        # Dispatch code batches
        for items, results_list in _iter_batch_results(code_batches, _call_code_batch, "Code"):

            for idx, item in enumerate(items):
                nid = item["_node_id"]
                parsed = results_list[idx] if idx < len(results_list) else None
                if parsed:
                    arch = parsed.get("architecture_layer", "unknown")
                    if arch not in VALID_ARCHITECTURE_LAYERS:
                        arch = "unknown"
                    entry = EpistemicEntry(
                        node_id=nid,
                        extended_summary=str(parsed.get("extended_summary", ""))[:max_sum_chars],
                        domain_tags=[str(t) for t in parsed.get("domain_tags", [])][:6],
                        architecture_layer=arch,
                        subsystem=parsed.get("subsystem"),
                        design_patterns=parsed.get("design_patterns"),
                        cross_references=parsed.get("cross_references"),
                        tech_debt=parsed.get("tech_debt"),
                        staleness_risk=parsed.get("staleness_risk"),
                        epistemic_confidence=max(0.0, min(1.0, float(parsed.get("epistemic_confidence", 0.5)))),
                        pass_number=2,
                        enriched_at=datetime.now(timezone.utc).isoformat(),
                        model=self.llm.model,
                    )
                    enriched[nid] = entry
                    done += 1
                else:
                    failed += 1
            if progress_callback:
                progress_callback("epistemic_enrichment", current_progress + done + failed, total_progress, progress_baseline)

            # Intra-tier checkpoint: flush after every batch so a crash mid-tier
            # does not lose all the work in the active tier. Important for
            # cloud-batched profiles where a single tier can hold thousands of
            # nodes and the daemon may not survive long enough to reach the
            # post-tier checkpoint in the caller.
            try:
                self._write_epistemic(enriched)
            except Exception as ce:
                logger.warning("Intra-tier code-batch checkpoint failed: %s", ce)

        # Cooperative cancel check: the iterator stopped dispatching once the
        # token was set (and yielded the batches already in flight).
        if cancel_token and cancel_token.is_cancelled:
            logger.info("Epistemic code batches stopped after %d done, %d failed — returning early", done, failed)
            return done, failed

        # Build doc items and pack strictly inside budget.input_budget
        sec_cap = 100 if win >= 200_000 else 20
        ref_cap = 50 if win >= 200_000 else 10
        out_bound_doc = output_bounded_max_items(
            caps, 600, fallback_items=doc_batch_size, hard_cap=max(doc_batch_size, 30),
        )
        eff_doc_max_items = (
            out_bound_doc
            if (win >= 250_000 and caps.max_output and caps.max_output > 0)
            else (
                min(doc_batch_size, out_bound_doc)
                if (caps.max_output and caps.max_output > 0)
                else doc_batch_size
            )
        )
        doc_items_all = []
        for node in doc_nodes:
            fp = node.get("file_path", "")
            nid = node["id"]
            aug = augmentations.get(nid, {})
            section_names = self._get_section_names(nid, edges, nodes_by_id)
            file_refs, link_targets = self._get_reference_paths(nid, edges, nodes_by_id)
            neighbor_ctx = self._get_neighbor_context(
                nid, edges, nodes_by_id, augmentations, enriched,
                max_neighbors=max_neighbors_cap,
            )
            _max_lines = (2000 if win >= 200_000 else 500) if nid in _narrative_ids else 3000
            excerpt = self._get_file_excerpt(fp, max_lines=_max_lines)[:per_item_char_cap]
            doc_items_all.append({
                "file_path": fp,
                "section_names": ", ".join(section_names[:sec_cap]) or "(none)",
                "pass1_summary": aug.get("summary", "(none)"),
                "pass1_doc_type": aug.get("doc_type", "unknown"),
                "pass1_doc_status": aug.get("doc_status", "unknown"),
                "file_refs": ", ".join(file_refs[:ref_cap]) or "(none)",
                "link_targets": ", ".join(link_targets[:ref_cap]) or "(none)",
                "neighbor_context": neighbor_ctx,
                "content_excerpt": excerpt,
                "_node": node,
                "_node_id": nid,
            })

        doc_batches = pack_batches_by_budget(
            doc_items_all,
            lambda it: max(
                80,
                int((len(it["content_excerpt"]) + len(it["neighbor_context"]) + len(it["section_names"]) + 350) / max(1.0, budget.chars_per_token)),
            ),
            input_budget=budget.input_budget,
            fixed_overhead_tokens=tree_tokens + 2000,
            max_items=eff_doc_max_items,
        )

        def _ask_doc(items):
            prompt = build_batched_epistemic_doc_prompt(items, shared_prefix=shared_tree_prefix)
            prompt_tokens = max(1, int(len(prompt) / max(1.0, budget.chars_per_token)))
            num_predict, _num_ctx, warnings = compute_optimal_settings(
                task=PipelineTask.EPISTEMIC,
                prompt_tokens=prompt_tokens,
                model=self.llm.model,
                think=False,
                endpoint_id=ep_id,
                provider=self.llm.provider,
                endpoint_url=ep_url,
            )
            num_predict = clamp_batch_num_predict(
                num_predict, caps, per_item_tokens=DOC_ENTRY_OUTPUT_TOKENS, item_count=len(items),
            )
            from prep.core.context_config import compute_num_ctx
            num_ctx = compute_num_ctx(
                prompt_tokens,
                num_predict,
                self.llm.model,
                endpoint_id=ep_id,
                provider=self.llm.provider,
                endpoint_url=ep_url,
                context_window=budget.window_tokens,
            )

            if self._hold_paused():
                self._raise_hold_paused()

            is_leader = ep_gate.claim_leader() if ep_gate is not None else False
            if ep_gate is not None and not is_leader:
                ep_gate.wait_for_warm()
            try:
                text, tokens = call_llm_with_cache(
                    self.llm,
                    prompt,
                    system=BATCHED_EPISTEMIC_DOC_SYSTEM,
                    num_predict=num_predict,
                    num_ctx=num_ctx,
                    response_schema=doc_schema,
                    think=False,
                    max_chars=batched_max_chars("epistemic", len(items)),
                    prompt_cache_key=ep_cache_key,
                    on_first_chunk=ep_gate.mark_warm if (ep_gate is not None and is_leader) else None,
                )
            finally:
                if ep_gate is not None and is_leader:
                    ep_gate.mark_warm()
            return self._batch_answer_rows(items, text)

        def _dispatch_doc_call(items: list[dict[str, Any]]) -> list[dict[str, Any] | None]:
            return self._rows_asking_again("doc", items, _ask_doc)

        def _call_doc_batch(items):
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            try:
                return _dispatch_doc_call(items)
            except (HoldPausedError, PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
                raise
            except Exception as e:
                if len(items) > 1:
                    mid = len(items) // 2
                    logger.warning(
                        "Batched epistemic doc failed for %d items (%s) — halving into %d + %d",
                        len(items), e, mid, len(items) - mid,
                    )
                    combined: List[Any] = []
                    for half in (items[:mid], items[mid:]):
                        try:
                            combined.extend(_dispatch_doc_call(half))
                        except (HoldPausedError, PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
                            raise
                        except Exception as sub_e:
                            logger.warning("Halved epistemic doc batch (%d) failed: %s", len(half), sub_e)
                            combined.extend([None] * len(half))
                    return combined
                logger.warning("Batched epistemic doc failed for %d items: %s", len(items), e)
                return []

        # Dispatch doc batches
        for items, results_list in _iter_batch_results(doc_batches, _call_doc_batch, "Doc"):

            for idx, item in enumerate(items):
                nid = item["_node_id"]
                parsed = results_list[idx] if idx < len(results_list) else None
                if parsed:
                    arch = parsed.get("architecture_layer", "documentation")
                    if arch not in VALID_ARCHITECTURE_LAYERS:
                        arch = "documentation"
                    entry = EpistemicEntry(
                        node_id=nid,
                        extended_summary=str(parsed.get("extended_summary", ""))[:max_sum_chars],
                        domain_tags=[str(t) for t in parsed.get("domain_tags", [])][:6],
                        architecture_layer=arch,
                        subsystem=parsed.get("subsystem"),
                        design_patterns=parsed.get("design_patterns"),
                        cross_references=parsed.get("cross_references"),
                        tech_debt=parsed.get("tech_debt"),
                        staleness_risk=parsed.get("staleness_risk"),
                        epistemic_confidence=max(0.0, min(1.0, float(parsed.get("epistemic_confidence", 0.5)))),
                        pass_number=2,
                        enriched_at=datetime.now(timezone.utc).isoformat(),
                        model=self.llm.model,
                        doc_type=parsed.get("doc_type"),
                        doc_status=parsed.get("doc_status"),
                        decision_chains=parsed.get("decision_chains"),
                    )
                    enriched[nid] = entry
                    done += 1
                else:
                    failed += 1
            if progress_callback:
                progress_callback("epistemic_enrichment", current_progress + done + failed, total_progress)

            # Intra-tier checkpoint after each doc batch (mirror of code path).
            try:
                self._write_epistemic(enriched)
            except Exception as ce:
                logger.warning("Intra-tier doc-batch checkpoint failed: %s", ce)

        if cancel_token and cancel_token.is_cancelled:
            logger.info("Epistemic doc batches stopped after %d done, %d failed — returning early", done, failed)

        return done, failed

    def run(
        self,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        max_items: Optional[int] = None,
        cancel_token: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Run Pass 2 epistemic enrichment on all eligible file nodes.

        Steps:
        1. Load trace graph, augmentations, existing epistemic entries.
        2. Sort file nodes in reverse-topological order (or into tiers for batching).
        3. Enrich each node with the LLM + neighbor context.
        4. Write trace_epistemic.jsonl overlay atomically.

        If *cancel_token* is provided, the loop checks it periodically and
        flushes partial results before raising PipelinePausedError or
        PipelineCancelledError.
        """
        start = time.monotonic()

        nodes = self.load_trace_nodes()
        edges = self.load_trace_edges()
        augmentations = self.load_augmentations()
        existing = self.load_existing()

        if not nodes:
            logger.info("No trace nodes found, skipping epistemic enrichment")
            return {"total": 0, "enriched": 0, "skipped": 0, "failed": 0}

        nodes_by_id = {n["id"]: n for n in nodes}

        # Only enrich non-empty file nodes (sections and symbols get their scores from parent)
        # We explicitly check for content to exclude empty __init__.py files from the total count.
        all_file_nodes = [n for n in nodes if n.get("kind") == "file"]
        file_nodes = []
        for n in all_file_nodes:
            fp = n.get("file_path", "")
            # Check if file has any content (reading just 1 line is enough)
            if self._get_file_excerpt(fp, max_lines=1):
                file_nodes.append(n)

        # Filter to nodes needing enrichment
        to_enrich = [n for n in file_nodes if self._needs_enrichment(n, existing, augmentations)]

        if max_items:
            to_enrich = to_enrich[:max_items]

        total_work = len(to_enrich)
        total_file_count = len(file_nodes)
        existing_count = len(existing)
        logger.info(
            "Epistemic enrichment: %d files to enrich (%d existing, %d total file nodes)",
            total_work, existing_count, total_file_count,
        )

        # Start with existing entries
        enriched = dict(existing)
        done = 0
        failed = 0
        # Phase 127: when a HoldPausedError bubbles up, run() catches it
        # at run-level, logs once, sets paused=True, and exits cleanly.
        # The returned stats include "paused" so callers can distinguish
        # "we hit a soft-hold and stopped early — retry next run" from
        # "we finished" or "we failed permanently".
        paused = False
        pause_info: Optional[Dict[str, str]] = None

        if progress_callback:
            progress_callback("epistemic_enrichment", existing_count, total_file_count, existing_count)

        # Decide: batched (BYOK) or sequential (local)
        use_batching = (
            self._batch_profile is not None
            and self._batch_profile.name.value != "off"
        )

        try:
            if use_batching and to_enrich:
                from .batch_profiles import BatchStage
                code_batch_size = self._batch_profile.batch_size(BatchStage.EPISTEMIC_CODE)
                doc_batch_size = self._batch_profile.batch_size(BatchStage.EPISTEMIC_DOC)

                # Sort into tiers for tier-based batching
                tiers = topological_sort_into_tiers(to_enrich, edges)
                logger.info(
                    "BATCHED epistemic enrichment: %d files in %d tiers, code_batch_size=%d, doc_batch_size=%d (%s profile)",
                    total_work, len(tiers), code_batch_size, doc_batch_size, self._batch_profile.name.value,
                )
                last_tier_finished = True
                for tier_idx, tier in enumerate(tiers):
                    # Cooperative cancellation check between tiers
                    if cancel_token and cancel_token.is_cancelled:
                        logger.info("Batched epistemic enrichment paused/cancelled at tier %d/%d — flushing partial results", tier_idx, len(tiers))
                        self._write_epistemic(enriched)
                        cancel_token.raise_if_cancelled()

                    tier_done, tier_failed = self._enrich_tier_batched(
                        tier, edges, nodes_by_id, augmentations, enriched, code_batch_size, doc_batch_size,
                        progress_callback=progress_callback,
                        current_progress=existing_count + done + failed,
                        total_progress=total_file_count,
                        cancel_token=cancel_token,
                        progress_baseline=existing_count,
                    )
                    done += tier_done
                    failed += tier_failed
                    # Every node of the tier got a verdict (enriched or failed).
                    last_tier_finished = tier_done + tier_failed >= len(tier)
                    # Write checkpoint after each tier
                    self._write_epistemic(enriched)
                    logger.info(
                        "Tier %d/%d complete: %d enriched, %d failed (%d items in tier) — checkpoint saved",
                        tier_idx + 1, len(tiers), tier_done, tier_failed, len(tier),
                    )
                    if progress_callback:
                        progress_callback("epistemic_enrichment", existing_count + done + failed, total_file_count, existing_count)
                # A tier's batch loop stops on the token and returns
                # normally; the check above runs only before the next tier.
                # A pause in the last tier would otherwise return a partial
                # stage as finished, which the orchestrator records as
                # completed under PAUSING, so Resume skips it (Phase 145 P1
                # review). The tier checkpoint above flushed what the tier
                # finished, the batches in flight at the stop included. A
                # pause that landed once the last tier had finished stopped
                # nothing: the stage is complete, so it returns, and an
                # incremental Resume does not re-enrich every modified file.
                if cancel_token and cancel_token.is_cancelled and not last_tier_finished:
                    logger.info("Batched epistemic enrichment paused/cancelled in its last tier — partial results flushed")
                    cancel_token.raise_if_cancelled()
            else:
                concurrency = _get_llm_concurrency("deep")

                if concurrency <= 1:
                    # Sort in reverse-topological order (leaves first)
                    to_enrich = topological_sort_files(to_enrich, edges)

                    # Sequential by design: each node's neighbor context reads from 'enriched',
                    # which accumulates results from earlier nodes in topological order.
                    # Parallelizing would break the cascading context benefit.
                    for node in to_enrich:
                        # Cooperative cancellation check
                        if cancel_token and cancel_token.is_cancelled:
                            logger.info("Epistemic enrichment paused/cancelled at %d/%d — flushing partial results", done, total_work)
                            self._write_epistemic(enriched)
                            cancel_token.raise_if_cancelled()

                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                        try:
                            entry = self.enrich_node(node, edges, nodes_by_id, augmentations, enriched)
                        except HoldPausedError:
                            raise
                        except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
                            self._write_epistemic(enriched)
                            if cancel_token:
                                cancel_token.raise_if_cancelled()
                            raise
                        if entry:
                            enriched[entry.node_id] = entry
                            done += 1
                        else:
                            failed += 1

                        if progress_callback:
                            progress_callback("epistemic_enrichment", existing_count + done + failed, total_file_count, existing_count)

                        # Periodic checkpoint to avoid losing progress on crash
                        if done > 0 and done % 25 == 0:
                            self._write_epistemic(enriched)
                            logger.info("Epistemic checkpoint saved at %d/%d items", done, total_work)
                else:
                    # Tier-based concurrent enrichment: nodes within a tier are independent
                    # (they only depend on earlier tiers), so they can be processed in parallel.
                    # After each tier completes, results merge into 'enriched' before the next tier.
                    tiers = topological_sort_into_tiers(to_enrich, edges)
                    logger.info(
                        "Concurrent epistemic enrichment: %d files in %d tiers, concurrency=%d",
                        total_work, len(tiers), concurrency,
                    )
                    for tier_idx, tier in enumerate(tiers):
                        # Cooperative cancellation check between tiers
                        if cancel_token and cancel_token.is_cancelled:
                            logger.info("Epistemic enrichment paused/cancelled at tier %d/%d — flushing partial results", tier_idx, len(tiers))
                            self._write_epistemic(enriched)
                            cancel_token.raise_if_cancelled()

                        lock = threading.Lock()
                        tier_done = 0
                        tier_failed = 0
                        last_checkpoint_count = 0
                        INTRA_TIER_CHECKPOINT_EVERY = 25
                        # Phase 127: a HoldPausedError on any worker means
                        # the (project, endpoint) is on soft-hold.  Re-raise
                        # to the outer try so the run can checkpoint and
                        # exit cleanly without counting paused calls as
                        # failures.
                        _tier_pause: Optional[HoldPausedError] = None
                        with ThreadPoolExecutor(max_workers=concurrency) as pool:
                            futures = {
                                pool.submit(
                                    self.enrich_node, node, edges, nodes_by_id, augmentations, enriched
                                ): node
                                for node in tier
                            }
                            for future in as_completed(futures):
                                if cancel_token and cancel_token.is_cancelled:
                                    self._write_epistemic(enriched)
                                    raise_fn = getattr(cancel_token, "raise_if_cancelled", None)
                                    if callable(raise_fn):
                                        raise_fn()
                                    break
                                snapshot = None
                                cur_done = cur_failed = 0
                                try:
                                    entry = future.result()
                                    with lock:
                                        if entry:
                                            enriched[entry.node_id] = entry
                                            tier_done += 1
                                        else:
                                            tier_failed += 1
                                        cur_done, cur_failed = tier_done, tier_failed
                                        completed_in_tier = tier_done + tier_failed
                                        if completed_in_tier - last_checkpoint_count >= INTRA_TIER_CHECKPOINT_EVERY:
                                            snapshot = dict(enriched)
                                            last_checkpoint_count = completed_in_tier
                                except HoldPausedError as hpe:
                                    # Capture and break out — pause, not failure.
                                    _tier_pause = hpe
                                    with lock:
                                        cur_done, cur_failed = tier_done, tier_failed
                                except Exception as e:
                                    from prep.core.llm_client import LLMRequestAborted
                                    from prep.services.cancellation import (
                                        PipelineCancelledError,
                                        PipelinePausedError,
                                    )
                                    if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                        self._write_epistemic(enriched)
                                        if cancel_token:
                                            raise_fn = getattr(cancel_token, "raise_if_cancelled", None)
                                            if callable(raise_fn):
                                                raise_fn()
                                        raise
                                    logger.warning("Epistemic enrichment failed: %s", e)
                                    with lock:
                                        tier_failed += 1
                                        cur_done, cur_failed = tier_done, tier_failed
                                if snapshot is not None:
                                    try:
                                        self._write_epistemic(snapshot)
                                        logger.debug(
                                            "Intra-tier checkpoint: %d/%d in tier %d/%d (%d total enriched)",
                                            cur_done + cur_failed, len(tier), tier_idx + 1, len(tiers), len(snapshot),
                                        )
                                    except Exception as ce:
                                        logger.warning("Intra-tier checkpoint failed: %s", ce)
                                if progress_callback:
                                    progress_callback(
                                        "epistemic_enrichment",
                                        existing_count + done + cur_done + failed + cur_failed,
                                        total_file_count,
                                        existing_count,
                                    )
                                if _tier_pause is not None:
                                    break
                        done += tier_done
                        failed += tier_failed
                        # Write checkpoint after each tier
                        self._write_epistemic(enriched)
                        if _tier_pause is not None:
                            raise _tier_pause
                        logger.info("Epistemic checkpoint saved after tier %d/%d (%d items so far)", tier_idx + 1, len(tiers), done)
                        if progress_callback:
                            progress_callback("epistemic_enrichment", existing_count + done + failed, total_file_count, existing_count)
        except HoldPausedError as hpe:
            # Phase 127: a soft-hold paused this run.  Log ONCE at INFO
            # level for operator visibility (per-dispatch checks log at
            # DEBUG to avoid spam).  Flush whatever we have, signal
            # paused=True in stats, return cleanly — caller treats this
            # as "retry on next run", NOT as a permanent failure.
            paused = True
            pause_info = {
                "project_id": hpe.project_id,
                "endpoint_id": hpe.endpoint_id,
            }
            remaining = max(total_work - (done + failed), 0)
            logger.info(
                "Epistemic enrichment paused on soft-hold "
                "(project=%s endpoint=%s) — %d enriched, %d remaining will retry next run",
                hpe.project_id, hpe.endpoint_id, done, remaining,
            )
            self._write_epistemic(enriched)

        # Write atomically
        self._write_epistemic(enriched)

        duration_ms = (time.monotonic() - start) * 1000

        if progress_callback and not paused:
            progress_callback("epistemic_complete", total_file_count, total_file_count)

        # §9.3 #32 (PR-Q-fixup-r1, scrutiny PRQ-1; PR-Q-fixup-r2
        # scrutiny FIXUP-6 — corrected line refs + scope claim):
        # the _processed_count the orchestrator override hoists into
        # manifest.quality.processed MUST be filtered against the
        # current file_nodes set. `enriched` is the merged dict of
        # `existing` (which load_existing reads from the on-disk
        # trace_epistemic.jsonl indiscriminately — including entries
        # whose node_id no longer matches an in-scope file node because
        # of L3 policy changes or file deletions) PLUS this-run
        # additions.
        #
        # Scope clarification: this filter excludes OUT-OF-SCOPE orphans
        # (nodes no longer in file_nodes). It does NOT distinguish
        # in-scope entries WRITTEN by DEEPENING vs ENRICHMENT — both
        # stages write to trace_epistemic.jsonl per stages.py
        # STAGE_OUTPUT_FILE (lines 218/222), so an in-scope node
        # deepened-but-not-enriched-this-run still counts as
        # "processed" here. That stage-attribution asymmetry is tracked
        # as PRQ-CSI-002 and closed by PR-S (DEEPENING worker adopts
        # the same override contract).
        #
        # Without the filter, _processed_count is cumulative-with-
        # orphans; the orchestrator clamps to _expected_total but the
        # inconsistency persists in the worker's own `total_enriched`
        # field. This mirrors the `valid_node_ids` orphan filter
        # PR-P-fixup added to TraceAugmenter for the structurally-
        # identical catalogue case.
        file_node_ids = {n["id"] for n in file_nodes}
        in_scope_enriched_count = sum(1 for nid in enriched if nid in file_node_ids)

        # T-S1.0 touchpoint 1 / T-S1.3: _expected_total must be profile-aware.
        # The project-wide file-node count overcounts when a profile disables
        # enrichment for some files (e.g. prose_docs scopes) — the manifest
        # would read success_rate < 1.0 forever even though nothing failed.
        # Subtract gate-rejected files so the denominator matches the set the
        # stage actually intends to process. No gate → unchanged behavior.
        # When the gate rejects every file the count is 0; the orchestrator's
        # _apply_worker_expected_total bails on <=0 and falls back to the
        # JSONL-derived total (0 entries → 0), so no 0/0 division occurs.
        gate = getattr(self, "profile_gate", None)
        if gate is not None:
            expected_total = sum(
                1
                for n in file_nodes
                if n.get("file_path") and gate.allows(n["file_path"])
            )
        else:
            expected_total = len(file_nodes)

        stats: Dict[str, Any] = {
            "total_file_nodes": len(file_nodes),
            "enriched_this_run": done,
            "failed_this_run": failed,
            "skipped": len(file_nodes) - total_work,
            "total_enriched": len(enriched),
            "duration_ms": round(duration_ms, 1),
            "paused": paused,
            # §9.3 #32 (PR-Q): canonical keys for orchestrator's
            # _write_stage_manifest_and_update_run quality-block override.
            # `_expected_total` is the file node count the stage intends to
            # process (profile-aware per T-S1.3; project-wide when no profile
            # gate is in effect — the pre-profile denominator).
            # `_processed_count` is the kind-and-scope-filtered count of
            # enriched entries — PR-Q-fixup-r1 narrows this from the
            # pre-fixup `len(enriched)` (cumulative with orphans) so the
            # numerator semantically matches the denominator without
            # relying solely on the orchestrator's defensive clamp.
            # Both fields are read by orchestrator.py:_write_stage_manifest_
            # and_update_run via the worker_result dict. Without them, the
            # manifest would default to jsonl-line-count semantics (FINDING
            # §2o §3a: 20/2072 → success_rate=1.0).
            "_expected_total": expected_total,
            "_processed_count": in_scope_enriched_count,
        }
        if pause_info is not None:
            stats["pause_info"] = pause_info

        if paused:
            logger.info(
                "Epistemic enrichment paused: %d enriched, %d failed in %.1fs (will retry on next run)",
                done, failed, duration_ms / 1000,
            )
        else:
            logger.info(
                "Epistemic enrichment complete: %d enriched, %d failed in %.1fs",
                done, failed, duration_ms / 1000,
            )

        return stats

    def _write_epistemic(self, entries: Dict[str, EpistemicEntry]) -> None:
        """Write epistemic entries atomically."""
        self.index_dir.mkdir(parents=True, exist_ok=True)
        sorted_entries = sorted(entries.values(), key=lambda e: e.node_id)

        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", dir=self.index_dir, delete=False, encoding="utf-8",
        )
        try:
            for entry in sorted_entries:
                tmp.write(json.dumps(entry.to_dict(), sort_keys=True) + "\n")
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.rename(tmp.name, self.epistemic_path)
        except Exception:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
            raise

    def compute_all_scores(self) -> Dict[str, EpistemicScore]:
        """Compute epistemic scores for all file nodes.

        Requires trace_nodes.jsonl, trace_edges.jsonl, trace_augmented.jsonl,
        and trace_epistemic.jsonl to all exist.
        """
        nodes = self.load_trace_nodes()
        edges = self.load_trace_edges()
        augmentations = self.load_augmentations()
        epistemic = self.load_existing()

        if not nodes:
            return {}

        nodes_by_id = {n["id"]: n for n in nodes}
        enriched_ids = set(epistemic.keys())

        # Build neighbor map
        neighbor_map: Dict[str, Set[str]] = defaultdict(set)
        for e in edges:
            src, tgt = e.get("source", ""), e.get("target", "")
            if src in nodes_by_id and tgt in nodes_by_id:
                neighbor_map[src].add(tgt)
                neighbor_map[tgt].add(src)

        # Count cross-references per node
        cross_ref_counts: Dict[str, int] = defaultdict(int)
        for e in edges:
            if e.get("kind") in ("references", "links_to"):
                src, tgt = e.get("source", ""), e.get("target", "")
                # A reference from a doc to code (or vice versa) counts for both
                cross_ref_counts[src] += 1
                cross_ref_counts[tgt] += 1

        scores: Dict[str, EpistemicScore] = {}
        file_nodes = [n for n in nodes if n.get("kind") == "file"]

        for node in file_nodes:
            nid = node["id"]
            score = compute_epistemic_score(
                node_id=nid,
                augmentation=augmentations.get(nid),
                epistemic=epistemic.get(nid),
                neighbor_ids=neighbor_map.get(nid, set()),
                enriched_node_ids=enriched_ids,
                cross_ref_count=cross_ref_counts.get(nid, 0),
            )
            scores[nid] = score

        return scores
