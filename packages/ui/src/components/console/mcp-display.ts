/**
 * MCP display-name mapping — how Claude Code renders tool names in the
 * transcript.
 *
 * Claude Code calls each MCP tool's `userFacingName()`, which resolves to
 * `${serverName} - ${annotations.title || toolName} (MCP)`. SourcePrep's
 * tools declare their titles in `src/prep/mcp_tools.py` ("Prep: Code
 * Search", etc.), so this is the exact string a real user sees:
 *
 *   ⏺ prep - Prep: Code Search (MCP)(query: "…")
 *
 * The wire name (`mcp__prep__prep_search`) never reaches the transcript.
 */

/** Display info for an MCP tool as Claude Code shows it. */
export interface McpToolDisplay {
  /** Full userFacingName: "prep - Prep: Code Search (MCP)". */
  name: string;
  /** The " (MCP)" suffix, rendered dim and separate from the bold name. */
  mcpSuffix: ' (MCP)';
  /** Server alias, for composing the result prefix line. */
  server: string;
}

/** SourcePrep's real annotations.title values from src/prep/mcp_tools.py. */
const TOOL_TITLES: Record<string, string> = {
  prep: 'Codebase Context',
  prep_search: 'Code Search',
  prep_impact: 'Impact Analysis',
  prep_audit: 'Codebase Audit',
  prep_observe: 'Observations',
  prep_concepts: 'Concepts',
  prep_projects: 'Projects',
};

/**
 * Build the Claude Code display name for a SourcePrep MCP tool.
 * Unknown tools fall back to the raw name.
 */
export function mcpDisplayName(tool: string): McpToolDisplay {
  const title = TOOL_TITLES[tool] ?? tool;
  return {
    name: `prep - Prep: ${title} (MCP)`,
    mcpSuffix: ' (MCP)',
    server: 'prep',
  };
}

/**
 * Render MCP tool arguments the way Claude Code does: inline, one line,
 * `key: value, key: value` — keys unquoted, values JSON-stringified.
 * Empty args render no parens at all.
 */
export function mcpDisplayArgs(args: string): string {
  if (!args || args === '{}' || args === '()') return '';
  // Args in demo scripts arrive as a compact literal like
  // `query: "payment retry policy"`. Wrap them in parens inline.
  return `(${args})`;
}
