"""
Batched prompt templates for BYOK multi-item LLM calls.

Each function takes a list of per-item data dicts and returns a single
prompt string + system message that asks the model to produce a JSON array
of results — one per input item, in order.

These are the batched counterparts of the individual prompts in:
- augmenter.py (SYMBOL_SUMMARY_PROMPT, FILE_ROLE_PROMPT, DOC_ROLE_PROMPT)
- inferred_edges.py (INFERRED_EDGES_PROMPT)
- epistemic_enrichment.py (EPISTEMIC_CODE_PROMPT, EPISTEMIC_DOC_PROMPT)
- cluster.py (MODULE_SYNTHESIS_PROMPT)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


# ── Catalogue: Symbols ────────────────────────────────────────────

BATCHED_SYMBOL_SYSTEM = """You are a code analyst. You produce concise, accurate summaries of code symbols.
You MUST respond with a JSON object containing a "results" array. Each element corresponds to one input symbol, in order.
No markdown, no explanation outside the JSON."""

def build_batched_symbol_prompt(
    items: List[Dict[str, Any]],
    *,
    shared_prefix: str = "",
) -> str:
    """Build a batched prompt for multiple symbol summaries.

    Each item dict should contain: name, symbol_type, file_path, start_line,
    end_line, source_code, imports, role_hint.
    """
    parts: List[str] = []
    if shared_prefix:
        parts.append(shared_prefix.rstrip() + "\n")
    parts.append(
        f"Analyze each of the following {len(items)} code symbols. "
        f"For EACH symbol, produce one JSON object with: summary, role, confidence.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    )

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== SYMBOL {i}: {item.get('name', '?')} ===")
        parts.append(f"Type: {item.get('symbol_type', '?')}")
        parts.append(f"File: {item.get('file_path', '?')}")
        parts.append(f"Lines: {item.get('start_line', '?')}-{item.get('end_line', '?')}")
        parts.append(f"Imports: {item.get('imports', '')}")
        parts.append(f"Source:\n```\n{item.get('source_code', '')}\n```")

    parts.append(
        '\nFor each symbol, respond with: '
        '{"id": <symbol_number>, "name": "<symbol_name>", '
        '"summary": "1-2 sentence description", '
        '"role": "<one of: entry_point, handler, utility, model, config, test, internal, script, api, core, ui>", '
        '"confidence": 0.85}'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Catalogue: Files ──────────────────────────────────────────────

BATCHED_FILE_SYSTEM = """You are a code analyst. You classify files by their role in a codebase.
You MUST respond with a JSON object containing a "results" array. Each element corresponds to one input file, in order.
No markdown, no explanation outside the JSON."""

def build_batched_file_prompt(
    items: List[Dict[str, Any]],
    *,
    shared_prefix: str = "",
) -> str:
    """Build a batched prompt for multiple file role classifications.

    Each item dict should contain: file_path, symbol_names, imports,
    content_label, head.
    """
    parts: List[str] = []
    if shared_prefix:
        parts.append(shared_prefix.rstrip() + "\n")
    parts.append(
        f"Classify each of the following {len(items)} files. "
        f"For EACH file, produce one JSON object with: summary, role, confidence, key_exports, related_files.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    )

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== FILE {i}: {item.get('file_path', '?')} ===")
        parts.append(f"Symbols defined: {item.get('symbol_names', '')}")
        parts.append(f"Imports: {item.get('imports', '')}")
        label = item.get('content_label', 'First 30 lines')
        parts.append(f"{label}:\n```\n{item.get('head', '')}\n```")
        tail = item.get('tail_section', '')
        if tail:
            parts.append(tail)

    parts.append(
        '\nFor each file, write a SPECIFIC summary (not generic). '
        'Bad: "Python source file." Good: "Pipeline orchestrator — coordinates 11-stage indexing and manages LLM lifecycle."\n'
        'Respond with: '
        '{"id": <file_number>, "file": "<file_path>", '
        '"summary": "1 sentence file purpose", '
        '"role": "<one of: api, core, model, utility, config, test, script, ui, documentation>", '
        '"confidence": 0.85, '
        '"key_exports": ["symbol1"], '
        '"related_files": ["path/to/related.py"]}'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Catalogue: Docs ───────────────────────────────────────────────

BATCHED_DOC_SYSTEM = """You are a documentation analyst. You classify documentation files by their type, status, and relationship to the codebase.
You MUST respond with a JSON object containing a "results" array. Each element corresponds to one input document, in order.
No markdown, no explanation outside the JSON."""

def build_batched_doc_prompt(
    items: List[Dict[str, Any]],
    *,
    shared_prefix: str = "",
) -> str:
    """Build a batched prompt for multiple doc role classifications.

    Each item dict should contain: file_path, section_names, file_refs,
    link_targets, content_label, content.
    """
    parts: List[str] = []
    if shared_prefix:
        parts.append(shared_prefix.rstrip() + "\n")
    parts.append(
        f"Analyze each of the following {len(items)} documentation files. "
        f"For EACH file, produce one JSON object.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    )

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== DOC {i}: {item.get('file_path', '?')} ===")
        parts.append(f"Sections: {item.get('section_names', '')}")
        parts.append(f"File references: {item.get('file_refs', '')}")
        parts.append(f"Link targets: {item.get('link_targets', '')}")
        label = item.get('content_label', 'Content')
        parts.append(f"{label}:\n```\n{item.get('content', '')}\n```")

    parts.append(
        '\nFor each doc, respond with: '
        '{"id": <doc_number>, "file": "<file_path>", '
        '"summary": "1-2 sentence doc purpose", '
        '"role": "documentation", "confidence": 0.85, '
        '"doc_type": "<research|design_spec|plan|guide|reference|changelog|readme|todo|status|analysis|overview>", '
        '"doc_status": "<active|completed|shelved|superseded|draft|stale>", '
        '"related_files": ["src/path.py"]}'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Catalogue: Reference docs (prose_docs profile, T-S2.1) ────────

BATCHED_REFDOC_SYSTEM = """You are a reference-documentation analyst. You classify reference docs
(man pages, handbook chapters, guides, formula pages, FAQs) by the kind of
reference they are and the questions they answer. You MUST respond with a JSON
object containing a "results" array. Each element corresponds to one input
document, in order. No markdown, no explanation outside the JSON."""


def build_batched_refdoc_prompt(
    items: List[Dict[str, Any]],
    *,
    shared_prefix: str = "",
) -> str:
    """Build a batched prompt for reference-doc classification (prose_docs).

    Mirrors build_batched_doc_prompt but uses the reference-doc taxonomy
    (man_page, handbook_chapter, guide, formula, faq, reference), drops
    doc_status, and asks for SEE ALSO / cross-reference targets as
    related_files. Items carry: file_path, section_names, cross_refs,
    content_label, content.
    """
    parts: List[str] = []
    if shared_prefix:
        parts.append(shared_prefix.rstrip() + "\n")
    parts.append(
        f"Analyze each of the following {len(items)} reference documents. "
        f"For EACH document, produce one JSON object.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    )

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== REFDOC {i}: {item.get('file_path', '?')} ===")
        parts.append(f"Sections: {item.get('section_names', '')}")
        parts.append(f"SEE ALSO / cross-refs: {item.get('cross_refs', '')}")
        label = item.get("content_label", "Content excerpt")
        parts.append(f"{label}:\n```\n{item.get('content', '')}\n```")

    parts.append(
        '\nFor each reference doc, respond with: '
        '{"id": <doc_number>, "file": "<file_path>", '
        '"summary": "1-2 sentence description of what this reference covers and which questions it answers", '
        '"role": "documentation", "confidence": 0.85, '
        '"doc_type": "<man_page|handbook_chapter|guide|formula|faq|reference>", '
        '"related_files": ["see_also_target.1", "target.5"]}'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Catalogue: System config (system_config profile, T-S2.1) ──────

BATCHED_CONFIG_SYSTEM = """You are a system-configuration analyst. You classify config files by what they
control and the service/daemon they configure, noting risk and blast radius. You
MUST respond with a JSON object containing a "results" array. Each element
corresponds to one input file, in order. No markdown, no explanation outside
the JSON."""


def build_batched_config_prompt(
    items: List[Dict[str, Any]],
    *,
    shared_prefix: str = "",
) -> str:
    """Build a batched prompt for system-config classification.

    Items carry: file_path, section_names, content_label, content.
    """
    parts: List[str] = []
    if shared_prefix:
        parts.append(shared_prefix.rstrip() + "\n")
    parts.append(
        f"Analyze each of the following {len(items)} system configuration files. "
        f"For EACH file, produce one JSON object.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    )

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== CONFIG {i}: {item.get('file_path', '?')} ===")
        parts.append(f"Sections / directive blocks: {item.get('section_names', '')}")
        label = item.get("content_label", "First 120 lines")
        parts.append(f"{label}:\n```\n{item.get('content', '')}\n```")

    parts.append(
        '\nFor each config file, respond with: '
        '{"id": <file_number>, "file": "<file_path>", '
        '"summary": "Configures <service>: what this file controls, the main directives it sets, '
        'and a one-clause risk/sensitivity note (auth, mounts, network, secrets).", '
        '"role": "config", "confidence": 0.85, '
        '"related_files": ["sibling/config/path"]}'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Catalogue: Narrative (Unstructured) ───────────────────────────

BATCHED_NARRATIVE_SYSTEM = """You are a document summarizer. You produce brief, accurate summaries of documents.
You MUST respond with a JSON object containing a "results" array. Each element corresponds to one input document, in order.
No markdown, no explanation outside the JSON."""

def build_batched_narrative_prompt(
    items: List[Dict[str, Any]],
    *,
    shared_prefix: str = "",
    max_head_chars: Optional[int] = 2000,
) -> str:
    """Build a batched prompt for unstructured narrative documents.

    Uses a simpler prompt than build_batched_doc_prompt to avoid parse
    failures on marketing copy, changelogs, and simple READMEs.

    Each item dict should contain: file_path, content_label, head.
    """
    parts: List[str] = []
    if shared_prefix:
        parts.append(shared_prefix.rstrip() + "\n")
    parts.append(
        f"Summarize each of the following {len(items)} documents briefly. "
        f"For EACH document, produce one JSON object with: summary, role, confidence.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    )

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== DOC {i}: {item.get('file_path', '?')} ===")
        label = item.get('content_label', 'Content')
        raw_head = item.get('head', '') or ''
        head = raw_head[:max_head_chars] if max_head_chars is not None else raw_head
        parts.append(f"{label}:\n{head}")

    parts.append(
        '\nFor each document, respond with: '
        '{"id": <doc_number>, "file": "<file_path>", '
        '"summary": "1-2 sentence description", '
        '"role": "documentation", '
        '"confidence": 0.7, '
        '"doc_type": "<overview|changelog|readme|plan|other>", '
        '"doc_status": "<active|completed|draft|stale>"}'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Inferred Edges ────────────────────────────────────────────────

BATCHED_INFERRED_EDGES_SYSTEM = """You are a code analyst specializing in cross-file dependency detection.
You MUST respond with a JSON object containing a "results" array. Each element corresponds to one input file, in order.
No markdown, no explanation outside the JSON.

EVIDENCE DISCIPLINE:
- The `evidence` field MUST be a verbatim quoted substring of the source code shown for that file.
  Format: `"evidence": "<exact substring from the Source block>"`. Do not paraphrase or restate.
- If you cannot quote a verbatim substring that demonstrates the edge, OMIT the edge.
- Hedging language in evidence is forbidden: "likely", "would", "designed for",
  "though source is not shown", "probably", "may use", "could", "implies".
  Hedging means you are inferring rather than observing — omit the edge instead.

BUILD-MANIFEST EXCEPTION:
- Build manifests (Package.swift, package.json, pyproject.toml, Cargo.toml, requirements.txt,
  build.gradle, pom.xml, setup.py, BUILD, etc.) declare what frameworks/dependencies a TARGET
  links — they do NOT "configure" individual source files.
- Do NOT emit `configures` edges from a build manifest to a source file. The transitive
  relationship "manifest declares framework F → source file imports F" is not a graph edge.
- You MAY emit edges between build manifests and other build scripts/CI configs."""

def build_batched_inferred_edges_prompt(
    items: List[Dict[str, Any]],
    known_files: str,
) -> str:
    """Build a cache-first batched prompt for inferred edge detection on multiple files.

    Static ``known_files`` precedes per-batch ``len(items)`` so provider KV-prefix
    caches remain hot across full and trailing batches.
    """
    parts = [
        f"Known files in the codebase:\n{known_files}\n\n"
        f"For each of the following {len(items)} source files, identify relationships "
        f"to OTHER files that static import analysis would miss.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    ]

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== FILE {i}: {item.get('file_path', '?')} ===")
        parts.append(f"Language: {item.get('language', '?')}")
        parts.append(f"Existing edges: {item.get('existing_edges', '(none)')}")
        parts.append(f"Source:\n```\n{item.get('source_code', '')}\n```")

    parts.append(
        '\nFor each file, respond with: '
        '{"id": <file_number>, "file": "<file_path>", '
        '"edges": [{"target_file": "path/to/target.py", "kind": "calls|implements|configures|listens_to|dispatches", '
        '"evidence": "reason", "confidence": 0.8}]}'
        '\nRules: ONLY emit edges to files in the known_files list. Max 10 edges per file. '
        'Return empty edges array if none found.'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Epistemic: Code ───────────────────────────────────────────────

# Relation labels a code file's cross reference may carry, shared by the
# single-file prompt (epistemic_enrichment.EPISTEMIC_CODE_PROMPT) and the
# batched one below. Each label reads from the file being analysed to the
# target, so a test and the module it covers take opposite labels. The
# catch-all comes last. The answer schema leaves the label a free string, so
# a label outside this list is stored as written.
CODE_RELATIONSHIP_LABELS: tuple[str, ...] = (
    "imports",
    "tests",
    "tested_by",
    "documented_by",
    "configured_by",
    "built_by",
    "references",
)
CODE_RELATIONSHIP_CHOICES = "|".join(CODE_RELATIONSHIP_LABELS)
CODE_RELATIONSHIP_GUIDANCE = (
    "relationship reads from this file to the target. "
    "imports: this file imports the target. "
    "tests: this file is a test of the target. "
    "tested_by: the target is a test of this file. "
    "documented_by, configured_by, built_by: the target documents, configures or builds this file. "
    "references: any other link."
)

BATCHED_EPISTEMIC_CODE_SYSTEM = """You are a senior software architect performing deep epistemic analysis of source code files.
You produce structured, accurate analysis grounded in the actual source code shown in each item.
You MUST respond with a JSON object containing a "results" array. Each element corresponds to one input file, in order.
No markdown, no explanation outside the JSON."""

def build_batched_epistemic_code_prompt(
    items: List[Dict[str, Any]],
    *,
    shared_prefix: str = "",
) -> str:
    """Build a batched prompt for epistemic code enrichment.

    Each item dict should contain: file_path, language, pass1_summary,
    pass1_role, neighbor_context, source_excerpt.
    """
    parts: List[str] = []
    if shared_prefix:
        parts.append(shared_prefix.rstrip() + "\n")
    parts.append(
        f"Perform deep epistemic analysis of each of the following {len(items)} code files. "
        f"For EACH file, produce a detailed analysis.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    )

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== CODE FILE {i}: {item.get('file_path', '?')} ===")
        parts.append(f"Language: {item.get('language', '?')}")
        parts.append(f"Pass 1 summary: {item.get('pass1_summary', '(none)')}")
        parts.append(f"Pass 1 role: {item.get('pass1_role', 'unknown')}")
        parts.append(f"Neighbor context:\n{item.get('neighbor_context', '(none)')}")
        parts.append(f"Source excerpt:\n```\n{item.get('source_excerpt', '')}\n```")

    parts.append(
        '\nFor each file, respond with: '
        '{"id": <file_number>, "file": "<file_path>", '
        '"extended_summary": "2-4 sentence detailed description", '
        '"domain_tags": ["1-4 descriptive tags (e.g. monetization, auth, ui, data-persistence)"], '
        '"architecture_layer": "<presentation|business_logic|data|infrastructure|configuration|testing|documentation|build|unknown>", '
        '"subsystem": "logical subsystem (e.g. ad-framework, user-auth, trace-engine)", '
        '"design_patterns": ["only notable patterns observed in source; empty list if none"], '
        '"cross_references": [{"target": "path", "relationship": "' + CODE_RELATIONSHIP_CHOICES + '", "context": "one short sentence"}], '
        '"tech_debt": [{"item": "concise issue", "severity": "low|medium|high", "context": "specific location"}], '
        '"staleness_risk": "low|medium|high — likelihood the file changes a lot", '
        '"epistemic_confidence": 0.85}'
    )
    parts.append(
        '\nFIELD DISCIPLINE:\n'
        '- cross_references: include concrete imports, tests, configs, or docs shown in the source excerpt or '
        'neighbor context (targets may be docs OR source files; emit [] only if no meaningful refs appear). '
        + CODE_RELATIONSHIP_GUIDANCE + '\n'
        '- tech_debt: include explicit markers AND substantive architectural concerns. '
        'Do not invent issues. Emit [] only when truly clean.'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Epistemic: Docs ───────────────────────────────────────────────

# Relation labels a documentation file's cross reference may carry, shared by
# the single-file prompt (epistemic_enrichment.EPISTEMIC_DOC_PROMPT) and the
# batched one below. They read from the document to the target. The code-side
# labels read backwards here: a guide is not "documented_by" the code it
# describes. built_by is kept for a document that a script generates.
DOC_RELATIONSHIP_LABELS: tuple[str, ...] = ("documents", "built_by", "references")
DOC_RELATIONSHIP_CHOICES = "|".join(DOC_RELATIONSHIP_LABELS)
DOC_RELATIONSHIP_GUIDANCE = (
    "relationship reads from this document to the target. "
    "documents: this document describes the target (code, configuration, a script or a test). "
    "built_by: the target generates this document. "
    "references: any other link, such as to another document."
)

BATCHED_EPISTEMIC_DOC_SYSTEM = """You are a senior software architect performing deep epistemic analysis of documentation files.
You produce structured, accurate analysis grounded in the actual document content shown in each item.
You MUST respond with a JSON object containing a "results" array. Each element corresponds to one input document, in order.
No markdown, no explanation outside the JSON."""

def build_batched_epistemic_doc_prompt(
    items: List[Dict[str, Any]],
    *,
    shared_prefix: str = "",
) -> str:
    """Build a batched prompt for epistemic doc enrichment.

    Each item dict should contain: file_path, section_names, pass1_summary,
    pass1_doc_type, pass1_doc_status, file_refs, link_targets,
    neighbor_context, content_excerpt.
    """
    parts: List[str] = []
    if shared_prefix:
        parts.append(shared_prefix.rstrip() + "\n")
    parts.append(
        f"Perform deep epistemic analysis of each of the following {len(items)} documentation files. "
        f"For EACH file, produce a detailed analysis.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    )

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== DOC FILE {i}: {item.get('file_path', '?')} ===")
        parts.append(f"Sections: {item.get('section_names', '(none)')}")
        parts.append(f"Pass 1 summary: {item.get('pass1_summary', '(none)')}")
        parts.append(f"Pass 1 doc_type: {item.get('pass1_doc_type', 'unknown')}")
        parts.append(f"Pass 1 doc_status: {item.get('pass1_doc_status', 'unknown')}")
        parts.append(f"File references: {item.get('file_refs', '(none)')}")
        parts.append(f"Link targets: {item.get('link_targets', '(none)')}")
        parts.append(f"Neighbor context:\n{item.get('neighbor_context', '(none)')}")
        parts.append(f"Content excerpt:\n```\n{item.get('content_excerpt', '')}\n```")

    parts.append(
        '\nFor each doc, respond with: '
        '{"id": <doc_number>, "file": "<file_path>", '
        '"extended_summary": "2-4 sentence description", '
        '"domain_tags": ["1-4 descriptive tags"], '
        '"architecture_layer": "documentation", '
        '"subsystem": "logical subsystem this doc covers", '
        '"doc_type": "<research|design_spec|plan|guide|reference|changelog|readme|todo|status|analysis|overview>", '
        '"doc_status": "<active|completed|shelved|superseded|draft|stale>", '
        '"decision_chains": [{"decision": "one line", "rationale": "2-3 sentences anchored in doc", "tradeoffs": "acknowledged cost"}], '
        '"cross_references": [{"target": "path", "relationship": "' + DOC_RELATIONSHIP_CHOICES + '", "context": "one short sentence"}], '
        '"tech_debt": [{"item": "concise issue", "severity": "low|medium|high", "context": "specific text location"}], '
        '"staleness_risk": "low|medium|high", '
        '"epistemic_confidence": 0.85}'
    )
    parts.append(
        '\nFIELD DISCIPLINE:\n'
        '- doc_status reconciliation: PRESERVE Pass 1 doc_status unless the content excerpt explicitly contradicts '
        'it (e.g., Pass 1 said "active" but the doc is empty / a stub / marked deprecated). '
        'If you change it, explain why in extended_summary.\n'
        '- decision_chains: each entry anchored in the doc body. Do not invent decisions; emit [] when none observed.\n'
        '- cross_references: emit concrete cross-references to code files, configs, or sibling docs named in the '
        'document, file references, link targets, or neighbor context. Emit [] only when the document references '
        'no other repository files. ' + DOC_RELATIONSHIP_GUIDANCE + '\n'
        '- tech_debt: include explicit issues found in text (broken refs, contradictions, stale content). '
        'Do not hallucinate. Emit [] when none observed.'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── Clustering ────────────────────────────────────────────────────

BATCHED_CLUSTER_SYSTEM = """You are a software architect synthesizing module-level summaries from file clusters.
You MUST respond with a JSON object containing a "results" array. Each element corresponds to one input cluster, in order.
No markdown, no explanation outside the JSON."""

def build_batched_cluster_prompt(items: List[Dict[str, Any]]) -> str:
    """Build a batched prompt for multiple cluster syntheses.

    Each item dict should contain: cluster_name, domain_tags, file_count,
    member_summaries, external_deps.
    """
    parts = [
        f"Synthesize a module-level summary for each of the following {len(items)} file clusters. "
        f"For EACH cluster, produce a synthesis.\n"
        f"Return a JSON object: {{\"results\": [{{...}}, {{...}}, ...]}}\n"
    ]

    for i, item in enumerate(items, 1):
        parts.append(f"\n=== CLUSTER {i}: {item.get('cluster_name', '?')} ===")
        parts.append(f"Domain tags: {item.get('domain_tags', '')}")
        parts.append(f"File count: {item.get('file_count', '?')}")
        parts.append(f"Member summaries:\n{item.get('member_summaries', '')}")
        parts.append(f"External dependencies:\n{item.get('external_deps', '(none)')}")

    parts.append(
        '\nNAMING RULES: Each name must be specific and descriptive. '
        'Good: "LLM Concurrency Scheduler", "Trace Graph Builder". '
        'Bad: "UI Subsystem", "Config Module", "Pipeline #2". '
        'Never use generic labels, numbered clones, or single-word names.'
    )
    parts.append(
        '\nSUMMARY RULES: Lead with WHAT the subsystem does, not what files it contains. '
        'Bad: "Contains 15 TypeScript files." '
        'Good: "Renders the architecture diagram with semantic zoom and annotations."'
    )
    parts.append(
        '\nFor each cluster, respond with: '
        '{"id": <cluster_number>, "name": "Descriptive Module Name", '
        '"summary": "2-4 sentence module purpose", '
        '"architecture_layers": ["business_logic"], '
        '"component_status": "complete|partial|stubbed|deprecated", '
        '"data_flow": "optional description of data flow", '
        '"dependencies": ["other-subsystem"], '
        '"tech_debt_summary": "optional summary or null"}'
    )
    parts.append('\nJSON response:')
    return "\n".join(parts)


# ── JSON Schema Definitions ──────────────────────────────────────
# For providers that support structured output (OpenAI json_schema,
# Anthropic output_config, Google response_schema).

# Every field the two batched epistemic prompts ask for is required in the answer
# schema. While only six were, an answer could leave the others out of every entry, and
# two answers of the frozen SubQ run did (2026-12-16): the one for 32 code files has
# neither design_patterns nor cross_references, the one for 17 documents has no
# decision_chains, cross_references or doc_status. A replay of the document request
# carries them on all 17 rows. docs/Phase155_UltraLongContextScaling/14 has the counts.
EPISTEMIC_CODE_REQUIRED_FIELDS: tuple[str, ...] = (
    "id",
    "file",
    "extended_summary",
    "domain_tags",
    "architecture_layer",
    "subsystem",
    "design_patterns",
    "cross_references",
    "tech_debt",
    "staleness_risk",
    "epistemic_confidence",
)
EPISTEMIC_DOC_REQUIRED_FIELDS: tuple[str, ...] = (
    "id",
    "file",
    "extended_summary",
    "domain_tags",
    "architecture_layer",
    "subsystem",
    "doc_type",
    "doc_status",
    "decision_chains",
    "cross_references",
    "tech_debt",
    "staleness_risk",
    "epistemic_confidence",
)


def get_structured_schema(stage: str) -> Dict[str, Any]:
    """Return a JSON schema for structured output for a given stage.

    These schemas are used with providers that support guaranteed-valid
    JSON output (OpenAI strict mode, Anthropic structured outputs, etc.).
    """
    schemas = {
        "catalogue_symbol": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "id": {"type": "integer"},
                            "name": {"type": "string"},
                            "summary": {"type": "string"},
                            "role": {"type": "string"},
                            "confidence": {"type": "number"},
                        },
                        "required": ["id", "name", "summary", "role", "confidence"],
                    },
                },
            },
            "required": ["results"],
        },
        "catalogue_file": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "file": {"type": "string"},
                            "summary": {"type": "string"},
                            "role": {"type": "string"},
                            "confidence": {"type": "number"},
                            "key_exports": {"type": "array", "items": {"type": "string"}},
                            "related_files": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["id", "file", "summary", "role", "confidence"],
                    },
                },
            },
            "required": ["results"],
        },
        "inferred_edges": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "id": {"type": "integer"},
                            "file": {"type": "string"},
                            "edges": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "additionalProperties": False,
                                    "properties": {
                                        "target_file": {"type": "string"},
                                        "kind": {"type": "string"},
                                        "evidence": {"type": "string"},
                                        "confidence": {"type": "number"},
                                    },
                                    # evidence is REQUIRED — the EVIDENCE DISCIPLINE
                                    # block in BATCHED_INFERRED_EDGES_SYSTEM requires
                                    # a verbatim source-quote per edge. Edges without
                                    # quotable evidence should be omitted entirely.
                                    "required": ["target_file", "kind", "evidence", "confidence"],
                                },
                            },
                        },
                        "required": ["id", "file", "edges"],
                    },
                },
            },
            "required": ["results"],
        },
        "epistemic_code": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "file": {"type": "string"},
                            "extended_summary": {"type": "string"},
                            "domain_tags": {"type": "array", "items": {"type": "string"}},
                            "architecture_layer": {"type": "string"},
                            "subsystem": {"type": "string"},
                            "design_patterns": {"type": "array", "items": {"type": "string"}},
                            # cross_references and tech_debt are arrays of structured
                            # objects (Phase 140 B-side iteration #2 codified the
                            # emergent shape — model was already emitting objects
                            # despite the prior bare-string schema).
                            "cross_references": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "target": {"type": "string"},
                                        "relationship": {"type": "string"},
                                        "context": {"type": "string"},
                                    },
                                    "required": ["target"],
                                },
                            },
                            "tech_debt": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "item": {"type": "string"},
                                        "severity": {"type": "string"},
                                        "context": {"type": "string"},
                                    },
                                    "required": ["item"],
                                },
                            },
                            "staleness_risk": {"type": "string"},
                            "epistemic_confidence": {"type": "number"},
                        },
                        "required": list(EPISTEMIC_CODE_REQUIRED_FIELDS),
                    },
                },
            },
            "required": ["results"],
        },
        "catalogue_doc": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "summary": {"type": "string"},
                            "doc_type": {"type": "string"},
                            "doc_status": {"type": "string"},
                            "topics": {"type": "array", "items": {"type": "string"}},
                            "confidence": {"type": "number"},
                        },
                        "required": ["id", "summary", "doc_type", "doc_status", "confidence"],
                    },
                },
            },
            "required": ["results"],
        },
        "epistemic_doc": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "file": {"type": "string"},
                            "extended_summary": {"type": "string"},
                            "domain_tags": {"type": "array", "items": {"type": "string"}},
                            "architecture_layer": {"type": "string"},
                            "subsystem": {"type": "string"},
                            "doc_type": {"type": "string"},
                            "doc_status": {"type": "string"},
                            # decision_chains / cross_references / tech_debt are
                            # arrays of structured objects (Phase 140 B-side codified
                            # the emergent shape — README.md captured output already
                            # emits decision_chains with {decision, rationale,
                            # tradeoffs} despite the prior bare-string schema).
                            "decision_chains": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "decision": {"type": "string"},
                                        "rationale": {"type": "string"},
                                        "tradeoffs": {"type": "string"},
                                    },
                                    "required": ["decision"],
                                },
                            },
                            "cross_references": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "target": {"type": "string"},
                                        "relationship": {"type": "string"},
                                        "context": {"type": "string"},
                                    },
                                    "required": ["target"],
                                },
                            },
                            "tech_debt": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "item": {"type": "string"},
                                        "severity": {"type": "string"},
                                        "context": {"type": "string"},
                                    },
                                    "required": ["item"],
                                },
                            },
                            "staleness_risk": {"type": "string"},
                            "epistemic_confidence": {"type": "number"},
                        },
                        "required": list(EPISTEMIC_DOC_REQUIRED_FIELDS),
                    },
                },
            },
            "required": ["results"],
        },
        "clustering": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "name": {"type": "string"},
                            "summary": {"type": "string"},
                            "architecture_layers": {"type": "array", "items": {"type": "string"}},
                            "component_status": {"type": "string"},
                            "data_flow": {"type": ["string", "null"]},
                            "dependencies": {"type": "array", "items": {"type": "string"}},
                            "tech_debt_summary": {"type": ["string", "null"]},
                        },
                        "required": ["id", "name", "summary"],
                    },
                },
            },
            "required": ["results"],
        },
        "catalogue_narrative": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "file": {"type": "string"},
                            "summary": {"type": "string"},
                            "role": {"type": "string"},
                            "confidence": {"type": "number"},
                            "doc_type": {"type": "string"},
                            "doc_status": {"type": "string"},
                        },
                        "required": ["id", "file", "summary", "role", "confidence"],
                    },
                },
            },
            "required": ["results"],
        },
    }
    return schemas.get(stage, {})
