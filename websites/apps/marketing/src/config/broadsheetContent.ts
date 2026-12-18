const isDev = process.env.NODE_ENV !== 'production';

export const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';
export const HOW_IT_WORKS_URL = `${DOCS_URL}/how-it-works/indexing`;

export interface DocLink {
  label: string;
  href: string;
}

export interface WorkflowBeat {
  title: string;
  body: string;
}

export const broadsheetContent = {
  // Chapter 1: Structural Code Graph vs. raw text search
  mechanism: {
    kicker: 'CODE GRAPH',
    headline: 'Run prep before grep.',
    lead: 'Grep matches text without following imports or callers. SourcePrep maps definitions, references, and call chains into a local graph.',
    techNote: 'Rust + Tree-sitter AST across 8 languages and Markdown',
    techLinks: [
      { label: 'Code Graph docs', href: `${DOCS_URL}/how-it-works/code-graph` },
    ] as DocLink[],
    calloutLabel: 'STRUCTURE',
    calloutValue: 'AST Graph',
    calloutNote: 'Definitions, references & imports',
    ledgerLinks: [
      { label: 'Smart Search', href: `${DOCS_URL}/how-it-works/smart-search` },
      { label: 'Context Compression', href: `${DOCS_URL}/how-it-works/compression` },
    ] as DocLink[],
  },

  // Chapter 2: Background MCP workflow inside the user's AI tool
  diagnosticSuite: {
    kicker: 'BACKGROUND MCP',
    headline: 'Your AI queries the code graph while you work.',
    lead: 'Connect once over MCP. Ask a normal question in Claude, Codex, or Cursor, and your agent pulls the relevant files and call paths on its own.',
    techNote: 'Local MCP server (stdio / SSE) · never edits source files',
    techLinks: [
      { label: 'MCP docs', href: `${DOCS_URL}/mcp` },
    ] as DocLink[],
    calloutLabel: 'INTERFACE',
    calloutValue: 'MCP',
    calloutNote: 'Local stdio or SSE server',
    railHeader: 'HOW ONE REQUEST RUNS',
    beats: [
      {
        title: '1. You ask in plain English',
        body: 'Describe a bug or refactor in your client the same way you already prompt.',
      },
      {
        title: '2. Your agent queries the graph',
        body: 'In the background, your client calls SourcePrep to trace UI components and backend handlers.',
      },
      {
        title: '3. SourcePrep returns exact context',
        body: 'Connected files, routes, and symbol signatures land in the prompt window sized to the task.',
      },
    ] as WorkflowBeat[],
    railLink: {
      label: 'Context Assembly docs',
      href: `${DOCS_URL}/how-it-works/context`,
    } as DocLink,
  },

  // Chapter 3: Multi-project local dashboard, Graph Enrichment, Persistent Agent Memory, Concepts & Audit Enrichment
  immuneSystem: {
    kicker: 'DASHBOARD & MEMORY',
    headline: 'Manage multiple repositories and keep agent memory current.',
    lead: 'Add repositories, boost or mute folders in search, and check index health in the local dashboard while the file watcher syncs changes.',
    techNote: 'Automatic file watcher · background graph enrichment · local code index',
    techLinks: [
      { label: 'Dashboard', href: `${DOCS_URL}/dashboard` },
      { label: 'Folder & file weighting', href: `${DOCS_URL}/guides/path-weights` },
      { label: 'Graph Enrichment', href: `${DOCS_URL}/how-it-works/graph-enrichment` },
    ] as DocLink[],
    calloutLabel: 'DRIFT CHECK',
    calloutValue: '[STALE]',
    calloutNote: 'Flags observations when linked files change',
    narrative: [
      {
        heading: 'Persistent Agent Memory',
        body: 'File-linked observations persist across sessions in SQLite and automatically flag [STALE] when a commit modifies those files.',
      },
      {
        heading: 'Architectural Rules & Audit Triage',
        body: 'Attach testable codebase rules to modules, and rank ruff, semgrep, or CodeQL findings by how many callers they affect.',
      },
    ],
    deepDiveLinks: [
      { label: 'Model window scaling (1M–4M tokens)', href: `${DOCS_URL}/how-it-works/graph-enrichment#context-scaling` },
      { label: 'Rules & memory MCP tools', href: `${DOCS_URL}/mcp` },
      { label: 'Audit Enrichment docs', href: `${DOCS_URL}/guides/audit-enrichment` },
    ] as DocLink[],
    dashboardTitle: 'Dashboard UI',
    dashboardCaption: 'Folder search weights (×0.6, ×1.0), Fast Sync and Deep Enrichment stages, stale file counts, and live process logs.',
    dashboardImage: '/images/og-image-dashboard.png',
    dashboardAlt: 'SourcePrep local dashboard showing multi-project index status, knowledge sources, and graph enrichment',
  },

  // Chapter 4: LLMs, MCP Clients & Local Install
  ecosystem: {
    kicker: 'LLMS, MCP & INSTALL',
    headline: 'One local daemon for your models and every AI client.',
    lead: 'Install on macOS or Windows (Linux planned). Choose how models run and connect your coding tools.',
    techNote: '7 MCP tools · Local Ollama or cloud BYOK',
    techLinks: [
      { label: 'IDE & CLI setup docs', href: `${DOCS_URL}/mcp` },
    ] as DocLink[],
    calloutLabel: 'LICENSE',
    calloutValue: 'Apache 2.0',
    calloutNote: 'Open source · Runs locally',
    llmChoice: {
      badge: 'Model choice',
      title: 'Local Ollama or your own API keys',
      summary: 'Run privately on local Ollama models, or bring your own API keys for Ollama Cloud, Anthropic, OpenAI, or Google.',
    },
    mcpClients: {
      badge: 'MCP standard',
      title: 'One server across your editors and CLIs',
      summary: 'Connect Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code + Copilot, and any MCP-compatible tool to the same local index.',
      link: { label: 'MCP setup guides', href: `${DOCS_URL}/mcp` } as DocLink,
    },
    dispatchLabel: 'GET STARTED',
    dispatchNote: 'Code indexes, embeddings, and project memory stay in local SQLite on your machine.',
  },
};
