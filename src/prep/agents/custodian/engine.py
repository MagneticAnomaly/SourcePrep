"""Digital Custodian Engine — detects dead code, verifies safety, plans cleanup.

Pipeline: discover -> verify -> plan -> (optionally execute) -> report.
Dry-run by default. Uses AgentCore when available.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from prep.agents.custodian.manifest import ArchiveManifest, ManifestEntry
from prep.agents.custodian.prompts import (
    SAFETY_VERIFICATION_SYSTEM,
    render_archive_readme,
    render_safety_verification_prompt,
)
from prep.agents.shared.models import CleanupCandidate, CleanupPlan

logger = logging.getLogger(__name__)

LLMFn = Callable[..., Tuple[str, int]]

_DEAD_CODE_CATEGORIES = {"dead_code", "orphan", "deprecated", "unused_export"}


class CustodianEngine:
    """Detects dead code, verifies safety, and plans cleanup operations."""

    def __init__(
        self,
        core: Optional[Any] = None,
        *,
        index_dir: Optional[Path] = None,
        project_id: str = "",
    ) -> None:
        if core is not None:
            self._core = core
            self._index_dir = core._data._index_dir
            self._project_id = core.project_id
        elif index_dir is not None:
            self._core = None
            self._index_dir = Path(index_dir)
            self._project_id = project_id
        else:
            raise ValueError("Provide either 'core' (AgentCore) or 'index_dir'")

        self._manifest = ArchiveManifest(self._index_dir)

    def _get_impact(self, file_path: str) -> int:
        if self._core is not None:
            result = self._core.get_impact_radius(file_path)
            return len(result.get("dependents", []))
        return 0

    def _is_claimed_by_other(self, file_path: str) -> bool:
        """Check if another agent has claimed this file."""
        if self._core and self._core.collab:
            try:
                return self._core.collab.claims.is_claimed(
                    self._project_id, file_path,
                    exclude_agent="custodian",
                )
            except Exception:
                pass
        return False

    def _read_file_contents(self, file_path: str) -> str:
        if self._core is not None and hasattr(self._core, '_data'):
            project_root = self._core._data._project_root
            if project_root:
                full_path = project_root / file_path
                if full_path.exists():
                    return full_path.read_text(encoding="utf-8", errors="replace")
        return ""

    # -- Stage 1: Discovery --

    def discover(
        self,
        findings: List[Dict[str, Any]],
        max_candidates: int = 50,
    ) -> List[CleanupCandidate]:
        if not findings:
            return []

        candidates: List[CleanupCandidate] = []
        for f in findings:
            category = f.get("category", "").lower()
            if category not in _DEAD_CODE_CATEGORIES:
                continue
            for file_path in f.get("affected_files", []):
                # Phase 73.5: Skip files claimed by another agent
                if self._is_claimed_by_other(file_path):
                    logger.info(
                        "Custodian: skipping %s — claimed by "
                        "another agent", file_path,
                    )
                    continue
                dep_count = self._get_impact(file_path)
                candidates.append(CleanupCandidate(
                    file_path=file_path,
                    finding_id=f.get("id", ""),
                    dependent_count=dep_count,
                    classification="needs_review",
                    reason=f.get("description", ""),
                ))

        return candidates[:max_candidates]

    def _extract_imports(self, file_path: str, file_contents: str) -> List[str]:
        """Extract static imports for *file_path* from trace_edges or file source."""
        imports: List[str] = []
        seen: set[str] = set()
        edges_path = self._index_dir / "trace_edges.jsonl" if self._index_dir else None
        if edges_path and edges_path.is_file():
            node_id = f"file:{file_path}"
            try:
                with open(edges_path, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.strip()
                        if not line or file_path not in line:
                            continue
                        try:
                            e = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if e.get("source") == node_id and e.get("kind") in ("imports", "uses", "calls"):
                            tgt = str(e.get("target", ""))
                            cleaned = tgt[len("file:"):] if tgt.startswith("file:") else tgt
                            if cleaned and cleaned not in seen:
                                seen.add(cleaned)
                                imports.append(cleaned)
                                if len(imports) >= 50:
                                    return imports
            except OSError:
                pass
        if imports:
            return imports
        import re as _re
        for raw_line in file_contents.splitlines()[:300]:
            s = raw_line.strip()
            m = _re.match(r"^(?:from\s+([A-Za-z0-9_.]+)\s+import|import\s+([A-Za-z0-9_.,\s]+))", s)
            if m:
                mod = (m.group(1) or m.group(2) or "").split(",")[0].strip().split()[0]
                if mod and mod not in seen:
                    seen.add(mod)
                    imports.append(mod)
                    if len(imports) >= 50:
                        break
        return imports

    # -- Stage 2: Safety Verification --

    def verify_candidate(
        self,
        candidate: CleanupCandidate,
        llm_fn: LLMFn,
    ) -> CleanupCandidate:
        file_contents = self._read_file_contents(candidate.file_path)
        client = (
            getattr(llm_fn, "_llm_client", None)
            or getattr(llm_fn, "__self__", None)
            or getattr(self._core, "llm", None)
        )
        win = 0
        max_lines = 200
        if client is not None and hasattr(client, "model"):
            try:
                from prep.core.prompt_budget import budget_for_client
                win = int(budget_for_client(client, 4096).window_tokens or 0)
                if win >= 1_000_000:
                    max_lines = 2000
                elif win >= 250_000:
                    max_lines = 800
            except Exception:
                win = 0
                max_lines = 200

        prompt = render_safety_verification_prompt(
            file_path=candidate.file_path,
            file_contents=file_contents,
            dependent_count=candidate.dependent_count,
            import_list=self._extract_imports(candidate.file_path, file_contents) if win >= 250_000 else [],
            module_name="",
            domain_tags=[],
            max_lines=max_lines,
        )

        response, _ = llm_fn(prompt, system=SAFETY_VERIFICATION_SYSTEM, json_mode=True)

        try:
            from prep.agents.shared.json_utils import extract_json
            result = extract_json(response)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Failed to parse safety verification response: {exc}"
            ) from exc

        classification = result.get("classification", "NEEDS_REVIEW").lower()
        reason = result.get("reason", "")

        return CleanupCandidate(
            file_path=candidate.file_path,
            finding_id=candidate.finding_id,
            dependent_count=candidate.dependent_count,
            classification=classification,
            reason=reason,
        )

    def verify_candidates(
        self,
        candidates: List[CleanupCandidate],
        llm_fn: LLMFn,
    ) -> List[CleanupCandidate]:
        return [self.verify_candidate(c, llm_fn) for c in candidates]

    # -- Stage 3: Plan --

    def plan_cleanup(
        self,
        candidates: List[CleanupCandidate],
        dry_run: bool = True,
        max_files: int = 20,
    ) -> CleanupPlan:
        from datetime import date
        branch_name = f"custodian/cleanup-{date.today().isoformat()}"

        safe = [c for c in candidates if c.classification == "safe_to_delete"]
        capped = safe[:max_files]

        return CleanupPlan(
            branch_name=branch_name,
            candidates=capped,
            archive_branch="custodian/archive",
            dry_run=dry_run,
        )

    # -- Full Pipeline --

    def run(
        self,
        findings: List[Dict[str, Any]],
        llm_fn: LLMFn,
        dry_run: bool = True,
        max_candidates: int = 50,
        max_files: int = 20,
    ) -> CleanupPlan:
        candidates = self.discover(findings, max_candidates=max_candidates)
        if not candidates:
            return CleanupPlan(dry_run=dry_run)

        verified = self.verify_candidates(candidates, llm_fn)
        plan = self.plan_cleanup(verified, dry_run=dry_run, max_files=max_files)

        return plan

    # -- Push Packaging --

    def package_for_push(
        self,
        plan: CleanupPlan,
    ) -> Tuple[Any, List[Any], List[Any]]:
        from prep.adapters.pm_models import PMGoal, PMIssue, PMProject

        project = PMProject(
            name=f"Code Cleanup — {self._project_id}",
            description=(
                f"Custodian cleanup plan: {len(plan.candidates)} files identified "
                f"for deletion. Dry run: {plan.dry_run}."
            ),
        )

        goals: List[PMGoal] = []
        issues: List[PMIssue] = []

        for candidate in plan.candidates:
            issue = PMIssue(
                title=f"Remove: {candidate.file_path}",
                description=(
                    f"**Classification:** {candidate.classification}\n"
                    f"**Reason:** {candidate.reason}\n"
                    f"**Dependents at scan:** {candidate.dependent_count}\n"
                    f"**Finding:** {candidate.finding_id}"
                ),
                priority="P3",
                category="cleanup",
                effort="small",
                prep_address=f"prep://{self._project_id}/custodian/{candidate.finding_id}",
            )
            issues.append(issue)

        return project, goals, issues

    @property
    def manifest(self) -> ArchiveManifest:
        return self._manifest
