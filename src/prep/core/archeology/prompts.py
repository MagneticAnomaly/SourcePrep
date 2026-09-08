"""Frontier prompts for the archeology passes (Plan 2026-09-08, task F4).

Three prompts, one per pass (addendum G5):

* worker      — one cluster, full source in context, returns the module-
                synthesis keys (``cluster.py`` MODULE_SYNTHESIS_PROMPT) plus
                the archeology keys (addendum F2).
* coordinator — all L1 dossiers, boundary edges, and the verifier's absent
                claims; returns cross-cluster protocols, adjudications, naming,
                glossary, unknowns, and the L0 executive.
* redteam     — one bounded round of questions the dossiers cannot answer.

Rules baked into every prompt: JSON only; every claim carries evidence as
``{"file", "line"}`` using only paths present in the bundle; when the source
does not settle a question, write an unknown rather than a guess.
Source bundles are line-numbered so evidence lines are exact.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List

REQUIRED_WORKER_KEYS: frozenset = frozenset({
    # module-synthesis contract, unchanged
    "name", "summary", "component_status", "data_flow", "dependencies",
    "tech_debt_summary",
    # archeology contract
    "state_machine", "protocols", "workarounds", "invariants", "scenarios",
    "contradictions", "unknowns", "glossary", "claims", "narrative",
})

REQUIRED_COORDINATOR_KEYS: frozenset = frozenset({
    "protocols", "adjudications", "naming", "glossary", "unknowns", "executive",
})

MAX_REDTEAM_QUESTIONS = 12
MAX_EXECUTIVE_CHARS = 1_200


def source_bundle(files: Dict[str, str]) -> str:
    """Render ``{path: text}`` as line-numbered blocks, sorted by path."""
    parts: List[str] = []
    for path in sorted(files):
        lines = files[path].splitlines()
        body = "\n".join(f"{i + 1:5d}| {ln}" for i, ln in enumerate(lines))
        parts.append(f"=== {path} ({len(lines)} lines) ===\n{body}")
    return "\n\n".join(parts)


def edge_summary(edges: Iterable[Dict[str, Any]], limit: int = 200) -> str:
    """One line per edge: ``kind  source -> target``."""
    out: List[str] = []
    for e in edges:
        out.append(f"{e.get('kind', '?'):<10} {e.get('source', '?')} -> {e.get('target', '?')}")
        if len(out) >= limit:
            out.append(f"... ({limit} shown)")
            break
    return "\n".join(out) if out else "(no edges)"


WORKER_SYSTEM = """You are an expert reverse engineer producing a verified mental model of one subsystem of an unfamiliar codebase.
You have the subsystem's complete source and the interface surface of its neighbours.
You MUST respond with valid JSON only, no prose outside the JSON.
Every factual claim carries evidence as {"file": "<path from the bundle>", "line": <number>}. Never cite a path that is not in the bundle.
When the source does not settle a question, add an entry to "unknowns" instead of guessing."""

WORKER_PROMPT = """Subsystem: {cluster_name}  (cluster_id: {cluster_id}, {file_count} files)

## Graph edges inside and across this subsystem
{edge_summary}

## Interface surface of neighbouring subsystems (signatures and exported types only)
{boundary_surface}

## Complete source of this subsystem (line-numbered)
{source_bundle}

## Task
Read everything, then produce ONE JSON object with exactly these keys:
{{
  "name": "human-readable subsystem name",
  "summary": "2-4 sentences: what it does, its role, its current state",
  "component_status": "complete|partial|stubbed|deprecated",
  "data_flow": "how data moves through this subsystem, step by step",
  "dependencies": ["other subsystem names it depends on"],
  "tech_debt_summary": "brief summary or null",
  "state_machine": [
    {{"state": "...", "event": "...", "guard": "condition or 'true'", "action": "...", "next_state": "...",
      "evidence": [{{"file": "...", "line": 0}}]}}
  ],
  "protocols": [
    {{"protocol_id": "p-<short>", "name": "...", "kind": "rpc|event|wire|ipc",
      "ingress_cluster": "{cluster_id}", "egress_cluster": "<neighbour cluster_id or 'external'>",
      "message_schema": {{"fields": {{}}}}, "evidence": [{{"file": "...", "line": 0}}]}}
  ],
  "workarounds": [{{"where": "file:line", "what": "...", "why": "the bug or constraint it compensates for", "evidence": [...]}}],
  "invariants": [{{"statement": "locking, ownership, lifecycle order, or error-handling rule", "holds_over": ["paths"], "evidence": [...]}}],
  "scenarios": [{{"entry_point": "path or symbol", "title": "what happens when ...", "steps": [{{"file": "...", "line": 0, "description": "..."}}]}}],
  "contradictions": [{{"kind": "doc_vs_code|comment_vs_behaviour|cross_module", "statement": "...", "a": {{"file": "...", "line": 0}}, "b": {{"file": "...", "line": 0}}}}],
  "unknowns": [{{"question": "...", "why_unanswerable": "..."}}],
  "glossary": {{"term the code uses": "what it actually means"}},
  "claims": [
    {{"claim_id": "{cluster_id}-c<N>", "cluster_id": "{cluster_id}", "kind": "calls|imports",
      "statement": "...", "source": "<file path>", "target": "<file path>", "evidence": [{{"file": "...", "line": 0}}]}}
  ],
  "narrative": "long-form explanation for a new maintainer; may be several thousand words"
}}

Rules:
- "claims" must list every cross-file call or import you rely on in the narrative, one per pair, with file paths exactly as they appear in the bundle. They will be checked against the real graph.
- Prefer many small, cited claims over one uncited paragraph.
- Empty lists are fine. Never omit a key."""

COORDINATOR_SYSTEM = """You are the lead architect reconciling subsystem dossiers written by other analysts into one coherent model of a codebase.
You MUST respond with valid JSON only.
You are given the physical cross-subsystem edges and a list of analyst claims the graph could not confirm. Adjudicate each: withdraw, keep with a reason, or reword.
Do not invent paths. Unresolved questions go to "unknowns"."""

COORDINATOR_PROMPT = """## Subsystem dossiers (L1, one per cluster)
{dossiers_json}

## Physical edges that cross subsystem boundaries
{boundary_edges}

## Claims the graph could NOT confirm (verdict absent)
{absences_json}

## Task
Produce ONE JSON object with exactly these keys:
{{
  "protocols": [
    {{"protocol_id": "x-<short>", "name": "...", "kind": "rpc|event|wire|ipc",
      "ingress_cluster": "<cluster_id>", "egress_cluster": "<cluster_id>",
      "message_schema": {{"fields": {{}}}}, "evidence": [{{"file": "...", "line": 0}}]}}
  ],
  "adjudications": [{{"claim_id": "...", "decision": "withdraw|keep|reword", "reason": "...", "reworded": "optional new statement"}}],
  "naming": {{"<cluster_id>": "final subsystem name"}},
  "glossary": {{"term": "meaning, reconciled across subsystems"}},
  "unknowns": [{{"question": "...", "why_unanswerable": "..."}}],
  "executive": "L0 summary of the whole codebase for an agent's first read, at most {max_executive_chars} characters"
}}

Rules:
- A protocol needs at least one physical boundary edge between the two clusters; otherwise put it in "unknowns".
- Reconcile names so no two clusters share a name.
- Never omit a key."""

REDTEAM_PROMPT = """## Subsystem dossiers
{dossiers_json}

## Task
List the most important questions a maintainer would ask that these dossiers cannot answer from their own content.
For each, name the files that would have to be read to answer it.
Respond with ONE JSON object: {{"questions": [{{"cluster_id": "...", "question": "...", "files_needed": ["path", "..."]}}]}}
At most {max_questions} questions, most important first."""


def render_worker_prompt(
    *, cluster_id: str, cluster_name: str, files: Dict[str, str],
    edges: Iterable[Dict[str, Any]], boundary_surface: str,
) -> str:
    return WORKER_PROMPT.format(
        cluster_name=cluster_name, cluster_id=cluster_id, file_count=len(files),
        edge_summary=edge_summary(edges), boundary_surface=boundary_surface or "(none)",
        source_bundle=source_bundle(files),
    )


def render_coordinator_prompt(
    *, dossiers: List[Dict[str, Any]], boundary_edges: Iterable[Dict[str, Any]],
    absences: List[Dict[str, Any]],
) -> str:
    return COORDINATOR_PROMPT.format(
        dossiers_json=json.dumps(dossiers, ensure_ascii=False, indent=1),
        boundary_edges=edge_summary(boundary_edges, limit=1_000),
        absences_json=json.dumps(absences, ensure_ascii=False, indent=1),
        max_executive_chars=MAX_EXECUTIVE_CHARS,
    )


def render_redteam_prompt(*, dossiers: List[Dict[str, Any]]) -> str:
    return REDTEAM_PROMPT.format(
        dossiers_json=json.dumps(dossiers, ensure_ascii=False, indent=1),
        max_questions=MAX_REDTEAM_QUESTIONS,
    )


def missing_keys(payload: Dict[str, Any], required: frozenset) -> List[str]:
    return sorted(k for k in required if k not in payload)
