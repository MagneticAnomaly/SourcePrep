"""Derive antibody suggestions from concepts.

Constraint and architecture concepts can be auto-derived into antibodies.

Status inheritance: a derived antibody adopts the status of its source
concept. An ``active`` (curated, vetted) concept produces an ``active``
antibody that fires on file changes via ``immune_watcher``. Any other
concept status (``seed``, ``proposed``, ``triage_pending``, etc.)
produces a ``testing`` antibody that requires manual promotion through
``prep_audit(antibody_id, status='active')`` before it fires. Archived
and superseded concepts do not derive antibodies at all.

Layer filter: only the small ``kind='concept'`` layer (cross-cutting
architectural axioms, ~30-100 per project) derives antibodies. The
dense ``kind='module_rationale'`` layer (~thousands per project, raw
per-module observations) does not — those are too noisy to fire
runtime alerts from, even when categorized as constraint/architecture.

Stable IDs: a derived antibody's ID is a deterministic hash of
``(source_concept_id, trigger_type, target, pattern)`` so re-runs of
the same concept produce the same antibody ID and the underlying
``INSERT OR REPLACE`` upserts in place rather than accumulating
duplicates across pipeline runs.

This propagates the existing concept-promotion gate to the antibody
layer rather than introducing a second gate. Before this change, every
derived antibody started in ``testing`` and required a separate manual
promotion step that nobody performed in practice — leaving the immune
system functionally inactive even when concepts had been curated.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional

from prep.core.antibodies import (
    Antibody, Trigger, TriggerType, Response, ResponseType, Severity,
)

# Concept statuses that should not derive antibodies at all.
_SKIP_DERIVATION_STATUSES: frozenset[str] = frozenset({
    "archived", "superseded", "deprecated",
})

# Only the curated cross-cutting concept layer derives antibodies.
# ``module_rationale`` (per-module observations, ~thousands per project)
# is too noisy a substrate for runtime immune-system alerts.
_DERIVABLE_KIND = "concept"


def _antibody_status_for_concept(concept_status: str) -> str:
    """Map a concept status to the antibody status it should inherit.

    Only ``active`` concepts produce ``active`` antibodies. Everything
    else stays in ``testing`` — the existing safety valve for unvetted
    concepts continues to apply at the antibody layer too.
    """
    return "active" if concept_status == "active" else "testing"


def _stable_antibody_id(
    source_concept_id: str,
    trigger_type: TriggerType,
    target: str,
    pattern: str = "",
) -> str:
    """Generate a deterministic 12-char antibody ID from its identity.

    Re-running derivation on the same concept must produce the same ID
    so ``INSERT OR REPLACE`` in the antibody store upserts in place
    instead of accumulating duplicates. uuid4 was the previous choice
    and turned every pipeline run into N new rows.
    """
    key = f"{source_concept_id}|{trigger_type.value}|{target}|{pattern}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


_DOC_EXTS = (".md", ".markdown", ".rst", ".txt")


def _select_code_anchors(anchors: List[str]) -> List[str]:
    """Return non-doc code/config anchors; skip prose docs so antibodies never watch .md files."""
    cleaned = [a.strip() for a in anchors if isinstance(a, str) and a.strip()]
    if not cleaned:
        return []
    return [a for a in cleaned if not a.lower().endswith(_DOC_EXTS)]


def _clean_antibody_note(assertion: str, content: str) -> str:
    """Avoid surfacing raw hypothetical grep commands inside runtime immune alerts."""
    a = (assertion or "").strip().strip("_")
    if a and not a.lower().startswith(("grep ", "run `grep", "run grep", "rg ", "without grounding")):
        return a[:220]
    c = (content or "").strip()
    return c[:200] if c else a[:200]


def suggest_antibody(concept: Dict[str, Any], *, target_override: Optional[str] = None) -> Optional[Antibody]:
    """Suggest an antibody from a concept, if derivable."""
    kind = concept.get("kind", _DERIVABLE_KIND)
    if kind != _DERIVABLE_KIND:
        return None

    category = concept.get("category", "")
    confidence = float(concept.get("confidence") or 0.0)
    assertion = (concept.get("assertion") or "").strip()

    concept_status = concept.get("status", "seed")
    if concept_status in _SKIP_DERIVATION_STATUSES:
        return None

    anchors = concept.get("anchors", [])
    selected_anchors = _select_code_anchors(anchors)
    if not selected_anchors:
        return None
    has_code_anchor = any(
        isinstance(a, str) and a.strip() and not a.strip().lower().endswith(_DOC_EXTS)
        for a in anchors
    )
    is_structural_category = category in ("constraint", "architecture", "security")
    is_t3_code_invariant = confidence >= 0.90 and bool(assertion) and has_code_anchor
    if not (is_structural_category or is_t3_code_invariant):
        return None
    target_anchor = target_override or selected_anchors[0]

    title = concept.get("title", "")
    assertion = concept.get("assertion", "")
    content = concept.get("content", "")
    concept_id = concept.get("id", "")

    text = assertion or content
    if not text:
        return None

    note = _clean_antibody_note(assertion, content)
    antibody_status = _antibody_status_for_concept(concept_status)

    import_pattern = _extract_import_pattern(text)
    if import_pattern:
        severity = Severity.REVIEW if category == "constraint" else Severity.WARN
        return Antibody(
            id=_stable_antibody_id(
                concept_id, TriggerType.IMPORT_ADDED, target_anchor, import_pattern,
            ),
            name=f"Guard: {title}",
            source_concept_id=concept_id,
            trigger=Trigger(
                type=TriggerType.IMPORT_ADDED,
                target=target_anchor,
                pattern=import_pattern,
            ),
            response=Response(
                type=ResponseType.AMBIENT_INJECT,
                message=f"Potential violation of '{title}': {note}",
            ),
            severity=severity,
            status=antibody_status,
        )

    severity = Severity.INFORM if category == "architecture" else Severity.WARN
    return Antibody(
        id=_stable_antibody_id(
            concept_id, TriggerType.FILE_MODIFIED, target_anchor,
        ),
        name=f"Watch: {title}",
        source_concept_id=concept_id,
        trigger=Trigger(
            type=TriggerType.FILE_MODIFIED,
            target=target_anchor,
        ),
        response=Response(
            type=ResponseType.AMBIENT_INJECT,
            message=f"File modified — concept '{title}' applies here: {note}",
        ),
        severity=severity,
        status=antibody_status,
    )


def _extract_import_pattern(text: str) -> Optional[str]:
    """Try to extract an import restriction regex from concept text.

    Looks for phrases like 'never import X', 'must not import X',
    'should not depend on X', 'no X imports'.
    """
    text_lower = text.lower()

    # "never/must not/should not import X, Y, Z"
    m = re.search(
        r"(?:never|must not|should not|cannot|don'?t)\s+"
        r"(?:import|depend on|use)\s+"
        r"([a-zA-Z0-9_][a-zA-Z0-9_,\s]*[a-zA-Z0-9_])",
        text_lower,
    )
    if m:
        # Split on commas and 'or'/'and', keep only identifier-like tokens
        raw = re.split(r"[,]|\bor\b|\band\b", m.group(1))
        modules = [tok.strip() for tok in raw
                   if tok.strip() and re.match(r"^[a-zA-Z0-9_]+$", tok.strip())]
        if modules:
            return "|".join(re.escape(mod) for mod in modules[:5])

    # "no X imports" or "zero X dependencies"
    m = re.search(
        r"(?:no|zero)\s+([a-zA-Z0-9_]+)\s+(?:imports|dependencies|deps)",
        text_lower,
    )
    if m:
        return re.escape(m.group(1))

    return None


def derive_antibodies_for_project(concepts: List[Dict[str, Any]]) -> List[Antibody]:
    """Derive antibody suggestions for all derivable concepts in a project.

    Covers up to 3 code anchors per concept so multi-file invariants fire on
    whichever participating source file is edited, rather than only anchors[0].
    """
    antibodies: List[Antibody] = []
    for c in concepts:
        code_targets = _select_code_anchors(c.get("anchors", []))[:3]
        if not code_targets:
            continue
        for target in code_targets:
            ab = suggest_antibody(c, target_override=target)
            if ab is not None:
                antibodies.append(ab)
    return antibodies
