"""
AutoAudit Tier 2 synthesizer for Prep (Phase 43).

Takes Tier 1 findings + graph data and uses an LLM to generate
user-facing markdown report documents.
"""
from __future__ import annotations

import inspect
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from prep.core.context_config import PipelineTask, compute_optimal_settings
from prep.core.llm_client import TASK_MAX_CHARS
from typing import Any, Callable, Dict, List, Optional

from .models import AuditContext, AuditDocument, AuditResult, Finding
from .spaghetti_scorer import SpaghettiResult
from . import prompts

logger = logging.getLogger(__name__)

# From this window up, the audit sends every indexed file whole when they all fit.
WHOLE_SOURCE_MIN_WINDOW = 1_000_000

# Characters per prompt token assumed when checking that fit. Measured on
# subq-savant-1.4 on 2026-12-17 over this repository: source without line numbers ran
# 3.98 characters per token, the same files line-numbered 3.53, and the rest of the
# audit prefix 4.08. The lower figure here leaves room for a model that splits source
# into more tokens.
WHOLE_SOURCE_CHARS_PER_TOKEN = 3.8

# The per-file cut of the priority selection, which the audit sends when the whole
# codebase does not fit.
PRIORITY_SOURCE_MAX_CHARS_PER_FILE = 30_000


class AuditSynthesizer:
    """LLM-based synthesis of audit findings into markdown documents."""

    def __init__(self, llm_client: Any, project_name: str = "", *, project_id: str = ""):
        self.llm = llm_client
        self.project_name = project_name
        self.project_id = project_id
        self._active_shared_prefix: str = ""
        self._active_cache_key: Optional[str] = None
        self._active_prefix_gate: Optional[Any] = None
        self._active_audit_budget: Optional[Any] = None
        # What the last shared prefix's source section holds; see _build_shared_audit_prefix.
        self.source_bundle_info: dict[str, Any] = {}

    def _whole_codebase_bundle(
        self,
        root_path: Path,
        priority_paths: list[str],
        ctx: AuditContext,
        budget: Any,
        head_chars: int,
    ) -> tuple[str, list[str], list[str]] | None:
        """Return every indexed file, whole and without line numbers, when they all fit.

        Line numbers cost about a quarter more tokens on source (see
        ``WHOLE_SOURCE_CHARS_PER_TOKEN``), so a codebase that fills most of the window
        fits only without them. The files fit when the prefix, at that many characters
        per token, stays inside the stage's input budget. ``head_chars`` is the length
        of the prefix before its source section.

        Returns ``(bundle, included, indexed)``, or ``None`` when the files do not fit;
        the caller then sends its priority selection. ``included`` can be shorter than
        ``indexed`` only by files that are missing or are not text.
        """
        indexed = sorted({str(n.get("file_path") or "") for n in ctx.file_nodes.values()} - {""})
        if not indexed:
            return None
        max_chars = int(budget.input_budget * WHOLE_SOURCE_CHARS_PER_TOKEN) - head_chars
        if max_chars <= 0:
            return None

        # A character is at most four bytes of UTF-8, so files of more than four times
        # the room cannot fit and need not be read.
        total_bytes = 0
        for rel in indexed:
            try:
                total_bytes += (root_path / rel).stat().st_size
            except OSError:
                continue
            if total_bytes > 4 * max_chars:
                return None

        from prep.core.source_bundle import build_budgeted_source_bundle
        ordered = list(dict.fromkeys([p for p in priority_paths if p] + indexed))
        # Built without a limit and measured afterwards: a limit would leave out the
        # files that did not fit, and this section is all of them or none.
        bundle, included = build_budgeted_source_bundle(
            root_path, ordered,
            max_total_chars=sys.maxsize, max_chars_per_file=None, line_numbered=False,
        )
        if not bundle or len(bundle) > max_chars:
            return None
        return bundle, included, indexed

    def _window_scale_params(self, win: int) -> tuple[int, int, int, Optional[int]]:
        """Return (max_findings, max_hotspots, max_atlas_chars, mod_summary_chars)."""
        if win >= 1_000_000:
            return 300, 100, 100_000, None
        if win >= 250_000:
            return 80, 40, 40_000, 500
        return 20, 12, 2_000, 150

    def _build_shared_audit_prefix(
        self,
        result: AuditResult,
        ctx: AuditContext,
        spaghetti: Optional[SpaghettiResult],
        budget: Any,
    ) -> str:
        """Assemble the cache-friendly shared evidence prefix across LLM reports."""
        win = getattr(budget, "window_tokens", None) or 0
        max_findings, max_hotspots, max_atlas_chars, mod_summary_chars = self._window_scale_params(win)

        atlas_content = ""
        if ctx.atlas:
            raw_atlas = ctx.atlas.get("content", "") or ""
            atlas_content = raw_atlas[:max_atlas_chars]

        seg_atlas_text = ""
        if win >= 250_000 and ctx.index_dir is not None:
            seg_dir = Path(ctx.index_dir) / "atlas_segments"
            if seg_dir.is_dir():
                try:
                    import json as _json
                    seg_limit = 60 if win >= 1_000_000 else 20
                    seg_cap = 6_000 if win >= 1_000_000 else 2_000
                    seg_blocks: List[str] = []
                    for sp in sorted(seg_dir.glob("seg_*.json"))[:seg_limit]:
                        sd = _json.loads(sp.read_text(encoding="utf-8", errors="replace"))
                        sc = (sd.get("content") or "").strip()
                        if sc:
                            seg_blocks.append(f"### {sd.get('dir_path') or sp.stem}\n{sc[:seg_cap]}")
                    if seg_blocks:
                        seg_atlas_text = "\n\nSEGMENT ATLASES:\n" + "\n\n".join(seg_blocks)
                except Exception:
                    seg_atlas_text = ""

        desc_limit = 1500 if win >= 250_000 else 200
        findings_sections: List[str] = []
        cat_specs = (
            ("ALL FINDINGS (top by severity)", result.findings, max_findings),
            ("ARCHITECTURE FINDINGS", result.findings_by_category("architecture"), max_findings),
            ("HUB BOTTLENECKS", result.findings_by_analyzer("hub_bottlenecks"), max_findings // 2 or 10),
            ("CIRCULAR DEPENDENCIES", result.findings_by_analyzer("circular_deps"), max_findings // 2 or 10),
            ("MISPLACED IMPORTS", result.findings_by_analyzer("misplaced_imports"), max_findings // 2 or 10),
            ("DUPLICATE LOGIC", result.findings_by_analyzer("duplicate_logic"), max_findings // 2 or 10),
            ("DEAD CODE", result.findings_by_analyzer("dead_code"), max_findings // 2 or 15),
            ("TECH DEBT FINDINGS", result.findings_by_analyzer("tech_debt"), max_findings // 2 or 15),
            ("LARGE FILES", result.findings_by_analyzer("large_files"), max_findings // 2 or 10),
            ("STALENESS FINDINGS", result.findings_by_analyzer("staleness"), max_findings // 2 or 5),
        )
        for header, flist, cap in cat_specs:
            formatted = self._format_findings(flist, max_items=cap, max_desc_chars=desc_limit) if flist else "(none)"
            findings_sections.append(f"{header}:\n{formatted}")

        modules_text = self._format_modules(ctx.modules, max_summary_chars=mod_summary_chars)
        spaghetti_text = self._format_spaghetti_top(spaghetti, max_files=max_hotspots)

        head = (
            f"PROJECT: {self.project_name}\n"
            f"FILES: {len(ctx.file_nodes)} | NODES: {len(ctx.nodes)} | "
            f"EDGES: {len(ctx.edges)} | MODULES: {len(ctx.modules)}\n"
            f"FINDINGS SUMMARY: {result.finding_count} total, "
            f"{len(result.findings_by_severity('critical'))} critical, "
            f"{len(result.findings_by_severity('warning'))} warning\n\n"
            f"CODEBASE ATLAS:\n{atlas_content or '(no atlas generated yet)'}{seg_atlas_text}\n\n"
            f"MODULES ({len(ctx.modules)}):\n{modules_text}\n\n"
            f"SPAGHETTI HOTSPOTS:\n{spaghetti_text}\n\n"
            + "\n\n".join(findings_sections)
        )

        source_section = ""
        info: dict[str, Any] = {
            "mode": "none", "line_numbered": False, "max_chars_per_file": None,
            "files_included": 0, "files_indexed": len(ctx.file_nodes), "files_left_out": [],
            "source_chars": 0, "window_tokens": win or None,
            "input_budget_tokens": getattr(budget, "input_budget", None),
        }
        if win >= 250_000 and ctx.project_root is not None:
            root_path = Path(ctx.project_root)
            if root_path.is_dir():
                from prep.core.source_bundle import build_budgeted_source_bundle
                priority_paths: List[str] = []
                if spaghetti and spaghetti.files:
                    ranked_sp = sorted(
                        (f for f in spaghetti.files if f.severity in ("critical", "warning")),
                        key=lambda f: -f.score,
                    )
                    priority_paths.extend(f.file_path for f in ranked_sp)
                for f in result.findings:
                    if f.severity in ("critical", "warning"):
                        priority_paths.extend(f.file_paths)
                top_hubs = sorted(
                    ctx.file_nodes.items(),
                    key=lambda kv: ctx.in_degree(kv[0]),
                    reverse=True,
                )
                hub_limit = 200 if win >= 1_000_000 else 80
                for _nid, node in top_hubs[:hub_limit]:
                    fp = node.get("file_path", "")
                    if fp:
                        priority_paths.append(fp)

                whole = (
                    self._whole_codebase_bundle(root_path, priority_paths, ctx, budget, len(head))
                    if win >= WHOLE_SOURCE_MIN_WINDOW
                    else None
                )
                if whole is not None:
                    bundle_txt, included, indexed = whole
                    source_section = (
                        f"\n\nSOURCE CODE EVIDENCE (all {len(included)} indexed files, complete, "
                        f"without line numbers):\n{bundle_txt}"
                    )
                    held = set(included)
                    info.update({
                        "mode": "whole", "files_included": len(included),
                        "files_indexed": len(indexed),
                        "files_left_out": [p for p in indexed if p not in held][:50],
                        "source_chars": len(bundle_txt),
                    })
                else:
                    src_budget = (
                        int(budget.input_budget_chars * 0.50)
                        if win >= 1_000_000
                        else min(120_000, int(budget.input_budget_chars * 0.30))
                    )
                    bundle_txt, included = build_budgeted_source_bundle(
                        root_path, priority_paths, max_total_chars=src_budget,
                        max_chars_per_file=PRIORITY_SOURCE_MAX_CHARS_PER_FILE,
                    )
                    if bundle_txt:
                        source_section = f"\n\nSOURCE CODE EVIDENCE (line-numbered hubs, hotspots & critical findings):\n{bundle_txt}"
                        info.update({
                            "mode": "priority", "line_numbered": True,
                            "max_chars_per_file": PRIORITY_SOURCE_MAX_CHARS_PER_FILE,
                            "files_included": len(included), "source_chars": len(bundle_txt),
                        })

        info["prefix_chars"] = len(head) + len(source_section)
        self.source_bundle_info = info
        return head + source_section

    def _record_source_bundle(self, ctx: AuditContext) -> None:
        """Log what the shared prefix's source section holds and record it as telemetry.

        The prompt itself is not stored, so this event is the record of which files a
        run's audit reports were written from.
        """
        info = self.source_bundle_info
        if not info:
            return
        logger.info(
            "[Audit] source section: %s, %d of %d indexed files, %d chars, prefix %d chars",
            info.get("mode"), info.get("files_included", 0), info.get("files_indexed", 0),
            info.get("source_chars", 0), info.get("prefix_chars", 0),
        )
        if ctx.index_dir is None:
            return
        try:
            from prep.services.pipeline_telemetry import record_event
            record_event(
                Path(ctx.index_dir), "audit_source_bundle", dict(info),
                stage="audit", project_id=self.project_id or None,
            )
        except Exception:
            logger.debug("[Audit] recording the source section failed", exc_info=True)

    def _run_cached_report(
        self,
        *,
        task_suffix: str,
        legacy_prompt: str,
        legacy_system: str,
        temperature: float = 0.3,
    ) -> str:
        """Invoke LLM using shared cache-first prefix when active, else legacy prompt."""
        from prep.core.prefix_gate import call_llm_with_cache
        from prep.core.prompt_budget import budget_for_client

        if self._active_shared_prefix:
            prompt = f"{self._active_shared_prefix}\n\n{task_suffix}"
            system = prompts.AUDIT_SHARED_SYSTEM
        else:
            prompt = legacy_prompt
            system = legacy_system

        budget = self._active_audit_budget or budget_for_client(self.llm, 8192)
        raw_ep_id = getattr(self.llm, "endpoint_id", None)
        ep_id = raw_ep_id if isinstance(raw_ep_id, str) and raw_ep_id else None
        ep_url = str(getattr(self.llm, "endpoint_url", "") or "")
        provider = str(getattr(self.llm, "provider", "") or "")

        prompt_tokens = max(1, int(len(prompt) / max(1.0, getattr(budget, "chars_per_token", 4.0))))
        num_predict, num_ctx, _warnings = compute_optimal_settings(
            task=PipelineTask.AUDIT,
            prompt_tokens=prompt_tokens,
            model=self.llm.model,
            think=False,
            endpoint_id=ep_id,
            provider=provider,
            endpoint_url=ep_url,
        )
        win = getattr(budget, "window_tokens", None) or 0
        if win >= 250_000:
            num_predict = max(num_predict, getattr(budget, "output_reserve", 8192))
        max_chars = (
            max(TASK_MAX_CHARS["audit"], getattr(budget, "output_reserve", 8192) * 4)
            if win >= 250_000
            else TASK_MAX_CHARS["audit"]
        )

        gate = self._active_prefix_gate
        cache_key = self._active_cache_key
        is_leader = gate.claim_leader() if gate is not None else False
        if gate is not None and not is_leader:
            gate.wait_for_warm()

        try:
            from prep.services.pipeline.holds import hold_paused_for_llm, raise_hold_paused_for_llm
            if hold_paused_for_llm(self.llm, self.project_id, logger):
                raise_hold_paused_for_llm(self.llm, self.project_id)
            text, _tokens = call_llm_with_cache(
                self.llm,
                prompt=prompt,
                system=system,
                json_mode=False,
                temperature=temperature,
                num_predict=num_predict,
                think=False,
                max_chars=max_chars,
                num_ctx=num_ctx,
                prompt_cache_key=cache_key,
                on_first_chunk=gate.mark_warm if (gate is not None and is_leader) else None,
            )
        finally:
            if gate is not None and is_leader:
                gate.mark_warm()
        return _clean_markdown(text)

    def synthesize_all(
        self,
        result: AuditResult,
        ctx: AuditContext,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        *,
        concurrency: Optional[int] = None,
        spaghetti: Optional[SpaghettiResult] = None,
        cancel_token: Optional[Any] = None,
    ) -> List[AuditDocument]:
        """Generate all report documents from findings.

        Returns a list of AuditDocument objects. Each document is
        independently generated — if one fails, others still succeed.

        Phase 96F: When ``concurrency`` is provided and > 1, the 5
        document generators run in parallel via a ThreadPoolExecutor.
        Concurrency is sourced from the scheduler's swarm budget when
        the audit stage runs inside a swarm window.  Falls back to
        sequential execution when concurrency is None or 1, when only
        one generator is present, or when threading isn't applicable.

        Audit's "swarm" shape is parallel-fixed-fan-out: there are 5
        independent document generators, no coordinator/synthesizer
        decomposition needed (unlike concepts which decomposes work
        per-module).  ThreadPoolExecutor is the right primitive here.
        """
        generators = [
            ("AUDIT_SUMMARY", "Audit Summary", self._gen_summary),
            ("ARCHITECTURE_ANALYSIS", "Architecture Analysis", self._gen_architecture),
            ("GAP_ANALYSIS", "Gap Analysis", self._gen_gaps),
            ("COMPONENT_INVENTORY", "Component Inventory", self._gen_inventory),
            ("TECH_DEBT_REPORT", "Tech Debt Report", self._gen_tech_debt),
        ]

        from prep.core.prefix_gate import PrefixCacheGate, make_cache_key
        from prep.core.prompt_budget import budget_for_client

        audit_budget = budget_for_client(self.llm, 8192) if self.llm is not None else None
        shared_prefix = ""
        cache_key = None
        prefix_gate = None
        llm_generators_count = sum(1 for name, _, _ in generators if name != "COMPONENT_INVENTORY")

        if self.llm is not None and audit_budget is not None:
            shared_prefix = self._build_shared_audit_prefix(result, ctx, spaghetti, audit_budget)
            self._record_source_bundle(ctx)
            proj_tag = self.project_name or (str(ctx.index_dir) if ctx.index_dir else "default")
            cache_key = make_cache_key("audit", proj_tag, shared_prefix)
            abort_fn = getattr(self.llm, "_abort_requested", None)
            prefix_gate = PrefixCacheGate(
                enabled=(bool(concurrency and concurrency > 1) and llm_generators_count > 1 and len(shared_prefix) >= 8_000),
                abort_check=abort_fn if callable(abort_fn) else None,
            )

        self._active_shared_prefix = shared_prefix
        self._active_cache_key = cache_key
        self._active_prefix_gate = prefix_gate
        self._active_audit_budget = audit_budget
        try:
            if concurrency and concurrency > 1 and len(generators) > 1:
                return self._synthesize_parallel(
                    generators, result, ctx,
                    concurrency=concurrency,
                    progress_callback=progress_callback,
                    spaghetti=spaghetti,
                    cancel_token=cancel_token,
                )
            return self._synthesize_sequential(
                generators, result, ctx,
                progress_callback=progress_callback,
                spaghetti=spaghetti,
                cancel_token=cancel_token,
            )
        finally:
            self._active_shared_prefix = ""
            self._active_cache_key = None
            self._active_prefix_gate = None
            self._active_audit_budget = None

    def _synthesize_sequential(
        self,
        generators: List,
        result: AuditResult,
        ctx: AuditContext,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        *,
        spaghetti: Optional[SpaghettiResult] = None,
        cancel_token: Optional[Any] = None,
    ) -> List[AuditDocument]:
        """Sequential synthesis path — original Phase 43 behavior."""
        documents: List[AuditDocument] = []
        total = len(generators)

        for i, (name, title, gen_fn) in enumerate(generators):
            if cancel_token:
                cancel_token.raise_if_cancelled()
            if progress_callback:
                progress_callback("audit_synthesizing", i, total)

            doc = self._run_generator(
                name, title, gen_fn, result, ctx, spaghetti=spaghetti,
            )
            documents.append(doc)

        if progress_callback:
            progress_callback("audit_synthesizing", total, total)

        return documents

    def _synthesize_parallel(
        self,
        generators: List,
        result: AuditResult,
        ctx: AuditContext,
        *,
        concurrency: int,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        spaghetti: Optional[SpaghettiResult] = None,
        cancel_token: Optional[Any] = None,
    ) -> List[AuditDocument]:
        """Phase 96F: Parallel synthesis using ThreadPoolExecutor.

        Each of the 5 (or N) document generators runs in its own thread.
        Order is preserved in the output list — results are placed at
        their original index regardless of completion order.

        Concurrency is capped at min(concurrency, len(generators)) so we
        don't spawn idle threads.
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        total = len(generators)
        max_workers = min(concurrency, total)
        documents: List[Optional[AuditDocument]] = [None] * total

        logger.info(
            "[Audit/Swarm] Parallel synthesis: %d generators across %d workers",
            total, max_workers,
        )

        if progress_callback:
            progress_callback("audit_synthesizing", 0, total)

        completed = 0
        from prep.core.llm_client import LLMRequestAborted
        from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
        from prep.services.pipeline.holds import HoldPausedError
        from prep.services.token_telemetry import inherit_telemetry_context
        wrapped_run = inherit_telemetry_context(self._run_generator)
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_idx = {
                executor.submit(
                    wrapped_run, name, title, gen_fn, result, ctx,
                    spaghetti=spaghetti,
                ): i
                for i, (name, title, gen_fn) in enumerate(generators)
            }
            for future in as_completed(future_to_idx):
                if cancel_token:
                    cancel_token.raise_if_cancelled()
                idx = future_to_idx[future]
                try:
                    documents[idx] = future.result()
                except HoldPausedError:
                    raise
                except (PipelinePausedError, PipelineCancelledError, LLMRequestAborted):
                    if cancel_token:
                        cancel_token.raise_if_cancelled()
                    raise
                except Exception as e:
                    # _run_generator already catches generator errors and
                    # returns a fallback. Reaching here means a deeper
                    # failure — emit a minimal stub.
                    name, title, _ = generators[idx]
                    logger.error(
                        "Audit generator %s raised at the future level: %s",
                        name, e, exc_info=True,
                    )
                    documents[idx] = self._structural_fallback(name, title, result, ctx)
                completed += 1
                if progress_callback:
                    progress_callback("audit_synthesizing", completed, total)

        # All slots filled (None should be impossible at this point but defensive cast)
        return [d for d in documents if d is not None]

    def _run_generator(
        self,
        name: str,
        title: str,
        gen_fn: Callable,
        result: AuditResult,
        ctx: AuditContext,
        *,
        spaghetti: Optional[SpaghettiResult] = None,
    ) -> AuditDocument:
        """Run a single document generator and wrap as an AuditDocument.

        Catches generator exceptions and returns a structural fallback
        document so partial failures don't kill the whole synthesis.
        Extracted from synthesize_all in Phase 96F so it can be reused
        by both sequential and parallel paths. Phase 124 T5b: thread
        ``spaghetti`` through so generators that consume it (currently
        ``_gen_summary`` and ``_gen_tech_debt``) get the data; others
        ignore the kwarg via ``inspect``-free duck-typing — see below.
        """
        from prep.services.pipeline.holds import HoldPausedError
        try:
            # Generators that opt in to spaghetti accept it as a kwarg.
            # Use inspect.signature to detect support so we don't swallow
            # a real TypeError raised inside the generator's body.
            params = inspect.signature(gen_fn).parameters
            accepts_spaghetti = "spaghetti" in params or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
            )
            if accepts_spaghetti:
                content = gen_fn(result, ctx, spaghetti=spaghetti)
            else:
                content = gen_fn(result, ctx)

            # Phase 124 T5b telemetry: record which generators consumed
            # spaghetti so we can verify the wire-up post-run.
            try:
                from prep.services.pipeline_telemetry import record_event
                from pathlib import Path as _Path
                # Best-effort idx_dir lookup — use ctx if it carries one
                idx = getattr(ctx, "index_dir", None)
                if idx is not None:
                    record_event(
                        _Path(idx),
                        "audit_synth_generator",
                        {
                            "generator": name,
                            "accepts_spaghetti": accepts_spaghetti,
                            "spaghetti_provided": spaghetti is not None,
                            "spaghetti_file_count": (
                                spaghetti.file_count
                                if spaghetti is not None else 0
                            ),
                            "content_chars": len(content) if content else 0,
                        },
                        stage="audit",
                    )
            except Exception:
                pass
            doc = AuditDocument(
                name=name,
                title=title,
                content=content,
                generated_at=datetime.now(timezone.utc).isoformat(),
                finding_count=result.finding_count,
                char_count=len(content),
            )
            logger.info("Generated %s (%d chars)", name, len(content))
            return doc
        except HoldPausedError:
            raise
        except Exception as e:
            from prep.core.llm_client import LLMRequestAborted
            from prep.services.cancellation import PipelineCancelledError, PipelinePausedError
            if isinstance(e, (PipelinePausedError, PipelineCancelledError, LLMRequestAborted)):
                raise
            logger.warning("Failed to generate %s: %s", name, e)
            return self._structural_fallback(name, title, result, ctx)

    # ── Individual generators ────────────────────────────────────

    def _gen_summary(
        self,
        result: AuditResult,
        ctx: AuditContext,
        *,
        spaghetti: Optional[SpaghettiResult] = None,
    ) -> str:
        """Generate AUDIT_SUMMARY.md"""
        if self._active_shared_prefix:
            return self._run_cached_report(
                task_suffix=prompts.AUDIT_SUMMARY_TASK.format(project_name=self.project_name),
                legacy_prompt="",
                legacy_system=prompts.AUDIT_SUMMARY_SYSTEM,
                temperature=0.3,
            )
        findings_text = self._format_findings(result.findings, max_items=20)
        atlas_content = ""
        if ctx.atlas:
            atlas_content = ctx.atlas.get("content", "")[:2000]
        spaghetti_text = self._format_spaghetti_top(spaghetti, max_files=8)

        prompt = prompts.AUDIT_SUMMARY_PROMPT.format(
            project_name=self.project_name,
            file_count=len(ctx.file_nodes),
            node_count=len(ctx.nodes),
            edge_count=len(ctx.edges),
            module_count=len(ctx.modules),
            atlas_content=atlas_content or "(no atlas generated yet)",
            finding_count=result.finding_count,
            critical_count=len(result.findings_by_severity("critical")),
            warning_count=len(result.findings_by_severity("warning")),
            findings_formatted=findings_text,
            spaghetti_hotspots=spaghetti_text,
        )
        return self._run_cached_report(
            task_suffix="",
            legacy_prompt=prompt,
            legacy_system=prompts.AUDIT_SUMMARY_SYSTEM,
            temperature=0.3,
        )

    def _gen_architecture(self, result: AuditResult, ctx: AuditContext) -> str:
        """Generate ARCHITECTURE_ANALYSIS.md"""
        if self._active_shared_prefix:
            return self._run_cached_report(
                task_suffix=prompts.ARCHITECTURE_ANALYSIS_TASK.format(project_name=self.project_name),
                legacy_prompt="",
                legacy_system=prompts.ARCHITECTURE_ANALYSIS_SYSTEM,
                temperature=0.3,
            )
        modules_text = self._format_modules(ctx.modules)
        arch_findings = self._format_findings(
            result.findings_by_category("architecture"), max_items=15
        )
        hub_findings = self._format_findings(
            result.findings_by_analyzer("hub_bottlenecks"), max_items=10
        )
        circular = self._format_findings(
            result.findings_by_analyzer("circular_deps"), max_items=10
        )

        prompt = prompts.ARCHITECTURE_ANALYSIS_PROMPT.format(
            project_name=self.project_name,
            module_count=len(ctx.modules),
            modules_formatted=modules_text,
            arch_findings=arch_findings or "(none)",
            hub_files=hub_findings or "(none)",
            circular_deps=circular or "(none)",
        )
        return self._run_cached_report(
            task_suffix="",
            legacy_prompt=prompt,
            legacy_system=prompts.ARCHITECTURE_ANALYSIS_SYSTEM,
            temperature=0.3,
        )

    def _gen_gaps(self, result: AuditResult, ctx: AuditContext) -> str:
        """Generate GAP_ANALYSIS.md"""
        if self._active_shared_prefix:
            return self._run_cached_report(
                task_suffix=prompts.GAP_ANALYSIS_TASK.format(project_name=self.project_name),
                legacy_prompt="",
                legacy_system=prompts.GAP_ANALYSIS_SYSTEM,
                temperature=0.3,
            )
        prompt = prompts.GAP_ANALYSIS_PROMPT.format(
            project_name=self.project_name,
            misplaced_findings=self._format_findings(
                result.findings_by_analyzer("misplaced_imports"), max_items=10
            ) or "(none)",
            duplicate_findings=self._format_findings(
                result.findings_by_analyzer("duplicate_logic"), max_items=10
            ) or "(none)",
            dead_code_findings=self._format_findings(
                result.findings_by_analyzer("dead_code"), max_items=15
            ) or "(none)",
            tech_debt_findings=self._format_findings(
                result.findings_by_analyzer("tech_debt"), max_items=10
            ) or "(none)",
            modules_formatted=self._format_modules(ctx.modules),
        )
        return self._run_cached_report(
            task_suffix="",
            legacy_prompt=prompt,
            legacy_system=prompts.GAP_ANALYSIS_SYSTEM,
            temperature=0.3,
        )

    def _gen_inventory(self, result: AuditResult, ctx: AuditContext) -> str:
        """Deterministically generate complete COMPONENT_INVENTORY.md across all files."""
        from prep.core.audit.models import effective_file_size

        lines: List[str] = [
            "## Component Table",
            "",
            "| File | Role | Module | Summary | Lines | In-Degree |",
            "|---|---|---|---|---:|---:|",
        ]
        # Group files by module name, sorting within each module by in-degree desc.
        grouped: Dict[str, List[tuple[int, str, str, str, int]]] = {}
        for nid, node in ctx.file_nodes.items():
            fp = str(node.get("file_path", "") or "")
            if not fp:
                continue
            aug = ctx.augmentations.get(nid, {}) if ctx.augmentations else {}
            role = str(aug.get("role", "?") or "?").replace("|", "/")
            raw_sum = str(aug.get("summary", "") or "").replace("\n", " ").replace("|", "/")
            summary = (raw_sum[:117] + "...") if len(raw_sum) > 120 else raw_sum
            size = effective_file_size(node)
            approx_lines = max(1, size // 40) if size > 0 else 0
            in_deg = int(ctx.in_degree(nid))
            mod = ctx.module_for_file(fp)
            mod_name = str(mod.get("name", "?") if mod else "unassigned").replace("|", "/")
            grouped.setdefault(mod_name, []).append((in_deg, fp, role, summary, approx_lines))

        def _mod_sort_key(name: str) -> tuple[int, str]:
            return (1 if name == "unassigned" else 0, name.lower())

        for mod_name in sorted(grouped, key=_mod_sort_key):
            rows = sorted(grouped[mod_name], key=lambda item: (-item[0], item[1]))
            for in_deg, fp, role, summary, approx_lines in rows:
                lines.append(
                    f"| `{fp}` | {role} | {mod_name} | {summary or '—'} | {approx_lines} | {in_deg} |"
                )

        if len(lines) == 4:
            lines.append("| (none) | — | — | No indexed files | 0 | 0 |")
        return "\n".join(lines)

    def _gen_tech_debt(
        self,
        result: AuditResult,
        ctx: AuditContext,
        *,
        spaghetti: Optional[SpaghettiResult] = None,
    ) -> str:
        """Generate TECH_DEBT_REPORT.md"""
        if self._active_shared_prefix:
            return self._run_cached_report(
                task_suffix=prompts.TECH_DEBT_REPORT_TASK.format(project_name=self.project_name),
                legacy_prompt="",
                legacy_system=prompts.TECH_DEBT_REPORT_SYSTEM,
                temperature=0.3,
            )
        spaghetti_text = self._format_spaghetti_top(spaghetti, max_files=12)

        prompt = prompts.TECH_DEBT_REPORT_PROMPT.format(
            project_name=self.project_name,
            tech_debt_findings=self._format_findings(
                result.findings_by_analyzer("tech_debt"), max_items=15
            ) or "(none)",
            large_file_findings=self._format_findings(
                result.findings_by_analyzer("large_files"), max_items=10
            ) or "(none)",
            staleness_findings=self._format_findings(
                result.findings_by_analyzer("staleness"), max_items=5
            ) or "(none)",
            spaghetti_hotspots=spaghetti_text,
            modules_formatted=self._format_modules(ctx.modules),
        )
        return self._run_cached_report(
            task_suffix="",
            legacy_prompt=prompt,
            legacy_system=prompts.TECH_DEBT_REPORT_SYSTEM,
            temperature=0.3,
        )

    # ── Structural fallback (no LLM) ────────────────────────────

    def _structural_fallback(
        self, name: str, title: str, result: AuditResult, ctx: AuditContext
    ) -> AuditDocument:
        """Generate a stats-only document when LLM is unavailable."""
        lines = [
            f"# {title}",
            "",
            f"*Generated structurally (LLM unavailable) at {datetime.now(timezone.utc).isoformat()}*",
            "",
            f"- **Total findings:** {result.finding_count}",
        ]
        for sev in ("critical", "warning", "info", "suggestion"):
            count = len(result.findings_by_severity(sev))
            if count:
                lines.append(f"- **{sev.title()}:** {count}")

        lines.append("")
        lines.append("## Findings")
        lines.append("")

        for f in result.findings[:30]:
            lines.append(f"### [{f.severity.upper()}] {f.title}")
            lines.append(f"{f.description}")
            if f.suggested_action:
                lines.append(f"**Action:** {f.suggested_action}")
            lines.append("")

        content = "\n".join(lines)
        return AuditDocument(
            name=name,
            title=title,
            content=content,
            generated_at=datetime.now(timezone.utc).isoformat(),
            finding_count=result.finding_count,
            char_count=len(content),
        )

    # ── Formatting helpers ───────────────────────────────────────

    @staticmethod
    def _format_spaghetti_top(
        spaghetti: Optional[SpaghettiResult],
        *,
        max_files: int = 10,
        severities: tuple = ("critical", "warning"),
    ) -> str:
        """Format the top spaghetti hotspots as a compact prompt block.

        Phase 124 T5b: structural refactor-urgency scores (file-level
        coupling + size + tech-debt + epistemic confidence) flow into
        the audit synthesizer's prompt so the markdown reports cite
        spaghetti hotspots by file with score/severity instead of
        re-deriving them from individual findings.
        """
        if spaghetti is None:
            return "(no spaghetti data — pipeline T5 may not have run)"
        if not spaghetti.files:
            return "(spaghetti scan ran but returned 0 files)"
        sev_set = set(severities)
        ranked = [f for f in spaghetti.files if f.severity in sev_set]
        ranked.sort(key=lambda f: -f.score)
        if not ranked:
            return "(no critical/warning hotspots)"
        lines: List[str] = []
        for f in ranked[:max_files]:
            tags: List[str] = []
            if f.in_circular:
                tags.append("circular")
            if f.tech_debt_count:
                tags.append(f"{f.tech_debt_count} debt items")
            if f.estimated_lines:
                tags.append(f"~{f.estimated_lines}L")
            if f.fan_in:
                tags.append(f"fan_in={f.fan_in}")
            tag_str = f" [{', '.join(tags)}]" if tags else ""
            lines.append(
                f"- {f.file_path}  score={f.score:.2f} ({f.severity}){tag_str}"
            )
        if len(ranked) > max_files:
            lines.append(f"... and {len(ranked) - max_files} more hotspots")
        return "\n".join(lines)

    @staticmethod
    def _format_findings(
        findings: List[Finding],
        max_items: int = 20,
        *,
        max_desc_chars: int = 200,
    ) -> str:
        """Format findings as text for LLM prompts."""
        lines: List[str] = []
        for f in findings[:max_items]:
            files_str = ", ".join(f.file_paths[:3])
            lines.append(
                f"[{f.severity.upper()}] {f.title}\n"
                f"  Files: {files_str}\n"
                f"  {f.description[:max_desc_chars]}\n"
                f"  Action: {f.suggested_action}"
            )
        if len(findings) > max_items:
            lines.append(f"... and {len(findings) - max_items} more findings")
        return "\n\n".join(lines)

    @staticmethod
    def _format_modules(
        modules: List[Dict[str, Any]],
        *,
        max_summary_chars: Optional[int] = 150,
    ) -> str:
        """Format module list for LLM prompts."""
        lines: List[str] = []
        for m in modules:
            name = m.get("name", m.get("module_id", "?"))
            raw_sum = m.get("summary", "") or ""
            summary = raw_sum if max_summary_chars is None else raw_sum[:max_summary_chars]
            file_count = m.get("file_count", len(m.get("member_files", [])))
            status = m.get("component_status", "unknown")
            deps = ", ".join(m.get("dependencies", [])[:5]) or "none"
            lines.append(
                f"- **{name}** ({file_count} files, {status}): {summary}\n"
                f"  Dependencies: {deps}"
            )
        return "\n".join(lines) if lines else "(no modules)"

    @staticmethod
    def _format_file_summaries(ctx: AuditContext, max_files: int = 100) -> str:
        """Format file summaries for the inventory prompt."""
        lines: List[str] = []
        # Sort by in-degree (most-imported first)
        file_items = sorted(
            ctx.file_nodes.items(),
            key=lambda kv: ctx.in_degree(kv[0]),
            reverse=True,
        )
        from prep.core.audit.models import effective_file_size
        for nid, node in file_items[:max_files]:
            fp = node.get("file_path", "")
            lang = node.get("language", "?")
            # Phase 136 Part 10: effective_file_size falls back to
            # line_count * 40 when the Rust file-node schema omits
            # `size` (cutover regression).  Without this fallback the
            # prompt rendered "~0 lines" for every file, degrading the
            # LLM synthesis signal.
            size = effective_file_size(node)
            aug = ctx.augmentations.get(nid, {})
            role = aug.get("role", "?")
            summary = aug.get("summary", "")[:100]
            in_deg = ctx.in_degree(nid)
            mod = ctx.module_for_file(fp)
            mod_name = mod.get("name", "?") if mod else "unassigned"

            lines.append(
                f"{fp} | {role} | {mod_name} | {summary} | ~{size // 40} lines | in-degree={in_deg}"
            )
        if len(ctx.file_nodes) > max_files:
            lines.append(f"... and {len(ctx.file_nodes) - max_files} more files")
        return "\n".join(lines)


def save_documents(documents: List[AuditDocument], index_dir: Path) -> List[str]:
    """Write generated documents to {index_dir}/audit/ as markdown files.

    Returns list of written file names.
    """
    audit_dir = Path(index_dir) / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)

    written: List[str] = []
    for doc in documents:
        filename = f"{doc.name}.md"
        path = audit_dir / filename
        path.write_text(doc.content, encoding="utf-8")
        written.append(filename)
        logger.info("Wrote %s (%d chars)", filename, doc.char_count)

    return written


def _clean_markdown(text: str) -> str:
    """Clean LLM output for markdown documents."""
    import re
    # Strip think tags
    text = re.sub(r'<think>.*?</think>\s*', '', text, flags=re.DOTALL)
    text = re.sub(r'<think>.*', '', text, flags=re.DOTALL)
    text = re.sub(r'</?output>\s*', '', text, flags=re.DOTALL)
    # Strip markdown code fences wrapping the entire output
    text = text.strip()
    if text.startswith("```markdown"):
        text = text[len("```markdown"):].strip()
    if text.startswith("```md"):
        text = text[len("```md"):].strip()
    if text.startswith("```"):
        text = text[3:].strip()
    if text.endswith("```"):
        text = text[:-3].strip()

    # Phase 140 A3: defense-in-depth anti-preamble. The audit SYSTEM
    # prompts ask the model to start directly with "## ", but kimi
    # K2.6 sometimes still emits planning preamble for the larger
    # prompts (AUDIT_SUMMARY, COMPONENT_INVENTORY) — and on the
    # second-shipped version even echoes the anti-preamble instruction
    # back as preamble. The cheap guaranteed fix is to slice from the
    # first REAL "## " heading onward.
    #
    # A "real" heading: line-start "## " followed by a capitalized word
    # that doesn't look like instruction-echo. The previous naive
    # str.find("## ") was matching the literal "## " INSIDE quoted
    # instruction text the model echoed back. Stricter regex required.
    _real_h2 = re.search(
        r'(?:^|\n)## ([A-Z][A-Za-z0-9 &/\-]{2,80})(?:\n|$)',
        text,
    )
    if _real_h2 and _real_h2.start() > 50:
        # Slice from the matched heading position (skip leading newline).
        slice_at = _real_h2.start()
        if text[slice_at] == '\n':
            slice_at += 1
        text = text[slice_at:].strip()
    return text
