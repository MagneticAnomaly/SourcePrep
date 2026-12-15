"""
CodebaseAtlas — the main atlas generator class.

Generates and caches single-document or segmented architectural overviews.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from prep.core.context_config import PipelineTask, compute_module_cap, compute_optimal_settings
from prep.core.llm_client import TASK_MAX_CHARS, _is_cloud_endpoint
from prep.core.swarm_orchestrator import (
    SwarmOrchestrator,
    SwarmResult,
    WorkerAssignment,
    WorkItem,
    compute_swarm_wall_budget,
)
from prep.core.swarm_registry import get_min_groups_threshold, get_swarm_tier
from prep.services.pipeline.holds import (
    HoldPausedError,
    hold_paused_for_llm,
    raise_hold_paused_for_llm,
)
from prep.services.pipeline.workers import WorkerFactory
from prep.services.pipeline.workers.base import Worker

from .models import AtlasDocument, Segment, SegmentDescriptor, SegmentDocument
from .prompts import (
    ATLAS_PROMPT,
    ATLAS_SYSTEM,
    CORPUS_ATLAS_PROMPT,
    HOST_ATLAS_PROMPT,
    ROOT_ATLAS_PROMPT,
    ROOT_ATLAS_SYSTEM,
    SEGMENT_ATLAS_PROMPT,
    SEGMENT_ATLAS_SYSTEM,
    SEGMENT_CORPUS_PROMPT,
    SEGMENT_HOST_PROMPT,
)
from .routing import (
    MAX_ATLAS_CHARS,
    MIN_ATLAS_CHARS,
    MIN_FILES_FOR_ATLAS,
    MIN_FILES_FOR_ROUTING,
    MIN_MODULES_FOR_ROUTING,
    ROOT_ATLAS_MAX_CHARS,
    ROOT_ATLAS_MIN_CHARS,
    ROUTING_SEGMENT_BOOST,
    SEGMENT_ATLAS_MAX_CHARS,
    SEGMENT_ATLAS_MIN_CHARS,
    build_routing_descriptors,
    compute_atlas_budget,
    compute_root_atlas_budget,
    compute_segments,
)
from .validators import validate_atlas_content

logger = logging.getLogger(__name__)


# ── Phase 105: evidence-aware formatting helpers ─────────────────────


def _format_hubs_with_labels(
    hubs: list[tuple[str, int]],
    classifier: Callable[[str], str],
) -> str:
    """Return a one-line hub description grouped by label, or fallback to
    the raw `<name> (<n> edges)` format if all hubs classify as 'unknown'
    (meaning no evidence available).

    Labels only — no raw numbers emitted in the grouped form.
    """
    labeled: dict[str, list[str]] = {
        "stable": [], "evolving": [], "fragile": [], "unknown": [],
    }
    for path, _edges in hubs:
        label = classifier(path)
        if label not in labeled:
            label = "unknown"
        labeled[label].append(path)

    # All-unknown → emit today's format so no-evidence behavior is
    # byte-identical to pre-phase-105 output
    if len(labeled["unknown"]) == len(hubs):
        return ", ".join(f"{p} ({d} edges)" for p, d in hubs)

    parts: list[str] = []
    for label in ("stable", "evolving", "fragile"):
        names = labeled[label]
        if names:
            parts.append(f"{', '.join(names)} ({label})")
    if labeled["unknown"]:
        parts.append(", ".join(labeled["unknown"]))
    return ", ".join(parts)


def _build_hot_zones_line(zones: list[str]) -> str:
    """Return the 'Active zones' line for cross_parts, or '' if no zones."""
    if not zones:
        return ""
    return "Active zones: " + ", ".join(f"`{z}`" for z in zones)


# ── Atlas Generator ──────────────────────────────────────────────────

class CodebaseAtlas(Worker):
    """Generates and caches a single-document codebase map.

    Usage::

        atlas = CodebaseAtlas(index_dir, llm_client)

        # Generate (or regenerate) the atlas
        doc = atlas.generate()

        # Load cached atlas from disk
        doc = atlas.load()

        # Check if regeneration needed
        if atlas.is_stale():
            doc = atlas.generate()

        # Structural-only fallback (no LLM)
        doc = atlas.generate_structural()
    """

    def __init__(
        self,
        index_dir: Path,
        llm: Optional[Any] = None,  # LLMClient from augmenter.py
        project_root: Optional[Path] = None,
        project_name: Optional[str] = None,
        project_id: Optional[str] = None,
    ):
        self.index_dir = Path(index_dir)
        self.llm = llm
        self.project_root = Path(project_root) if project_root else None
        # FIX-16-2 sibling: prefer the registered project name over the
        # filesystem dir name. The repo dir may be a stale codename while
        # the canonical product name differs. Falls back to project_root.name
        # when not provided.
        self.project_name = project_name
        # P127-F2: project_id powers the soft-hold check at each LLM
        # dispatch.  None / empty is acceptable — hold_paused_for_llm
        # short-circuits at `if not project_id` and returns False.
        self.project_id = project_id
        self.atlas_path = self.index_dir / "atlas.json"
        self.atlas_prev_path = self.index_dir / "atlas_prev.json"
        self.segments_dir = self.index_dir / "atlas_segments"
        self._active_segment_shared_prefix: str = ""
        self._active_segment_cache_key: Optional[str] = None
        self._active_segment_prefix_gate: Optional[Any] = None

    def _format_hub_source_grounding(
        self,
        hub_paths: List[str],
        *,
        budget: Any,
        share: float = 0.35,
    ) -> str:
        """Build a budgeted source block of key hub files at >=250K context windows."""
        win = getattr(budget, "window_tokens", None) or 0
        if win < 250_000 or not hub_paths or self.project_root is None:
            return ""
        if not self.project_root.is_dir():
            return ""
        from prep.core.source_bundle import build_budgeted_source_bundle
        hard_cap = (
            2_400_000 if win >= 4_000_000
            else (800_000 if win >= 1_000_000 else 120_000)
        )
        max_chars = min(hard_cap, int(budget.input_budget_chars * share))
        bundle_txt, _inc = build_budgeted_source_bundle(
            self.project_root, hub_paths, max_total_chars=max_chars, max_chars_per_file=40_000,
        )
        if not bundle_txt:
            return ""
        return f"\n\n--- KEY SOURCE FILES (line-numbered) ---\n{bundle_txt}"

    def _atlas_output_limits(
        self,
        file_count: int,
        *,
        kind: str = "segment",
    ) -> Tuple[int, int]:
        """Return (target_chars, max_chars) scaled above 250K while keeping <250K identical."""
        if kind == "full":
            base = max(MIN_ATLAS_CHARS, compute_atlas_budget(file_count))
        elif kind == "root":
            base = compute_root_atlas_budget(file_count)
        else:
            base = min(
                SEGMENT_ATLAS_MAX_CHARS,
                max(SEGMENT_ATLAS_MIN_CHARS, int(file_count * 8)),
            )
        if base <= 0:
            return 0, 0
        win = 0
        if self.llm is not None:
            try:
                from prep.core.prompt_budget import budget_for_client
                win = budget_for_client(self.llm, 16_384).window_tokens or 0
            except Exception:
                win = 0
        target_chars = base
        if win >= 4_000_000:
            if kind == "full":
                target_chars = max(base, min(28_000, max(8_000, int(file_count * 6))))
            elif kind == "root":
                target_chars = max(base, min(20_000, max(6_000, int(file_count * 4))))
            else:
                target_chars = max(base, min(10_000, max(3_500, int(file_count * 16))))
        elif win >= 1_000_000:
            if kind == "full":
                target_chars = max(base, min(18_000, max(6_000, int(file_count * 5))))
            elif kind == "root":
                target_chars = max(base, min(12_000, max(4_500, int(file_count * 3))))
            else:
                target_chars = max(base, min(6_000, max(2_500, int(file_count * 12))))
        elif win >= 250_000:
            if kind == "full":
                target_chars = max(base, min(10_000, max(4_500, int(file_count * 4))))
            elif kind == "root":
                target_chars = max(base, min(6_000, max(3_000, int(file_count * 2))))
            else:
                target_chars = max(base, min(3_000, max(1_800, int(file_count * 10))))
        return target_chars, int(target_chars * 1.3)

    def _build_segment_cache_context(
        self,
        segments: List[Segment],
        hub_files: List[Tuple[str, int]],
        root_doc: Optional[AtlasDocument],
        concurrency: int,
    ) -> Tuple[str, Optional[str], Optional[Any]]:
        """Build static workspace orientation prefix, cache key, and PrefixCacheGate."""
        from prep.core.prefix_gate import PrefixCacheGate, make_cache_key
        from prep.core.prompt_budget import budget_for_client

        seg_budget = budget_for_client(self.llm, 16_384) if self.llm is not None else None
        if (
            concurrency <= 1
            or len(segments) <= 1
            or seg_budget is None
            or (seg_budget.window_tokens or 0) < 250_000
        ):
            return "", None, None

        seg_overview = "\n".join(
            f"- {s.name} ({s.dir_path}, {s.file_count} files)" for s in segments
        )
        root_text = root_doc.content if root_doc is not None else ""
        hub_src = self._format_hub_source_grounding(
            [p for p, _ in hub_files], budget=seg_budget, share=0.20,
        )
        shared_prefix = (
            f"--- WORKSPACE ORIENTATION (shared across segments) ---\n"
            f"{root_text}\n\n"
            f"--- SEGMENT OVERVIEW ---\n{seg_overview}"
            f"{hub_src}"
        )
        cache_key = make_cache_key(
            "atlas_segments", self.project_id or self.project_name or "proj", shared_prefix,
        )
        abort_fn = getattr(self.llm, "_abort_requested", None)
        prefix_gate = PrefixCacheGate(
            enabled=len(shared_prefix) >= 8_000,
            abort_check=abort_fn if callable(abort_fn) else None,
        )
        return shared_prefix, cache_key, prefix_gate

    def _prepare_segment_prompt(
        self,
        segment: Segment,
        all_modules: List[Dict[str, Any]],
        hub_files: List[Tuple[str, int]],
        all_segments: List[Segment],
        *,
        analysis_focus: Optional[str] = None,
        cross_segment_hints: Optional[List[str]] = None,
    ) -> Tuple[str, str, int, List[Dict[str, Any]], List[Tuple[str, int]]]:
        """Build (system, prompt, max_chars, seg_modules, seg_hubs) shared by segment atlas generators."""
        target_chars, max_chars = self._atlas_output_limits(segment.file_count, kind="segment")

        seg_file_set = set(segment.file_paths)
        seg_modules = [
            m for m in all_modules
            if any(fp in seg_file_set for fp in m.get("member_files", []))
        ]
        seg_hubs = [(p, d) for p, d in hub_files if p in seg_file_set]
        seg_to_other = self._compute_external_deps(segment, all_segments)
        module_text = self._format_modules(seg_modules) if seg_modules else "(no module data for this segment)"

        seg_layers: Counter = Counter()
        epi_path = self.index_dir / "trace_epistemic.jsonl"
        if epi_path.exists():
            try:
                with open(epi_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                            nid = d.get("node_id", "")
                            fp = nid.replace("file:", "", 1) if nid.startswith("file:") else ""
                            if fp in seg_file_set:
                                seg_layers[d.get("architecture_layer", "unknown")] += 1
                        except json.JSONDecodeError:
                            continue
            except OSError:
                pass
        layer_text = ", ".join(f"{l}: {c}" for l, c in seg_layers.most_common(5)) if seg_layers else "(no layer data)"
        hub_text = self._format_hubs(seg_hubs) if seg_hubs else "(no hub data for this segment)"
        ext_deps_text = seg_to_other if seg_to_other else "(no cross-segment dependencies detected)"

        from prep.core.prompt_budget import budget_for_client
        seg_call_budget = budget_for_client(self.llm, 16_384)
        file_list_cap = len(segment.file_paths) if (seg_call_budget.window_tokens or 0) >= 250_000 else 50
        file_lines = list(segment.file_paths[:file_list_cap])
        if len(segment.file_paths) > file_list_cap:
            file_lines.append(f"... +{len(segment.file_paths) - file_list_cap} more files")
        file_listing = "\n".join(file_lines) if file_lines else "(no files)"

        system = SEGMENT_ATLAS_SYSTEM.format(target_chars=target_chars, max_chars=max_chars)
        seg_body_prompt = self._segment_prompt_for(segment).format(
            segment_name=segment.name,
            segment_dir=segment.dir_path,
            segment_file_count=segment.file_count,
            module_summaries=module_text,
            architecture_layers=layer_text,
            hub_files=hub_text,
            file_listing=file_listing,
            external_deps=ext_deps_text,
            target_chars=target_chars,
            max_chars=max_chars,
        )
        if analysis_focus is not None:
            hints_text = (
                "\n".join(f"- {h}" for h in (cross_segment_hints or []))
                if cross_segment_hints
                else "- (none identified)"
            )
            seg_body_prompt += (
                "\n\n## Coordinator Guidance\n"
                f"Analysis focus: {analysis_focus}\n"
                "Cross-segment connections to highlight:\n"
                f"{hints_text}\n"
            )

        seg_src_paths = [p for p, _ in seg_hubs] + [
            fp for fp in segment.file_paths if fp not in {p for p, _ in seg_hubs}
        ]
        seg_src = self._format_hub_source_grounding(
            seg_src_paths, budget=seg_call_budget, share=0.25,
        )
        if self._active_segment_shared_prefix:
            prompt = f"{self._active_segment_shared_prefix}\n\n{seg_body_prompt}{seg_src}"
        else:
            prompt = f"{seg_body_prompt}{seg_src}"
        return system, prompt, max_chars, seg_modules, seg_hubs

    def _get_swarm_enabled(self) -> bool:
        """Check if swarm is enabled in pipeline settings."""
        try:
            from prep.services.settings_store import settings
            return bool(settings.get("swarm_enabled", True))
        except Exception:
            return True

    # ── Public API ─────────────────────────────────────────────

    def generate(
        self,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        cancel_token: Any = None,
    ) -> AtlasDocument:
        """Generate the Atlas via reasoning LLM.

        Reads pre-computed enrichment data (modules, epistemic, graph stats),
        formats a prompt, and makes one LLM call. Falls back to structural
        Atlas if LLM is unavailable.

        Returns:
            AtlasDocument with the generated content.
        """
        start = time.monotonic()

        if progress_callback:
            progress_callback("atlas_generation", 0, 3)

        full_modules = self._load_modules()
        modules = full_modules  # may be capped for prompt; full set used for metadata

        if self.llm:
            from prep.core.context_config import detect_available_vram_gb
            from prep.core.model_capabilities import resolve_caps
            caps = resolve_caps(
                getattr(self.llm, "endpoint_id", None),
                self.llm.model,
                provider=self.llm.provider,
                endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
            )
            vram = detect_available_vram_gb() if caps.is_local else 0.0
            cap = compute_module_cap(
                len(modules),
                available_vram_gb=vram,
                model=self.llm.model,
                is_local=caps.is_local,
                context_window=caps.effective_window,
            )
            if cap < len(modules):
                # Sort by file count descending and take top N
                modules = sorted(modules, key=lambda x: -x.get("file_count", 0))[:cap]
                logger.info("Capped atlas modules at %d (from %d)", cap, len(modules))

        epistemic = self._load_epistemic_summary()
        graph_stats = self._load_graph_stats()
        hub_files = self._identify_hubs(graph_stats)

        if progress_callback:
            progress_callback("atlas_generation", 1, 3)

        if not modules:
            logger.info("No modules found — generating structural atlas")
            return self.generate_structural()

        if self.llm is None:
            logger.info("No LLM configured — generating structural atlas")
            return self.generate_structural()

        # Compute budget-aware char targets
        file_count = graph_stats.get("file_count", 0)
        target_chars, max_chars = self._atlas_output_limits(file_count, kind="full")

        # Format prompt inputs
        module_text = self._format_modules(modules)
        layer_text = self._format_layers(epistemic)
        stats_text = self._format_graph_stats(graph_stats)
        hub_text = self._format_hubs(hub_files)

        system = ATLAS_SYSTEM.format(
            target_chars=target_chars,
            max_chars=max_chars,
        )
        prompt = ATLAS_PROMPT.format(
            module_summaries=module_text,
            architecture_layers=layer_text,
            graph_stats=stats_text,
            hub_files=hub_text,
            target_chars=target_chars,
            max_chars=max_chars,
        )
        from prep.core.prompt_budget import budget_for_client
        root_budget = budget_for_client(self.llm, 8192)
        src_grounding = self._format_hub_source_grounding(
            [p for p, _deg in hub_files], budget=root_budget,
        )
        if src_grounding:
            prompt = f"{prompt}{src_grounding}"

        if progress_callback:
            progress_callback("atlas_generation", 2, 3)

        # One reasoning LLM call — free-form prose, not JSON.
        # Disable thinking mode: qwen3/deepseek reasoning models stream their
        # internal deliberation as plain text when think=None, corrupting the
        # stored atlas.  We want only the final answer.
        prompt_tokens = len(prompt) // 4
        num_predict, num_ctx, warnings = compute_optimal_settings(
            task=PipelineTask.ATLAS,
            prompt_tokens=prompt_tokens,
            model=self.llm.model,
            think=False, endpoint_id=getattr(self.llm, "endpoint_id", None), provider=self.llm.provider, endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
        )

        from prep.core.llm_client import LLMRequestAborted
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError

        try:
            if hold_paused_for_llm(self.llm, self.project_id, logger):
                raise_hold_paused_for_llm(self.llm, self.project_id)
            text, tokens = self.llm.generate(
                prompt, system=system, num_predict=num_predict, num_ctx=num_ctx,
                json_mode=False, temperature=0.3, think=False,
            )
            content = self._postprocess(text, max_chars)
        except HoldPausedError:
            raise
        except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
            if cancel_token:
                cancel_token.raise_if_cancelled()
            raise
        except Exception as e:
            logger.warning("Atlas LLM generation failed: %s — falling back to structural", e)
            return self.generate_structural()

        # Quality gate: reject extremely short output
        if len(content) < MIN_ATLAS_CHARS // 2:
            logger.warning(
                "Atlas output too short (%d chars, min %d) — falling back to structural",
                len(content), MIN_ATLAS_CHARS // 2,
            )
            return self.generate_structural()

        # Content gate: reject prompt-leak / repeat-loop / missing-section output
        reject_reason = validate_atlas_content(content)
        if reject_reason:
            logger.warning(
                "Atlas output rejected by content validator (%s) — falling back to structural",
                reject_reason,
            )
            return self.generate_structural()

        doc = AtlasDocument(
            content=content,
            generated_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model if self.llm else "unknown",
            file_count=graph_stats.get("file_count", 0),
            module_count=len(full_modules),
            char_count=len(content),
            mode="llm",
            segment_ids=self._current_segment_ids(),
        )

        self._save(doc)

        duration_ms = (time.monotonic() - start) * 1000
        logger.info(
            "Atlas generated: %d chars, %d modules, %.1fs",
            len(content), len(full_modules), duration_ms / 1000,
        )

        if progress_callback:
            progress_callback("atlas_complete", 3, 3)

        return doc

    def generate_structural(self) -> AtlasDocument:
        """Generate a structural-only Atlas from graph stats (no LLM).

        Available to all tiers. Provides basic orientation: languages,
        file counts, hub files, module domains.
        """
        graph_stats = self._load_graph_stats()
        full_modules = self._load_modules()
        modules = full_modules  # may be capped for prompt; full set used for metadata

        if self.llm:
            from prep.core.context_config import detect_available_vram_gb
            from prep.core.model_capabilities import resolve_caps
            caps = resolve_caps(
                getattr(self.llm, "endpoint_id", None),
                self.llm.model,
                provider=self.llm.provider,
                endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
            )
            vram = detect_available_vram_gb() if caps.is_local else 0.0
            cap = compute_module_cap(
                len(modules),
                available_vram_gb=vram,
                model=self.llm.model,
                is_local=caps.is_local,
                context_window=caps.effective_window,
            )
            if cap < len(modules):
                # Sort by file count descending and take top N
                modules = sorted(modules, key=lambda x: -x.get("file_count", 0))[:cap]
                logger.info("Capped atlas modules at %d (from %d)", cap, len(modules))

        epistemic = self._load_epistemic_summary()
        hub_files = self._identify_hubs(graph_stats)

        file_count = graph_stats.get("file_count", 0)
        if file_count < MIN_FILES_FOR_ATLAS:
            content = ""
        else:
            content = self._build_structural_content(
                graph_stats, modules, epistemic, hub_files,
            )

        doc = AtlasDocument(
            content=content,
            generated_at=datetime.now(timezone.utc).isoformat(),
            model="structural",
            file_count=file_count,
            module_count=len(full_modules),
            char_count=len(content),
            mode="structural",
            segment_ids=self._current_segment_ids(),
        )

        self._save(doc)
        return doc

    # ── Segmented Atlas ───────────────────────────────────────────

    def generate_segmented(
        self,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        cancel_token: Optional[Any] = None,
    ) -> Tuple[AtlasDocument, List[SegmentDocument]]:
        """Generate hierarchical atlas: root + per-segment atlases.

        Discovers segments from directory structure, generates a short root
        atlas for global orientation, then generates per-segment atlases for
        subsystem depth.

        Returns:
            (root_doc, [segment_docs]) tuple.
        """
        start = time.monotonic()

        # Discover segments
        segments = compute_segments(
            self.index_dir, self.project_root, extra_deep_dirs=self._atlas_deep_dirs()
        )
        if not segments or len(segments) < 2:
            logger.info("Too few segments (%d) — falling back to single atlas", len(segments))
            doc = self.generate(progress_callback=progress_callback)
            return doc, []

        total_steps = 1 + len(segments)  # root + each segment
        if progress_callback:
            progress_callback("atlas_segmented", 0, total_steps)

        # Load shared data
        modules = self._load_modules()

        if self.llm:
            from prep.core.context_config import detect_available_vram_gb
            from prep.core.model_capabilities import resolve_caps
            caps = resolve_caps(
                getattr(self.llm, "endpoint_id", None),
                self.llm.model,
                provider=self.llm.provider,
                endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
            )
            vram = detect_available_vram_gb() if caps.is_local else 0.0
            cap = compute_module_cap(
                len(modules),
                available_vram_gb=vram,
                model=self.llm.model,
                is_local=caps.is_local,
                context_window=caps.effective_window,
            )
            if cap < len(modules):
                # Sort by file count descending and take top N
                modules = sorted(modules, key=lambda x: -x.get("file_count", 0))[:cap]
                logger.info("Capped atlas modules at %d (from %d)", cap, len(modules))

        epistemic = self._load_epistemic_summary()
        graph_stats = self._load_graph_stats()
        hub_files = self._identify_hubs(graph_stats)

        if self.llm is None:
            logger.info("No LLM — falling back to single structural atlas")
            doc = self.generate_structural()
            return doc, []

        # Generate root atlas
        root_doc = self._generate_root_atlas(segments, graph_stats, modules, cancel_token=cancel_token)
        if progress_callback:
            progress_callback("atlas_segmented", 1, total_steps)

        # Phase 79: Swarm-orchestrated segment generation
        # Use swarm when: model supports it, swarm is enabled, and enough segments
        swarm_tier = get_swarm_tier(
            self.llm.provider,
            self.llm.model,
            endpoint_id=getattr(self.llm, "endpoint_id", None),
            endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
        )
        swarm_threshold = get_min_groups_threshold()
        use_swarm = (
            swarm_tier.can_coordinate
            and self._get_swarm_enabled()
            and len(segments) >= swarm_threshold
        )
        if use_swarm:
            logger.info(
                "[Swarm] Atlas swarm activated: %d segments, tier=%s",
                len(segments), swarm_tier,
            )
            swarm_docs, swarm_result = self._run_swarm(
                segments, modules, epistemic, graph_stats, hub_files,
                progress_callback=progress_callback,
                cancel_token=cancel_token,
                root_doc=root_doc,
            )
            # 2026-05-27 (Phase 141): check completeness BEFORE accepting
            # swarm output as the final atlas.  If the wall-cap or stall
            # cancelled some workers, ``len(worker_results) < len(segments)``
            # — accepting the partial set would produce a smaller
            # atlas_segments_manifest.json than the previous run, which
            # the IntegrityGuard would (correctly) flag as a MAJOR_SHRINK.
            # Atlas's sequential fallback path below CAN produce a
            # complete result, so fall through to it rather than raising
            # — wasted swarm work, but the user gets a complete atlas.
            if swarm_result is not None and swarm_result.paused:
                info = swarm_result.pause_info or {}
                raise HoldPausedError(
                    info.get("project_id") or self.project_id or "<unset>",
                    info.get("endpoint_id") or "<unresolved>",
                    pause_info=info,
                )
            swarm_complete = (
                swarm_result is not None
                and not swarm_result.paused
                and len(swarm_result.worker_results) >= len(segments)
            )
            if swarm_docs and swarm_complete:
                if swarm_result and swarm_result.synthesis:
                    self._write_atlas_synthesis(swarm_result)
                # Persist the root atlas. The Phase 79 swarm-success branch
                # previously fell through to `return` without saving — the
                # sequential fallback path below ends with self._save(doc),
                # but this branch did not. Result: atlas_segments/*,
                # atlas_routing.json, atlas_markdown_links.json, and
                # atlas_manifest.json all updated on swarm success, but
                # the root atlas.json was never (re)written. Downstream
                # (dashboard atlas panel, /pipeline/status atlas.exists,
                # is_stale's consumed_changeset_run_id read) then fell
                # back to the golden checkpoint and reported stale-after-
                # rebuild. _save() also stamps consumed_changeset_run_id
                # so Phase 136 Part 11's is_stale short-circuit fires
                # correctly on the next call.
                self._save(root_doc)
                duration_s = time.monotonic() - start
                logger.info(
                    "Segmented atlas (swarm): root + %d segments in %.1fs",
                    len(swarm_docs), duration_s,
                )
                if progress_callback:
                    progress_callback("atlas_complete", total_steps, total_steps)
                return root_doc, swarm_docs
            if swarm_docs and not swarm_complete:
                attempted = (
                    len(swarm_result.worker_results) if swarm_result else 0
                )
                logger.error(
                    "[Swarm] Atlas swarm INCOMPLETE: %d of %d segments attempted "
                    "(rest cancelled by wall-cap or stall).  Discarding partial "
                    "result and falling through to sequential generation to "
                    "produce a complete atlas.  Wasted swarm cost: ~%d LLM calls.",
                    attempted, len(segments), attempted,
                )
            else:
                logger.warning("[Swarm] Atlas swarm returned empty results — falling back to standard path")

        # Generate per-segment atlases
        # Phase 72: Use the scheduler's batch concurrency budget to
        # process multiple segments in parallel when using cloud endpoints.
        try:
            from prep.core.batch_profiles import get_batch_concurrency
            concurrency = get_batch_concurrency(
                self.llm.provider,
                model=self.llm.model,
                endpoint_id=getattr(self.llm, "endpoint_id", None),
            )
        except Exception as exc:
            logger.warning("get_batch_concurrency failed for atlas, falling back to sequential: %s", exc)
            concurrency = 1

        logger.info(
            "Segmented atlas: generating %d segment atlases with concurrency=%d",
            len(segments), concurrency,
        )

        segment_docs: List[SegmentDocument] = []
        shared_prefix, cache_key, prefix_gate = self._build_segment_cache_context(
            segments, hub_files, root_doc, concurrency,
        )

        self._active_segment_shared_prefix = shared_prefix
        self._active_segment_cache_key = cache_key
        self._active_segment_prefix_gate = prefix_gate
        try:
            if concurrency > 1 and len(segments) > 1:
                import threading
                from concurrent.futures import ThreadPoolExecutor, as_completed
                from prep.services.token_telemetry import inherit_telemetry_context

                lock = threading.Lock()
                done_count = 0

                def _gen_segment(seg):
                    if cancel_token:
                        cancel_token.raise_if_cancelled()
                    return self._generate_segment_atlas(
                        seg, modules, epistemic, graph_stats, hub_files, segments,
                    )

                wrapped_gen_segment = inherit_telemetry_context(_gen_segment)
                with ThreadPoolExecutor(max_workers=min(concurrency, len(segments))) as pool:
                    futures = {
                        pool.submit(wrapped_gen_segment, seg): seg
                        for seg in segments
                    }
                    for future in as_completed(futures):
                        if cancel_token:
                            cancel_token.raise_if_cancelled()
                        seg = futures[future]
                        try:
                            seg_doc = future.result()
                            with lock:
                                segment_docs.append(seg_doc)
                        except HoldPausedError:
                            raise
                        except Exception as e:
                            from prep.core.llm_client import LLMRequestAborted
                            from prep.services.cancellation import (
                                PipelineCancelledError,
                                PipelinePausedError,
                            )
                            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                                if cancel_token:
                                    cancel_token.raise_if_cancelled()
                                raise
                            logger.warning("Failed to generate segment atlas for %s: %s", seg.id, e)

                        with lock:
                            done_count += 1
                            if progress_callback:
                                progress_callback("atlas_segmented", 1 + done_count, total_steps)
            else:
                for i, segment in enumerate(segments):
                    if cancel_token:
                        cancel_token.raise_if_cancelled()
                    try:
                        seg_doc = self._generate_segment_atlas(
                            segment, modules, epistemic, graph_stats, hub_files, segments,
                        )
                        segment_docs.append(seg_doc)
                    except HoldPausedError:
                        raise
                    except Exception as e:
                        from prep.core.llm_client import LLMRequestAborted
                        from prep.services.cancellation import (
                            PipelineCancelledError,
                            PipelinePausedError,
                        )
                        if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                            if cancel_token:
                                cancel_token.raise_if_cancelled()
                            raise
                        logger.warning("Failed to generate segment atlas for %s: %s", segment.id, e)

                    if progress_callback:
                        progress_callback("atlas_segmented", 2 + i, total_steps)
        finally:
            self._active_segment_shared_prefix = ""
            self._active_segment_cache_key = None
            self._active_segment_prefix_gate = None

        duration_s = time.monotonic() - start
        logger.info(
            "Segmented atlas: root + %d segments in %.1fs (concurrency=%d)",
            len(segment_docs), duration_s, concurrency,
        )

        if progress_callback:
            progress_callback("atlas_complete", total_steps, total_steps)

        return root_doc, segment_docs

    # ── Profile-keyed prompt selection (T-S2.3) ─────────────────────

    def _profile_gate(self):
        """Return a ProfileGate for this project, preferring the injected
        worker gate and falling back to a throwaway ATLAS-stage gate."""
        gate = getattr(self, "profile_gate", None)
        if gate is not None:
            return gate
        if not self.project_id:
            return None
        try:
            from prep.services.pipeline.stages import StageId
            from prep.core.pipeline_profiles import ProfileGate

            return ProfileGate(self.project_id, StageId.ATLAS)
        except Exception:  # pragma: no cover - atlas must never break on profile resolution
            return None

    def _dominant_profile(self, file_paths: List[str]) -> str:
        """Resolve the dominant pipeline profile over *file_paths* by scope
        membership (T-S2.3). Returns ``"code"`` when no gate / no paths, so
        unscoped projects keep the legacy prompts unchanged."""
        gate = self._profile_gate()
        if gate is None or not file_paths:
            return "code"
        from collections import Counter

        counts: Counter = Counter()
        # Cap the sample for large corpora — a dominant-profile read over
        # 16K doc paths is the expensive part; 2K is a stable sample.
        for fp in file_paths[:2000]:
            try:
                counts[gate.profile_for_path(fp)] += 1
            except Exception:
                counts["code"] += 1
        if not counts:
            return "code"
        return counts.most_common(1)[0][0]

    def _root_prompt_for(self, segments: List[Segment]) -> Tuple[str, bool]:
        """Pick the root atlas prompt by project-wide dominant profile.

        Returns ``(prompt_template, mixed_host)``. Mixed (prose_docs
        dominant with a system_config host scope also present) → CORPUS
        variant with ``mixed_host=True`` so the caller folds a host-
        configuration note into the cross-cutting data (Halbert is
        knowledge-dominant by volume).
        """
        all_paths: List[str] = []
        for seg in segments:
            all_paths.extend(seg.file_paths)
        profiles_seen: set = set()
        gate = self._profile_gate()
        if gate is not None:
            for fp in all_paths[:2000]:
                try:
                    profiles_seen.add(gate.profile_for_path(fp))
                except Exception:
                    pass
        dominant = self._dominant_profile(all_paths)
        if dominant == "system_config":
            return HOST_ATLAS_PROMPT, False
        if dominant == "prose_docs":
            mixed_host = "system_config" in profiles_seen
            return CORPUS_ATLAS_PROMPT, mixed_host
        return ROOT_ATLAS_PROMPT, False

    def _segment_prompt_for(self, segment: Segment) -> str:
        """Pick the per-segment atlas prompt by the segment's dominant
        profile (majority of its file paths by scope membership)."""
        dominant = self._dominant_profile(segment.file_paths)
        if dominant == "prose_docs":
            return SEGMENT_CORPUS_PROMPT
        if dominant == "system_config":
            return SEGMENT_HOST_PROMPT
        return SEGMENT_ATLAS_PROMPT

    def _atlas_deep_dirs(self) -> Optional[List[str]]:
        """Project-config ``atlas_deep_dirs`` (T-S2.4): extra top-level dirs
        to segment at depth 2 (e.g. ``['knowledge']`` → ``knowledge/linux``,
        ``knowledge/macos``). None when unset → compute_segments stays
        byte-identical to before.
        """
        if not self.project_id:
            return None
        try:
            from prep.services.project_helpers import require_project

            proj = require_project(self.project_id)
            cfg = proj.config if isinstance(proj.config, dict) else {}
            dirs = cfg.get("atlas_deep_dirs")
            if isinstance(dirs, list) and dirs:
                return [str(d) for d in dirs if d]
        except Exception:  # pragma: no cover - never break atlas on config read
            logger.debug("atlas_deep_dirs read failed for %s", self.project_id, exc_info=True)
        return None

    def _generate_root_atlas(
        self,
        segments: List[Segment],
        graph_stats: Dict[str, Any],
        modules: List[Dict[str, Any]],
        cancel_token: Any = None,
    ) -> AtlasDocument:
        """Generate the root atlas — global orientation header.

        Budget scales with project size (55% of full atlas budget,
        clamped 1200-2500) so it's useful on its own in the dashboard.
        """
        file_count = graph_stats.get("file_count", 0)
        target_chars, max_chars = self._atlas_output_limits(file_count, kind="root")

        # Format segment map
        seg_lines: List[str] = []
        for seg in segments:
            tags_str = ", ".join(seg.domain_tags[:5]) if seg.domain_tags else "(no tags)"
            seg_lines.append(f"- {seg.name} ({seg.dir_path}, {seg.file_count} files): {tags_str}")
        segment_map = "\n".join(seg_lines)

        # Format graph stats
        stats_text = self._format_graph_stats(graph_stats)

        # Cross-cutting: extract hub files and shared domain tags across segments
        hub_files = self._identify_hubs(graph_stats)
        cross_parts: List[str] = []
        if hub_files:
            # Phase 105: decorate with evidence labels when available
            hub_str = self._hub_str_with_evidence(hub_files[:5])
            cross_parts.append(f"Hub files: {hub_str}")

            # Phase 105: append Active zones line when evidence qualifies
            zones_line = self._hot_zones_line()
            if zones_line:
                cross_parts.append(zones_line)

        # Find domain tags shared across multiple segments
        tag_segments: Dict[str, int] = defaultdict(int)
        for seg in segments:
            for tag in seg.domain_tags[:5]:
                tag_segments[tag] += 1
        shared_tags = [t for t, c in sorted(tag_segments.items(), key=lambda x: -x[1]) if c >= 2]
        if shared_tags:
            cross_parts.append(f"Shared domains: {', '.join(shared_tags[:8])}")

        cross_cutting = "\n".join(cross_parts) if cross_parts else "(insufficient data)"

        # T-S2.3: profile-keyed root prompt. Mixed (knowledge-dominant with
        # a host config scope present) folds a host-configuration note into
        # the cross-cutting data the CORPUS prompt receives.
        root_prompt_tmpl, mixed_host = self._root_prompt_for(segments)
        if mixed_host:
            host_segments = [s for s in segments if self._dominant_profile(s.file_paths) == "system_config"]
            if host_segments:
                host_names = ", ".join(s.name for s in host_segments[:6])
                cross_cutting = (
                    cross_cutting + f"\nHost config segments present: {host_names}. "
                    "Include a brief HOST CONFIG paragraph in the header noting the "
                    "host's configured services/auth surfaces covered by those segments."
                )

        system = ROOT_ATLAS_SYSTEM.format(target_chars=target_chars, max_chars=max_chars)
        prompt = root_prompt_tmpl.format(
            segment_map=segment_map,
            graph_stats=stats_text,
            cross_cutting=cross_cutting,
            target_chars=target_chars,
            max_chars=max_chars,
        )
        if self.llm is not None and hub_files:
            from prep.core.prompt_budget import budget_for_client
            root_budget = budget_for_client(self.llm, 8192)
            src_grounding = self._format_hub_source_grounding(
                [p for p, _deg in hub_files], budget=root_budget, share=0.25,
            )
            if src_grounding:
                prompt = f"{prompt}{src_grounding}"

        prompt_tokens = len(prompt) // 4
        num_predict, num_ctx, warnings = compute_optimal_settings(
            task=PipelineTask.ATLAS,
            prompt_tokens=prompt_tokens,
            model=self.llm.model,
            think=False, endpoint_id=getattr(self.llm, "endpoint_id", None), provider=self.llm.provider, endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
        )

        from prep.core.llm_client import LLMRequestAborted
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError

        try:
            if hold_paused_for_llm(self.llm, self.project_id, logger):
                raise_hold_paused_for_llm(self.llm, self.project_id)
            text, tokens = self.llm.generate(
                prompt, system=system, num_predict=num_predict, num_ctx=num_ctx,
                json_mode=False, temperature=0.3, think=False,
            )
            content = self._postprocess(text, max_chars)
        except HoldPausedError:
            raise
        except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
            if cancel_token:
                cancel_token.raise_if_cancelled()
            raise
        except Exception as e:
            logger.warning("Root atlas LLM failed: %s — using structural", e)
            content = ""

        # Quality gate: thinking models may produce only <think> tokens which
        # _postprocess strips, leaving empty content.  Fall back to structural.
        if len(content) < MIN_ATLAS_CHARS // 2:
            if content:
                logger.warning(
                    "Root atlas LLM output too short (%d chars) — using structural",
                    len(content),
                )
            else:
                logger.warning("Root atlas LLM output empty after postprocess — using structural")
            content = self._build_structural_content(
                graph_stats, modules, self._load_epistemic_summary(),
                self._identify_hubs(graph_stats),
            )
        else:
            # Content gate: reject prompt-leak / repeat-loop / missing-section output.
            # Observed in dogfood (2026-05-06) on this repo's own index.
            reject_reason = validate_atlas_content(content)
            if reject_reason:
                logger.warning(
                    "Root atlas LLM output rejected by content validator (%s) — using structural",
                    reject_reason,
                )
                content = self._build_structural_content(
                    graph_stats, modules, self._load_epistemic_summary(),
                    self._identify_hubs(graph_stats),
                )

        full_modules = self._load_modules()

        doc = AtlasDocument(
            content=content,
            generated_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model if self.llm else "structural",
            file_count=graph_stats.get("file_count", 0),
            module_count=len(full_modules),
            char_count=len(content),
            mode="llm" if self.llm else "structural",
            segment_ids=self._current_segment_ids(),
        )

        self._save(doc)
        # Save segment manifest alongside root atlas
        self._save_segment_manifest(segments)
        return doc

    def _generate_segment_atlas(
        self,
        segment: Segment,
        all_modules: List[Dict[str, Any]],
        epistemic: Dict[str, Any],
        graph_stats: Dict[str, Any],
        hub_files: List[Tuple[str, int]],
        all_segments: List[Segment],
    ) -> SegmentDocument:
        """Generate atlas for one segment."""
        system, prompt, max_chars, seg_modules, seg_hubs = self._prepare_segment_prompt(
            segment, all_modules, hub_files, all_segments,
        )

        prompt_tokens = len(prompt) // 4
        num_predict, num_ctx, warnings = compute_optimal_settings(
            task=PipelineTask.ATLAS,
            prompt_tokens=prompt_tokens,
            model=self.llm.model,
            think=False, endpoint_id=getattr(self.llm, "endpoint_id", None), provider=self.llm.provider, endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
        )

        gate = self._active_segment_prefix_gate
        cache_key = self._active_segment_cache_key
        is_leader = gate.claim_leader() if gate is not None else False
        if gate is not None and not is_leader:
            gate.wait_for_warm()

        from prep.core.llm_client import LLMRequestAborted
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError

        try:
            if hold_paused_for_llm(self.llm, self.project_id, logger):
                raise_hold_paused_for_llm(self.llm, self.project_id)
            from prep.core.prefix_gate import call_llm_with_cache
            text, tokens = call_llm_with_cache(
                self.llm,
                prompt,
                system=system,
                num_predict=num_predict,
                num_ctx=num_ctx,
                json_mode=False,
                temperature=0.3,
                think=False,
                prompt_cache_key=cache_key,
                on_first_chunk=gate.mark_warm if (gate is not None and is_leader) else None,
            )
            content = self._postprocess(text, max_chars)
        except HoldPausedError:
            raise
        except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
            raise
        except Exception as e:
            logger.warning("Segment atlas LLM failed for %s: %s — using structural", segment.name, e)
            content = ""
        finally:
            if gate is not None and is_leader:
                gate.mark_warm()

        # Quality gate: fall back to structural summary for this segment
        reject_reason = (
            None if len(content) < SEGMENT_ATLAS_MIN_CHARS // 2
            else validate_atlas_content(content)
        )
        if len(content) < SEGMENT_ATLAS_MIN_CHARS // 2 or reject_reason:
            if reject_reason:
                logger.warning(
                    "Segment atlas %s: rejected by content validator (%s) — using structural",
                    segment.name, reject_reason,
                )
            else:
                logger.warning(
                    "Segment atlas %s: LLM output too short (%d chars) — using structural",
                    segment.name, len(content),
                )
            parts = [f"SEGMENT: {segment.name} ({segment.dir_path}, {segment.file_count} files)"]
            if seg_modules:
                mod_names = [m.get("name", "?") for m in seg_modules[:10]]
                parts.append(f"Modules: {', '.join(mod_names)}")
            if seg_hubs:
                hub_str = ", ".join(f"{p} ({d} edges)" for p, d in seg_hubs[:5])
                parts.append(f"Key files: {hub_str}")
            top_files = segment.file_paths[:15]
            parts.append(f"Files: {', '.join(top_files)}")
            content = ". ".join(parts)

        seg_doc = SegmentDocument(
            content=content,
            generated_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model,
            segment_id=segment.id,
            segment_name=segment.name,
            dir_path=segment.dir_path,
            file_count=segment.file_count,
            char_count=len(content),
            mode="llm",
        )

        self._save_segment(seg_doc)
        return seg_doc

    def _generate_segment_atlas_with_angle(
        self,
        segment: Segment,
        all_modules: List[Dict[str, Any]],
        epistemic: Dict[str, Any],
        graph_stats: Dict[str, Any],
        hub_files: List[Tuple[str, int]],
        all_segments: List[Segment],
        analysis_focus: str,
        cross_segment_hints: List[str],
    ) -> SegmentDocument:
        """Generate atlas for one segment with coordinator-assigned analysis angle.

        Extends _generate_segment_atlas by appending coordinator guidance to
        the prompt before the LLM call. Used by the atlas swarm fan-out phase.
        """
        system, prompt, max_chars, seg_modules, seg_hubs = self._prepare_segment_prompt(
            segment,
            all_modules,
            hub_files,
            all_segments,
            analysis_focus=analysis_focus,
            cross_segment_hints=cross_segment_hints,
        )

        prompt_tokens = len(prompt) // 4
        num_predict, num_ctx, warnings = compute_optimal_settings(
            task=PipelineTask.ATLAS,
            prompt_tokens=prompt_tokens,
            model=self.llm.model,
            think=False, endpoint_id=getattr(self.llm, "endpoint_id", None), provider=self.llm.provider, endpoint_url=str(getattr(self.llm, "endpoint_url", "") or ""),
        )

        gate = self._active_segment_prefix_gate
        cache_key = self._active_segment_cache_key
        is_leader = gate.claim_leader() if gate is not None else False
        if gate is not None and not is_leader:
            gate.wait_for_warm()

        from prep.core.llm_client import LLMRequestAborted
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError

        try:
            if hold_paused_for_llm(self.llm, self.project_id, logger):
                raise_hold_paused_for_llm(self.llm, self.project_id)
            from prep.core.prefix_gate import call_llm_with_cache
            text, tokens = call_llm_with_cache(
                self.llm,
                prompt,
                system=system,
                num_predict=num_predict,
                num_ctx=num_ctx,
                json_mode=False,
                temperature=0.3,
                think=False,
                prompt_cache_key=cache_key,
                on_first_chunk=gate.mark_warm if (gate is not None and is_leader) else None,
            )
            content = self._postprocess(text, max_chars)
        except HoldPausedError:
            raise
        except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
            raise
        except Exception as e:
            logger.warning(
                "Segment atlas (swarm) LLM failed for %s: %s — using structural",
                segment.name, e,
            )
            content = ""
        finally:
            if gate is not None and is_leader:
                gate.mark_warm()

        # Quality gate: fall back to structural summary for this segment
        reject_reason = (
            None if len(content) < SEGMENT_ATLAS_MIN_CHARS // 2
            else validate_atlas_content(content)
        )
        if len(content) < SEGMENT_ATLAS_MIN_CHARS // 2 or reject_reason:
            if reject_reason:
                logger.warning(
                    "Segment atlas (swarm) %s: rejected by content validator (%s) — using structural",
                    segment.name, reject_reason,
                )
            else:
                logger.warning(
                    "Segment atlas (swarm) %s: LLM output too short (%d chars) — using structural",
                    segment.name, len(content),
                )
            parts = [f"SEGMENT: {segment.name} ({segment.dir_path}, {segment.file_count} files)"]
            if seg_modules:
                mod_names = [m.get("name", "?") for m in seg_modules[:10]]
                parts.append(f"Modules: {', '.join(mod_names)}")
            if seg_hubs:
                hub_str = ", ".join(f"{p} ({d} edges)" for p, d in seg_hubs[:5])
                parts.append(f"Key files: {hub_str}")
            top_files = segment.file_paths[:15]
            parts.append(f"Files: {', '.join(top_files)}")
            content = ". ".join(parts)

        seg_doc = SegmentDocument(
            content=content,
            generated_at=datetime.now(timezone.utc).isoformat(),
            model=self.llm.model,
            segment_id=segment.id,
            segment_name=segment.name,
            dir_path=segment.dir_path,
            file_count=segment.file_count,
            char_count=len(content),
            mode="llm",
        )

        self._save_segment(seg_doc)
        return seg_doc

    def _run_swarm(
        self,
        segments: List[Segment],
        all_modules: List[Dict[str, Any]],
        epistemic: Dict[str, Any],
        graph_stats: Dict[str, Any],
        hub_files: List[Tuple[str, int]],
        progress_callback: Optional[Callable[..., None]] = None,
        cancel_token: Optional[Any] = None,
        root_doc: Optional[AtlasDocument] = None,
    ) -> Tuple[List[SegmentDocument], Optional[SwarmResult]]:
        """Run swarm-orchestrated segment atlas generation.

        Returns (segment_docs, swarm_result).
        Empty list signals the caller to fall back to standard path.
        """
        # Phase 79: Swarm stages bypass the scheduler's fair-share division
        # to get the full concurrency budget. The stage still waits its turn
        # in the queue — only the worker parallelism is maximized.
        # Phase 82: concurrency is scheduler-driven. scheduler.full_budget_for_swarm()
        # returns slot.dynamic_capacity discovered by AIMD for cloud endpoints and
        # VRAM-bounded max_concurrent for local nodes. batch_profiles.get_batch_concurrency()
        # reads the same scheduler. No extra cap here — the real ceiling is
        # discovered live from provider rate-limit responses.
        concurrency = 1
        try:
            from prep.services.pipeline.scheduler import pipeline_scheduler
            full = pipeline_scheduler.full_budget_for_swarm(
                self.llm.provider, self.llm.model,
                endpoint_id=getattr(self.llm, "endpoint_id", None),
            )
            if full is not None:
                concurrency = full
        except (ImportError, Exception) as exc:
            logger.debug("Swarm full budget unavailable, trying batch concurrency: %s", exc)
        if concurrency <= 1:
            try:
                from prep.core.batch_profiles import get_batch_concurrency
                concurrency = get_batch_concurrency(
                    self.llm.provider,
                    model=self.llm.model,
                    endpoint_id=getattr(self.llm, "endpoint_id", None),
                )
            except Exception:
                concurrency = 1
        is_cloud = _is_cloud_endpoint(self.llm)
        logger.info("[Swarm] Atlas using concurrency=%d for fan-out (cloud=%s)", concurrency, is_cloud)

        # F-59 rework: set per-worker and wall-time caps to prevent
        # apparent hangs on sequential cloud endpoints.
        # Phase 112: coord and worker decoupled — coord uses coordinator_llm slot.
        # 2026-05-27 (Phase 141): scale wall budget with workload.
        # See compute_swarm_wall_budget docstring for rationale.
        wall_budget = compute_swarm_wall_budget(
            n_items=len(segments), concurrency=concurrency, is_cloud=is_cloud,
        )
        orch = SwarmOrchestrator(
            coordinator_llm=WorkerFactory._get_coordinator_llm_client(),
            worker_llm=self.llm,
            concurrency=concurrency,
            # Cloud coord/synth timeouts: 10s/120s → 180s/240s.
            # See group_reasoning.py for rationale — Qwen3.6-Plus needs
            # 100K-token-class headroom for coord prompts, and atlas
            # generation has the same prompt-size profile as cluster
            # synthesis so the same budget applies.
            coordinator_timeout_s=180.0 if is_cloud else 90.0,
            synthesis_timeout_s=240.0 if is_cloud else 180.0,
            worker_timeout_s=180.0 if is_cloud else 300.0,
            max_wall_time_s=wall_budget,
            # P127-F2: CodebaseAtlas now carries self.project_id; thread
            # it into the swarm so the worker_llm dispatch respects the
            # multi-project soft-hold gate.
            project_id=self.project_id or None,
        )

        # Build WorkItems from segments
        items: List[WorkItem] = []
        seg_map: Dict[str, Segment] = {}
        for seg in segments:
            seg_map[seg.id] = seg
            summary = (
                f"{seg.dir_path} ({seg.file_count} files); "
                f"domains: {', '.join(seg.domain_tags[:5]) if seg.domain_tags else 'unknown'}"
            )
            full_context = json.dumps({
                "segment_id": seg.id,
                "name": seg.name,
                "dir_path": seg.dir_path,
                "file_count": seg.file_count,
                "file_paths": seg.file_paths[:20],
                "module_ids": seg.module_ids[:10],
                "domain_tags": seg.domain_tags,
            })
            items.append(WorkItem(id=seg.id, summary=summary, full_context=full_context))

        coordinator_prompt = (
            "You are coordinating parallel architectural analysis of {n} codebase segments.\n"
            "Each segment is a directory-based subsystem.\n\n"
            "Segments:\n{{group_summaries}}\n\n"
            "For EACH segment, assign a specific analysis_angle (architectural focus area)\n"
            "and priority_concerns (cross-segment dependencies or risks to highlight).\n\n"
            "Respond with JSON:\n"
            '{{"assignments": [{{"item_id": "seg:...", "analysis_angle": "...", '
            '"priority_concerns": ["..."]}}]}}'
        ).format(n=len(items))

        synthesis_prompt = (
            "Below are the atlas results from {n} parallel segment analyses.\n\n"
            "{{worker_outputs}}\n\n"
            "Synthesize cross-segment patterns:\n"
            '{{"cross_segment_data_flows": ["..."], '
            '"shared_dependencies": ["..."], '
            '"architectural_coherence": "high|medium|low", '
            '"key_insight": "..."}}'
        ).format(n=len(items))

        def worker_fn(item: WorkItem, assignment: WorkerAssignment) -> Optional[str]:
            if cancel_token:
                cancel_token.raise_if_cancelled()
            seg = seg_map.get(item.id)
            if seg is None:
                return None
            try:
                seg_doc = self._generate_segment_atlas_with_angle(
                    seg, all_modules, epistemic, graph_stats, hub_files, segments,
                    analysis_focus=assignment.analysis_angle,
                    cross_segment_hints=assignment.priority_concerns,
                )
                return json.dumps({
                    "segment_id": seg_doc.segment_id,
                    "dir_path": seg_doc.dir_path,
                    "content": seg_doc.content,
                    "file_count": seg_doc.file_count,
                })
            except Exception as exc:
                from prep.core.llm_client import LLMRequestAborted
                from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
                from prep.services.pipeline.holds import HoldPausedError
                if isinstance(
                    exc,
                    (HoldPausedError, PipelinePausedError, PipelineCancelledError, LLMRequestAborted),
                ):
                    raise
                logger.warning("[Swarm] Worker failed for segment %s: %s", item.id, exc)
                return None

        def progress_fn(done: int, total: int) -> None:
            if progress_callback:
                progress_callback("atlas_segmented", 1 + done, 1 + total)

        shared_prefix, cache_key, prefix_gate = self._build_segment_cache_context(
            segments, hub_files, root_doc, concurrency,
        )
        self._active_segment_shared_prefix = shared_prefix
        self._active_segment_cache_key = cache_key
        self._active_segment_prefix_gate = prefix_gate
        try:
            result = orch.execute(
                items=items,
                coordinator_prompt=coordinator_prompt,
                worker_fn=worker_fn,
                synthesis_prompt=synthesis_prompt,
                progress_fn=progress_fn,
                cancel_token=cancel_token,
            )
        finally:
            self._active_segment_shared_prefix = ""
            self._active_segment_cache_key = None
            self._active_segment_prefix_gate = None

        if result is None:
            return [], None

        # Convert worker results back to SegmentDocument objects
        seg_docs: List[SegmentDocument] = []
        for wr in result.worker_results:
            if wr.success and wr.parsed:
                try:
                    seg = seg_map.get(wr.item_id)
                    if seg is None:
                        continue
                    content = wr.parsed.get("content", "")
                    seg_file_set = set(seg.file_paths)
                    seg_doc = SegmentDocument(
                        content=content,
                        generated_at=datetime.now(timezone.utc).isoformat(),
                        model=self.llm.model,
                        segment_id=seg.id,
                        segment_name=seg.name,
                        dir_path=seg.dir_path,
                        file_count=seg.file_count,
                        char_count=len(content),
                        mode="llm",
                    )
                    seg_docs.append(seg_doc)
                except (KeyError, ValueError) as exc:
                    logger.warning("[Swarm] Failed to reconstruct SegmentDocument for %s: %s", wr.item_id, exc)

        return seg_docs, result

    def _write_atlas_synthesis(self, result: SwarmResult) -> None:
        """Write swarm atlas synthesis artifact to disk."""
        artifact = {
            "stage": "atlas_swarm_synthesis",
            "model": self.llm.model if self.llm else "unknown",
            "segments_analyzed": result.stats.total_items,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "synthesis": result.synthesis,
            "stats": {
                "workers_succeeded": result.stats.workers_succeeded,
                "workers_failed": result.stats.workers_failed,
                "wall_clock_seconds": round(result.stats.wall_clock_seconds, 1),
            },
        }
        path = self.index_dir / "atlas_swarm_synthesis.json"
        self.index_dir.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(artifact, f, indent=2)
        logger.info("[Swarm] Atlas synthesis written to %s", path)

    def _compute_external_deps(
        self,
        segment: Segment,
        all_segments: List[Segment],
    ) -> str:
        """Compute edges from this segment's files to other segments."""
        seg_file_set = set(segment.file_paths)
        # Build reverse index: file_path → segment_name
        file_to_seg: Dict[str, str] = {}
        for s in all_segments:
            if s.id == segment.id:
                continue
            for fp in s.file_paths:
                file_to_seg[fp] = s.name

        # Count edges to other segments
        dep_counts: Counter = Counter()
        for edge_file in ("trace_edges.jsonl", "trace_inferred_edges.jsonl"):
            edge_path = self.index_dir / edge_file
            if not edge_path.exists():
                continue
            try:
                with open(edge_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                            src = d.get("source", "").replace("file:", "", 1)
                            tgt = d.get("target", "").replace("file:", "", 1)
                            if src in seg_file_set and tgt in file_to_seg:
                                dep_counts[file_to_seg[tgt]] += 1
                            elif tgt in seg_file_set and src in file_to_seg:
                                dep_counts[file_to_seg[src]] += 1
                        except json.JSONDecodeError:
                            continue
            except OSError:
                pass

        if not dep_counts:
            return ""
        parts = [f"{name}: {count} edges" for name, count in dep_counts.most_common(5)]
        return "\n".join(parts)

    # ── Segment Selection (Query-Time) ────────────────────────────

    def build_file_to_segment_index(self) -> Dict[str, str]:
        """Build a mapping of source_path → segment_id for query-time routing.

        Loads the segment manifest from the root atlas and maps each file
        to its segment. Returns empty dict if no segments exist.
        """
        manifest = self._load_segment_manifest()
        if not manifest:
            return {}

        index: Dict[str, str] = {}
        for seg_info in manifest:
            seg_id = seg_info.get("id", "")
            for fp in seg_info.get("file_paths", []):
                index[fp] = seg_id
        return index

    def select_segments(
        self,
        source_paths: List[str],
        max_segments: int = 3,
    ) -> List[SegmentDocument]:
        """Select relevant segment atlases based on search result file paths.

        Maps source_paths to segment IDs, ranks by hit count, returns
        top segments as loaded SegmentDocument objects.
        """
        file_index = self.build_file_to_segment_index()
        if not file_index:
            return []

        # Count hits per segment
        seg_hits: Counter = Counter()
        for path in source_paths:
            seg_id = file_index.get(path)
            if seg_id:
                seg_hits[seg_id] += 1
            else:
                # Try prefix matching for paths that don't exact-match
                for fp, sid in file_index.items():
                    if path.startswith(fp.rsplit("/", 1)[0] + "/") if "/" in fp else False:
                        seg_hits[sid] += 1
                        break

        # Load and return top segments
        result: List[SegmentDocument] = []
        for seg_id, _count in seg_hits.most_common(max_segments):
            doc = self._load_segment(seg_id)
            if doc and doc.content:
                result.append(doc)
        return result

    # ── Routing (Pre-Retrieval Segment Selection) ─────────────────

    def generate_routing(
        self,
        embedder: Any,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
    ) -> List[SegmentDescriptor]:
        """Build routing descriptors from pipeline data and embed them.

        1. Discovers segments via compute_segments()
        2. Builds structural descriptors (no LLM) via build_routing_descriptors()
        3. Embeds each descriptor's COVERS text using the project embedder
        4. Saves descriptors + embeddings to disk

        Returns list of SegmentDescriptor objects (empty if below threshold).
        """
        import numpy as np

        segments = compute_segments(
            self.index_dir, self.project_root, extra_deep_dirs=self._atlas_deep_dirs()
        )
        if not segments or len(segments) < 2:
            logger.info("Too few segments (%d) for routing", len(segments))
            return []

        # Check activation threshold
        graph_stats = self._load_graph_stats()
        file_count = graph_stats.get("file_count", 0)
        modules = self._load_modules()
        if file_count < MIN_FILES_FOR_ROUTING and len(modules) < MIN_MODULES_FOR_ROUTING:
            logger.info(
                "Below routing threshold (files=%d, modules=%d)",
                file_count, len(modules),
            )
            return []

        if progress_callback:
            progress_callback("atlas_routing", 0, len(segments) + 1)

        descriptors = build_routing_descriptors(segments, self.index_dir)
        if not descriptors:
            return []

        if progress_callback:
            progress_callback("atlas_routing", 1, len(segments) + 1)

        # Embed each descriptor's COVERS text
        embed_fn = getattr(embedder, "embed", None)
        if embed_fn is None:
            logger.warning("Embedder has no embed() method — skipping routing embeddings")
            return descriptors

        vectors: List[List[float]] = []
        for i, desc in enumerate(descriptors):
            try:
                result = embed_fn(desc.covers)
                vectors.append(result.vector)
            except Exception as e:
                logger.warning("Failed to embed descriptor %s: %s", desc.segment_id, e)
                vectors.append([])

            if progress_callback:
                progress_callback("atlas_routing", 2 + i, len(segments) + 1)

        # Filter out failed embeddings
        valid_descs: List[SegmentDescriptor] = []
        valid_vecs: List[List[float]] = []
        for desc, vec in zip(descriptors, vectors):
            if vec:
                valid_descs.append(desc)
                valid_vecs.append(vec)

        if not valid_vecs:
            logger.warning("No valid descriptor embeddings produced")
            return []

        embeddings = np.array(valid_vecs, dtype=np.float32)

        # Persist
        self._save_routing(valid_descs, embeddings, getattr(embedder, 'model_name', 'unknown'))

        logger.info(
            "Routing: %d descriptors embedded and saved",
            len(valid_descs),
        )
        return valid_descs

    def load_routing(self) -> Tuple[List[SegmentDescriptor], Optional[Any]]:
        """Load cached routing descriptors and embeddings from disk.

        Returns (descriptors, embeddings_ndarray) or ([], None) if not found.
        """
        routing_path = self.index_dir / "atlas_routing.json"
        embeddings_path = self.index_dir / "atlas_routing_embeddings.npy"

        if not routing_path.exists() or not embeddings_path.exists():
            return [], None

        try:
            with open(routing_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            descriptors = [
                SegmentDescriptor.from_dict(d)
                for d in data.get("descriptors", [])
            ]
        except (json.JSONDecodeError, KeyError, OSError) as e:
            logger.warning("Failed to load routing descriptors: %s", e)
            return [], None

        try:
            import numpy as np
            embeddings = np.load(str(embeddings_path))
        except Exception as e:
            logger.warning("Failed to load routing embeddings: %s", e)
            return descriptors, None

        if embeddings.shape[0] != len(descriptors):
            logger.warning(
                "Routing data mismatch: %d descriptors vs %d embeddings",
                len(descriptors), embeddings.shape[0],
            )
            return [], None

        return descriptors, embeddings

    def has_routing(self) -> bool:
        """Check if routing data (descriptors + embeddings) exists on disk."""
        return (
            (self.index_dir / "atlas_routing.json").exists()
            and (self.index_dir / "atlas_routing_embeddings.npy").exists()
        )

    def get_routed_file_paths(
        self,
        selected: List[Tuple[SegmentDescriptor, float]],
    ) -> Set[str]:
        """Extract the set of all file paths from selected segments."""
        paths: Set[str] = set()
        for desc, _score in selected:
            paths.update(desc.file_paths)
        return paths

    def _save_routing(
        self,
        descriptors: List[SegmentDescriptor],
        embeddings: Any,
        embedding_model: str,
    ) -> None:
        """Save routing descriptors and embeddings atomically."""
        import numpy as np

        self.index_dir.mkdir(parents=True, exist_ok=True)
        routing_path = self.index_dir / "atlas_routing.json"
        embeddings_path = self.index_dir / "atlas_routing_embeddings.npy"

        # Save descriptors JSON
        data = {
            "version": 1,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "embedding_model": embedding_model,
            "descriptor_count": len(descriptors),
            "descriptors": [d.to_dict() for d in descriptors],
        }
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", dir=self.index_dir,
            delete=False, encoding="utf-8",
        )
        try:
            json.dump(data, tmp, indent=2, sort_keys=True)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.rename(tmp.name, routing_path)
        except Exception:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
            raise

        # Save embeddings numpy array
        tmp_npy = tempfile.NamedTemporaryFile(
            suffix=".npy", dir=self.index_dir, delete=False,
        )
        try:
            np.save(tmp_npy, embeddings)
            tmp_npy.flush()
            os.fsync(tmp_npy.fileno())
            tmp_npy.close()
            os.rename(tmp_npy.name, embeddings_path)
        except Exception:
            try:
                os.unlink(tmp_npy.name)
            except OSError:
                pass
            raise

    def get_display_content(self) -> Tuple[str, int]:
        """Get full atlas content for dashboard display.

        Concatenates root atlas + all segment atlases into a single string
        so the frontend can render it in one card. Returns (content, char_count).

        If no segments exist, returns the root atlas content alone.
        """
        doc = self.load()
        if doc is None or not doc.content:
            return "", 0

        if not self.has_segments():
            return doc.content, len(doc.content)

        # Build: root + each segment separated by blank lines
        blocks: List[str] = [doc.content]
        seg_docs = self.load_segments()
        for seg_doc in seg_docs:
            if seg_doc.content:
                blocks.append(f"[{seg_doc.segment_name.upper()}] ({seg_doc.dir_path})\n{seg_doc.content}")

        full = "\n\n".join(blocks)
        return full, len(full)

    # ── Post-processing ─────────────────────────────────────────

    @staticmethod
    def _postprocess(text: str, max_chars: int) -> str:
        """Clean LLM output: strip markdown artifacts, normalize whitespace, truncate.

        Models often sneak in markdown despite prompt instructions. This ensures
        the stored atlas is clean plain text.
        """
        import re

        content = text.strip()

        # Strip LLM thinking tokens (e.g. <think>...</think> from reasoning models)
        content = re.sub(r'<think>.*?</think>\s*', '', content, flags=re.DOTALL)
        # Also handle unclosed <think> tags (model started thinking but didn't close)
        content = re.sub(r'<think>.*', '', content, flags=re.DOTALL)
        content = content.strip()

        # Strip markdown bold/italic markers
        content = re.sub(r'\*{1,3}([^*]+)\*{1,3}', r'\1', content)
        # Strip markdown headers (## Header → Header)
        content = re.sub(r'^#{1,4}\s+', '', content, flags=re.MULTILINE)
        # Strip markdown bullet chars (- item → item, * item → item)
        content = re.sub(r'^[\-\*]\s+', '', content, flags=re.MULTILINE)
        # Collapse triple+ newlines to double
        content = re.sub(r'\n{3,}', '\n\n', content)
        # Strip leading/trailing whitespace per line
        content = '\n'.join(line.rstrip() for line in content.split('\n'))
        content = content.strip()

        # Hard truncate at sentence boundary if over max_chars
        if len(content) > max_chars:
            truncated = content[:max_chars]
            # Try to break at last sentence end
            last_period = truncated.rfind('.')
            last_newline = truncated.rfind('\n')
            break_at = max(last_period, last_newline)
            if break_at > max_chars * 0.7:  # only if we keep >70%
                content = truncated[:break_at + 1].rstrip()
            else:
                content = truncated.rstrip()

        return content

    def load(self) -> Optional[AtlasDocument]:
        """Load cached Atlas from disk. Returns None if not found.

        Also returns None if the cached content fails the content validator
        (prompt-leak, repeat-loop, missing sections). This makes is_stale()
        report stale and triggers regeneration on the next pipeline pass —
        critical for self-healing after the 2026-05-06 dogfood incident
        where bad LLM output was persisted to disk and served indefinitely.
        Empty content is allowed (intentional for repos below the file
        threshold).
        """
        if not self.atlas_path.exists():
            return None
        try:
            with open(self.atlas_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            doc = AtlasDocument.from_dict(data)
        except (json.JSONDecodeError, KeyError, OSError) as e:
            logger.warning("Failed to load atlas: %s", e)
            return None

        if doc.content:
            reject_reason = validate_atlas_content(doc.content)
            if reject_reason:
                logger.warning(
                    "Cached atlas content rejected by validator (%s) — treating as stale",
                    reject_reason,
                )
                return None
        return doc

    def _load_consumed_changeset_run_id(self) -> Optional[str]:
        """Phase 136 Part 11: return the run_id of the Changeset the
        current on-disk atlas was built from, or None if absent.

        Read from atlas.json (not atlas_manifest.json) because atlas
        and stage 1 may live in different pipeline runs — the manifest's
        own run_id records when the atlas STAGE ran, not which
        Changeset it consumed.  The atlas worker stamps
        `consumed_changeset_run_id` in `_save()`; this helper reads
        it back.  Empty/missing on pre-Phase-136 atlases → caller
        falls back to the legacy churn check."""
        if not self.atlas_path.exists():
            return None
        try:
            with open(self.atlas_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return None
        run_id = data.get("consumed_changeset_run_id")
        return run_id if isinstance(run_id, str) and run_id else None

    def is_stale(self) -> bool:
        """Phase 135.5: stale iff stage 1's Changeset has churn OR atlas
        doesn't exist yet. Phase 135.5b: lazy-loads the changeset from
        <index_dir>/changeset.json when not explicitly injected (so API
        endpoints, post-flight, headless_runner all get correct answers).

        Phase 136 Part 11: if the changeset's run_id matches the
        `consumed_changeset_run_id` stamped into atlas.json at save time,
        the atlas already consumed this changeset and is not stale.
        Without this check, every non-empty rebuild leaves the atlas
        permanently stale because the changeset's `added` list is the
        initial scan (e.g. 1971 files) and the churn check trips on it
        forever — the bug surfaced in the 2026-05-17 dashboard screenshot
        showing all 10 sub-atlases as Stale 90s after a successful
        rebuild.  Pre-Phase-136 atlases have an empty consumed run_id
        and fall through to the legacy churn check (safe)."""
        if not self.exists():
            return True
        cs = self._resolve_changeset()
        if cs is None:
            return True
        # P11: short-circuit when the atlas already processed this changeset.
        consumed = self._load_consumed_changeset_run_id()
        if consumed and cs.run_id and consumed == cs.run_id:
            return False
        return bool(cs.added) or bool(cs.modified) or bool(cs.deleted)

    def _current_segment_ids(self) -> List[str]:
        """Compute current segment IDs from the trace graph."""
        try:
            segments = compute_segments(
                self.index_dir,
                project_root=Path(self.project_root) if self.project_root else None,
                extra_deep_dirs=self._atlas_deep_dirs(),
            )
            return [s.id for s in segments]
        except Exception:
            return []

    def exists(self) -> bool:
        """Check if a cached Atlas exists on disk."""
        return self.atlas_path.exists()

    # ── Data Loading ───────────────────────────────────────────

    def _load_modules(self) -> List[Dict[str, Any]]:
        """Load module entries from trace_modules.jsonl."""
        modules: List[Dict[str, Any]] = []
        path = self.index_dir / "trace_modules.jsonl"
        if not path.exists():
            return modules
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        modules.append(json.loads(line))
        except (OSError, json.JSONDecodeError) as e:
            logger.warning("Failed to load modules: %s", e)
        return modules

    def _load_epistemic_summary(self) -> Dict[str, Any]:
        """Load aggregate stats from trace_epistemic.jsonl.

        Returns a summary dict with layer counts, domain tag counts,
        and average confidence — not individual entries.
        """
        layers: Counter = Counter()
        domains: Counter = Counter()
        total_conf = 0.0
        count = 0

        path = self.index_dir / "trace_epistemic.jsonl"
        if not path.exists():
            return {"layers": {}, "domains": {}, "avg_confidence": 0.0, "count": 0}

        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        d = json.loads(line)
                        layer = d.get("architecture_layer", "unknown")
                        layers[layer] += 1
                        for tag in (d.get("domain_tags") or []):
                            domains[tag] += 1
                        total_conf += float(d.get("epistemic_confidence", 0.0))
                        count += 1
                    except (json.JSONDecodeError, ValueError):
                        continue
        except OSError as e:
            logger.warning("Failed to load epistemic entries: %s", e)

        return {
            "layers": dict(layers.most_common(20)),
            "domains": dict(domains.most_common(30)),
            "avg_confidence": round(total_conf / count, 3) if count else 0.0,
            "count": count,
        }

    def _load_graph_stats(self) -> Dict[str, Any]:
        """Load graph topology stats from trace manifest and node/edge files."""
        stats: Dict[str, Any] = {
            "file_count": 0,
            "node_count": 0,
            "edge_count": 0,
            "languages": {},
            "file_hashes": {},
            "node_degrees": {},  # path → in-degree
        }

        # Manifest
        manifest_path = self.index_dir / "trace_manifest.json"
        if manifest_path.exists():
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    manifest = json.load(f)
                # Try counts.files_parsed (current format), then stats.files_indexed (legacy)
                counts = manifest.get("counts", {})
                stats["file_count"] = (
                    counts.get("files_parsed", 0)
                    or manifest.get("stats", {}).get("files_indexed", 0)
                )
                stats["file_hashes"] = manifest.get("file_hashes", {})
                # Also use file_hashes length as file_count if counts missing
                if not stats["file_count"] and stats["file_hashes"]:
                    stats["file_count"] = len(stats["file_hashes"])
            except (OSError, json.JSONDecodeError):
                pass

        # Count unique files and detect languages from extensions
        # trace_nodes.jsonl has multiple nodes per file — deduplicate
        lang_counter: Counter = Counter()
        seen_files: Set[str] = set()
        node_count = 0
        # id -> file_path. Resolves edge endpoints (file:/sym:/sec:) to the
        # real file they live in; external_module nodes map to "" so they
        # drop out of every graph-shape stat. Matches the live trace API's
        # hub logic (src/prep/core/trace/index.py get_hub_files).
        node_file: dict[str, str] = {}
        nodes_path = self.index_dir / "trace_nodes.jsonl"
        if nodes_path.exists():
            try:
                with open(nodes_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                            node_count += 1
                            fp = d.get("file_path", "")
                            node_id = str(d.get("id") or d.get("node_id") or "")
                            if node_id:
                                node_file[node_id] = fp or ""
                            if fp and fp not in seen_files:
                                seen_files.add(fp)
                                ext = Path(fp).suffix.lower()
                                if ext:
                                    lang_counter[ext] += 1
                        except json.JSONDecodeError:
                            continue
            except OSError:
                pass
        stats["node_count"] = node_count
        stats["languages"] = dict(lang_counter.most_common(15))
        # If manifest didn't provide file_count, use deduped count from nodes
        if not stats["file_count"]:
            stats["file_count"] = len(seen_files)

        # Count edges, compute in-degree, edge kinds, dir deps, cycles
        edge_count = 0
        in_degree: Counter = Counter()
        out_degree: Counter = Counter()
        edge_kind_counter: Counter = Counter()
        # OPP-S1: Track source_dir -> target_dir edges for inter-subsystem deps
        dir_edge_pairs: set = set()  # (src_dir, tgt_dir)
        # OPP-E4: Track file-level edges for cycle detection
        file_edges: Dict[str, set] = defaultdict(set)

        # Edge kinds that describe a document, not code structure. Doc files
        # emit references/links_to for cross-references; treating those as
        # dependency edges made ~86% of reported "cycles" doc link pairs
        # (Halbert review bug 6.2). `contains` is file->section containment
        # inside one file, never a cross-file edge.
        _NON_STRUCTURAL_EDGE_KINDS = {"references", "links_to", "contains"}
        # Endpoints with these suffixes never belong in a code cycle/chain
        # or in a degree count.
        _DOC_SUFFIXES = {".md", ".markdown", ".rst", ".txt", ".adoc"}

        def _is_doc_path(path: str) -> bool:
            return Path(path).suffix.lower() in _DOC_SUFFIXES

        def _resolve_endpoint(node_file: dict[str, str], node_id: str) -> str:
            # Resolve an edge endpoint to a real project file path, or "" if
            # it isn't one (external modules, markdown link-extraction
            # artifacts, ids missing from the nodes file).
            if node_file:
                return node_file.get(node_id, "")
            # No nodes file — fall back to prefix stripping, skipping exts.
            path = node_id[5:] if node_id.startswith("file:") else node_id
            return "" if path.startswith("ext:") else path

        for edge_file in ("trace_edges.jsonl", "trace_inferred_edges.jsonl"):
            edge_path = self.index_dir / edge_file
            if not edge_path.exists():
                continue
            try:
                with open(edge_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                            edge_count += 1
                            source = d.get("source", "")
                            target = d.get("target", "")
                            kind = d.get("kind", d.get("edge_kind", "unknown"))
                            edge_kind_counter[kind] += 1

                            src_path = _resolve_endpoint(node_file, source)
                            tgt_path = _resolve_endpoint(node_file, target)

                            # Degrees, directory deps, cycles and call chains
                            # all describe CROSS-FILE STRUCTURAL relationships.
                            # The same gate covers them all: without it,
                            # `contains` edges credit every symbol back to its
                            # own file, and a 300-symbol types.ts out-scores a
                            # true 50-importer hub in the hub list.
                            is_structural = bool(src_path) and bool(tgt_path) \
                                and src_path != tgt_path \
                                and kind not in _NON_STRUCTURAL_EDGE_KINDS \
                                and not _is_doc_path(src_path) \
                                and not _is_doc_path(tgt_path)

                            if is_structural:
                                in_degree[tgt_path] += 1
                                out_degree[src_path] += 1

                                # Dir-level dependency tracking (OPP-S1)
                                src_dir = src_path.split("/")[0] if "/" in src_path else ""
                                tgt_dir = tgt_path.split("/")[0] if "/" in tgt_path else ""
                                if src_dir and tgt_dir and src_dir != tgt_dir:
                                    dir_edge_pairs.add((src_dir, tgt_dir))

                                # File-level edges for cycle detection (OPP-E4)
                                file_edges[src_path].add(tgt_path)
                        except json.JSONDecodeError:
                            continue
            except OSError:
                pass
        stats["edge_count"] = edge_count
        stats["node_degrees"] = dict(in_degree.most_common(50))
        stats["edge_kinds"] = dict(edge_kind_counter.most_common(10))

        # OPP-S1: Build dir_dependencies map {src_dir: [tgt_dir1, tgt_dir2, ...]}
        dir_deps: Dict[str, List[str]] = defaultdict(list)
        for src, tgt in dir_edge_pairs:
            if tgt not in dir_deps[src]:
                dir_deps[src].append(tgt)
        stats["dir_dependencies"] = dict(dir_deps)

        # OPP-S2: Entry point detection
        _ENTRY_NAMES = {
            "main.py", "app.py", "server.py", "cli.py", "__main__.py",
            "index.ts", "index.js", "main.ts", "main.rs", "lib.rs",
            "main.go", "cmd/main.go", "manage.py", "wsgi.py", "asgi.py",
        }
        entry_points: List[str] = []
        # Files matching common entry point names
        for fp in seen_files:
            basename = fp.rsplit("/", 1)[-1] if "/" in fp else fp
            if basename in _ENTRY_NAMES:
                entry_points.append(fp)
        # Files with 0 in-degree but high out-degree (they import but aren't imported)
        if not entry_points:
            zero_in = [fp for fp in seen_files if fp not in in_degree and out_degree.get(fp, 0) >= 3]
            entry_points.extend(sorted(zero_in, key=lambda x: -out_degree.get(x, 0))[:3])
        stats["entry_points"] = entry_points[:5]

        # OPP-S4: Test directory detection
        test_dir_counter: Counter = Counter()
        _TEST_PATTERNS = {"tests", "test", "__tests__", "spec", "specs", "test_"}
        for fp in seen_files:
            parts = fp.split("/")
            for part in parts:
                if part.lower() in _TEST_PATTERNS or part.lower().startswith("test"):
                    test_dir_counter[part] += 1
                    break
        stats["test_dirs"] = dict(test_dir_counter.most_common(5))

        # OPP-E4: Simple cycle detection (file-level bidirectional edges)
        cycles: List[Tuple[str, str]] = []
        checked: set = set()
        for src, targets in file_edges.items():
            for tgt in targets:
                pair = tuple(sorted([src, tgt]))
                if pair not in checked and src in file_edges.get(tgt, set()):
                    cycles.append((src, tgt))
                    checked.add(pair)
        stats["cycle_count"] = len(cycles)
        stats["cycles"] = cycles[:5]

        # OPP-W4: Call chain visualization -- find longest import paths.
        # Uses greedy DFS (always follow highest-out-degree neighbor) to
        # avoid combinatorial explosion. O(depth * starts) worst case.
        _MAX_CHAIN_DEPTH = 8
        call_chains: List[List[str]] = []
        chain_starts = entry_points[:3] if entry_points else [
            fp for fp, _ in sorted(out_degree.items(), key=lambda x: -x[1])[:3]
        ]
        for start in chain_starts:
            if start not in file_edges:
                continue
            # Greedy DFS: at each step, follow the neighbor with highest out-degree
            chain: List[str] = [start]
            visited: set = {start}
            current = start
            for _ in range(_MAX_CHAIN_DEPTH):
                neighbors = [n for n in file_edges.get(current, set()) if n not in visited]
                if not neighbors:
                    break
                # Pick neighbor with highest out-degree (most likely to continue the chain)
                nxt = max(neighbors, key=lambda n: out_degree.get(n, 0))
                chain.append(nxt)
                visited.add(nxt)
                current = nxt
            if len(chain) >= 3:
                call_chains.append(chain)
        call_chains.sort(key=len, reverse=True)
        stats["call_chains"] = call_chains[:5]

        # Use file_count from manifest; fall back to counting file: nodes
        if stats["file_count"] == 0:
            stats["file_count"] = node_count

        return stats

    def _identify_hubs(
        self, graph_stats: Dict[str, Any], top_n: int = 10,
    ) -> List[Tuple[str, int]]:
        """Identify hub files (highest in-degree) from graph stats."""
        degrees = graph_stats.get("node_degrees", {})
        if not degrees:
            return []
        sorted_items = sorted(degrees.items(), key=lambda x: -x[1])
        return sorted_items[:top_n]

    def _hub_str_with_evidence(
        self, hubs: List[Tuple[str, int]],
    ) -> str:
        """Produce the hub-file one-liner, optionally labeled by churn."""
        from prep.core.git_evidence import atlas_decoration_enabled
        if not atlas_decoration_enabled() or self.project_root is None:
            return ", ".join(f"{p} ({d} edges)" for p, d in hubs)

        try:
            from prep.services.git_evidence_service import get_git_evidence
            evidence = get_git_evidence(self.project_root)
        except Exception:
            evidence = None
        if evidence is None:
            return ", ".join(f"{p} ({d} edges)" for p, d in hubs)

        def _classify(p: str) -> str:
            try:
                return evidence.classify_hub(p)
            except Exception:
                return "unknown"

        return _format_hubs_with_labels(hubs, _classify)

    def _hot_zones_line(self) -> str:
        """Produce the 'Active zones' line, or empty string."""
        from prep.core.git_evidence import atlas_decoration_enabled
        if not atlas_decoration_enabled() or self.project_root is None:
            return ""

        try:
            from prep.services.git_evidence_service import get_git_evidence
            evidence = get_git_evidence(self.project_root)
        except Exception:
            return ""
        if evidence is None:
            return ""

        try:
            zones = evidence.hot_zones(top_n=5, min_commits=10, depth=3)
        except Exception:
            return ""
        return _build_hot_zones_line(zones)

    # ── Prompt Formatting ──────────────────────────────────────

    def _format_modules(self, modules: List[Dict[str, Any]]) -> str:
        """Format module summaries for the LLM prompt."""
        if not modules:
            return "(no modules)"
        parts: List[str] = []
        for m in sorted(modules, key=lambda x: -x.get("file_count", 0)):
            mid = m.get("module_id", "?")
            name = m.get("name", mid)
            summary = m.get("summary", "(no summary)")
            fc = m.get("file_count", 0)
            status = m.get("component_status", "unknown")
            tags = ", ".join(m.get("domain_tags", [])[:5])
            deps = ", ".join(m.get("dependencies", [])[:5]) if m.get("dependencies") else ""
            debt = m.get("tech_debt_summary", "")

            line = f"- {name} ({fc} files, {status}): {summary}"
            if tags:
                line += f" Tags: [{tags}]."
            if deps:
                line += f" Depends on: [{deps}]."
            if debt:
                line += f" Tech debt: {debt}"
            parts.append(line)
        return "\n".join(parts)

    def _format_layers(self, epistemic: Dict[str, Any]) -> str:
        """Format architecture layer distribution."""
        layers = epistemic.get("layers", {})
        if not layers:
            return "(no layer data)"
        parts = [f"{layer}: {count} files" for layer, count in
                 sorted(layers.items(), key=lambda x: -x[1])]
        return ", ".join(parts)

    def _format_graph_stats(self, stats: Dict[str, Any]) -> str:
        """Format graph statistics for LLM atlas prompt.

        Phase 50: Enhanced with edge kinds, entry points, test dirs,
        cycle info, and dir dependencies for OPP-E1..E5.
        """
        parts: List[str] = [
            f"Files: {stats.get('file_count', 0)}",
            f"Graph nodes: {stats.get('node_count', 0)}",
            f"Graph edges: {stats.get('edge_count', 0)}",
        ]
        langs = stats.get("languages", {})
        if langs:
            lang_parts = [f"{ext}: {count}" for ext, count in
                         sorted(langs.items(), key=lambda x: -x[1])[:8]]
            parts.append(f"Languages: {', '.join(lang_parts)}")
        # OPP-E3: Edge kind breakdown
        edge_kinds = stats.get("edge_kinds", {})
        if edge_kinds:
            kind_parts = [f"{k}: {v}" for k, v in sorted(edge_kinds.items(), key=lambda x: -x[1])[:5]]
            parts.append(f"Edge types: {', '.join(kind_parts)}")
        # OPP-S2: Entry points
        entry_points = stats.get("entry_points", [])
        if entry_points:
            parts.append(f"Entry points: {', '.join(entry_points[:5])}")
        # OPP-S4: Test directories
        test_dirs = stats.get("test_dirs", {})
        if test_dirs:
            td_parts = [f"{d}/ ({c} files)" for d, c in sorted(test_dirs.items(), key=lambda x: -x[1])[:3]]
            parts.append(f"Test dirs: {', '.join(td_parts)}")
        # OPP-E4: Cycles
        cycle_count = stats.get("cycle_count", 0)
        if cycle_count > 0:
            parts.append(f"Import cycles: {cycle_count}")
        # OPP-S1/E5: Dir-level dependencies
        dir_deps = stats.get("dir_dependencies", {})
        if dir_deps:
            dep_parts = []
            for src, targets in sorted(dir_deps.items())[:6]:
                dep_parts.append(f"{src} -> {', '.join(targets[:3])}")
            parts.append(f"Directory dependencies: {'; '.join(dep_parts)}")
        # OPP-W4: Call chains
        call_chains = stats.get("call_chains", [])
        if call_chains:
            chain_strs = [" -> ".join(c) for c in call_chains[:3]]
            parts.append(f"Longest import chains: {'; '.join(chain_strs)}")
        return ". ".join(parts)

    def _format_hubs(self, hub_files: List[Tuple[str, int]]) -> str:
        """Format hub files list."""
        if not hub_files:
            return "(no hub data)"
        parts = [f"{path} ({degree} incoming edges)" for path, degree in hub_files[:10]]
        return "\n".join(parts)

    # ── Structural Content Builder ─────────────────────────────

    def _build_structural_content(
        self,
        graph_stats: Dict[str, Any],
        modules: List[Dict[str, Any]],
        epistemic: Dict[str, Any],
        hub_files: List[Tuple[str, int]],
    ) -> str:
        """Build structural-only Atlas content (no LLM).

        Uses the same section format as the LLM-generated atlas (IDENTITY,
        STACK, SUBSYSTEMS, HUB FILES) so that when the LLM atlas replaces
        this preliminary version, the AI sees richer content in the same
        familiar structure.

        Phase 50 OPP-S1..S4: Enhanced with inter-subsystem dependency
        arrows, entry point detection, language percentages, and test
        directory detection. See ATLAS_OPPORTUNITIES.md for research basis.
        """
        sections: List[str] = []

        file_count = graph_stats.get("file_count", 0)
        node_count = graph_stats.get("node_count", 0)
        edge_count = graph_stats.get("edge_count", 0)

        # IDENTITY: prefer the registered project name (e.g. the canonical
        # product name) over the filesystem dir basename (which may be a
        # stale repo directory name).
        identity = self.project_name or (
            self.project_root.name if self.project_root else None
        )
        if identity:
            sections.append(f"IDENTITY: {identity}")

        # OPP-S3: STACK with language percentages instead of raw counts
        langs = graph_stats.get("languages", {})
        if langs:
            top_langs = sorted(langs.items(), key=lambda x: -x[1])[:8]
            total_files = sum(c for _, c in top_langs) or 1
            lang_parts = []
            for ext, count in top_langs:
                pct = round(100 * count / total_files)
                lang_parts.append(f"{ext} {pct}%")
            sections.append(f"STACK: {', '.join(lang_parts)}")

        # STRUCTURE: Graph topology
        sections.append(f"STRUCTURE: {file_count} files, {node_count} nodes, {edge_count} edges")

        # OPP-E3: Edge kind summary (available from Stage 1)
        edge_kinds = graph_stats.get("edge_kinds", {})
        if edge_kinds:
            kind_parts = [f"{k}: {v}" for k, v in sorted(edge_kinds.items(), key=lambda x: -x[1])[:5]]
            sections.append(f"EDGE TYPES: {', '.join(kind_parts)}")

        # OPP-E4: Circular dependency warnings
        cycle_count = graph_stats.get("cycle_count", 0)
        if cycle_count > 0:
            cycles = graph_stats.get("cycles", [])
            if cycles:
                cycle_str = "; ".join(f"{a} <-> {b}" for a, b in cycles[:3])
                sections.append(f"CIRCULAR DEPS ({cycle_count}): {cycle_str}")
            else:
                sections.append(f"CIRCULAR DEPS: {cycle_count} import cycles detected")

        # OPP-S2: Entry points (files with 0 in-degree that import many things,
        # or files matching common entry point names)
        entry_points = graph_stats.get("entry_points", [])
        if entry_points:
            ep_str = ", ".join(entry_points[:5])
            sections.append(f"ENTRY POINTS: {ep_str}")

        # SUBSYSTEMS: Directory-based segments (available from Stage 1 data)
        # If modules exist (Stage 8+), use those. Otherwise fall back to
        # compute_segments() which groups files by directory from trace_nodes.
        subsystem_dirs: List[str] = []  # collected for OPP-S1
        if modules:
            mod_lines = []
            for m in sorted(modules, key=lambda x: -x.get("file_count", 0))[:10]:
                name = m.get("name", m.get("module_id", "?"))
                fc = m.get("file_count", 0)
                summary = m.get("summary", "")
                tags = ", ".join(m.get("domain_tags", [])[:3])
                line = f"  {name} ({fc} files)"
                if summary:
                    line += f" -- {summary[:80]}"
                elif tags:
                    line += f" -- {tags}"
                mod_lines.append(line)
                subsystem_dirs.append(name)
            if mod_lines:
                sections.append("SUBSYSTEMS:\n" + "\n".join(mod_lines))
        else:
            # No modules yet -- use directory-based segment detection
            try:
                segments = compute_segments(
                    self.index_dir, self.project_root, extra_deep_dirs=self._atlas_deep_dirs()
                )
                if segments:
                    seg_lines = []
                    for seg in segments[:10]:
                        seg_lines.append(f"  {seg.dir_path}/ ({seg.file_count} files)")
                        subsystem_dirs.append(seg.dir_path)
                    sections.append("SUBSYSTEMS:\n" + "\n".join(seg_lines))
            except Exception:
                logger.debug("compute_segments failed in structural atlas (non-fatal)", exc_info=True)

        # OPP-S1: Inter-subsystem dependency arrows from trace_edges.jsonl
        dir_deps = graph_stats.get("dir_dependencies", {})
        if dir_deps and subsystem_dirs:
            dep_lines = []
            for src_dir in subsystem_dirs[:8]:
                targets = dir_deps.get(src_dir, [])
                if targets:
                    # Only show targets that are also known subsystems
                    known = [t for t in targets if t in subsystem_dirs and t != src_dir]
                    if known:
                        dep_lines.append(f"  {src_dir} -> {', '.join(known[:4])}")
            if dep_lines:
                sections.append("DEPENDENCIES:\n" + "\n".join(dep_lines))

        # OPP-S4: Test directory detection
        test_dirs = graph_stats.get("test_dirs", {})
        if test_dirs:
            test_parts = [f"{d}/ ({c} files)" for d, c in
                         sorted(test_dirs.items(), key=lambda x: -x[1])[:3]]
            sections.append(f"TESTS: {', '.join(test_parts)}")

        # Architecture layers (from epistemic data, Stage 6+)
        layers = epistemic.get("layers", {})
        if layers:
            top_layers = sorted(layers.items(), key=lambda x: -x[1])[:5]
            layer_str = ", ".join(f"{layer}: {count}" for layer, count in top_layers)
            sections.append(f"LAYERS: {layer_str}")

        # HUB FILES: Highest connectivity (available from Stage 1)
        if hub_files:
            # Phase 105: decorate with evidence labels when available (parity with LLM path)
            hub_str = self._hub_str_with_evidence(hub_files[:5])
            sections.append(f"HUB FILES: {hub_str}")

            # Phase 105: append Active zones line when evidence qualifies (parity with LLM path)
            zones_line = self._hot_zones_line()
            if zones_line:
                sections.append(zones_line)

        # OPP-W4: Call chain visualization (longest import paths)
        call_chains = graph_stats.get("call_chains", [])
        if call_chains:
            chain_lines = []
            for chain in call_chains[:3]:
                chain_lines.append("  " + " -> ".join(chain))
            sections.append("CALL CHAINS:\n" + "\n".join(chain_lines))

        # OPP-E6: Confidence/quality indicators (from epistemic data, Stage 6+)
        avg_conf = epistemic.get("avg_confidence", 0.0)
        ep_count = epistemic.get("count", 0)
        if avg_conf > 0 and ep_count > 0:
            sections.append(f"CONFIDENCE: {avg_conf:.2f} avg across {ep_count} files")

        # Domain tags (from epistemic data, Stage 6+)
        domains = epistemic.get("domains", {})
        if domains:
            top_domains = sorted(domains.items(), key=lambda x: -x[1])[:8]
            domain_str = ", ".join(f"{tag}" for tag, _ in top_domains)
            sections.append(f"DOMAINS: {domain_str}")

        return "\n".join(sections)

    # ── Persistence ────────────────────────────────────────────

    def _save(self, doc: AtlasDocument) -> None:
        """Save Atlas atomically, preserving previous version.

        Phase 136 Part 11: stamps the doc with the consumed Changeset's
        run_id immediately before persistence so `is_stale()` can detect
        the atlas-already-consumed-this-changeset case on subsequent
        calls.  Without this, the dashboard reports Stale immediately
        after a successful rebuild because the changeset's `added` list
        still contains every file from the initial scan."""
        self.index_dir.mkdir(parents=True, exist_ok=True)

        # P11: stamp the consumed Changeset run_id (best effort — falls
        # back to empty string when no changeset is available, which
        # makes is_stale degrade to the legacy churn check).
        cs = self._resolve_changeset()
        if cs is not None and cs.run_id:
            doc.consumed_changeset_run_id = cs.run_id

        # Rotate: current → prev
        if self.atlas_path.exists():
            try:
                os.replace(str(self.atlas_path), str(self.atlas_prev_path))
            except OSError:
                pass

        # Write new atlas atomically
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", dir=self.index_dir,
            delete=False, encoding="utf-8",
        )
        try:
            json.dump(doc.to_dict(), tmp, indent=2, sort_keys=True)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.rename(tmp.name, self.atlas_path)
        except Exception:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
            raise

    def load_previous(self) -> Optional[AtlasDocument]:
        """Load previous Atlas version (for diff detection)."""
        if not self.atlas_prev_path.exists():
            return None
        try:
            with open(self.atlas_prev_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return AtlasDocument.from_dict(data)
        except (json.JSONDecodeError, KeyError, OSError):
            return None

    # ── Segment Persistence ────────────────────────────────────

    def _save_segment(self, doc: SegmentDocument) -> None:
        """Save a segment atlas atomically."""
        self.segments_dir.mkdir(parents=True, exist_ok=True)
        target = self.segments_dir / f"seg_{doc.segment_id}.json"

        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", dir=self.segments_dir,
            delete=False, encoding="utf-8",
        )
        try:
            json.dump(doc.to_dict(), tmp, indent=2, sort_keys=True)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.rename(tmp.name, target)
        except Exception:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
            raise

    def _load_segment(self, segment_id: str) -> Optional[SegmentDocument]:
        """Load a cached segment atlas. Returns None if content fails the
        validator (poisoned cache self-heals via re-generation)."""
        path = self.segments_dir / f"seg_{segment_id}.json"
        if not path.exists():
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            doc = SegmentDocument.from_dict(data)
        except (json.JSONDecodeError, KeyError, OSError) as e:
            logger.warning("Failed to load segment %s: %s", segment_id, e)
            return None
        if doc.content:
            reject_reason = validate_atlas_content(doc.content)
            if reject_reason:
                logger.warning(
                    "Cached segment %s rejected by validator (%s) — treating as stale",
                    segment_id, reject_reason,
                )
                return None
        return doc

    def load_segments(self) -> List[SegmentDocument]:
        """Load all cached segment atlases. Skips entries whose content fails
        the validator (poisoned segment caches self-heal on next regen)."""
        if not self.segments_dir.exists():
            return []
        docs: List[SegmentDocument] = []
        for path in sorted(self.segments_dir.glob("seg_*.json")):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                doc = SegmentDocument.from_dict(data)
            except (json.JSONDecodeError, KeyError, OSError):
                continue
            if doc.content:
                reject_reason = validate_atlas_content(doc.content)
                if reject_reason:
                    logger.warning(
                        "Cached segment %s rejected by validator (%s) — skipping",
                        path.name, reject_reason,
                    )
                    continue
            docs.append(doc)
        return docs

    def _save_segment_manifest(self, segments: List[Segment]) -> None:
        """Save the segment manifest as a companion file to atlas.json."""
        self.index_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = self.index_dir / "atlas_segments_manifest.json"
        manifest = [s.to_dict() for s in segments]

        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", dir=self.index_dir,
            delete=False, encoding="utf-8",
        )
        try:
            json.dump(manifest, tmp, indent=2)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.rename(tmp.name, manifest_path)
        except Exception:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
            raise

    def _load_segment_manifest(self) -> List[Dict[str, Any]]:
        """Load the segment manifest."""
        manifest_path = self.index_dir / "atlas_segments_manifest.json"
        if not manifest_path.exists():
            return []
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def has_segments(self) -> bool:
        """Check if segmented atlases exist."""
        manifest_path = self.index_dir / "atlas_segments_manifest.json"
        return manifest_path.exists() and self.segments_dir.exists()

    def get_role_atlas(
        self,
        role: str,
        *,
        overrides: Optional[Any] = None,
        pinned_concepts: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Return a role-filtered sub-atlas.

        When no overrides or pinned concepts are supplied, the cached
        copy (``atlas_roles/{role_id}.txt``) is returned if present.
        Any override forces a live projection since the cache represents
        the default RoleVector shape.

        Args:
            role: Free-form role name (e.g. "CEO", "design engineer",
                  "Senior QA Lead", "security").
            overrides: Optional ``RoleOverride`` layered on top of the
                built-in RoleVector (Phase 104). ``None`` → use defaults.
            pinned_concepts: Optional list of ``{"title", "content"}``
                concept dicts rendered as a preamble before the projection.

        Returns:
            A role-appropriate sub-atlas string, compressed to the
            role's character budget.
        """
        # Cache is only valid for the default role vector — any override
        # or pin necessarily invalidates it.
        if not overrides and not pinned_concepts:
            cached = self.load_cached_role_atlas(role)
            if cached:
                return cached

        # Live generation
        from .role_projection import project_atlas_for_role
        from .role_resolver import resolve_role

        role_vector = resolve_role(role)
        doc = self.load()
        base_content = doc.content if doc else ""
        return project_atlas_for_role(
            role_vector,
            self.index_dir,
            base_content,
            overrides=overrides,
            pinned_concepts=pinned_concepts,
        )

    def cache_role_atlases(self) -> Dict[str, int]:
        """Pre-generate and cache role sub-atlases for all built-in roles.

        Writes to index_dir/atlas_roles/{role_id}.txt.
        Called after atlas generation (Stage 9) and after structural
        atlas generation (Stage 1) for the fast-path fallback.

        Returns:
            Mapping of role_id → char_count for each cached atlas.
        """
        from .role_projection import project_atlas_for_role
        from .role_resolver import resolve_role
        from .role_vectors import BUILT_IN_ROLES

        roles_dir = self.index_dir / "atlas_roles"
        roles_dir.mkdir(parents=True, exist_ok=True)

        doc = self.load()
        base_content = doc.content if doc else ""

        results: Dict[str, int] = {}
        for role_id in BUILT_IN_ROLES:
            try:
                role_vector = resolve_role(role_id)
                content = project_atlas_for_role(
                    role_vector, self.index_dir, base_content,
                )
                # Write atomically
                role_path = roles_dir / f"{role_id}.txt"
                tmp_path = role_path.with_suffix(".tmp")
                with open(tmp_path, "w", encoding="utf-8") as f:
                    f.write(content)
                tmp_path.replace(role_path)
                results[role_id] = len(content)
            except Exception as e:
                logger.debug("Failed to cache role atlas for %s: %s", role_id, e)

        logger.info(
            "Cached %d role sub-atlases in %s",
            len(results), roles_dir,
        )
        return results

    def load_cached_role_atlas(self, role: str) -> Optional[str]:
        """Load a cached role sub-atlas from disk.

        Args:
            role: Free-form role name (resolved to find cache key).

        Returns:
            Cached atlas content, or None if not cached or stale.
        """
        from .role_resolver import resolve_role

        role_vector = resolve_role(role)
        role_id = role_vector.role_id

        role_path = self.index_dir / "atlas_roles" / f"{role_id}.txt"
        if not role_path.exists():
            return None

        # Staleness check: if the base atlas is newer than this cache,
        # the cache is stale.
        if self.atlas_path.exists():
            atlas_mtime = self.atlas_path.stat().st_mtime
            cache_mtime = role_path.stat().st_mtime
            if atlas_mtime > cache_mtime:
                logger.debug(
                    "Role atlas cache stale for %s (atlas: %.0f > cache: %.0f)",
                    role_id, atlas_mtime, cache_mtime,
                )
                return None

        try:
            return role_path.read_text(encoding="utf-8")
        except OSError:
            return None

    def clear_role_cache(self) -> int:
        """Remove all cached role sub-atlases.

        Returns:
            Number of cache files removed.
        """
        roles_dir = self.index_dir / "atlas_roles"
        if not roles_dir.exists():
            return 0

        removed = 0
        for f in roles_dir.glob("*.txt"):
            try:
                f.unlink()
                removed += 1
            except OSError:
                pass
        return removed

