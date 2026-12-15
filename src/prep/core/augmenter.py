"""
Trace Augmenter for Prep.

LLM-based augmentation of trace nodes with summaries, roles, and confidence scores.
Implements the Phase 1 pipeline (Steps 2-3) from LLM_TRACE_AUGMENTATION_RESEARCH.md.

Key design constraints:
- Each LLM call is self-contained (~2-4k tokens), never whole-repo context.
- Augmentation is stored as an overlay (trace_augmented.jsonl), never modifies trace_nodes.
- Confidence scores (0.0-1.0) on every generated attribute.
- Incremental: only re-augments nodes whose source file hash changed.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from prep.core.context_config import PipelineTask, compute_optimal_settings
from prep.core.llm_client import TASK_MAX_CHARS, batched_max_chars
from prep.services.pipeline.holds import HoldAwareMixin, HoldPausedError
from prep.services.pipeline.workers.base import Worker

logger = logging.getLogger(__name__)

AUGMENT_FORMAT_VERSION = "1.0"

# Symbol roles the fast model can assign
VALID_ROLES = frozenset({
    "entry_point", "handler", "utility", "model", "config",
    "test", "internal", "script", "api", "core", "ui",
    "documentation",
})

# Document types for markdown files
VALID_DOC_TYPES = frozenset({
    "research", "design_spec", "plan", "guide", "reference",
    "changelog", "readme", "todo", "status", "analysis", "overview",
})

VALID_DOC_STATUSES = frozenset({
    "active", "completed", "shelved", "superseded", "draft", "stale",
})

# Reference-document types for the prose_docs profile (T-S2.1). Reference
# docs have a kind, not a lifecycle status, so REFDOC entries set doc_type
# and leave doc_status unset. `guide` and `reference` overlap VALID_DOC_TYPES
# by design (a guide is a guide in either taxonomy).
VALID_REFDOC_TYPES = frozenset({
    "man_page", "handbook_chapter", "guide", "formula", "faq", "reference",
})

# Checkpoint interval: save augmentations every N items to avoid losing
# progress on mid-run crashes (LLM parse errors, OOM, timeouts, etc.).
_CHECKPOINT_INTERVAL_DEFAULT = 500


def _get_checkpoint_interval() -> int:
    """Read checkpoint_interval from global advanced_config, with fallback."""
    try:
        from prep.services.settings_store import settings
        adv = settings.get("advanced_config")
        if adv and isinstance(adv, dict):
            return int(adv.get("checkpoint_interval", _CHECKPOINT_INTERVAL_DEFAULT))
    except Exception:
        pass
    return _CHECKPOINT_INTERVAL_DEFAULT


# ── Re-exports from llm_client.py (Refactor 2, GAP-1) ────────────────
# These were originally defined here.  Kept as re-exports so that
# existing ``from .augmenter import LLMClient`` etc. still work.
from .llm_client import (  # noqa: F401
    LLMClient,
    _get_llm_concurrency,
    _parse_confidence,
    _parse_json_response,
    _repair_truncated_json,
    _strip_think_tags,
)


@dataclass
class AugmentationEntry:
    """Single augmentation overlay for a trace node."""
    node_id: str
    summary: str
    role: str
    confidence: float
    augmented_at: str
    model: str
    version: int = 1
    validated: bool = False
    validated_at: Optional[str] = None
    validated_by: Optional[str] = None
    related_files: Optional[List[str]] = None  # LLM-hypothesized related files (feeds Pass 0.5)
    doc_type: Optional[str] = None  # for .md files: research, design_spec, plan, etc.
    doc_status: Optional[str] = None  # for .md files: active, completed, shelved, etc.

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "node_id": self.node_id,
            "summary": self.summary,
            "role": self.role,
            "confidence": round(self.confidence, 3),
            "augmented_at": self.augmented_at,
            "model": self.model,
            "version": self.version,
            "validated": self.validated,
        }
        if self.validated_at:
            d["validated_at"] = self.validated_at
        if self.validated_by:
            d["validated_by"] = self.validated_by
        if self.related_files:
            d["related_files"] = self.related_files
        if self.doc_type:
            d["doc_type"] = self.doc_type
        if self.doc_status:
            d["doc_status"] = self.doc_status
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "AugmentationEntry":
        return cls(
            node_id=d["node_id"],
            summary=d.get("summary", ""),
            role=d.get("role", "internal"),
            confidence=_parse_confidence(d.get("confidence"), 0.0),
            augmented_at=d.get("augmented_at", ""),
            model=d.get("model", "unknown"),
            version=int(d.get("version", 1)),
            validated=bool(d.get("validated", False)),
            validated_at=d.get("validated_at"),
            validated_by=d.get("validated_by"),
            # Phase 134: the per-entry source hash field was deleted; any
            # existing JSON with that key is silently ignored here.
            related_files=d.get("related_files"),
            doc_type=d.get("doc_type"),
            doc_status=d.get("doc_status"),
        )




@dataclass
class AugmentResult:
    """Result of an augmentation run."""
    total_nodes: int = 0
    augmented: int = 0
    skipped: int = 0
    failed: int = 0
    synthetic: int = 0  # entries created from path metadata (no LLM)
    tokens_used: int = 0
    duration_ms: float = 0.0
    errors: List[str] = field(default_factory=list)

    # §9.3 #32: count of nodes in the project trace whose kind is augmentable
    # (currently `symbol` or `file`). This is the project-wide denominator
    # the manifest needs to match against `len(entries)` (the cumulative
    # numerator). Pre-PR-P, the manifest used `total_nodes - skipped` which
    # by substitution equals `total_work` (this-run scope) and produced
    # ratios > 100% when entries accumulated across incremental runs.
    project_augmentable_count: int = 0

    # Telemetry for batching and context sizes
    batches_attempted: int = 0
    batches_failed: int = 0
    items_batched: int = 0
    items_parsed: int = 0
    max_prompt_tokens: int = 0
    total_prompt_tokens: int = 0
    model_ctx_size: int = 0

    # Telemetry for granular exploratory tracking
    retry_telemetry: List[Dict[str, Any]] = field(default_factory=list)

    # Synthetic tracking
    synthetic_reasons: Dict[str, List[str]] = field(default_factory=dict)

    # Phase 127: soft-hold pause signaling.  When ``paused`` is True the
    # run stopped early because a soft-hold blocked further LLM dispatch
    # (exclusive priority on another project, or swarm window draining
    # ours).  Callers should treat this as "retry on next run" rather
    # than counting it as a permanent failure.
    paused: bool = False
    pause_info: Optional[Dict[str, str]] = None


# LLMClient class is now in llm_client.py (re-exported above)


# ── Prompt templates ──────────────────────────────────────────────────

SYMBOL_SUMMARY_SYSTEM = """You are a code analyst. You produce concise, accurate summaries of code symbols.
You MUST respond with valid JSON only. No markdown, no explanation outside the JSON."""

SYMBOL_SUMMARY_PROMPT = """Analyze this code symbol and provide a summary.

Symbol: {name} ({symbol_type})
File: {file_path}
Lines: {start_line}-{end_line}

Source code:
```
{source_code}
```

File imports: {imports}

Respond with this exact JSON format:
{{"summary": "1-2 sentence description of what this symbol does", "role": "{role_hint}", "confidence": 0.85}}

Where role is one of: entry_point, handler, utility, model, config, test, internal, script, api, core, ui

JSON response:"""

FILE_ROLE_SYSTEM = """You are a code analyst. You classify files by their role in a codebase.
You MUST respond with valid JSON only."""

FILE_ROLE_PROMPT = """Classify this file's role in the codebase.

File: {file_path}
Symbols defined: {symbol_names}
Imports: {imports}

{content_label}:
```
{head}
```
{tail_section}
Respond with this exact JSON format:
{{"summary": "1 sentence file purpose", "role": "utility", "confidence": 0.85, "key_exports": ["symbol1", "symbol2"], "related_files": ["path/to/related.py"]}}

Where role is one of: api, core, model, utility, config, test, script, ui, documentation
related_files: list up to 5 files this file most likely relates to (by path)

Write a SPECIFIC summary that describes what this file actually does, not a generic label.
Bad: "Python source file." Good: "Pipeline stage orchestrator — coordinates the 11-stage indexing pipeline and manages LLM model lifecycle."

JSON response:"""

DOC_ROLE_SYSTEM = """You are a documentation analyst. You classify documentation files by their type, status, and relationship to the codebase.
You MUST respond with valid JSON only."""

DOC_ROLE_PROMPT = """Analyze this documentation file.

File: {file_path}
Sections: {section_names}
File references found: {file_refs}
Link targets: {link_targets}

{content_label}:
```
{content}
```

Respond with this exact JSON format:
{{"summary": "1-2 sentence doc purpose", "role": "documentation", "confidence": 0.85, "doc_type": "design_spec", "doc_status": "active", "related_files": ["src/core/trace.py", "src/core/augmenter.py"]}}

Where doc_type is one of: research, design_spec, plan, guide, reference, changelog, readme, todo, status, analysis, overview
Where doc_status is one of: active, completed, shelved, superseded, draft, stale
related_files: list up to 5 code files this doc most closely describes or references

JSON response:"""


# ── Profile-keyed catalogue prompts (T-S2.1) ────────────────────────
#
# prose_docs (reference corpus: man pages, handbook, formula pages, FAQs)
# and system_config (host config tree) get role-specific prompts instead
# of the project-doc DOC_ROLE_PROMPT above. The `code` profile keeps the
# legacy is_markdown / FILE_ROLE dispatch unchanged.

REFDOC_ROLE_SYSTEM = """You are a reference-documentation analyst. You classify reference docs
(man pages, handbook chapters, guides, formula pages, FAQs) by the kind of
reference they are and the questions they answer. You MUST respond with
valid JSON only."""

REFDOC_ROLE_PROMPT = """Analyze this reference document.

File: {file_path}
Sections: {section_names}
SEE ALSO / cross-reference targets: {cross_refs}

{content_label}:
```
{content}
```

Respond with this exact JSON format:
{{"summary": "1-2 sentence description of what this reference covers and which questions it answers", "role": "documentation", "confidence": 0.85, "doc_type": "man_page", "related_files": ["target.1", "related.5"]}}

Where doc_type is one of: man_page, handbook_chapter, guide, formula, faq, reference
related_files: list up to 8 cross-referenced targets this doc points to — SEE ALSO
entries, backtick-mentioned command/file names, or [text](path) link targets that
resolve within the corpus. Prefer targets that exist as files under the project root.

Write a SPECIFIC summary: Bad: "A manual page." Good: "sshd_config man page — every sshd directive with accepted values and defaults; answers 'what does PermitRootLogin accept?'"

JSON response:"""


CONFIG_ROLE_SYSTEM = """You are a system-configuration analyst. You classify config files by what
they control and the service/daemon they configure, noting risk and blast
radius. You MUST respond with valid JSON only."""

CONFIG_ROLE_PROMPT = """Analyze this system configuration file.

File: {file_path}
Sections / directive blocks: {section_names}

{content_label}:
```
{content}
```

Respond with this exact JSON format:
{{"summary": "Configures <service>: what this file controls, the main directives it sets, and a one-clause risk/sensitivity note (auth, mounts, network, secrets).", "role": "config", "confidence": 0.85, "related_files": ["sibling/config/path"]}}

Where role is "config".
related_files: list up to 5 sibling/related config files this one interacts with
(drop-in overrides, units it enables, includes it pulls in).

Write a SPECIFIC summary naming the service and the blast radius: Bad: "A config file."
Good: "Configures sshd: sets Port, PermitRootLogin=no, and password auth policy; risk: auth — changes affect remote login security for the host."

JSON response:"""


# _strip_think_tags, _parse_json_response, _repair_truncated_json
# are now in llm_client.py (re-exported above)


class TraceAugmenter(HoldAwareMixin, Worker):
    """
    Augments trace nodes with LLM-generated summaries, roles, and confidence scores.

    Architecture:
    - Reads trace_nodes.jsonl + trace_edges.jsonl (static trace).
    - Calls a fast/small LLM per symbol node.
    - Writes trace_augmented.jsonl (overlay, never modifies static trace).
    - Supports incremental runs via Changeset (Phase 134+); pre-Phase-134
      used file hash comparison, which is deleted in Phase 134.
    """

    def __init__(
        self,
        index_dir: str | Path,
        repo_root: str | Path,
        llm_client: LLMClient,
        batch_profile: Optional["BatchProfile"] = None,
        project_id: Optional[str] = None,
    ):
        self.index_dir = Path(index_dir).resolve()
        self.repo_root = Path(repo_root).resolve()
        self.llm = llm_client
        self._batch_profile = batch_profile
        # Phase 127: project_id lets us check soft-holds before each LLM
        # dispatch.  None is acceptable (the hold check becomes a no-op
        # because no project-keyed hold can match an empty project id).
        self.project_id = project_id

        self.augmented_path = self.index_dir / "trace_augmented.jsonl"
        self.augment_manifest_path = self.index_dir / "trace_augment_manifest.json"

        # (edges, nodes, file_path→file_node_id, node_id→imports) — see
        # `_import_index`. Rebuilt whenever a different graph is passed in.
        self._import_index_cache: Optional[Tuple[
            List[Dict[str, Any]],
            Dict[str, Dict[str, Any]],
            Dict[str, str],
            Dict[str, List[str]],
        ]] = None

        from prep.services.settings_store import settings
        self.is_exploratory = settings.get("exploratory_testing_mode", False)

        from prep.core.batch_strategy import BatchRetryStrategy
        mode = "exploratory" if self.is_exploratory else "production"
        self.retry_strategy = BatchRetryStrategy(mode=mode)

    def _process_with_exploratory_fallback(
        self,
        initial_items: List[Dict],
        prompt_builder_fn: Callable,
        system_msg: str,
        schema: Any,
        result: AugmentResult,
        stage_name: str,
        shared_prefix: str = "",
        cache_key: Optional[str] = None,
        prefix_gate: Optional[Any] = None,
    ) -> List[Optional[Dict]]:
        """
        Executes an LLM batch with an internal queue for fallback subdivision.
        Returns a list of parsed dictionaries matching the order of initial_items,
        where failed items are None.
        """
        from prep.core.batch_strategy import BatchedResponseParser
        from prep.core.llm_client import LLMRequestAborted
        from prep.core.model_capabilities import resolve_caps
        from prep.core.prefix_gate import call_llm_with_cache
        from prep.core.prompt_budget import clamp_batch_num_predict, match_batch_results_by_id
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
        import time

        raw_ep_id = getattr(self.llm, "endpoint_id", None)
        ep_id = raw_ep_id if isinstance(raw_ep_id, str) and raw_ep_id else None
        ep_url = str(getattr(self.llm, "endpoint_url", "") or "")
        caps = resolve_caps(
            ep_id, self.llm.model, provider=self.llm.provider, endpoint_url=ep_url,
        )

        queue = [initial_items]
        final_results_by_id = {}

        while queue:
            current_batch = queue.pop(0)

            prompt = (
                prompt_builder_fn(current_batch, shared_prefix=shared_prefix)
                if shared_prefix
                else prompt_builder_fn(current_batch)
            )
            prompt_tokens = len(prompt) // 4
            num_predict, num_ctx, warnings = compute_optimal_settings(
                task=PipelineTask.AUGMENT,
                prompt_tokens=prompt_tokens,
                model=self.llm.model,
                think=False,
                endpoint_id=ep_id,
                provider=self.llm.provider,
                endpoint_url=ep_url,
            )
            # Telemetry tracking for this attempt
            result.max_prompt_tokens = max(result.max_prompt_tokens, prompt_tokens)
            result.total_prompt_tokens += prompt_tokens

            # Scale num_predict with batch size while clamping to model max_output
            num_predict = clamp_batch_num_predict(
                num_predict, caps, per_item_tokens=450, item_count=len(current_batch),
            )
            from prep.core.context_config import compute_num_ctx
            num_ctx = compute_num_ctx(
                prompt_tokens,
                num_predict,
                self.llm.model,
                endpoint_id=ep_id,
                provider=self.llm.provider,
                endpoint_url=ep_url,
                context_window=caps.effective_window,
            )
            
            result.model_ctx_size = max(result.model_ctx_size, num_ctx)
            result.batches_attempted += 1
            result.items_batched += len(current_batch)
            
            start_time = time.monotonic()

            is_leader = prefix_gate.claim_leader() if prefix_gate is not None else False
            if prefix_gate is not None and not is_leader:
                prefix_gate.wait_for_warm()

            try:
                # Phase 127: respect soft-holds before dispatching the batch.
                # Raise HoldPausedError so the queue-subdivide retry path
                # (the ``except Exception`` below) does NOT thrash on a
                # held endpoint — the dedicated re-raise above lets it
                # bubble to ``run()``.
                if self._hold_paused():
                    self._raise_hold_paused()

                text, tokens = call_llm_with_cache(
                    self.llm,
                    prompt, system=system_msg,
                    num_predict=num_predict, num_ctx=num_ctx,
                    response_schema=schema,
                    think=False,
                    max_chars=batched_max_chars("augmentation", len(current_batch)),
                    prompt_cache_key=cache_key,
                    on_first_chunk=prefix_gate.mark_warm if (prefix_gate is not None and is_leader) else None,
                )
                parsed_items = BatchedResponseParser.parse(text, expected_count=len(current_batch))
                duration = (time.monotonic() - start_time) * 1000
                
                if len(parsed_items) == 0 and len(current_batch) > 0:
                    raise ValueError(f"Batch parse returned 0 items from LLM text of length {len(text)}")
                    
                result.items_parsed += len(parsed_items)
                
                # Reorder results by id/file/name/index to map back to inputs
                matched = match_batch_results_by_id(current_batch, parsed_items, path_key="file")
                for idx, parsed in enumerate(matched):
                    if parsed is not None:
                        final_results_by_id[current_batch[idx]["_node_id"]] = parsed

                result.retry_telemetry.append({
                    "original_batch_size": len(initial_items),
                    "attempted_batch_size": len(current_batch),
                    "failure_type": "none",
                    "success": True,
                    "duration_ms": duration,
                    "model": self.llm.model,
                    "stage": stage_name
                })

            except HoldPausedError:
                # Phase 127: pause is not a failure — bubble up to
                # ``run()`` without subdividing the batch.
                raise
            except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
                raise
            except Exception as e:
                duration = (time.monotonic() - start_time) * 1000
                error_type = "parse_error" if "parse" in str(e).lower() else "server_error"
                if "429" in str(e) or "rate limit" in str(e).lower():
                    error_type = "rate_limit"
                    
                logger.warning("Batched %s augmentation failed for batch of %d: %s", stage_name, len(current_batch), e)
                result.batches_failed += 1
                
                result.retry_telemetry.append({
                    "original_batch_size": len(initial_items),
                    "attempted_batch_size": len(current_batch),
                    "failure_type": error_type,
                    "success": False,
                    "duration_ms": duration,
                    "model": self.llm.model,
                    "stage": stage_name
                })
                
                # Use strategy to calculate subdivisions and prepend to queue
                next_batches = self.retry_strategy.calculate_next_attempts(current_batch, error_type)
                queue = next_batches + queue
            finally:
                if prefix_gate is not None and is_leader:
                    prefix_gate.mark_warm()
                
        # Return mapped list matching order of initial_items
        return [final_results_by_id.get(item["_node_id"]) for item in initial_items]

    def load_existing(self) -> Dict[str, AugmentationEntry]:
        """Load existing augmentations from disk."""
        entries: Dict[str, AugmentationEntry] = {}
        if self.augmented_path.exists():
            try:
                with open(self.augmented_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            d = json.loads(line)
                            entry = AugmentationEntry.from_dict(d)
                            entries[entry.node_id] = entry
            except Exception as e:
                logger.warning("Failed to load existing augmentations: %s", e)
        return entries

    def load_trace_nodes(self) -> List[Dict[str, Any]]:
        """Load trace nodes from the static trace index, applying live policy filter."""
        from prep.core.trace.loaders import load_filtered_trace_nodes

        return load_filtered_trace_nodes(
            index_dir=self.index_dir,
            repo_root=self.repo_root,
            warn_label="augmenter.load_trace_nodes",
        )

    def load_trace_edges(self) -> List[Dict[str, Any]]:
        """Load trace edges from the static trace index."""
        edges_path = self.index_dir / "trace_edges.jsonl"
        edges: List[Dict[str, Any]] = []
        if edges_path.exists():
            with open(edges_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        edges.append(json.loads(line))
        return edges

    def _should_skip(
        self,
        node: Dict[str, Any],
        existing: Dict[str, AugmentationEntry],
    ) -> bool:
        """Phase 134: skip a node iff it's already augmented AND the
        changeset says we should not process its file in this run.
        Replaces the pre-Phase-134 per-entry source-hash comparison."""
        node_id = node["id"]
        if node_id not in existing:
            return False  # never augmented → must process
        file_path = node.get("file_path", "")
        if not file_path:
            # Symbol-level node without a file_path; nothing to gate on.
            return True  # already in existing, no change signal → skip
        # T-S1.3: per-scope profile gate — catalogue disabled for this file's
        # profile means the file is permanently out of scope for this stage.
        # First-check so a rejected file never counts as "needs processing".
        gate = getattr(self, "profile_gate", None)
        if gate is not None and not gate.allows(file_path):
            return True
        return not self.should_process(file_path)

    def _needs_augmentation(
        self,
        node: Dict[str, Any],
        existing: Dict[str, AugmentationEntry],
    ) -> bool:
        """Check if a node needs (re-)augmentation.

        Phase 134: delegates to _should_skip (which uses the Changeset
        injected via self.changeset).
        """
        return not self._should_skip(node, existing)

    def _read_source_snippet(self, file_path: str, span: Optional[Dict[str, int]], max_chars: int = 2000) -> str:
        """Read source code for a symbol, limited to max_chars."""
        try:
            full_path = self.repo_root / file_path
            if not full_path.exists():
                return ""
            text = full_path.read_text(encoding="utf-8", errors="ignore")
            if span:
                lines = text.splitlines()
                start = max(0, span.get("start_line", 1) - 1)
                end = min(len(lines), span.get("end_line", len(lines)))
                snippet = "\n".join(lines[start:end])
            else:
                snippet = text
            return snippet[:max_chars]
        except Exception:
            return ""

    def _get_file_head(self, file_path: str, max_lines: int = 30) -> str:
        """Read the first N lines of a file."""
        try:
            full_path = self.repo_root / file_path
            if not full_path.exists():
                return ""
            text = full_path.read_text(encoding="utf-8", errors="ignore")
            lines = text.splitlines()[:max_lines]
            return "\n".join(lines)
        except Exception:
            return ""

    def _get_file_tail(self, file_path: str, max_lines: int = 20) -> str:
        """Read the last N lines of a file (for large file context)."""
        try:
            full_path = self.repo_root / file_path
            if not full_path.exists():
                return ""
            text = full_path.read_text(encoding="utf-8", errors="ignore")
            lines = text.splitlines()
            if len(lines) <= 60:
                return ""  # File is small enough that head covers it
            return "\n".join(lines[-max_lines:])
        except Exception:
            return ""

    def _get_strategic_excerpt(
        self,
        file_path: str,
        section_nodes: List[Dict[str, Any]],
        head_lines: int = 300,
        section_lines: int = 50,
        max_total: int = 1000,
    ) -> str:
        """Read head + top-ranked sections for strategic LLM input.

        Uses Rust-extracted section metadata (ref_count) to select the
        most important sections from the file, rather than blindly reading
        the first N lines.
        """
        try:
            full_path = self.repo_root / file_path
            if not full_path.exists():
                return ""
            text = full_path.read_text(encoding="utf-8", errors="ignore")
            lines = text.splitlines()
        except Exception:
            return ""

        # Always include the head
        head = lines[:head_lines]
        parts: List[tuple] = [("head", head)]
        budget = max_total - len(head)

        # Rank sections by importance (ref_count descending, then by depth)
        ranked = sorted(
            section_nodes,
            key=lambda s: (
                s.get("metadata", {}).get("ref_count", 0),
                s.get("metadata", {}).get("header_depth", 6),
            ),
            reverse=True,
        )

        for sec in ranked:
            if budget <= 0:
                break
            span = sec.get("span")
            if not span:
                continue
            start = span.get("start_line", 1) - 1  # 0-indexed
            if start < head_lines:
                continue  # already covered by head
            end = min(start + section_lines, span.get("end_line", start + section_lines))
            end = min(end, len(lines))
            chunk = lines[start:end]
            parts.append((sec.get("name", "section"), chunk))
            budget -= len(chunk)

        # Format with section markers so LLM knows these are excerpts
        output: List[str] = []
        for name, chunk in parts:
            if name != "head":
                output.append(f"--- [Section: {name}] ---")
            output.extend(chunk)
        return "\n".join(output)

    def _import_index(
        self,
        edges: List[Dict[str, Any]],
        nodes: Dict[str, Dict[str, Any]],
    ) -> Tuple[Dict[str, str], Dict[str, List[str]]]:
        """Build (file_path → file node id, node id → import names) once per graph.

        Cached against the *identity* of the exact `edges` / `nodes` objects
        it was built from.  Holding those references is what makes the `is`
        comparison sound — a freed object's ``id()`` can be reused, a live
        one's cannot.  A caller that passes a different graph gets a rebuild.

        `run()` drops the cache before it loads a fresh graph, so the
        retained references never outlive the augmentation pass.
        """
        cached = self._import_index_cache
        if cached is not None and cached[0] is edges and cached[1] is nodes:
            return cached[2], cached[3]

        # First file node wins for a given path — matches the `break` in the
        # original linear scan, which stopped at the first match in dict order.
        file_node_ids: Dict[str, str] = {}
        for nid, n in nodes.items():
            if n.get("kind") != "file":
                continue
            fp = n.get("file_path")
            if fp and fp not in file_node_ids:
                file_node_ids[fp] = nid

        imports_by_source: Dict[str, List[str]] = {}
        for e in edges:
            if e.get("kind") != "imports":
                continue
            imp = (e.get("metadata") or {}).get("import", "")
            if imp:
                imports_by_source.setdefault(e.get("source"), []).append(imp)

        self._import_index_cache = (edges, nodes, file_node_ids, imports_by_source)
        return file_node_ids, imports_by_source

    def _get_file_imports(self, file_path: str, edges: List[Dict[str, Any]], nodes: Dict[str, Dict[str, Any]]) -> str:
        """Get import statements for a file from trace edges.

        Reads a prebuilt index rather than rescanning `nodes` and `edges`.
        This is called once per symbol by the batched pre-filter, so the
        original per-call double scan was O(symbols × (nodes + edges)) —
        ~13 minutes of pure CPU on an 83k-node/119k-edge repo before the
        first LLM request went out.
        """
        file_node_ids, imports_by_source = self._import_index(edges, nodes)
        file_node_id = file_node_ids.get(file_path)
        if not file_node_id:
            return ""
        return ", ".join(imports_by_source.get(file_node_id, [])[:20])

    # ── Synthetic fallback entries ─────────────────────────────────
    #
    # When LLM augmentation fails for any reason (network, parse, empty
    # source), we still need an augmentation entry so that the knowledge
    # index covers every traced file.  These helpers derive a useful
    # summary from file metadata alone — no LLM call needed.

    @staticmethod
    def _infer_role_from_path(file_path: str) -> str:
        """Heuristic role from file path segments."""
        fp = file_path.lower()
        if "test" in fp:
            return "test"
        if "config" in fp or fp.endswith((".json", ".toml", ".yaml", ".yml", ".ini", ".env")):
            return "config"
        if "doc" in fp or fp.endswith((".md", ".rst", ".txt")):
            return "documentation"
        if any(seg in fp for seg in ("api/", "routes/", "router", "endpoint")):
            return "api"
        if any(seg in fp for seg in ("ui/", "component", "view", "page")):
            return "ui"
        if any(seg in fp for seg in ("script", "bin/", "cli")):
            return "script"
        if "model" in fp:
            return "model"
        return "internal"

    @staticmethod
    def _lang_label(file_path: str, language: str = "") -> str:
        """Human-readable language label from path or language field."""
        if language and language != "unknown":
            return language.capitalize()
        ext_map = {
            ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
            ".tsx": "TypeScript React", ".jsx": "JavaScript React",
            ".rs": "Rust", ".go": "Go", ".rb": "Ruby", ".java": "Java",
            ".swift": "Swift", ".md": "Markdown", ".json": "JSON",
            ".toml": "TOML", ".yaml": "YAML", ".yml": "YAML",
            ".css": "CSS", ".scss": "SCSS", ".html": "HTML",
            ".sh": "Shell", ".sql": "SQL",
        }
        for ext, label in ext_map.items():
            if file_path.endswith(ext):
                return label
        return "source"

    def _synthetic_entry(
        self,
        node: Dict[str, Any],
        reason: str = "llm_failure",
    ) -> AugmentationEntry:
        """Create a synthetic augmentation entry from file metadata.

        The summary is derived from the file path structure rather than
        an LLM call.  This guarantees every traced node gets an entry
        in trace_augmented.jsonl with a non-empty summary.
        """
        file_path = node.get("file_path", "")
        language = node.get("language", "")
        lang_label = self._lang_label(file_path, language)
        role = self._infer_role_from_path(file_path)
        kind = node.get("kind", "file")

        if kind == "symbol":
            name = node.get("name", os.path.basename(file_path))
            sym_type = node.get("metadata", {}).get("symbol_type", "symbol")
            summary = f"{lang_label} {sym_type} '{name}' in {file_path}"
        else:
            summary = f"{lang_label} {role} file at {file_path}"

        model_label = f"synthetic:{reason}"
        logger.debug(
            "File fell back to synthetic mode '%s' (no extractable text or LLM skipped): %s",
            model_label, file_path
        )
        return AugmentationEntry(
            node_id=node["id"],
            summary=summary,
            role=role,
            confidence=0.1,  # low confidence signals synthetic origin
            augmented_at=datetime.now(timezone.utc).isoformat(),
            model=model_label,
        )

    def _llm_generate_with_retry(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_retries: int = 2,
        label: str = "item",
    ) -> Tuple[str, int]:
        """Helper for robust single-item generation with retries.

        Returns (text, tokens_used).  Raises RuntimeError after max_retries
        or for immediate parsing failures that shouldn't be retried.  Logs
        the last exception.
        """
        from prep.core.llm_client import LLMRequestAborted
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError

        prompt_tokens = len(prompt) // 4
        num_predict, num_ctx, warnings = compute_optimal_settings(
            task=PipelineTask.AUGMENT,
            prompt_tokens=prompt_tokens,
            model=self.llm.model,
            think=False,
        )

        last_err: Optional[Exception] = None
        for attempt in range(1 + max_retries):
            try:
                # Phase 127: respect soft-holds.  Raise HoldPausedError
                # rather than retrying — the retry loop should not burn
                # attempts against a held endpoint.
                if self._hold_paused():
                    self._raise_hold_paused()

                return self.llm.generate(
                    prompt, system=system,
                    num_predict=num_predict, num_ctx=num_ctx,
                    think=False,
                    max_chars=TASK_MAX_CHARS["augmentation"],
                )
            except HoldPausedError:
                # Phase 127: pause is not a failure — bubble up so the
                # caller (augment_symbol / augment_file / run) can
                # checkpoint and exit cleanly.
                raise
            except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
                raise
            except Exception as e:
                last_err = e
                if attempt < max_retries:
                    wait = (attempt + 1)  # 1s, 2s
                    logger.info(
                        "LLM retry %d/%d for %s after error: %s (waiting %ds)",
                        attempt + 1, max_retries, label, e, wait,
                    )
                    time.sleep(wait)
        raise last_err  # type: ignore[misc]

    def augment_symbol(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> Optional[AugmentationEntry]:
        """Augment a single symbol node with LLM summary."""
        file_path = node.get("file_path", "")
        span = node.get("span")
        source = self._read_source_snippet(file_path, span)
        if not source:
            logger.debug("Empty source for symbol %s — using synthetic entry", node.get("name"))
            return self._synthetic_entry(node, reason="empty_source")

        imports = self._get_file_imports(file_path, edges, nodes_by_id)
        symbol_type = node.get("metadata", {}).get("symbol_type", "function")
        role_hint = "utility"  # default hint
        if "test" in file_path.lower() or "test" in node.get("name", "").lower():
            role_hint = "test"

        prompt = SYMBOL_SUMMARY_PROMPT.format(
            name=node.get("name", ""),
            symbol_type=symbol_type,
            file_path=file_path,
            start_line=span.get("start_line", 0) if span else 0,
            end_line=span.get("end_line", 0) if span else 0,
            source_code=source,
            imports=imports or "(none)",
            role_hint=role_hint,
        )

        try:
            text, tokens = self._llm_generate_with_retry(
                prompt, system=SYMBOL_SUMMARY_SYSTEM,
                label=node.get("name", "?"),
            )
        except HoldPausedError:
            # Phase 127: pause is not a failure — bubble up so run()
            # can checkpoint and exit cleanly without writing a
            # synthetic-llm_failure entry that masks the pause.
            raise
        except Exception as e:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                raise
            logger.warning("LLM call failed for %s after retries: %s", node.get("name"), e)
            return self._synthetic_entry(node, reason="llm_failure")

        parsed = _parse_json_response(text)
        if parsed is None:
            logger.warning("Failed to parse LLM response for %s — raw: %.200s", node.get("name"), text)
            return self._synthetic_entry(node, reason="parse_failure")

        role = parsed.get("role", "internal")
        if role not in VALID_ROLES:
            role = "internal"

        confidence = _parse_confidence(parsed.get("confidence"), 0.5)

        summary = str(parsed.get("summary", "")).strip()[:500]
        if not summary:
            # LLM returned valid JSON but empty summary — derive from metadata
            name = node.get("name", os.path.basename(file_path))
            sym_type = node.get("metadata", {}).get("symbol_type", "symbol")
            summary = f"{sym_type.capitalize()} '{name}' in {file_path}"

        return AugmentationEntry(
            node_id=node["id"],
            summary=summary,
            role=role,
            confidence=confidence,
            augmented_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model,
        )

    # Paths containing these segments are build output / not worth augmenting
    _SKIP_PATH_SEGMENTS = frozenset({
        "node_modules", ".next", "out/_next", "dist/", "build/",
        "__pycache__", ".tox", ".eggs", "vendor/bundle",
    })

    def _should_skip_file(self, file_path: str) -> bool:
        """Return True if this file is likely build output or minified."""
        fp_lower = file_path.lower()
        for seg in self._SKIP_PATH_SEGMENTS:
            if seg in fp_lower:
                return True
        # Skip minified JS/CSS (very long lines, no useful structure)
        if fp_lower.endswith((".min.js", ".min.css")):
            return True
        # Heuristic: filenames with content hashes (e.g. chunk-abc123.js)
        base = os.path.basename(fp_lower)
        if base.count("-") >= 1 and base.endswith(".js") and len(base) > 20:
            return True
        return False

    def _get_section_nodes_for_file(
        self,
        node_id: str,
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Get section nodes contained by a file node."""
        sections = []
        for e in edges:
            if e.get("source") == node_id and e.get("kind") == "contains":
                target = nodes_by_id.get(e["target"])
                if target and target.get("kind") == "section":
                    sections.append(target)
        return sections

    def _get_reference_targets(
        self,
        node_id: str,
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> List[str]:
        """Get file paths referenced by this node via 'references' edges."""
        targets = []
        for e in edges:
            if e.get("source") == node_id and e.get("kind") == "references":
                target = nodes_by_id.get(e["target"])
                if target:
                    targets.append(target.get("file_path", e["target"]))
        return targets

    def _get_link_targets(
        self,
        node_id: str,
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> List[str]:
        """Get file paths linked by this node via 'links_to' edges."""
        targets = []
        for e in edges:
            if e.get("source") == node_id and e.get("kind") == "links_to":
                target = nodes_by_id.get(e["target"])
                if target:
                    targets.append(target.get("file_path", e["target"]))
        return targets

    def _profile_for_file(self, file_path: str) -> str:
        """Resolve the pipeline profile for *file_path* (T-S2.1).

        Uses the injected ProfileGate when present (worker path); returns
        ``"code"`` otherwise so non-worker callers and projects without
        profiled scopes keep the legacy is_markdown / code dispatch.
        """
        gate = getattr(self, "profile_gate", None)
        if gate is None:
            return "code"
        try:
            return gate.profile_for_path(file_path)
        except Exception:  # pragma: no cover - gate must never break augmentation
            logger.debug("profile resolution failed for %s", file_path, exc_info=True)
            return "code"

    def augment_file(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> Optional[AugmentationEntry]:
        """Augment a file node with LLM role classification.

        Profile-keyed (T-S2.1): prose_docs → reference-doc prompt,
        system_config → config prompt, code (or no gate) → legacy
        is_markdown / code dispatch (unchanged for unscoped projects).
        """
        file_path = node.get("file_path", "")
        if self._should_skip_file(file_path):
            # Skip build output files entirely
            logger.debug("Skipping build output file %s", file_path)
            return None

        # T-S2.1: profile-keyed prompt selection. prose_docs → reference-doc
        # prompt, system_config → config prompt, code (or no gate) → the
        # legacy is_markdown / code split (unchanged for every existing
        # project with no profiled scopes).
        profile = self._profile_for_file(file_path)
        if profile == "prose_docs":
            return self._augment_refdoc_file(node, edges, nodes_by_id)
        if profile == "system_config":
            return self._augment_config_file(node, edges, nodes_by_id)

        is_markdown = node.get("language") == "markdown" or file_path.endswith((".md", ".markdown"))

        if is_markdown:
            return self._augment_markdown_file(node, edges, nodes_by_id)
        else:
            return self._augment_code_file(node, edges, nodes_by_id)

    def _augment_code_file(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> Optional[AugmentationEntry]:
        """Augment a code file node with LLM role classification."""
        file_path = node.get("file_path", "")
        head = self._get_file_head(file_path)
        if not head:
            # Skip empty files (e.g. __init__.py) entirely to avoid noise
            logger.debug("Empty file head for %s — skipping augmentation", file_path)
            return None

        # Find symbols in this file
        symbol_names = []
        for e in edges:
            if e.get("source") == node["id"] and e.get("kind") == "contains":
                target = nodes_by_id.get(e["target"])
                if target and target.get("kind") == "symbol":
                    symbol_names.append(target.get("name", ""))

        imports = self._get_file_imports(file_path, edges, nodes_by_id)

        # Phase 73: Include tail lines for large files so the LLM sees
        # the public API / main entry point, not just imports.
        tail = self._get_file_tail(file_path, max_lines=20)
        tail_section = ""
        if tail:
            tail_section = f"\nLast 20 lines:\n```\n{tail}\n```\n"

        prompt = FILE_ROLE_PROMPT.format(
            file_path=file_path,
            symbol_names=", ".join(symbol_names[:30]) or "(none)",
            imports=imports or "(none)",
            content_label="First 30 lines",
            head=head,
            tail_section=tail_section,
        )

        try:
            text, tokens = self._llm_generate_with_retry(
                prompt, system=FILE_ROLE_SYSTEM,
                label=file_path,
            )
        except HoldPausedError:
            # Phase 127: pause is not a failure — bubble up so run()
            # can checkpoint and exit cleanly.
            raise
        except Exception as e:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                raise
            logger.warning("LLM call failed for file %s after retries: %s", file_path, e)
            return self._synthetic_entry(node, reason="llm_failure")

        parsed = _parse_json_response(text)
        if parsed is None:
            logger.warning("Failed to parse LLM response for file %s — raw: %.200s", file_path, text)
            return self._synthetic_entry(node, reason="parse_failure")

        role = parsed.get("role", "utility")
        if role not in VALID_ROLES:
            role = "utility"

        confidence = _parse_confidence(parsed.get("confidence"), 0.5)

        related = parsed.get("related_files")
        if isinstance(related, list):
            related = [str(r) for r in related[:5]]
        else:
            related = None

        summary = str(parsed.get("summary", "")).strip()[:500]
        if not summary:
            summary = f"Source file at {file_path}"

        return AugmentationEntry(
            node_id=node["id"],
            summary=summary,
            role=role,
            confidence=confidence,
            augmented_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model,
            related_files=related,
        )

    def _augment_markdown_file(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> Optional[AugmentationEntry]:
        """Augment a markdown file with doc-specific prompt and strategic excerpts."""
        file_path = node.get("file_path", "")
        node_id = node["id"]

        # Get section nodes for strategic excerpt ranking
        section_nodes = self._get_section_nodes_for_file(node_id, edges, nodes_by_id)
        section_names = [s.get("name", "") for s in section_nodes]

        # Get Rust-extracted cross-references
        file_refs = self._get_reference_targets(node_id, edges, nodes_by_id)
        link_targets = self._get_link_targets(node_id, edges, nodes_by_id)

        # Strategic excerpt: head + top-ranked sections
        if section_nodes:
            content = self._get_strategic_excerpt(file_path, section_nodes)
            content_label = f"Strategic excerpt ({node.get('metadata', {}).get('line_count', '?')} total lines)"
        else:
            content = self._get_file_head(file_path, max_lines=100)
            content_label = "First 100 lines"

        if not content:
            # Skip empty docs entirely
            logger.debug("Empty content for doc %s — skipping augmentation", file_path)
            return None

        prompt = DOC_ROLE_PROMPT.format(
            file_path=file_path,
            section_names=", ".join(section_names[:20]) or "(none)",
            file_refs=", ".join(file_refs[:15]) or "(none)",
            link_targets=", ".join(link_targets[:15]) or "(none)",
            content_label=content_label,
            content=content,
        )

        try:
            text, tokens = self._llm_generate_with_retry(
                prompt, system=DOC_ROLE_SYSTEM,
                label=file_path,
            )
        except HoldPausedError:
            # Phase 127: pause is not a failure — bubble up so run()
            # can checkpoint and exit cleanly.
            raise
        except Exception as e:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                raise
            logger.warning("LLM call failed for doc %s after retries: %s", file_path, e)
            return self._synthetic_entry(node, reason="llm_failure")

        parsed = _parse_json_response(text)
        if parsed is None:
            logger.warning("Failed to parse LLM response for doc %s — raw: %.200s", file_path, text)
            return self._synthetic_entry(node, reason="parse_failure")

        role = parsed.get("role", "documentation")
        if role not in VALID_ROLES:
            role = "documentation"

        confidence = _parse_confidence(parsed.get("confidence"), 0.5)

        doc_type = parsed.get("doc_type")
        if doc_type not in VALID_DOC_TYPES:
            doc_type = None

        doc_status = parsed.get("doc_status")
        if doc_status not in VALID_DOC_STATUSES:
            doc_status = None

        related = parsed.get("related_files")
        if isinstance(related, list):
            related = [str(r) for r in related[:5]]
        else:
            related = None

        summary = str(parsed.get("summary", "")).strip()[:500]
        if not summary:
            summary = f"Documentation file at {file_path}"

        return AugmentationEntry(
            node_id=node["id"],
            summary=summary,
            role=role,
            confidence=confidence,
            augmented_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model,
            related_files=related,
            doc_type=doc_type,
            doc_status=doc_status,
        )

    def _augment_refdoc_file(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> Optional[AugmentationEntry]:
        """Augment a reference-doc file (prose_docs profile) with the
        REFDOC prompt: doc_type ∈ {man_page, handbook_chapter, guide,
        formula, faq, reference}, no doc_status, SEE ALSO → related_files.
        (T-S2.1)"""
        file_path = node.get("file_path", "")
        node_id = node["id"]

        section_nodes = self._get_section_nodes_for_file(node_id, edges, nodes_by_id)
        section_names = [s.get("name", "") for s in section_nodes]
        # SEE ALSO / cross-references: union of backtick-mentioned file
        # refs and [text](path) link targets the Rust parser already emitted.
        file_refs = self._get_reference_targets(node_id, edges, nodes_by_id)
        link_targets = self._get_link_targets(node_id, edges, nodes_by_id)
        cross_refs = list(dict.fromkeys(file_refs + link_targets))  # dedupe, keep order

        if section_nodes:
            content = self._get_strategic_excerpt(file_path, section_nodes)
            content_label = f"Strategic excerpt ({node.get('metadata', {}).get('line_count', '?')} total lines)"
        else:
            content = self._get_file_head(file_path, max_lines=100)
            content_label = "First 100 lines"

        if not content:
            logger.debug("Empty content for refdoc %s — skipping augmentation", file_path)
            return None

        prompt = REFDOC_ROLE_PROMPT.format(
            file_path=file_path,
            section_names=", ".join(section_names[:20]) or "(none)",
            cross_refs=", ".join(cross_refs[:15]) or "(none)",
            content_label=content_label,
            content=content,
        )

        try:
            text, tokens = self._llm_generate_with_retry(
                prompt, system=REFDOC_ROLE_SYSTEM,
                label=file_path,
            )
        except HoldPausedError:
            raise
        except Exception as e:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                raise
            logger.warning("LLM call failed for refdoc %s after retries: %s", file_path, e)
            return self._synthetic_entry(node, reason="llm_failure")

        parsed = _parse_json_response(text)
        if parsed is None:
            logger.warning("Failed to parse LLM response for refdoc %s — raw: %.200s", file_path, text)
            return self._synthetic_entry(node, reason="parse_failure")

        confidence = _parse_confidence(parsed.get("confidence"), 0.5)

        doc_type = parsed.get("doc_type")
        if doc_type not in VALID_REFDOC_TYPES:
            doc_type = None

        related = parsed.get("related_files")
        if isinstance(related, list):
            related = [str(r) for r in related[:8]]
        else:
            related = None

        summary = str(parsed.get("summary", "")).strip()[:500]
        if not summary:
            summary = f"Reference document at {file_path}"

        return AugmentationEntry(
            node_id=node["id"],
            summary=summary,
            role="documentation",
            confidence=confidence,
            augmented_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model,
            related_files=related,
            doc_type=doc_type,
            # REFDOC entries have no lifecycle status — leave doc_status unset.
        )

    def _augment_config_file(
        self,
        node: Dict[str, Any],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
    ) -> Optional[AugmentationEntry]:
        """Augment a system-config file (system_config profile) with the
        CONFIG prompt: what it controls, which service it configures, and a
        risk/sensitivity note, folded into the summary. (T-S2.1)"""
        file_path = node.get("file_path", "")
        node_id = node["id"]

        section_nodes = self._get_section_nodes_for_file(node_id, edges, nodes_by_id)
        section_names = [s.get("name", "") for s in section_nodes]

        content = self._get_file_head(file_path, max_lines=120)
        content_label = "First 120 lines"
        if not content:
            logger.debug("Empty content for config %s — skipping augmentation", file_path)
            return None

        prompt = CONFIG_ROLE_PROMPT.format(
            file_path=file_path,
            section_names=", ".join(section_names[:20]) or "(none)",
            content_label=content_label,
            content=content,
        )

        try:
            text, tokens = self._llm_generate_with_retry(
                prompt, system=CONFIG_ROLE_SYSTEM,
                label=file_path,
            )
        except HoldPausedError:
            raise
        except Exception as e:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                raise
            logger.warning("LLM call failed for config %s after retries: %s", file_path, e)
            return self._synthetic_entry(node, reason="llm_failure")

        parsed = _parse_json_response(text)
        if parsed is None:
            logger.warning("Failed to parse LLM response for config %s — raw: %.200s", file_path, text)
            return self._synthetic_entry(node, reason="parse_failure")

        confidence = _parse_confidence(parsed.get("confidence"), 0.5)

        related = parsed.get("related_files")
        if isinstance(related, list):
            related = [str(r) for r in related[:5]]
        else:
            related = None

        summary = str(parsed.get("summary", "")).strip()[:500]
        if not summary:
            summary = f"System configuration file at {file_path}"

        return AugmentationEntry(
            node_id=node["id"],
            summary=summary,
            role="config",
            confidence=confidence,
            augmented_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model,
            related_files=related,
        )

    def _augment_symbols_batched(
        self,
        symbol_nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        augmented: Dict[str, "AugmentationEntry"],
        result: "AugmentResult",
        done: int,
        total_work: int,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        cancel_token: Optional[Any] = None,
    ) -> int:
        """Process symbol nodes in batches using batched prompts.

        Pre-filters symbols with empty source to synthetic entries.
        Returns the updated 'done' counter.
        """
        from .batch_profiles import BatchStage
        from .batch_prompts import (
            BATCHED_SYMBOL_SYSTEM,
            build_batched_symbol_prompt,
            get_structured_schema,
        )
        from .batch_strategy import BatchedResponseParser

        batch_size = self._batch_profile.batch_size(BatchStage.CATALOGUE_SYMBOL)
        logger.info(
            "Batched symbol augmentation: %d symbols, batch_size=%d (%s profile)",
            len(symbol_nodes), batch_size, self._batch_profile.name.value,
        )

        symbol_schema = get_structured_schema("catalogue_symbol")

        # Pre-filter: skip symbols with empty source (use synthetic directly)
        batchable = []
        for node in symbol_nodes:
            file_path = node.get("file_path", "")
            span = node.get("span")
            # Use smaller snippet for batching (1200 chars vs 2000) to fit more per batch
            source = self._read_source_snippet(file_path, span, max_chars=1200)
            if not source:
                entry = self._synthetic_entry(node, reason="empty_source")
                augmented[entry.node_id] = entry
                result.synthetic += 1
                done += 1
                if progress_callback:
                    progress_callback("augment_symbols", done, total_work)
                continue

            imports = self._get_file_imports(file_path, edges, nodes_by_id)
            symbol_type = node.get("metadata", {}).get("symbol_type", "function")
            role_hint = "utility"
            if "test" in file_path.lower() or "test" in node.get("name", "").lower():
                role_hint = "test"

            batchable.append({
                "name": node.get("name", ""),
                "symbol_type": symbol_type,
                "file_path": file_path,
                "start_line": span.get("start_line", 0) if span else 0,
                "end_line": span.get("end_line", 0) if span else 0,
                "source_code": source,
                "imports": imports or "(none)",
                "role_hint": role_hint,
                "_node": node,
                "_node_id": node["id"],
            })

        if not batchable:
            return done

        logger.info(
            "Batched symbol augmentation: %d batchable symbols (%d pre-filtered to synthetic)",
            len(batchable), len(symbol_nodes) - len(batchable),
        )

        # Build batch payloads
        batches = []
        for batch_start in range(0, len(batchable), batch_size):
            batches.append(batchable[batch_start:batch_start + batch_size])

        from .batch_profiles import get_batch_concurrency
        _concurrency = get_batch_concurrency(
            self.llm.provider,
            model=self.llm.model,
            endpoint_id=getattr(self.llm, "endpoint_id", None),
        )

        def _call_symbol_batch(items):
            return self._process_with_exploratory_fallback(
                initial_items=items,
                prompt_builder_fn=build_batched_symbol_prompt,
                system_msg=BATCHED_SYMBOL_SYSTEM,
                schema=symbol_schema,
                result=result,
                stage_name="symbol",
            )

        # Dispatch batches concurrently (or sequentially for concurrency=1)
        checkpoint_interval = _get_checkpoint_interval()

        def _iter_batch_results():
            """Yield (items, reordered) pairs — sequential or concurrent."""
            if _concurrency <= 1 or len(batches) <= 1:
                # Sequential fast-path: no ThreadPoolExecutor needed.
                # Prevents thread accumulation for cloud models (F-59).
                for batch_items in batches:
                    if cancel_token and cancel_token.is_cancelled:
                        logger.info("Symbol batching paused/cancelled at %d/%d — flushing", done, total_work)
                        self._write_augmentations(augmented)
                        cancel_token.raise_if_cancelled()
                    try:
                        yield batch_items, _call_symbol_batch(batch_items)
                    except HoldPausedError:
                        # Phase 127: bubble up so run() can checkpoint.
                        raise
                    except Exception as e:
                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                        if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                            self._write_augmentations(augmented)
                            if cancel_token:
                                cancel_token.raise_if_cancelled()
                            raise
                        logger.warning("Symbol batch failed: %s", e)
                        yield batch_items, [None] * len(batch_items)
            else:
                with ThreadPoolExecutor(max_workers=min(_concurrency, len(batches))) as pool:
                    future_to_items = {
                        pool.submit(_call_symbol_batch, items): items
                        for items in batches
                    }
                    for future in as_completed(future_to_items):
                        if cancel_token and cancel_token.is_cancelled:
                            logger.info("Symbol batching paused/cancelled at %d/%d — flushing", done, total_work)
                            self._write_augmentations(augmented)
                            pool.shutdown(wait=False, cancel_futures=True)
                            cancel_token.raise_if_cancelled()
                        batch_items = future_to_items[future]
                        try:
                            yield batch_items, future.result()
                        except HoldPausedError:
                            # Phase 127: bubble up so run() can checkpoint.
                            raise
                        except Exception as e:
                            from prep.core.llm_client import LLMRequestAborted
                            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                self._write_augmentations(augmented)
                                if cancel_token:
                                    cancel_token.raise_if_cancelled()
                                raise
                            logger.warning("Symbol batch future failed: %s", e)
                            yield batch_items, [None] * len(batch_items)

        for items, reordered in _iter_batch_results():

            for idx, item in enumerate(items):
                node = item["_node"]
                nid = item["_node_id"]
                file_path = item["file_path"]
                parsed = reordered[idx] if idx < len(reordered) else None

                if parsed:
                    role = parsed.get("role", "internal")
                    if role not in VALID_ROLES:
                        role = "internal"
                    summary = str(parsed.get("summary", "")).strip()[:500]
                    if not summary:
                        name = node.get("name", os.path.basename(file_path))
                        sym_type = node.get("metadata", {}).get("symbol_type", "symbol")
                        summary = f"{sym_type.capitalize()} '{name}' in {file_path}"
                    entry = AugmentationEntry(
                        node_id=nid,
                        summary=summary,
                        role=role,
                        confidence=_parse_confidence(parsed.get("confidence"), 0.7),
                        augmented_at=datetime.now(timezone.utc).isoformat(),
                        model=self.llm.model,
                    )
                    augmented[nid] = entry
                    result.augmented += 1
                else:
                    entry = self._synthetic_entry(node, reason="batch_parse_failure")
                    augmented[nid] = entry
                    result.synthetic += 1
                done += 1

            if progress_callback:
                progress_callback("augment_symbols", done, total_work)

            # Checkpoint after each batch completes
            if done % checkpoint_interval < len(items):
                self._write_augmentations(augmented)

            logger.info(
                "Batched symbol augmentation: %d/%d done (batch of %d -> %d parsed)",
                done, total_work, len(items), len(reordered),
            )

        return done

    def _run_profile_doc_batches(
        self,
        doc_nodes: List[Dict[str, Any]],
        *,
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        augmented: Dict[str, "AugmentationEntry"],
        result: "AugmentResult",
        done: int,
        total_work: int,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        cancel_token: Optional[Any] = None,
        _concurrency: int = 1,
        batch_size: int = 1,
        prompt_builder: Any,
        system_msg: str,
        schema: Any,
        stage_name: str,
        build_item: Callable[[Dict[str, Any]], Dict[str, Any]],
        make_entry: Callable[[Dict[str, Any], str, Dict[str, Any]], "AugmentationEntry"],
    ) -> int:
        """Generic batched-doc dispatcher for a profile-homogeneous doc group
        (T-S2.1). Shared by the prose_docs (refdoc) and system_config (config)
        catalogue paths; code-profile docs stay on the inline legacy
        batched-doc block. Returns the updated ``done`` counter.
        """
        if not doc_nodes:
            return done
        batches: List[List[Dict[str, Any]]] = []
        for batch_start in range(0, len(doc_nodes), batch_size):
            batch = doc_nodes[batch_start:batch_start + batch_size]
            batches.append([build_item(node) for node in batch])

        def _call(items):
            return self._process_with_exploratory_fallback(
                initial_items=items,
                prompt_builder_fn=prompt_builder,
                system_msg=system_msg,
                schema=schema,
                result=result,
                stage_name=stage_name,
            )

        def _iter():
            if _concurrency <= 1 or len(batches) <= 1:
                for batch_items in batches:
                    try:
                        yield batch_items, _call(batch_items)
                    except HoldPausedError:
                        raise
                    except Exception as e:
                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                        if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                            raise
                        logger.warning("%s batch failed: %s", stage_name, e)
                        yield batch_items, [None] * len(batch_items)
            else:
                with ThreadPoolExecutor(max_workers=min(_concurrency, len(batches))) as pool:
                    future_to_items = {pool.submit(_call, items): items for items in batches}
                    for future in as_completed(future_to_items):
                        batch_items = future_to_items[future]
                        try:
                            yield batch_items, future.result()
                        except HoldPausedError:
                            raise
                        except Exception as e:
                            from prep.core.llm_client import LLMRequestAborted
                            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                raise
                            logger.warning("%s batch future failed: %s", stage_name, e)
                            yield batch_items, [None] * len(batch_items)

        logger.info(
            "Batched %s augmentation: %d files, batch_size=%d",
            stage_name, len(doc_nodes), batch_size,
        )
        for items, results_list in _iter():
            for idx, item in enumerate(items):
                node = item["_node"]
                nid = item["_node_id"]
                parsed = results_list[idx] if idx < len(results_list) else None
                if parsed:
                    augmented[nid] = make_entry(node, item["file_path"], parsed)
                    result.augmented += 1
                else:
                    augmented[nid] = self._synthetic_entry(node, reason="batch_parse_failure")
                    result.synthetic += 1
                done += 1
            if progress_callback:
                progress_callback("augment_files", done, total_work)
            logger.info(
                "Batched %s augmentation: %d/%d done (batch of %d → %d parsed)",
                stage_name, done, total_work, len(items), len(results_list),
            )
            if cancel_token and cancel_token.is_cancelled:
                logger.info("%s batching paused/cancelled at %d/%d — flushing", stage_name, done, total_work)
                self._write_augmentations(augmented)
                cancel_token.raise_if_cancelled()
        return done

    def _augment_files_batched(
        self,
        file_nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
        nodes_by_id: Dict[str, Dict[str, Any]],
        augmented: Dict[str, "AugmentationEntry"],
        result: "AugmentResult",
        done: int,
        total_work: int,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        cancel_token: Optional[Any] = None,
    ) -> int:
        """Process file nodes in batches using batched prompts.

        Returns the updated 'done' counter.
        """
        from .batch_profiles import BatchStage
        from .batch_prompts import (
            BATCHED_FILE_SYSTEM,
            BATCHED_DOC_SYSTEM,
            BATCHED_REFDOC_SYSTEM,
            BATCHED_CONFIG_SYSTEM,
            BATCHED_NARRATIVE_SYSTEM,
            build_batched_file_prompt,
            build_batched_doc_prompt,
            build_batched_refdoc_prompt,
            build_batched_config_prompt,
            build_batched_narrative_prompt,
            get_structured_schema,
        )
        from .batch_strategy import BatchedResponseParser
        from .content_class import ContentClass, classify_nodes

        from .model_capabilities import resolve_caps
        from .prompt_budget import budget_for_client, output_bounded_max_items, pack_batches_by_budget

        caps = resolve_caps(
            getattr(self.llm, "endpoint_id", None),
            self.llm.model,
            provider=self.llm.provider,
            endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
        )
        budget = budget_for_client(self.llm, 4096)

        batch_size = self._batch_profile.batch_size(BatchStage.CATALOGUE_FILE)
        win = budget.window_tokens or 0
        out_bound_items = output_bounded_max_items(
            caps, 400, fallback_items=batch_size, hard_cap=100,
        )
        if win >= 250_000 and caps.max_output and caps.max_output > 0:
            code_max_items = out_bound_items
        elif caps.max_output and caps.max_output > 0:
            code_max_items = min(batch_size, out_bound_items)
        else:
            code_max_items = batch_size
        logger.info(
            "Batched file augmentation: %d files, max_items=%d (%s profile)",
            len(file_nodes), code_max_items, self._batch_profile.name.value,
        )

        file_schema = get_structured_schema("catalogue_file")
        doc_schema = get_structured_schema("catalogue_doc")
        narrative_schema = get_structured_schema("catalogue_narrative")

        # Phase 53: 3-way content classification replaces binary is_md split
        classified = classify_nodes(file_nodes)
        code_files = classified.get(ContentClass.STRUCTURED_CODE, [])
        doc_files = classified.get(ContentClass.STRUCTURED_DOCS, [])
        narrative_files = classified.get(ContentClass.UNSTRUCTURED_NARRATIVE, [])

        # T-S2.1: split structured docs by pipeline profile. The code-profile
        # docs stay on the existing batched-doc path below (unchanged). The
        # prose_docs (reference) and system_config groups get their own
        # batched prompts and an EXPLICIT, content-aware batch size (not the
        # generic catalogue_file//5 heuristic) so the prose corpus cost is
        # controlled by design (M3 cost correction). Halbert's scopes are
        # disjoint, so these groups are homogeneous in practice.
        refdoc_files: List[Dict[str, Any]] = []
        config_files: List[Dict[str, Any]] = []
        if doc_files:
            _code_docs: List[Dict[str, Any]] = []
            for _n in doc_files:
                _prof = self._profile_for_file(_n.get("file_path", ""))
                if _prof == "prose_docs":
                    refdoc_files.append(_n)
                elif _prof == "system_config":
                    config_files.append(_n)
                else:
                    _code_docs.append(_n)
            doc_files = _code_docs

        # Process code files in batches (concurrent batch dispatch for cloud APIs)
        from .batch_profiles import get_batch_concurrency
        from .prefix_gate import PrefixCacheGate, make_cache_key
        _concurrency = get_batch_concurrency(
            self.llm.provider,
            model=self.llm.model,
            endpoint_id=getattr(self.llm, "endpoint_id", None),
        )
        shared_tree_prefix = ""
        if win >= 250_000 and _concurrency > 1:
            tree_paths = sorted(
                n.get("file_path", "")
                for n in nodes_by_id.values()
                if n.get("kind") == "file" and n.get("file_path")
            )
            if tree_paths:
                tree_cap = min(64_000 if win >= 1_000_000 else 20_000, int(budget.input_budget_chars * 0.08))
                tree_lines: List[str] = ["--- REPOSITORY FILE TREE (shared context) ---"]
                used_tree = len(tree_lines[0])
                for p_tree in tree_paths:
                    line = f"- {p_tree}"
                    if used_tree + len(line) + 1 > tree_cap:
                        break
                    tree_lines.append(line)
                    used_tree += len(line) + 1
                shared_tree_prefix = "\n".join(tree_lines)
        aug_cache_key = (
            make_cache_key("augment", getattr(self, "project_id", "") or "proj", shared_tree_prefix)
            if shared_tree_prefix
            else None
        )
        abort_fn = getattr(self.llm, "_abort_requested", None)
        aug_gate = (
            PrefixCacheGate(
                enabled=len(shared_tree_prefix) >= 8_000,
                abort_check=abort_fn if callable(abort_fn) else None,
            )
            if shared_tree_prefix
            else None
        )
        tree_overhead_tok = max(0, int(len(shared_tree_prefix) / max(1.0, budget.chars_per_token)))

        # Pre-build all code payloads, scaling source excerpt for large windows
        large_win = bool(budget.window_tokens and budget.window_tokens >= 200_000)
        head_lines = 4000 if (budget.window_tokens and budget.window_tokens >= 1_000_000) else (600 if large_win else 30)
        per_code_char_cap = max(8_000, int(budget.input_budget * 0.15 * budget.chars_per_token))
        code_items = []
        for node in code_files:
            fp = node.get("file_path", "")
            nid = node["id"]
            symbol_names = ", ".join(
                n.get("name", "")
                for n in nodes_by_id.values()
                if n.get("kind") == "symbol"
                and n.get("file_path") == fp
            )[:2000 if large_win else 500]
            imports = self._get_file_imports(fp, edges, nodes_by_id)
            head = self._get_file_head(fp, max_lines=head_lines)[:per_code_char_cap]
            tail = "" if large_win else self._get_file_tail(fp, max_lines=20)
            tail_section = f"\nLast 20 lines:\n```\n{tail}\n```\n" if tail else ""
            code_items.append({
                "file_path": fp,
                "symbol_names": symbol_names,
                "imports": imports,
                "content_label": "Source code" if large_win else "First 30 lines",
                "head": head,
                "tail_section": tail_section,
                "_node": node,
                "_node_id": nid,
            })

        code_batches = pack_batches_by_budget(
            code_items,
            lambda it: max(
                40,
                int((len(it["head"]) + len(it["tail_section"]) + len(it["symbol_names"]) + len(it["imports"]) + 200) / max(1.0, budget.chars_per_token)),
            ),
            input_budget=budget.input_budget,
            fixed_overhead_tokens=tree_overhead_tok + 1500,
            max_items=code_max_items,
        )

        def _call_code_batch(items):
            return self._process_with_exploratory_fallback(
                initial_items=items,
                prompt_builder_fn=build_batched_file_prompt,
                system_msg=BATCHED_FILE_SYSTEM,
                schema=file_schema,
                result=result,
                stage_name="code_file",
                shared_prefix=shared_tree_prefix,
                cache_key=aug_cache_key,
                prefix_gate=aug_gate,
            )

        # Dispatch batches concurrently (or sequentially for concurrency=1)
        def _iter_code_batch_results():
            if _concurrency <= 1 or len(code_batches) <= 1:
                for batch_items in code_batches:
                    try:
                        yield batch_items, _call_code_batch(batch_items)
                    except HoldPausedError:
                        # Phase 127: bubble up so run() can checkpoint.
                        raise
                    except Exception as e:
                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                        if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                            raise
                        logger.warning("Code batch failed: %s", e)
                        yield batch_items, [None] * len(batch_items)
            else:
                with ThreadPoolExecutor(max_workers=min(_concurrency, len(code_batches))) as pool:
                    future_to_items = {
                        pool.submit(_call_code_batch, items): items
                        for items in code_batches
                    }
                    for future in as_completed(future_to_items):
                        batch_items = future_to_items[future]
                        try:
                            yield batch_items, future.result()
                        except HoldPausedError:
                            # Phase 127: bubble up so run() can checkpoint.
                            raise
                        except Exception as e:
                            from prep.core.llm_client import LLMRequestAborted
                            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                raise
                            logger.warning("Code batch future failed: %s", e)
                            yield batch_items, [None] * len(batch_items)

        for items, results_list in _iter_code_batch_results():

            for idx, item in enumerate(items):
                node = item["_node"]
                nid = item["_node_id"]
                fp = item["file_path"]
                parsed = results_list[idx] if idx < len(results_list) else None

                if parsed:
                    entry = AugmentationEntry(
                        node_id=nid,
                        summary=str(parsed.get("summary", ""))[:500],
                        role=parsed.get("role", self._infer_role_from_path(fp)),
                        confidence=_parse_confidence(parsed.get("confidence"), 0.7),
                        augmented_at=datetime.now(timezone.utc).isoformat(),
                        model=self.llm.model,
                        related_files=parsed.get("related_files", [])[:5],
                    )
                    augmented[nid] = entry
                    result.augmented += 1
                else:
                    entry = self._synthetic_entry(node, reason="batch_parse_failure")
                    augmented[nid] = entry
                    result.synthetic += 1
                done += 1

            if progress_callback:
                progress_callback("augment_files", done, total_work)

            logger.info(
                "Batched file augmentation: %d/%d done (batch of %d → %d parsed)",
                done, total_work, len(items), len(results_list),
            )

            # Cooperative cancel check between batches
            if cancel_token and cancel_token.is_cancelled:
                logger.info("File batching paused/cancelled at %d/%d — flushing", done, total_work)
                self._write_augmentations(augmented)
                cancel_token.raise_if_cancelled()

        # Process doc files in token-packed batches
        doc_batch_size = max(1, batch_size // 5)  # Docs are bigger
        per_doc_char_cap = max(8_000, int(budget.input_budget * 0.25 * budget.chars_per_token))

        doc_items_all = []
        for node in doc_files:
            fp = node.get("file_path", "")
            nid = node["id"]
            section_nodes = [
                nodes_by_id[e["target"]]
                for e in edges
                if e.get("source") == nid
                and e.get("kind") == "contains"
                and e.get("target", "") in nodes_by_id
                and nodes_by_id[e["target"]].get("kind") == "section"
            ]
            section_names = [s.get("name", "") for s in section_nodes]
            if win >= 1_000_000:
                content = self._get_strategic_excerpt(
                    fp, section_nodes, head_lines=2500, section_lines=200, max_total=8000,
                )[:per_doc_char_cap]
            elif large_win:
                content = self._get_strategic_excerpt(
                    fp, section_nodes, head_lines=800, section_lines=100, max_total=3000,
                )[:per_doc_char_cap]
            else:
                content = self._get_strategic_excerpt(fp, section_nodes)[:per_doc_char_cap]
            file_refs = ", ".join(
                e.get("target", "").replace("file:", "")
                for e in edges
                if e.get("source") == nid and e.get("kind") == "references"
            )[:1200 if large_win else 300]
            link_targets = ", ".join(
                e.get("target", "").replace("file:", "")
                for e in edges
                if e.get("source") == nid and e.get("kind") == "links_to"
            )[:1200 if large_win else 300]
            doc_items_all.append({
                "file_path": fp,
                "section_names": ", ".join(section_names[:60 if large_win else 20]) or "(none)",
                "file_refs": file_refs or "(none)",
                "link_targets": link_targets or "(none)",
                "content_label": "Content excerpt",
                "content": content,
                "_node": node,
                "_node_id": nid,
            })

        doc_out_items = output_bounded_max_items(
            caps, 500, fallback_items=doc_batch_size, hard_cap=80,
        )
        eff_doc_items = (
            doc_out_items
            if (win >= 250_000 and caps.max_output and caps.max_output > 0)
            else doc_batch_size
        )
        doc_batches = pack_batches_by_budget(
            doc_items_all,
            lambda it: max(
                60,
                int((len(it["content"]) + len(it["section_names"]) + len(it["file_refs"]) + 200) / max(1.0, budget.chars_per_token)),
            ),
            input_budget=budget.input_budget,
            fixed_overhead_tokens=tree_overhead_tok + 1500,
            max_items=eff_doc_items,
        )

        def _call_doc_batch(items):
            return self._process_with_exploratory_fallback(
                initial_items=items,
                prompt_builder_fn=build_batched_doc_prompt,
                system_msg=BATCHED_DOC_SYSTEM,
                schema=doc_schema,
                result=result,
                stage_name="doc_file",
                shared_prefix=shared_tree_prefix,
                cache_key=aug_cache_key,
                prefix_gate=aug_gate,
            )

        def _iter_doc_batch_results():
            if _concurrency <= 1 or len(doc_batches) <= 1:
                for batch_items in doc_batches:
                    try:
                        yield batch_items, _call_doc_batch(batch_items)
                    except HoldPausedError:
                        # Phase 127: bubble up so run() can checkpoint.
                        raise
                    except Exception as e:
                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                        if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                            raise
                        logger.warning("Doc batch failed: %s", e)
                        yield batch_items, [None] * len(batch_items)
            else:
                with ThreadPoolExecutor(max_workers=min(_concurrency, len(doc_batches))) as pool:
                    future_to_items = {
                        pool.submit(_call_doc_batch, items): items
                        for items in doc_batches
                    }
                    for future in as_completed(future_to_items):
                        batch_items = future_to_items[future]
                        try:
                            yield batch_items, future.result()
                        except HoldPausedError:
                            # Phase 127: bubble up so run() can checkpoint.
                            raise
                        except Exception as e:
                            from prep.core.llm_client import LLMRequestAborted
                            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                raise
                            logger.warning("Doc batch future failed: %s", e)
                            yield batch_items, [None] * len(batch_items)

        for items, results_list in _iter_doc_batch_results():

            for idx, item in enumerate(items):
                node = item["_node"]
                nid = item["_node_id"]
                fp = item["file_path"]
                parsed = results_list[idx] if idx < len(results_list) else None

                if parsed:
                    entry = AugmentationEntry(
                        node_id=nid,
                        summary=str(parsed.get("summary", ""))[:500],
                        role="documentation",
                        confidence=_parse_confidence(parsed.get("confidence"), 0.7),
                        augmented_at=datetime.now(timezone.utc).isoformat(),
                        model=self.llm.model,
                        related_files=parsed.get("related_files", [])[:5],
                        doc_type=parsed.get("doc_type"),
                        doc_status=parsed.get("doc_status"),
                    )
                    augmented[nid] = entry
                    result.augmented += 1
                else:
                    entry = self._synthetic_entry(node, reason="batch_parse_failure")
                    augmented[nid] = entry
                    result.synthetic += 1
                done += 1

            if progress_callback:
                progress_callback("augment_files", done, total_work)

            # Cooperative cancel check between doc batches
            if cancel_token and cancel_token.is_cancelled:
                logger.info("Doc batching paused/cancelled at %d/%d — flushing", done, total_work)
                self._write_augmentations(augmented)
                cancel_token.raise_if_cancelled()

        # T-S2.1: prose_docs (reference) and system_config (config) doc
        # groups. These were split out of doc_files above; code-profile docs
        # already ran through the legacy batched-doc block. Explicit,
        # content-aware batch sizes (not the generic //5 heuristic) so the
        # prose corpus cost is controlled by design (M3 cost correction).
        if refdoc_files:
            refdoc_batch_size = max(1, self._batch_profile.batch_size(BatchStage.EPISTEMIC_DOC))

            def _build_refdoc_item(node: Dict[str, Any]) -> Dict[str, Any]:
                fp = node.get("file_path", "")
                nid = node["id"]
                section_nodes = [
                    nodes_by_id[e["target"]]
                    for e in edges
                    if e.get("source") == nid
                    and e.get("kind") == "contains"
                    and e.get("target", "") in nodes_by_id
                    and nodes_by_id[e["target"]].get("kind") == "section"
                ]
                section_names = [s.get("name", "") for s in section_nodes]
                content = self._get_strategic_excerpt(fp, section_nodes)
                refs = ", ".join(
                    e.get("target", "").replace("file:", "")
                    for e in edges
                    if e.get("source") == nid and e.get("kind") == "references"
                )[:300]
                links = ", ".join(
                    e.get("target", "").replace("file:", "")
                    for e in edges
                    if e.get("source") == nid and e.get("kind") == "links_to"
                )[:300]
                cross_refs = ", ".join(p for p in (refs, links) if p) or "(none)"
                return {
                    "file_path": fp,
                    "section_names": ", ".join(section_names[:20]) or "(none)",
                    "cross_refs": cross_refs,
                    "content_label": "Content excerpt",
                    "content": content,
                    "_node": node,
                    "_node_id": nid,
                }

            def _make_refdoc_entry(node, fp, parsed):
                doc_type = parsed.get("doc_type")
                if doc_type not in VALID_REFDOC_TYPES:
                    doc_type = None
                related = parsed.get("related_files", [])
                related = [str(r) for r in related[:8]] if isinstance(related, list) else None
                return AugmentationEntry(
                    node_id=node["id"],
                    summary=str(parsed.get("summary", ""))[:500],
                    role="documentation",
                    confidence=_parse_confidence(parsed.get("confidence"), 0.7),
                    augmented_at=datetime.now(timezone.utc).isoformat(),
                    model=self.llm.model,
                    related_files=related,
                    doc_type=doc_type,
                )

            done = self._run_profile_doc_batches(
                refdoc_files,
                edges=edges, nodes_by_id=nodes_by_id, augmented=augmented,
                result=result, done=done, total_work=total_work,
                progress_callback=progress_callback, cancel_token=cancel_token,
                _concurrency=_concurrency, batch_size=refdoc_batch_size,
                prompt_builder=build_batched_refdoc_prompt,
                system_msg=BATCHED_REFDOC_SYSTEM, schema=doc_schema,
                stage_name="refdoc_file",
                build_item=_build_refdoc_item, make_entry=_make_refdoc_entry,
            )

        if config_files:
            config_batch_size = max(1, batch_size)  # host corpus is small; code batch size is fine

            def _build_config_item(node: Dict[str, Any]) -> Dict[str, Any]:
                fp = node.get("file_path", "")
                nid = node["id"]
                section_nodes = [
                    nodes_by_id[e["target"]]
                    for e in edges
                    if e.get("source") == nid
                    and e.get("kind") == "contains"
                    and e.get("target", "") in nodes_by_id
                    and nodes_by_id[e["target"]].get("kind") == "section"
                ]
                section_names = [s.get("name", "") for s in section_nodes]
                content = self._get_file_head(fp, max_lines=120)
                return {
                    "file_path": fp,
                    "section_names": ", ".join(section_names[:20]) or "(none)",
                    "content_label": "First 120 lines",
                    "content": content,
                    "_node": node,
                    "_node_id": nid,
                }

            def _make_config_entry(node, fp, parsed):
                related = parsed.get("related_files", [])
                related = [str(r) for r in related[:5]] if isinstance(related, list) else None
                return AugmentationEntry(
                    node_id=node["id"],
                    summary=str(parsed.get("summary", ""))[:500],
                    role="config",
                    confidence=_parse_confidence(parsed.get("confidence"), 0.7),
                    augmented_at=datetime.now(timezone.utc).isoformat(),
                    model=self.llm.model,
                    related_files=related,
                )

            done = self._run_profile_doc_batches(
                config_files,
                edges=edges, nodes_by_id=nodes_by_id, augmented=augmented,
                result=result, done=done, total_work=total_work,
                progress_callback=progress_callback, cancel_token=cancel_token,
                _concurrency=_concurrency, batch_size=config_batch_size,
                prompt_builder=build_batched_config_prompt,
                system_msg=BATCHED_CONFIG_SYSTEM, schema=doc_schema,
                stage_name="config_file",
                build_item=_build_config_item, make_entry=_make_config_entry,
            )

        # Phase 53 / 155B: Unstructured narrative files — pack batches on >=128K windows
        if narrative_files:
            narr_max_lines = 1500 if win >= 1_000_000 else (300 if win >= 250_000 else 50)
            if win >= 250_000 and caps.max_output and caps.max_output > 0:
                narr_max_items = output_bounded_max_items(
                    caps, 400, fallback_items=batch_size, hard_cap=60,
                )
            elif win >= 128_000:
                narr_max_items = max(1, min(batch_size, 25))
            else:
                narr_max_items = 1
            logger.info(
                "Narrative file augmentation: %d files (max_items=%d, lines=%d)",
                len(narrative_files), narr_max_items, narr_max_lines,
            )
            narrative_items = []
            for node in narrative_files:
                fp = node.get("file_path", "")
                nid = node["id"]
                head = self._get_file_head(fp, max_lines=narr_max_lines)
                narrative_items.append({
                    "file_path": fp,
                    "content_label": f"First {narr_max_lines} lines",
                    "head": head,
                    "_node": node,
                    "_node_id": nid,
                })

            narrative_batches = pack_batches_by_budget(
                narrative_items,
                lambda it: max(30, int((len(it["head"]) + len(it["file_path"]) + 150) / max(1.0, budget.chars_per_token))),
                input_budget=budget.input_budget,
                fixed_overhead_tokens=tree_overhead_tok + 1500,
                max_items=narr_max_items,
            )

            def _call_narrative_batch(items):
                narr_builder = (
                    (lambda batch, **kw: build_batched_narrative_prompt(batch, max_head_chars=None, **kw))
                    if win >= 250_000
                    else (lambda batch, **kw: build_batched_narrative_prompt(batch, max_head_chars=2000, **kw))
                )
                return self._process_with_exploratory_fallback(
                    initial_items=items,
                    prompt_builder_fn=narr_builder,
                    system_msg=BATCHED_NARRATIVE_SYSTEM,
                    schema=narrative_schema,
                    result=result,
                    stage_name="narrative_file",
                    shared_prefix=shared_tree_prefix,
                    cache_key=aug_cache_key,
                    prefix_gate=aug_gate,
                )

            def _iter_narrative_results():
                if _concurrency <= 1 or len(narrative_batches) <= 1:
                    for batch_items in narrative_batches:
                        try:
                            yield batch_items, _call_narrative_batch(batch_items)
                        except HoldPausedError:
                            raise
                        except Exception as e:
                            from prep.core.llm_client import LLMRequestAborted
                            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                raise
                            logger.warning("Narrative batch failed: %s", e)
                            yield batch_items, [None] * len(batch_items)
                else:
                    with ThreadPoolExecutor(max_workers=min(_concurrency, len(narrative_batches))) as pool:
                        future_to_items = {
                            pool.submit(_call_narrative_batch, b): b
                            for b in narrative_batches
                        }
                        for future in as_completed(future_to_items):
                            batch_items = future_to_items[future]
                            try:
                                yield batch_items, future.result()
                            except HoldPausedError:
                                raise
                            except Exception as e:
                                from prep.core.llm_client import LLMRequestAborted
                                from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                                if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                    raise
                                logger.warning("Narrative batch future failed: %s", e)
                                yield batch_items, [None] * len(batch_items)

            for batch_items, results_list in _iter_narrative_results():
                for idx, item in enumerate(batch_items):
                    node = item["_node"]
                    nid = item["_node_id"]
                    fp = item["file_path"]
                    parsed = results_list[idx] if idx < len(results_list) else None

                    if parsed:
                        entry = AugmentationEntry(
                            node_id=nid,
                            summary=str(parsed.get("summary", ""))[:500],
                            role="documentation",
                            confidence=_parse_confidence(parsed.get("confidence"), 0.7),
                            augmented_at=datetime.now(timezone.utc).isoformat(),
                            model=self.llm.model,
                            doc_type=parsed.get("doc_type"),
                            doc_status=parsed.get("doc_status"),
                        )
                        augmented[nid] = entry
                        result.augmented += 1
                    else:
                        entry = self._synthetic_entry(node, reason="narrative_parse_failure")
                        augmented[nid] = entry
                        result.synthetic += 1
                    done += 1

                    if progress_callback:
                        progress_callback("augment_files", done, total_work)

        return done

    def run(
        self,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        max_items: Optional[int] = None,
        cancel_token: Optional[Any] = None,
    ) -> AugmentResult:
        """
        Run augmentation on all trace nodes that need it.

        Steps:
        1. Load static trace + existing augmentations.
        2. Identify nodes needing augmentation (new or stale).
        3. Augment symbol nodes first, then file nodes.
        4. Write overlay atomically.
        """
        start = time.monotonic()
        result = AugmentResult()

        # Drop any index held from a previous pass before the new graph is
        # loaded, so we never retain two copies of a large trace.
        self._import_index_cache = None

        nodes = self.load_trace_nodes()
        edges = self.load_trace_edges()
        existing = self.load_existing()

        if not nodes:
            logger.info("No trace nodes found, skipping augmentation")
            return result

        nodes_by_id = {n["id"]: n for n in nodes}
        result.total_nodes = len(nodes)

        # Separate symbol and file nodes
        symbol_nodes = [n for n in nodes if n.get("kind") == "symbol"]
        file_nodes = [n for n in nodes if n.get("kind") == "file"]

        # §9.3 #32: project-wide augmentable id set. Single source of truth
        # for both the manifest denominator (`project_augmentable_count`)
        # and the orphan filter (`valid_node_ids` passed to _write_manifest).
        # Must use the SAME kind filter on both sides — otherwise an entry
        # on disk whose kind is in nodes_by_id but NOT in {symbol,file}
        # (e.g. legacy 'section' augmentations) would pass the orphan
        # filter and re-inflate the numerator past the denominator. Must
        # be computed BEFORE _needs_augmentation, which is the this-run
        # work selector.
        augmentable_ids = {n["id"] for n in symbol_nodes} | {n["id"] for n in file_nodes}
        result.project_augmentable_count = len(augmentable_ids)

        # Filter to nodes needing augmentation
        to_augment_symbols = [n for n in symbol_nodes if self._needs_augmentation(n, existing)]
        to_augment_files = [n for n in file_nodes if self._needs_augmentation(n, existing)]

        total_work = len(to_augment_symbols) + len(to_augment_files)
        if max_items and total_work > max_items:
            to_augment_symbols = to_augment_symbols[:max_items]
            remaining = max_items - len(to_augment_symbols)
            to_augment_files = to_augment_files[:max(0, remaining)]
            total_work = len(to_augment_symbols) + len(to_augment_files)

        logger.info(
            "Augmentation: %d symbols + %d files to process (%d existing, %d total nodes)",
            len(to_augment_symbols), len(to_augment_files), len(existing), len(nodes),
        )
        logger.info(
            "LLM: model=%s endpoint=%s provider=%s timeout=%.0fs",
            self.llm.model, self.llm.endpoint_url, self.llm.provider, self.llm.timeout,
        )

        # Pre-flight: test LLM with a tiny prompt to catch model-loading
        # issues or missing models before committing to 2000+ sequential calls.
        # Phase 127: when soft-held we skip the pre-flight (a held endpoint
        # is "paused, not broken") and signal pause to the caller.
        if self._hold_paused():
            from prep.services.pipeline.holds import resolve_endpoint_id_for_llm
            endpoint_id = resolve_endpoint_id_for_llm(self.llm) or "<unresolved>"
            result.paused = True
            result.pause_info = {
                "project_id": self.project_id or "<unset>",
                "endpoint_id": endpoint_id,
            }
            result.skipped = result.total_nodes - total_work
            logger.info(
                "Augmentation paused on soft-hold before pre-flight "
                "(project=%s endpoint=%s) — 0 augmented, %d remaining will retry next run",
                self.project_id or "<unset>", endpoint_id, total_work,
            )
            return result

        logger.info("Pre-flight LLM test...")
        try:
            preflight_start = time.monotonic()
            test_text, _ = self.llm.generate('Respond with: {"ok":true}', num_predict=20, think=False)
            preflight_elapsed = time.monotonic() - preflight_start
            logger.info("Pre-flight OK (%.1fs): %.100s", preflight_elapsed, test_text.strip())
        except HoldPausedError:
            raise
        except Exception as e:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                if cancel_token:
                    cancel_token.raise_if_cancelled()
                raise
            logger.error("Pre-flight LLM test FAILED: %s", e)
            raise RuntimeError(
                f"LLM pre-flight failed — model '{self.llm.model}' at {self.llm.endpoint_url} "
                f"is not responding. Check that the model is pulled and Ollama is running. Error: {e}"
            ) from e

        # Read checkpoint interval from global settings (once per run)
        checkpoint_interval = _get_checkpoint_interval()

        # Wrap progress_callback so incremental runs report true overall
        # position (e.g. 56%→100%) instead of resetting to 0%.
        # The offset is the number of nodes that already have valid
        # augmentations and will be skipped this run.
        _skip_offset = result.total_nodes - total_work  # already-done nodes

        # Gate the baseline reporting on the stage manifest. Without this,
        # any prior run's `trace_augmented.jsonl` whose hashes still match
        # the current nodes will surface as a two-tone "incremental" bar
        # even on a fresh-from-reset run — same class of bug we fixed for
        # deep_knowledge. The orchestrator wipes
        # `trace_augment_manifest.json` at catalogue stage start during a
        # rebuild, and full-reset deletes it too, so its absence cleanly
        # tracks "this stage has not completed in the current state."
        # When the manifest is absent we treat the run as initial: collapse
        # the offset to zero and let the bar render single-tone 0% → 100%
        # against the work this run is actually doing.
        _augment_manifest_path = self.index_dir / "trace_augment_manifest.json"
        _stage_completed_previously = _augment_manifest_path.exists()
        if not _stage_completed_previously:
            _skip_offset = 0

        if progress_callback and _skip_offset > 0:
            _inner_cb = progress_callback
            _total_for_bar = result.total_nodes

            def progress_callback(msg: str, current: int, total: int, baseline: int = 0) -> None:
                _inner_cb(msg, current + _skip_offset, _total_for_bar, _skip_offset)

        # Start with existing entries (will be updated/overwritten)
        augmented = dict(existing)
        done = 0
        pass_start = time.monotonic()

        # Determine batching mode (used by both Pass 1 and Pass 2)
        use_batching = (
            self._batch_profile is not None
            and self._batch_profile.name.value != "off"
        )

        # Phase 127: when a HoldPausedError bubbles up from any LLM call
        # site, we catch it once at run-level, log one INFO line, flush
        # a checkpoint, and exit cleanly with paused=True.  workers.py
        # treats paused as "retry on next run", NOT a permanent failure
        # that would trip circuit breakers.
        try:
            # Pass 1: Symbol augmentation
            if use_batching and to_augment_symbols:
                logger.info("Pass 1: BATCHED symbol augmentation (%d symbols, profile=%s)",
                            len(to_augment_symbols), self._batch_profile.name.value)
                done = self._augment_symbols_batched(
                    to_augment_symbols, edges, nodes_by_id,
                    augmented, result, done, total_work, progress_callback,
                    cancel_token,
                )
            elif to_augment_symbols:
                concurrency = _get_llm_concurrency("fast")
                logger.info("Pass 1: augmenting %d symbols (concurrency=%d)...", len(to_augment_symbols), concurrency)

                if concurrency <= 1:
                    # Sequential symbol augmentation
                    for node in to_augment_symbols:
                        # Cooperative cancellation check
                        if cancel_token and cancel_token.is_cancelled:
                            logger.info("Augmentation paused/cancelled at %d/%d — flushing partial results", done, total_work)
                            self._write_augmentations(augmented)
                            cancel_token.raise_if_cancelled()

                        if progress_callback:
                            progress_callback("augment_symbols", done, total_work)

                        item_start = time.monotonic()
                        entry = self.augment_symbol(node, edges, nodes_by_id)
                        item_elapsed = time.monotonic() - item_start
                        if entry:
                            augmented[entry.node_id] = entry
                            if entry.model.startswith("synthetic:"):
                                result.synthetic += 1
                            else:
                                result.augmented += 1
                        else:
                            result.failed += 1
                        done += 1

                        if done == 1:
                            logger.info(
                                "First LLM call %s (%.1fs) — node: %s",
                                "succeeded" if entry else "FAILED", item_elapsed, node.get("id", "?"),
                            )

                        # Periodic checkpoint to avoid losing progress on crash
                        if done % checkpoint_interval == 0:
                            self._write_augmentations(augmented)
                            logger.info("Checkpoint saved at %d/%d items", done, total_work)
                else:
                    # Concurrent symbol augmentation via thread pool.
                    # Phase 127: a HoldPausedError on any worker means the
                    # (project, endpoint) is on soft-hold.  Re-raise to the
                    # outer try so the run can checkpoint and exit cleanly
                    # without counting paused calls as failures.
                    _sym_pause: Optional[HoldPausedError] = None
                    _sym_control: Optional[BaseException] = None
                    lock = threading.Lock()
                    with ThreadPoolExecutor(max_workers=concurrency) as pool:
                        futures = {
                            pool.submit(self.augment_symbol, node, edges, nodes_by_id): node
                            for node in to_augment_symbols
                        }
                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                        for future in as_completed(futures):
                            try:
                                entry = future.result()
                            except HoldPausedError as hpe:
                                _sym_pause = hpe
                                entry = None
                            except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted) as ce:
                                _sym_control = ce
                                entry = None
                            except Exception as e:
                                logger.warning("Symbol augmentation thread failed: %s", e)
                                entry = None
                            if _sym_pause is not None or _sym_control is not None:
                                # Stop submitting / collecting further results;
                                # break out so the outer try can re-raise.
                                pool.shutdown(wait=False, cancel_futures=True)
                                break
                            with lock:
                                if entry:
                                    augmented[entry.node_id] = entry
                                    if entry.model.startswith("synthetic:"):
                                        result.synthetic += 1
                                    else:
                                        result.augmented += 1
                                else:
                                    result.failed += 1
                                done += 1
                                if progress_callback:
                                    progress_callback("augment_symbols", done, total_work)
                                if done % checkpoint_interval == 0:
                                    self._write_augmentations(augmented)
                                    logger.info("Checkpoint saved at %d/%d items", done, total_work)
                    if _sym_pause is not None:
                        raise _sym_pause
                    if _sym_control is not None:
                        raise _sym_control

            # Pass 2: File augmentation

            if use_batching and to_augment_files:
                logger.info("Pass 2: BATCHED file augmentation (%d files, profile=%s)",
                            len(to_augment_files), self._batch_profile.name.value)
                done = self._augment_files_batched(
                    to_augment_files, edges, nodes_by_id,
                    augmented, result, done, total_work, progress_callback,
                    cancel_token=cancel_token,
                )
            elif to_augment_files:
                # Individual file augmentation (local models / batching off)
                concurrency = _get_llm_concurrency("fast")
                logger.info("Pass 2: augmenting %d files (concurrency=%d)...", len(to_augment_files), concurrency)

                if concurrency <= 1:
                    # Sequential (default)
                    for node in to_augment_files:
                        # Cooperative cancellation check
                        if cancel_token and cancel_token.is_cancelled:
                            logger.info("Augmentation paused/cancelled at %d/%d — flushing partial results", done, total_work)
                            self._write_augmentations(augmented)
                            cancel_token.raise_if_cancelled()

                        if progress_callback:
                            progress_callback("augment_files", done, total_work)

                        item_start = time.monotonic()
                        entry = self.augment_file(node, edges, nodes_by_id)
                        item_elapsed = time.monotonic() - item_start
                        if entry:
                            augmented[entry.node_id] = entry
                            if entry.model.startswith("synthetic:"):
                                result.synthetic += 1
                            else:
                                result.augmented += 1
                        else:
                            result.failed += 1
                        done += 1

                        # Periodic checkpoint to avoid losing progress on crash
                        if done % checkpoint_interval == 0:
                            self._write_augmentations(augmented)
                            logger.info("Checkpoint saved at %d/%d items", done, total_work)
                else:
                    # Concurrent LLM calls via thread pool.
                    # Phase 127: a HoldPausedError on any worker means the
                    # (project, endpoint) is on soft-hold.  Re-raise to the
                    # outer try so the run can checkpoint and exit cleanly.
                    _file_pause: Optional[HoldPausedError] = None
                    _file_control: Optional[BaseException] = None
                    lock = threading.Lock()
                    with ThreadPoolExecutor(max_workers=concurrency) as pool:
                        futures = {
                            pool.submit(self.augment_file, node, edges, nodes_by_id): node
                            for node in to_augment_files
                        }
                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                        for future in as_completed(futures):
                            try:
                                entry = future.result()
                            except HoldPausedError as hpe:
                                _file_pause = hpe
                                entry = None
                            except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted) as ce:
                                _file_control = ce
                                entry = None
                            except Exception as e:
                                logger.warning("File augmentation thread failed: %s", e)
                                entry = None
                            if _file_pause is not None or _file_control is not None:
                                pool.shutdown(wait=False, cancel_futures=True)
                                break
                            with lock:
                                if entry:
                                    augmented[entry.node_id] = entry
                                    if entry.model.startswith("synthetic:"):
                                        result.synthetic += 1
                                    else:
                                        result.augmented += 1
                                else:
                                    result.failed += 1
                                done += 1
                                if progress_callback:
                                    progress_callback("augment_files", done, total_work)
                                # Periodic checkpoint to avoid losing progress on crash
                                if done % checkpoint_interval == 0:
                                    self._write_augmentations(augmented)
                                    logger.info("Checkpoint saved at %d/%d items", done, total_work)
                    if _file_pause is not None:
                        raise _file_pause
                    if _file_control is not None:
                        raise _file_control
        except HoldPausedError as hpe:
            # Phase 127: a soft-hold paused this run.  Log ONCE at INFO
            # level for operator visibility (per-dispatch checks log at
            # DEBUG to avoid spam).  Flush whatever we have, signal
            # paused=True in the AugmentResult, return cleanly — caller
            # treats this as "retry on next run", NOT a permanent failure.
            result.paused = True
            result.pause_info = {
                "project_id": hpe.project_id,
                "endpoint_id": hpe.endpoint_id,
            }
            remaining = max(total_work - done, 0)
            logger.info(
                "Augmentation paused on soft-hold "
                "(project=%s endpoint=%s) — %d processed, %d remaining will retry next run",
                hpe.project_id, hpe.endpoint_id, done, remaining,
            )
            self._write_augmentations(augmented)
        except Exception as exc:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(exc, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                self._write_augmentations(augmented)
                if cancel_token:
                    cancel_token.raise_if_cancelled()
            raise

        # Collect unreadable file paths (synthetic entries)
        for entry in augmented.values():
            if entry.model.startswith("synthetic:"):
                # e.g., 'synthetic:empty_source' -> 'empty_source'
                reason = entry.model.split(":", 1)[1] if ":" in entry.model else "unknown"
                # Extract path from node_id (e.g. 'file:src/app.py' or 'symbol:src/app.py:func')
                parts = entry.node_id.split(":", 2)
                file_path = parts[1] if len(parts) > 1 else entry.node_id
                result.synthetic_reasons.setdefault(reason, []).append(file_path)

        result.skipped = result.total_nodes - total_work

        # Write atomically
        self._write_augmentations(augmented)
        # §9.3 #32: pass the augmentable id set (kind-filtered, same source
        # as project_augmentable_count above) so orphan entries on disk
        # — including legacy entries whose kind is no longer augmentable —
        # don't inflate counts.augmented past counts.total_nodes.
        self._write_manifest(result, augmented, valid_node_ids=augmentable_ids)
        
        # Write exploratory telemetry
        if getattr(self, "is_exploratory", False) and result.retry_telemetry:
            try:
                # Store in .sourceprep/logs/ since index_dir is .sourceprep/index/proj_id
                logs_dir = self.index_dir.parent.parent / "logs"
                logs_dir.mkdir(parents=True, exist_ok=True)
                log_file = logs_dir / "exploratory_retries.jsonl"
                with open(log_file, "a", encoding="utf-8") as f:
                    for t in result.retry_telemetry:
                        # Add timestamp to each entry
                        t["timestamp"] = datetime.now(timezone.utc).isoformat()
                        f.write(json.dumps(t) + "\n")
            except Exception as e:
                logger.warning("Failed to write exploratory telemetry: %s", e)

        result.duration_ms = (time.monotonic() - start) * 1000

        # Phase 127: skip the "complete" progress_callback when paused —
        # we did not finish the work, the next run will resume.
        if progress_callback and not result.paused:
            progress_callback("augment_complete", total_work, total_work)

        if result.paused:
            logger.info(
                "Augmentation paused: %d augmented, %d synthetic, %d failed in %.1fs (will retry on next run)",
                result.augmented, result.synthetic, result.failed,
                result.duration_ms / 1000,
            )
        else:
            logger.info(
                "Augmentation complete: %d augmented, %d synthetic, %d skipped, %d failed in %.1fs",
                result.augmented, result.synthetic, result.skipped, result.failed,
                result.duration_ms / 1000,
            )
        return result

    def run_pass_05(
        self,
        trace_handle: Any = None,
    ) -> Dict[str, Any]:
        """Pass 0.5: Extract related_files from augmentations, validate via Rust.

        Reads trace_augmented.jsonl, collects all related_files hypotheses,
        and feeds them to the Rust engine's incorporate_inferred_edges()
        for validation. Writes trace_inferred_edges.jsonl.

        Args:
            trace_handle: A prep_engine.TraceHandle (Rust trace graph).
                          If None, attempts to import and load from index_dir.

        Returns:
            Dict with validation stats (accepted, rejected_*, boosted).
        """
        if trace_handle is None:
            try:
                import prep_engine
                trace_handle = prep_engine.load_trace(str(self.index_dir))
            except Exception as e:
                logger.warning("Cannot load Rust trace for Pass 0.5: %s", e)
                return {"error": str(e)}

        # Load augmentations
        existing = self.load_existing()
        if not existing:
            logger.info("No augmentations found, skipping Pass 0.5")
            return {"skipped": True, "reason": "no_augmentations"}

        # Collect hypotheses from related_files
        hypotheses: List[Dict[str, Any]] = []
        for entry in existing.values():
            if not entry.related_files:
                continue
            for rel_path in entry.related_files:
                rel_path = rel_path.strip()
                if not rel_path:
                    continue
                hypotheses.append({
                    "source_node_id": entry.node_id,
                    "target_file_path": rel_path,
                    "relationship": "related",
                    "confidence": entry.confidence,  # use augmentation confidence as edge confidence
                })

        if not hypotheses:
            logger.info("No related_files hypotheses found, skipping Pass 0.5")
            return {"skipped": True, "reason": "no_hypotheses"}

        logger.info("Pass 0.5: validating %d relationship hypotheses", len(hypotheses))

        # Call Rust validation
        result = trace_handle.incorporate_inferred_edges(hypotheses, min_confidence=0.7)

        # Write inferred edges to file
        inferred_count = trace_handle.write_inferred_edges(str(self.index_dir))

        stats = dict(result)
        stats["total_hypotheses"] = len(hypotheses)
        stats["inferred_edges_written"] = inferred_count

        logger.info(
            "Pass 0.5 complete: %d accepted, %d rejected (missing_src=%d, missing_tgt=%d, low_conf=%d, dup=%d), %d boosted",
            stats.get("accepted", 0),
            stats.get("rejected_missing_source", 0) + stats.get("rejected_missing_target", 0)
            + stats.get("rejected_low_confidence", 0) + stats.get("rejected_duplicate", 0),
            stats.get("rejected_missing_source", 0),
            stats.get("rejected_missing_target", 0),
            stats.get("rejected_low_confidence", 0),
            stats.get("rejected_duplicate", 0),
            stats.get("boosted", 0),
        )

        return stats

    def _write_augmentations(self, entries: Dict[str, AugmentationEntry]) -> None:
        """Write augmentations atomically."""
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
            os.rename(tmp.name, self.augmented_path)
        except Exception:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
            raise

    def _write_manifest(
        self,
        result: AugmentResult,
        entries: Dict[str, AugmentationEntry],
        valid_node_ids: Optional[Set[str]] = None,
    ) -> None:
        """Write augmentation manifest.

        §9.3 #32: when `valid_node_ids` is provided, the manifest's
        `counts.augmented` field counts only entries whose node_id is
        in that set — orphan entries from prior runs (whose nodes no
        longer exist in the trace) do NOT inflate the numerator past
        the project-wide denominator. Callers from `run()` pass
        `augmentable_ids` — the kind-filtered set of {symbol, file}
        node ids — NOT the full `nodes_by_id.keys()`; using the full
        set would let any non-augmentable-kind entries on disk (e.g.
        legacy `section` augmentations) bypass the orphan filter and
        re-inflate counts.augmented above counts.total_nodes. Legacy
        callers that omit `valid_node_ids` get the pre-PR-P
        `len(entries)` semantics (and trigger the fallback warning
        below if `project_augmentable_count` is also unset).
        """
        # Exclude synthetic entries from avg confidence — they have 0.1 confidence
        # and artificially drag down the average (e.g. 61% instead of ~85%).
        real_confidences = [e.confidence for e in entries.values() if not e.model.startswith("synthetic:")]
        all_confidences = [e.confidence for e in entries.values()]
        avg_conf = sum(real_confidences) / len(real_confidences) if real_confidences else 0.0
        low_conf = sum(1 for e in entries.values() if e.confidence < 0.5 and not e.model.startswith("synthetic:"))
        validated = sum(1 for e in entries.values() if e.validated)

        # §9.3 #32: numerator must share scope with the denominator.
        # When valid_node_ids is provided, orphan entries (node_id not in
        # current trace) are excluded from the count. Otherwise fall back
        # to the legacy cumulative count for back-compat.
        if valid_node_ids is not None:
            augmented_count = sum(1 for nid in entries.keys() if nid in valid_node_ids)
        else:
            augmented_count = len(entries)

        # §9.3 #32: project-wide augmentable count (set in run() at the
        # symbol_nodes / file_nodes split). This matches the denominator
        # `len(entries)` implicitly counts against. Pre-PR-P the field was
        # `result.total_nodes - result.skipped` which by substitution
        # collapsed to `total_work` (this-run scope); incremental no-op
        # runs would write total_nodes=small while len(entries)=large,
        # producing the 5501% chip. Fall back to the old value when
        # project_augmentable_count is 0 (callers constructing AugmentResult
        # outside run() haven't been migrated yet) — same semantics as
        # before for them, but log a warning so a regression that drops
        # the field-population in run() doesn't silently revert the fix.
        if result.project_augmentable_count > 0:
            total_for_manifest = result.project_augmentable_count
        else:
            total_for_manifest = result.total_nodes - result.skipped
            if result.total_nodes > 0:
                logger.warning(
                    "§9.3 #32 fallback: AugmentResult.project_augmentable_count "
                    "is 0 but total_nodes=%d > 0; using pre-PR-P denominator. "
                    "Caller should populate project_augmentable_count to keep "
                    "augmented_nodes <= total_nodes.",
                    result.total_nodes,
                )

        manifest = {
            "version": AUGMENT_FORMAT_VERSION,
            "incomplete": bool(result.paused),
            "paused": bool(result.paused),
            "pause_info": dict(result.pause_info or {}),
            "built_at": datetime.now(timezone.utc).isoformat(),
            "model": self.llm.model,
            "counts": {
                "total_nodes": total_for_manifest,
                "augmented": augmented_count,
                "validated": validated,
                "low_confidence": low_conf,
                "skipped_external": result.skipped,
            },
            "stats": {
                "avg_confidence": round(avg_conf, 3),
                "tokens_used": result.tokens_used,
                "duration_ms": round(result.duration_ms, 1),
                "augmented_this_run": result.augmented,
                "synthetic_this_run": result.synthetic,
                "failed_this_run": result.failed,
                "skipped_this_run": result.skipped,
            },
        }

        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", dir=self.index_dir, delete=False, encoding="utf-8",
        )
        try:
            json.dump(manifest, tmp, indent=2, sort_keys=True)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.rename(tmp.name, self.augment_manifest_path)
        except Exception:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
            raise

    def status(self) -> Dict[str, Any]:
        """Return augmentation status summary.

        Handles both v1 format (written by TraceAugmenter._write_manifest with
        ``counts``/``stats`` keys) and v2 format (written by the pipeline
        orchestrator's Phase 49 _write_stage_manifest_and_update_run with
        ``quality``/``output_files`` keys).  The v2 manifest overwrites the v1
        manifest after the catalogue stage completes in the pipeline.
        """
        if not self.augment_manifest_path.exists():
            return {
                "enabled": False,
                "total_nodes": 0,
                "augmented_nodes": 0,
                "validated_nodes": 0,
                "avg_confidence": 0.0,
                "low_confidence_count": 0,
            }

        try:
            with open(self.augment_manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)

            # ── v1 format: has "counts" / "stats" keys ──
            counts = manifest.get("counts", {})
            stats = manifest.get("stats", {})

            if counts.get("total_nodes") or counts.get("augmented"):
                # v1 manifest — original format written by _write_manifest()
                return {
                    "enabled": True,
                    "total_nodes": counts.get("total_nodes", 0),
                    "augmented_nodes": counts.get("augmented", 0),
                    "validated_nodes": counts.get("validated", 0),
                    "avg_confidence": stats.get("avg_confidence", 0.0),
                    "low_confidence_count": counts.get("low_confidence", 0),
                    "last_augment_at": manifest.get("built_at"),
                    "model": manifest.get("model"),
                }

            # ── v2 format (Phase 49): has "quality" / "output_files" keys ──
            quality = manifest.get("quality", {})
            output_files = manifest.get("output_files", {})
            model_info = manifest.get("model", {})

            total_items = quality.get("total_items", 0)
            if not total_items:
                # Try output_files item_count as fallback
                for finfo in output_files.values():
                    if isinstance(finfo, dict):
                        total_items = finfo.get("item_count", 0)
                        if total_items:
                            break

            if total_items > 0:
                # Derive augmented_nodes from processed count or total_items
                augmented = quality.get("processed", total_items)
                model_name = model_info.get("model_name") if isinstance(model_info, dict) else model_info
                return {
                    "enabled": True,
                    "total_nodes": total_items,
                    "augmented_nodes": augmented,
                    "validated_nodes": 0,
                    "avg_confidence": quality.get("avg_confidence", 0.0),
                    "low_confidence_count": 0,
                    "last_augment_at": manifest.get("finished_at"),
                    "model": model_info if isinstance(model_info, dict) else {"model_name": model_name},
                }

            # ── Fallback: count trace_augmented.jsonl entries directly ──
            if self.augmented_path.exists():
                try:
                    line_count = 0
                    with open(self.augmented_path, "r", encoding="utf-8") as f:
                        for line in f:
                            if line.strip():
                                line_count += 1
                    if line_count > 0:
                        return {
                            "enabled": True,
                            "total_nodes": line_count,
                            "augmented_nodes": line_count,
                            "validated_nodes": 0,
                            "avg_confidence": 0.0,
                            "low_confidence_count": 0,
                        }
                except Exception:
                    pass

            return {
                "enabled": False,
                "total_nodes": 0,
                "augmented_nodes": 0,
                "validated_nodes": 0,
                "avg_confidence": 0.0,
                "low_confidence_count": 0,
            }
        except Exception:
            return {
                "enabled": False,
                "total_nodes": 0,
                "augmented_nodes": 0,
                "validated_nodes": 0,
                "avg_confidence": 0.0,
                "low_confidence_count": 0,
            }
