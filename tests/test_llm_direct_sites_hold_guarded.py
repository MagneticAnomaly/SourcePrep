"""P127-F2 contract: every LLM-direct ``llm.generate`` call must be
hold-guarded.

These sites bypass SwarmOrchestrator's phase-boundary hold checks
because they call llm.generate directly (extract / summarize /
synthesize fallbacks).  Without a per-call hold check, a project
entering exclusive mid-call gets unguarded dispatch.

The contract for each enclosing function:

  1. A hold-check call (``hold_paused_for_llm`` or ``self._hold_paused``
     or ``self._raise_hold_paused``) appears as a statement at the
     function level BEFORE the first ``llm.generate`` call.

  2. If the ``llm.generate`` call sits inside a ``try`` whose handlers
     include ``except Exception`` (catch-all), there must also be an
     ``except HoldPausedError`` handler that re-raises (``raise``)
     so the pause signal isn't downgraded to a generic "LLM failed"
     warning.

The check is structural (AST), not behavioral, so the contract is
caught even when the runtime path isn't exercised by other tests.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Iterable

import pytest

import prep.core.cluster as cluster_mod
import prep.core.group_reasoning as group_reasoning_mod
import prep.core.atlas.generator as atlas_generator_mod
import prep.core.concept_seeder as concept_seeder_mod


_HOLD_CHECK_FN_NAMES = {
    "hold_paused_for_llm",
    "raise_hold_paused_for_llm",
    "_hold_paused",
    "_raise_hold_paused",
}


def _is_llm_generate_call(call: ast.Call) -> bool:
    """Return True if ``call`` is ``llm.generate(...)``, ``call_llm_with_cache(...)``,
    or ``self.llm.generate(...)`` / ``self.worker_llm.generate(...)``.
    """
    func = call.func
    if isinstance(func, ast.Name) and func.id == "call_llm_with_cache":
        return True
    if not isinstance(func, ast.Attribute):
        return False
    if func.attr != "generate":
        return False
    # The receiver is either a bare Name (``llm``) or an Attribute
    # whose final segment is an ``llm``-flavored field.
    receiver = func.value
    # A bare local holding a resolved client counts too — H4.3's
    # _synthesize_incremental takes the coordinator as a parameter, and a
    # dispatch site must not escape this contract by not being on ``self``.
    if isinstance(receiver, ast.Name):
        return receiver.id in {"llm", "worker_llm", "coordinator_llm"}
    if isinstance(receiver, ast.Attribute) and receiver.attr in {
        "llm", "worker_llm", "coordinator_llm",
    }:
        return True
    return False


def _is_hold_check_call(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Name) and func.id in _HOLD_CHECK_FN_NAMES:
        return True
    if isinstance(func, ast.Attribute) and func.attr in _HOLD_CHECK_FN_NAMES:
        return True
    return False


def _iter_calls(tree: ast.AST) -> Iterable[ast.Call]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            yield node


def _enclosing_function(tree: ast.AST, lineno: int) -> ast.AST | None:
    """Return the innermost FunctionDef containing ``lineno``."""
    best: ast.AST | None = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.lineno <= lineno <= (node.end_lineno or node.lineno):
                # Prefer the innermost (largest start line).
                if best is None or node.lineno > best.lineno:  # type: ignore[union-attr]
                    best = node
    return best


def _enclosing_try(tree: ast.AST, lineno: int) -> ast.Try | None:
    """Return the innermost Try containing ``lineno``, or None."""
    best: ast.Try | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            if node.lineno <= lineno <= (node.end_lineno or node.lineno):
                if best is None or node.lineno > best.lineno:
                    best = node
    return best


def _try_catches_generic_exception(node: ast.Try) -> bool:
    for h in node.handlers:
        if h.type is None:
            return True
        if isinstance(h.type, ast.Name) and h.type.id in {"Exception", "BaseException"}:
            return True
    return False


def _try_has_hold_pause_reraise(node: ast.Try) -> bool:
    """True if a handler catches HoldPausedError and re-raises it."""
    for h in node.handlers:
        t = h.type
        is_hold = (
            (isinstance(t, ast.Name) and t.id == "HoldPausedError")
            or (isinstance(t, ast.Attribute) and t.attr == "HoldPausedError")
        )
        if not is_hold:
            continue
        for stmt in h.body:
            if isinstance(stmt, ast.Raise) and stmt.exc is None:
                return True
        # Some carve-outs may re-raise via ``raise hpe`` — accept that too.
        for stmt in h.body:
            if isinstance(stmt, ast.Raise):
                return True
    return False


def _hold_check_reaches_call(func: ast.AST, call: ast.Call) -> bool:
    """True if a hold-check call appears in ``func`` strictly before
    the line of ``call`` AND in the same control-flow lineage (i.e.,
    same function body or any ancestor block reaching the call).

    Simplified: any hold-check whose line is below the function's
    start and above ``call.lineno`` counts.  Closures inside the
    function are not crawled — that's fine here because the hold
    check sits at the same nesting level as the generate call in
    the existing EpistemicEnricher pattern.
    """
    target_line = call.lineno
    for inner in ast.walk(func):
        if isinstance(inner, ast.Call) and _is_hold_check_call(inner):
            if inner.lineno < target_line:
                return True
    return False


# ── Catalog of every LLM-direct site (file, lineno) ────────────


F2_SITES: list[tuple[object, int]] = [
    # Line numbers re-anchored 2026-06-10 after Phase 144 Leiden→Louvain
    # swap (cluster.py docstring + log-message polish shifted these by +1).
    # Earlier anchor 2026-06-01 after Phase 141 (compute_swarm_wall_budget,
    # IntegrityGuard) and the Lane-A atlas-swarm self._save(root_doc) fix.
    # cluster.py — ClusterSynthesizer.  Five direct dispatch sites.
    # Re-anchored 2026-08-24: the committed T-S2.5 shared build-time edge
    # loader (load_all_build_edges delegation) shifted these by -1 from the
    # Phase-144 anchors; the pins had drifted and the contract guard was
    # silently broken.
    # Re-anchored 2026-12-04: Phase 153 passes the client's endpoint_id to
    # full_budget_for_swarm in _run_swarm (one added line), shifting the
    # last site by +1.
    # Re-anchored Phase 155B, 155C & 155E after prompt budget / caching / ultra-long-context edits.
    # Re-anchored Phase 155I: synthesize_cluster_with_angle sends its reduced-context
    # request for an answer with no JSON object (four added lines), shifting the last
    # three sites by +4.
    (cluster_mod, 1412),
    (cluster_mod, 1591),
    (cluster_mod, 1639),
    (cluster_mod, 1682),
    (cluster_mod, 2187),
    # atlas/generator.py — CodebaseAtlas.  Four direct/cached dispatch sites.
    (atlas_generator_mod, 494),
    (atlas_generator_mod, 1069),
    (atlas_generator_mod, 1165),
    (atlas_generator_mod, 1277),
    # group_reasoning.py — GroupReasoningEngine.  Two direct dispatch sites.
    # Re-anchored Phase 155O: both per-group requests (plain and angled) are sent
    # by _ask_group, so the two sites at 562 and 1045 are one, and the pins had
    # not been moved when a7607336 merged them.  The try that catches Exception
    # around that request is in _ask_group's caller, _call_group_llm, where
    # check (b) below cannot see it:
    # tests/test_p155o_group_reasoning_max_chars.py covers that a hold gets out.
    (group_reasoning_mod, 632),
    (group_reasoning_mod, 1110),
    # concept_seeder.py — module-level workers + packed batch + free helper.
    (concept_seeder_mod, 402),
    (concept_seeder_mod, 956),
    (concept_seeder_mod, 1568),
    (concept_seeder_mod, 1853),
]


def _id(item: tuple[object, int]) -> str:
    mod, lineno = item
    return f"{mod.__name__}:{lineno}"


@pytest.mark.parametrize("site", F2_SITES, ids=_id)
def test_llm_generate_site_is_hold_guarded(site):
    """Each catalogued ``llm.generate`` site must (a) be preceded by a
    hold check in its enclosing function and (b) if wrapped in a try
    catching Exception, re-raise HoldPausedError.

    NOTE: line numbers are pinned to the catalog above.  If a future
    refactor renumbers lines, update F2_SITES.  The structural
    invariant (hold check + carve-out) is what we're guarding — the
    catalog is the index.
    """
    mod, lineno = site
    src = Path(mod.__file__).read_text()
    tree = ast.parse(src)

    # Find the llm.generate call AT (or nearest after) the catalogued line.
    target: ast.Call | None = None
    for c in _iter_calls(tree):
        if not _is_llm_generate_call(c):
            continue
        if c.lineno == lineno:
            target = c
            break
    assert target is not None, (
        f"{mod.__name__}:{lineno} — expected an llm.generate call at this "
        f"line; line numbers in the F2 catalog must match the source."
    )

    func = _enclosing_function(tree, lineno)
    assert func is not None, (
        f"{mod.__name__}:{lineno} — could not find enclosing function"
    )

    # (a) hold check reaches the call within the function's scope.
    assert _hold_check_reaches_call(func, target), (
        f"{mod.__name__}:{lineno} — no hold-check call "
        f"(hold_paused_for_llm / _hold_paused) found before this "
        f"llm.generate inside function {getattr(func, 'name', '<?>')}.  "
        f"Add `if hold_paused_for_llm(...): raise_hold_paused_for_llm(...)` "
        f"or equivalent immediately before the dispatch."
    )

    # (b) carve-out: if a try with `except Exception` wraps this call,
    # there must also be `except HoldPausedError: raise` so the pause
    # isn't downgraded.
    try_node = _enclosing_try(tree, lineno)
    if try_node is None:
        return
    if not _try_catches_generic_exception(try_node):
        return
    assert _try_has_hold_pause_reraise(try_node), (
        f"{mod.__name__}:{lineno} — surrounding try (line {try_node.lineno}) "
        f"catches Exception generically.  Add `except HoldPausedError: raise` "
        f"before the existing except so HoldPausedError survives."
    )
