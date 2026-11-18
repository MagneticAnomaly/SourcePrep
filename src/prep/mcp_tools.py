"""
Shared tool definitions for Prep MCP servers.

Phase 50: Consolidated from 16 tools to 5 + 1 dev alias.
Descriptions use Purpose + Guidelines pattern (arXiv:2602.14878).

TOOLS       — the production tool set (listed in tools/list)
LEGACY_TOOLS — old definitions preserved for reference/testing
TOOL_ALIASES — maps old tool names to new tool handlers
"""
import os as _os

_DEV_MODE = _os.environ.get("PREP_DEV_MODE", "").lower() in ("1", "true", "yes")

# Shared project_id property — reused across all tools
_PROJECT_ID_PROP = {
    "type": "string",
    "description": "Prep project ID. Auto-detected from workspace root if omitted.",
}

# =============================================================================
# Production Tools (5 tools + optional dev alias)
# =============================================================================

_CORE_TOOLS = [
    # ── 1. prep (ambient context — the primary tool) ──────────────
    {
        "name": "prep",
        "description": (
            "Get structural codebase context -- modules, hub files, and knowledge base content. "
            "Call this FIRST at the start of every task to understand the codebase architecture "
            "before reading or editing files. Returns module summaries, the most-connected files, "
            "and any files the user has selected as focus areas. No arguments needed. "
            "Use prep_search instead when you need to find something specific."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": (
                        "(Phase 103 R4) Natural-language description of what you are about to do "
                        "(e.g. 'review the auth middleware for security issues', 'fix the react "
                        "dashboard panel'). When provided without an explicit `role`, Prep infers "
                        "the best-fitting role from the task text and returns a role-scoped atlas. "
                        "If inference confidence is low, falls back to the uniform atlas gracefully."
                    ),
                },
                "max_chars": {
                    "type": "integer",
                    "description": "(Advanced) Maximum characters in assembled context. Auto-sized for your AI tool if omitted.",
                },
                "role": {
                    "type": "string",
                    "description": (
                        "Optional role to filter context for a specific audience "
                        "(e.g. 'ceo', 'design engineer', 'security', 'intern'). "
                        "Returns a role-appropriate codebase view with matched detail level. "
                        "When both `role` and `task` are provided, `role` wins."
                    ),
                },
                "working_dir": {
                    "type": "string",
                    "description": (
                        "Directory you are currently working in (e.g. 'src/prep/services' or "
                        "an absolute path to a different repo). When set, Prep uses it for project "
                        "auto-detection in multi-project environments and includes L2 scoped "
                        "context: observations and concepts anchored to files in this directory."
                    ),
                },
                "scope": {
                    "type": "string",
                    "description": (
                        "Optional named scope to filter retrieval. Defaults to 'global' "
                        "(the project's full Knowledge Sources). Pass a scope id like "
                        "'marketing' or 'data-cleaning' to limit results to that file "
                        "subset. Unknown scopes silently fall back to global."
                    ),
                },
                "verbose": {
                    "type": "boolean",
                    "description": (
                        "(Advanced) Lift the per-tier module-list cap and emit full multi-sentence "
                        "module summaries. Default false — Prep returns a bounded, refresh-friendly "
                        "view. Set true only when you specifically need the exhaustive module catalog."
                    ),
                    "default": False,
                },
                "project_id": _PROJECT_ID_PROP,
            },
            "required": [],
        },
        "annotations": {"title": "Prep: Codebase Context", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    },
    # ── 2. prep_search (query-based retrieval) ────────────────────
    {
        "name": "prep_search",
        "description": (
            "Search for code using a natural language query or symbol name. "
            "Prep applies semantic search, structural trace expansion, and LOD compression "
            "to assemble focused context. Use 'type' to select the search mode: "
            "'context' (default) for semantic search with structural expansion, "
            "'symbol' for finding functions/classes/modules by name."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural language query or symbol name to search for.",
                },
                "type": {
                    "type": "string",
                    "description": "Search mode: 'context' (semantic search, default) or 'symbol' (find by name).",
                    "enum": ["context", "symbol"],
                    "default": "context",
                },
                "exclude_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "File paths already in your context. Prep excludes these to avoid redundancy.",
                    "default": [],
                },
                "max_chars": {
                    "type": "integer",
                    "description": "Maximum characters in assembled context. Default: 12000.",
                    "default": 12000,
                },
                "k": {
                    "type": "integer",
                    "description": "(Advanced) Number of initial chunks to retrieve. Default: 5.",
                    "default": 5,
                },
                "intent": {
                    "type": "string",
                    "description": (
                        "Override auto-detected intent. Prep classifies queries automatically "
                        "(LOCATE for 'where is X', RATIONALE for 'why X', etc.) — use this "
                        "only when auto-detection gets it wrong."
                    ),
                    "enum": ["locate", "explain", "rationale", "trace", "example", "compare", "discover"],
                },
                "kind": {
                    "type": "string",
                    "description": "(Advanced, symbol mode only) Filter by node kind.",
                    "enum": ["function", "class", "module", "method", "variable", "import"],
                },
                "role": {
                    "type": "string",
                    "description": (
                        "Optional role for trace-graph projection (centrality + layer + "
                        "domain weights). Does not filter files. Use scope= to limit "
                        "retrieval to a named file scope."
                    ),
                },
                "scope": {
                    "type": "string",
                    "description": (
                        "Optional named scope to filter retrieval. Defaults to 'global' "
                        "(the project's full Knowledge Sources). Pass a scope id like "
                        "'marketing' or 'data-cleaning' to limit results to that file "
                        "subset. Unknown scopes silently fall back to global."
                    ),
                },
                "working_dir": {
                    "type": "string",
                    "description": (
                        "Directory you are currently working in (e.g. 'src/prep/services' or "
                        "an absolute path to a different repo). When set, Prep uses it for project "
                        "auto-detection in multi-project environments and includes L2 scoped "
                        "context: observations and concepts anchored to files in this directory."
                    ),
                },
                "project_id": _PROJECT_ID_PROP,
            },
            "required": ["query"],
        },
        "annotations": {"title": "Prep: Code Search", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    },
    # ── 3. prep_impact (blast radius + graph traversal) ───────────
    {
        "name": "prep_impact",
        "description": (
            "Analyze what connects to a file or symbol -- dependencies, dependents, or both. "
            "Requires file_path or symbol. "
            "Call this BEFORE making changes to understand the blast radius. "
            "Use direction='dependents' (default) for 'what breaks if I change X?', "
            "'dependencies' for 'what does X depend on?', "
            "'all' for full neighborhood in the code graph."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "File path to analyze (e.g., 'src/auth/login.py').",
                },
                "symbol": {
                    "type": "string",
                    "description": "Symbol node ID for symbol-level analysis (from prep_search type='symbol' results).",
                },
                "direction": {
                    "type": "string",
                    "description": "Relationship direction: 'dependents' (what breaks), 'dependencies' (what it needs), 'all' (both). Default: 'dependents'.",
                    "enum": ["dependents", "dependencies", "all"],
                    "default": "dependents",
                },
                "max_hops": {
                    "type": "integer",
                    "description": "Traversal depth. 1 = direct dependents only (default — a short, actionable list). 2+ = include transitive; expand when the direct list isn't enough.",
                    "default": 1,
                },
                "edge_kinds": {
                    "type": "array",
                    "items": {"type": "string"},
                    # Keep the default list in step with DEPENDENCY_EDGE_KINDS in
                    # prep/core/trace/models.py; importing it here would pull the
                    # whole core package into MCP startup.
                    "description": (
                        "Edge kinds to follow. For direction='dependents' the default is "
                        "code dependencies: imports, calls, inherits, implements, "
                        "configures; documents that mention the file are counted on a "
                        "separate line. Add 'references' or 'links_to' to list those "
                        "documents as dependents. For 'dependencies' and 'all' the "
                        "default is imports."
                    ),
                },
                "scope": {
                    "type": "string",
                    "description": (
                        "Optional named scope to filter retrieval. Defaults to 'global' "
                        "(the project's full Knowledge Sources). Pass a scope id like "
                        "'marketing' or 'data-cleaning' to limit results to that file "
                        "subset. Unknown scopes silently fall back to global."
                    ),
                },
                "project_id": _PROJECT_ID_PROP,
            },
            "required": [],
        },
        "annotations": {"title": "Prep: Impact Analysis", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    },
    # ── 4. prep_audit (codebase health + enrichment) ────────────
    {
        "name": "prep_audit",
        "description": (
            "Codebase structural intelligence and finding enrichment. "
            "Two modes: (1) Call with no 'findings' param to get Prep's own "
            "structural insights — coupling hotspots, import cycles, hub concentration, "
            "concept violations. These are things only Prep can see. "
            "(2) Call with 'findings' param to enrich external lint/analysis results "
            "with structural context — dependent counts, hub status, related concepts, "
            "risk scores. Pipe ruff/eslint/semgrep output through here to make findings "
            "actionable. "
            "Legacy actions ('refactor', 'verify', 'report', 'advise') still work."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": (
                        "Operation mode. 'scan' (default) runs structural-only audit. "
                        "'antibodies' lists immune system defenses derived from concepts. "
                        "'refactor', 'verify', 'report', 'advise' are legacy actions."
                    ),
                    "enum": ["scan", "antibodies", "refactor", "verify", "report", "advise"],
                    "default": "scan",
                },
                "findings": {
                    "description": (
                        "External findings to enrich with Prep structural context. "
                        "Pass an array of objects [{file, message, line?, severity?, tool?}] "
                        "for simple enrichment, or a SARIF dict ({version, runs}) for "
                        "SARIF-in/SARIF-out enrichment. Omit to get Prep's own structural findings."
                    ),
                },
                "scope": {
                    "type": "string",
                    "description": "Limit structural scan to a specific file or directory path.",
                },
                "category": {
                    "type": "string",
                    "description": "(scan) Filter structural findings by type.",
                    "enum": ["coupling", "cycles", "hub_concentration", "concept_violation"],
                },
                "synthesize": {
                    "type": "boolean",
                    "description": "(legacy scan) Also generate LLM-written markdown reports. Default: false.",
                    "default": False,
                },
                "finding_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "(refactor) IDs of findings to address (e.g. ['ARCH-1', 'QUAL-3']).",
                },
                "instructions": {
                    "type": "string",
                    "description": "(refactor) Additional instructions for the refactoring approach.",
                },
                "analyzers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "(verify) Analyzer names to re-run (e.g. ['large_files', 'circular_deps']).",
                },
                "report_name": {
                    "type": "string",
                    "description": "(report) Name of the report to retrieve.",
                    "enum": ["AUDIT_SUMMARY", "ARCHITECTURE_ANALYSIS", "GAP_ANALYSIS", "COMPONENT_INVENTORY", "TECH_DEBT_REPORT"],
                },
                "max_findings": {
                    "type": "integer",
                    "description": "Maximum findings to return/enrich. Default: 200 for enrichment, 20 for structural.",
                },
                "output_format": {
                    "type": "string",
                    "description": "(enrichment) Output format. 'auto' returns same format as input. 'sarif' forces SARIF output even from simple input.",
                    "enum": ["auto", "sarif", "simple"],
                    "default": "auto",
                },
                "project_id": _PROJECT_ID_PROP,
            },
            "required": [],
        },
        "annotations": {"title": "Prep: Codebase Audit", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    },
    # ── 5. prep_observe (session memory) ──────────────────────────
    {
        "name": "prep_observe",
        "description": (
            "Save or retrieve observations about the codebase for cross-session memory. "
            "Observations persist across sessions and are flagged stale when linked files change. "
            "Use action='save' to record a decision, bug, or pattern (pass content). "
            "Use action='get' to retrieve previous observations (optional query or file_path filter)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Operation: 'save' or 'get'. Default: 'get'.",
                    "enum": ["save", "get"],
                    "default": "get",
                },
                "content": {
                    "type": "string",
                    "description": "(save) The observation text. Concise and actionable (max 2000 chars).",
                },
                "file_path": {
                    "type": "string",
                    "description": "(save) File the observation relates to. (get) Filter by file path.",
                },
                "symbol": {
                    "type": "string",
                    "description": "(save) Fully qualified symbol name. Optional.",
                },
                "category": {
                    "type": "string",
                    "description": "(save) Category. Default: 'note'.",
                    "enum": ["note", "decision", "bug", "pattern", "assumption"],
                    "default": "note",
                },
                "query": {
                    "type": "string",
                    "description": "(get) Search observations by content.",
                },
                "limit": {
                    "type": "integer",
                    "description": "(get) Maximum observations to return. Default: 10.",
                    "default": 10,
                },
                "include_stale": {
                    "type": "boolean",
                    "description": "(get) Include stale observations. Default: true.",
                    "default": True,
                },
                "as_of": {
                    "type": "number",
                    "description": (
                        "(get) Unix epoch timestamp for point-in-time queries. "
                        "Returns observations that were valid at this time. "
                        "Omit for current observations only."
                    ),
                },
                "scope": {
                    "type": "string",
                    "description": (
                        "Optional named scope to filter retrieval. Defaults to 'global' "
                        "(the project's full Knowledge Sources). Pass a scope id like "
                        "'marketing' or 'data-cleaning' to limit results to that file "
                        "subset. Unknown scopes silently fall back to global."
                    ),
                },
                "project_id": _PROJECT_ID_PROP,
            },
            "required": [],
        },
        "annotations": {"title": "Prep: Observations", "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    },
    # ── 6. prep_concepts (epistemic knowledge layer) ─────────────
    {
        "name": "prep_concepts",
        "description": (
            "Get or save high-level codebase concepts — the 'why' behind the code. "
            "Concepts capture business rationale, design decisions, domain knowledge, "
            "architectural intent, and constraints that aren't obvious from reading code. "
            "Use action='get' (default) to list or search concepts (pass query for search). "
            "Use action='save' to record a new concept (requires title + content)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": (
                        "Operation: 'get' (list/search), 'save' (create/update), "
                        "'questions' (list clarifying questions), 'answer' (answer "
                        "a question, creates a concept), 'approve' (promote seed → "
                        "active), 'archive' (archive a concept). Default: 'get'."
            ),
                    "enum": ["get", "save", "questions", "answer", "approve", "archive"],
                    "default": "get",
                },
                "query": {
                    "type": "string",
                    "description": "(get) Search concepts by title and content.",
                },
                "title": {
                    "type": "string",
                    "description": "(save) Short title for the concept.",
                },
                "content": {
                    "type": "string",
                    "description": "(save) Detailed explanation (max 4000 chars).",
                },
                "category": {
                    "type": "string",
                    "description": "Concept category.",
                    "enum": ["architecture", "domain", "product", "epistemic", "process", "brand", "security", "technical", "pattern", "constraint", "decision", "tradeoff"],
                    "default": "technical",
                },
                "assertion": {
                    "type": "string",
                    "description": "(save) A testable statement about what should be true. Used for violation detection.",
                },
                "anchors": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "(save) File paths the concept relates to. Concept is flagged stale when these change.",
                },
                "doc_links": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "File or directory path"},
                            "label": {"type": "string", "description": "Display label"},
                            "type": {"type": "string", "enum": ["source", "doc", "config", "external"]},
                        },
                        "required": ["path"],
                    },
                    "description": "(save) Linked documentation, source files, or folders.",
                },
                "supersede": {
                    "type": "string",
                    "description": "(save) ID of an existing concept that this new concept supersedes.",
                },
                "status": {
                    "type": "string",
                    "description": "(get) Filter by status.",
                    "enum": ["seed", "active", "archived", "proposed", "superseded", "deprecated", "triage_pending"],
                },
                "as_of": {
                    "type": "number",
                    "description": (
                        "(get) Unix epoch timestamp for point-in-time queries. "
                        "Returns concepts that were valid at this time. "
                        "Omit for current concepts only."
                    ),
                },
                "scope": {
                    "type": "string",
                    "description": (
                        "Optional named scope to filter retrieval. Defaults to 'global' "
                        "(the project's full Knowledge Sources). Pass a scope id like "
                        "'marketing' or 'data-cleaning' to limit results to that file "
                        "subset. Unknown scopes silently fall back to global."
                    ),
                },
                "concept_id": {
                    "type": "string",
                    "description": (
                        "(approve/archive) ID of the concept to approve or archive."
                    ),
                },
                "question_id": {
                    "type": "string",
                    "description": (
                        "(answer) ID of the clarifying question to answer."
                    ),
                },
                "answer": {
                    "type": "string",
                    "description": (
                        "(answer) The answer text. Answering a question creates "
                        "a concept from the question + answer."
                    ),
                },
                "project_id": _PROJECT_ID_PROP,
            },
            "required": [],
        },
        "annotations": {"title": "Prep: Concepts", "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    },
    # ── 7. prep_projects (global: which projects are served) ───────
    {
        "name": "prep_projects",
        "description": (
            "List every project registered with SourcePrep and whether it is served over MCP. "
            "Use it when a response's `[project: …]` header names a different repo than the one "
            "you are working in, when you need your repo's project_id, or to look up another "
            "repo. Served projects come first. A project marked \"off\" has \"Serve over MCP\" "
            "turned off in the dashboard and will not answer until it is turned on. "
            "No arguments."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
        "annotations": {"title": "Prep: Projects", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
]

# Dev alias: prep_context (listed only when PREP_DEV_MODE=1)
_DEV_ALIAS_TOOL = {
    "name": "prep_context",
    "description": (
        "Alias for `prep` -- get ambient structural codebase context. "
        "Same as calling prep with no arguments. "
        "Provided for development/testing clarity."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "max_chars": {
                "type": "integer",
                "description": "Maximum characters in assembled context. Default: 12000.",
                "default": 12000,
            },
            "verbose": {
                "type": "boolean",
                "description": "(Advanced) Lift the module-list cap. Default false.",
                "default": False,
            },
            "project_id": _PROJECT_ID_PROP,
        },
        "required": [],
    },
    "annotations": {"title": "Prep: Context (Dev)", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
}

# Build the final TOOLS list
TOOLS = list(_CORE_TOOLS)
if _DEV_MODE:
    TOOLS.append(_DEV_ALIAS_TOOL)


# =============================================================================
# Backward Compatibility: Alias Mapping
# =============================================================================
# Maps old tool names to (new_tool_name, param_transform_hint).
# The MCP server dispatch uses this to route calls from old tool names
# to new handlers. Old names are NOT listed in tools/list but still work
# when called directly (e.g., from existing .cursorrules or user habits).

TOOL_ALIASES = {
    # Direct aliases (identical behavior)
    "prep_context": "prep",
    "prep_":        "prep",

    # Absorbed into prep (ambient response includes health + coverage)
    "hi_prep":           "prep",
    "prep_status":       "prep",
    "prep_trace_coverage": "prep",

    # Consolidated into prep_search
    "prep_trace_search": "prep_search",       # type=symbol

    # Consolidated into prep_impact (direction=all for neighbors)
    "prep_trace_neighbors": "prep_impact",     # direction=all

    # Admin tool -- kept as hidden dispatch alias
    "prep_build": "prep_build",                # special: not in TOOLS but still dispatches

    # Consolidated into prep_audit
    "prep_audit_refactor": "prep_audit",       # action=refactor
    "prep_audit_check":    "prep_audit",       # action=verify
    "prep_audit_report":   "prep_audit",       # action=report

    # Consolidated into prep_observe
    "prep_save_observation": "prep_observe",   # action=save
    "prep_get_observations": "prep_observe",   # action=get
}


# =============================================================================
# Legacy Tools (preserved for reference and testing)
# =============================================================================
# The original 16 tool definitions. Not used in production but kept
# so tests can verify backward compatibility of the alias dispatch.

LEGACY_TOOLS = [
    {
        "name": "prep_status",
        "description": "Get Prep index status and daemon health. Returns index stats, build state, and configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted. Use prep_status to list available projects.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "activity",
                "light": "activity",
                "dark": "activity"
            }
        }
    },
    {
        "name": "prep_build",
        "description": "Trigger an index build. Returns immediately; build runs async in background. Use prep_status to check progress.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "full": {
                    "type": "boolean",
                    "description": "Force full rebuild (ignore cache). Default: false (incremental).",
                    "default": False,
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "database",
                "light": "database",
                "dark": "database"
            }
        }
    },
    {
        "name": "prep_search",
        "description": "Search for specific code context using a natural language query. Prep applies semantic search, structural trace expansion, LOD compression, and atlas routing to assemble focused context. For complex requests spanning multiple topics, call once per topic. IMPORTANT: If you receive a PROJECT_SELECTION_AMBIGUOUS error, it means the server cannot auto-detect which project you are working on. You must look at the list of available projects in the error message and immediately retry this tool by passing the correct `project_id`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural language query describing what context you need.",
                },
                "exclude_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "File paths already in your context. Prep will exclude these from results to avoid redundancy.",
                    "default": [],
                },
                "max_chars": {
                    "type": "integer",
                    "description": "Maximum characters in assembled context. Default: 12000.",
                    "default": 12000,
                },
                "k": {
                    "type": "integer",
                    "description": "(Advanced) Number of initial chunks to retrieve. Default: 5.",
                    "default": 5,
                },
                "trace_expand": {
                    "type": "boolean",
                    "description": "(Advanced) Follow trace edges to include structurally related code. Default: true.",
                    "default": True,
                },
                "compression": {
                    "type": "string",
                    "description": "(Advanced) Compression mode: 'none' (default), 'lingua' (LLMLingua-2 for docs), or 'auto' (dual-channel: lingua for docs, LOD for code).",
                    "enum": ["none", "lingua", "auto"],
                    "default": "none",
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID. Auto-detected from workspace root if omitted.",
                },
            },
            "required": ["query"],
        },
        "_meta": {
            "icons": {
                "default": "search",
                "light": "search",
                "dark": "search"
            }
        }
    },
    {
        "name": "prep",
        "description": "Get ambient codebase context — the primary Prep tool. Returns hub files (highest connectivity), module summaries, and structurally related neighbors based on the user's selected focus areas. No query needed. Use prep_search instead when you need to find something specific. (Full name: prep_context) IMPORTANT: If you receive a PROJECT_SELECTION_AMBIGUOUS error, it means the server cannot auto-detect which project you are working on. You must look at the list of available projects in the error message and immediately retry this tool by passing the correct `project_id`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_chars": {
                    "type": "integer",
                    "description": "Maximum characters in assembled context. Default: 12000.",
                    "default": 12000,
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "box",
                "light": "box",
                "dark": "box"
            }
        }
    },
    {
        "name": "prep_context",
        "description": "Alias for the primary `prep` tool — get ambient codebase context. Returns hub files (highest connectivity), module summaries, and structurally related neighbors based on the user's selected focus areas. No query needed. Use prep_search instead when you need to find something specific. IMPORTANT: If you receive a PROJECT_SELECTION_AMBIGUOUS error, it means the server cannot auto-detect which project you are working on. You must look at the list of available projects in the error message and immediately retry this tool by passing the correct `project_id`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_chars": {
                    "type": "integer",
                    "description": "Maximum characters in assembled context. Default: 12000.",
                    "default": 12000,
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "box",
                "light": "box",
                "dark": "box"
            }
        }
    },
    {
        "name": "prep_trace_search",
        "description": "Search the code graph (trace index) for symbols by name. Returns matching functions, classes, modules, and other code elements with their file locations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query for symbol names (e.g., 'handleClick', 'UserService').",
                },
                "kind": {
                    "type": "string",
                    "description": "Filter by node kind: 'function', 'class', 'module', 'method', etc. Default: all kinds.",
                    "enum": ["function", "class", "module", "method", "variable", "import"],
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results. Default: 20.",
                    "default": 20,
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted.",
                },
            },
            "required": ["query"],
        },
        "_meta": {
            "icons": {
                "default": "git-branch",
                "light": "git-branch",
                "dark": "git-branch"
            }
        }
    },
    {
        "name": "prep_trace_neighbors",
        "description": "Get neighboring nodes in the code graph for a given node ID. Returns imports, callers, callees, and other structural relationships.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "node_id": {
                    "type": "string",
                    "description": "The ID of the node to get neighbors for (from trace search results).",
                },
                "direction": {
                    "type": "string",
                    "description": "Edge direction: 'in' (callers/importers), 'out' (callees/imports), or 'both'. Default: 'both'.",
                    "enum": ["in", "out", "both"],
                    "default": "both",
                },
                "edge_kinds": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Filter by edge kinds: 'imports', 'calls', 'inherits', etc. Default: ['imports'].",
                },
                "max_nodes": {
                    "type": "integer",
                    "description": "Maximum neighbor nodes to return. Default: 25.",
                    "default": 25,
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted.",
                },
            },
            "required": ["node_id"],
        },
        "_meta": {
            "icons": {
                "default": "share-2",
                "light": "share-2",
                "dark": "share-2"
            }
        }
    },
    {
        "name": "prep_trace_coverage",
        "description": "Get trace coverage statistics: which files are traced, untraced, stale, or ignored. Useful for understanding code graph completeness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted. Use prep_status to list available projects.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "pie-chart",
                "light": "pie-chart",
                "dark": "pie-chart"
            }
        }
    },
    {
        "name": "hi_prep",
        "description": "Greet the user and show what you can see. Call this when the user says 'hi_prep' or asks what Prep knows. Present the response CONVERSATIONALLY — tell the user what files and areas you're looking at, mention any health issues, and offer the suggested prompts as numbered next-step options. If the user also asked a question, briefly summarize what you see then answer their question (use prep_search for specifics).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "hand-wave",
                "light": "hand-wave",
                "dark": "hand-wave"
            }
        }
    },
    {
        "name": "prep_impact",
        "description": "Analyze what depends on a file or symbol — 'what breaks if I change X?' Traverses reverse dependencies (callers, importers) in the code graph and returns a LOD-compressed impact summary. Use this before making changes to understand the blast radius.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "File path to analyze impact for (e.g., 'src/auth/login.py'). Converted to a file node ID internally.",
                },
                "symbol": {
                    "type": "string",
                    "description": "Symbol node ID to analyze (e.g., 'sym:UserService@src/auth/service.py:10'). Use this for symbol-level impact instead of file-level.",
                },
                "max_hops": {
                    "type": "integer",
                    "description": "Maximum traversal depth. 1 = direct dependents only (default — a short, actionable list). 2+ = include transitive; expand when needed.",
                    "default": 1,
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID to target. Optional — auto-detected from workspace root if omitted.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "alert-triangle",
                "light": "alert-triangle",
                "dark": "alert-triangle"
            }
        }
    },
    {
        "name": "prep_save_observation",
        "description": "Save a note about the codebase for future sessions. Observations are linked to specific files or symbols and automatically flagged stale when those files change. Use this to record architectural decisions, discovered bugs, design patterns, or assumptions you've made during analysis. Observations persist across sessions so you don't re-discover the same things.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "The observation text. Should be concise and actionable (max 2000 chars).",
                },
                "file_path": {
                    "type": "string",
                    "description": "File path the observation relates to. When this file changes, the observation is flagged stale.",
                },
                "symbol": {
                    "type": "string",
                    "description": "Fully qualified symbol name (e.g., 'UserService.validate'). Optional.",
                },
                "category": {
                    "type": "string",
                    "description": "Observation category. Default: 'note'.",
                    "enum": ["note", "decision", "bug", "pattern", "assumption"],
                    "default": "note",
                },
                "created_by": {
                    "type": "string",
                    "description": "Agent role identifier for attribution (e.g. 'researcher', 'pi/watchdog').",
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID. Auto-detected from workspace root if omitted.",
                },
            },
            "required": ["content"],
        },
        "_meta": {
            "icons": {
                "default": "bookmark",
                "light": "bookmark",
                "dark": "bookmark"
            }
        }
    },
    {
        "name": "prep_get_observations",
        "description": "Retrieve previous observations about the codebase. Returns notes saved in earlier sessions, with stale flags for observations whose linked files have changed. Use this at the start of a session or when working on a file to see what was previously discovered.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search observations by content. If omitted, returns the most recent observations.",
                },
                "file_path": {
                    "type": "string",
                    "description": "Filter observations linked to a specific file path.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum observations to return. Default: 10.",
                    "default": 10,
                },
                "include_stale": {
                    "type": "boolean",
                    "description": "Include stale observations (linked file changed). Default: true.",
                    "default": True,
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID. Auto-detected from workspace root if omitted.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "book-open",
                "light": "book-open",
                "dark": "book-open"
            }
        }
    },
    {
        "name": "prep_audit",
        "description": "Run or retrieve a codebase health audit. Returns structured findings about architecture, code quality, test coverage, tech debt, and more. Findings are generated from trace graph analysis (no LLM needed). Call with synthesize=true to also generate full markdown reports via LLM.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "synthesize": {
                    "type": "boolean",
                    "description": "If true, also generate LLM-written markdown reports (slower). Default: false (findings only).",
                    "default": False,
                },
                "category": {
                    "type": "string",
                    "description": "(Advanced) Filter to a specific finding category.",
                    "enum": ["size", "architecture", "quality", "coverage", "naming", "testing"],
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID. Auto-detected from workspace root if omitted.",
                },
            },
            "required": [],
        },
        "_meta": {
            "icons": {
                "default": "clipboard-check",
                "light": "clipboard-check",
                "dark": "clipboard-check"
            }
        }
    },
    {
        "name": "prep_audit_refactor",
        "description": "Get specific audit findings with trace context for implementation. The user has selected which findings to address. Each finding includes affected files, the problem, and the concrete action to take. Prep automatically includes relevant code context from the trace graph for the affected files. Use this after the user reviews prep_audit results and selects items to fix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "finding_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "IDs of the findings to address (e.g. ['ARCH-1', 'QUAL-3']). Get these from prep_audit.",
                },
                "instructions": {
                    "type": "string",
                    "description": "Optional additional instructions from the user about how to approach the refactoring.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID. Auto-detected from workspace root if omitted.",
                },
            },
            "required": ["finding_ids"],
        },
        "_meta": {
            "icons": {
                "default": "wrench",
                "light": "wrench",
                "dark": "wrench"
            }
        }
    },
    {
        "name": "prep_audit_check",
        "description": "Re-run specific audit analyzers to verify fixes. Returns only findings from the specified analyzers, so you can confirm whether a fix resolved the issue. Use this after making changes to verify the audit finding is gone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "analyzers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Analyzer names to re-run: large_files, circular_deps, misplaced_imports, dead_code, hub_bottlenecks, tech_debt, staleness, duplicate_logic, test_coverage, naming_consistency, api_surface.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID. Auto-detected from workspace root if omitted.",
                },
            },
            "required": ["analyzers"],
        },
        "_meta": {
            "icons": {
                "default": "check-circle",
                "light": "check-circle",
                "dark": "check-circle"
            }
        }
    },
    {
        "name": "prep_audit_report",
        "description": "Retrieve a specific audit report document by name. Reports are generated by prep_audit with synthesize=true. Available reports: AUDIT_SUMMARY, ARCHITECTURE_ANALYSIS, GAP_ANALYSIS, COMPONENT_INVENTORY, TECH_DEBT_REPORT.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report_name": {
                    "type": "string",
                    "description": "Name of the report to retrieve.",
                    "enum": ["AUDIT_SUMMARY", "ARCHITECTURE_ANALYSIS", "GAP_ANALYSIS", "COMPONENT_INVENTORY", "TECH_DEBT_REPORT"],
                },
                "project_id": {
                    "type": "string",
                    "description": "Prep project ID. Auto-detected from workspace root if omitted.",
                },
            },
            "required": ["report_name"],
        },
        "_meta": {
            "icons": {
                "default": "file-text",
                "light": "file-text",
                "dark": "file-text"
            }
        }
    },
]
