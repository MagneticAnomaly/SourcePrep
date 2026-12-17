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
    lead: 'Grep matches strings one file at a time. SourcePrep maps how your files, symbols, and call chains connect.',
    techNote: 'Rust + Tree-sitter AST across 8 languages and Markdown',
    techLinks: [
      { label: 'Code Graph docs', href: `${DOCS_URL}/how-it-works/code-graph` },
    ] as DocLink[],
    calloutLabel: 'CODE PARSER',
    calloutValue: '8 langs',
    calloutNote: 'Rust + Tree-sitter AST + Markdown',
    contrastHeading: 'GREP VS. CODE GRAPH',
    contrastNote: 'Text matches miss callers and bloat prompts.',
    comparison: {
      naive: {
        title: 'Grep and file reads',
        badge: 'Text search',
        statA: { label: 'Context pulled', value: 'Whole files' },
        statB: { label: 'Call graph', value: 'None' },
        summary: 'Matches literal strings without scope, misses indirect callers, and fills the prompt with unrelated files.',
      },
      epistemic: {
        title: 'Structural Code Graph',
        badge: 'Graph + vector search',
        statA: { label: 'Single lookup', value: '~1.5K tokens' },
        statB: { label: 'Full assembly', value: '5K–12.5K cap' },
        summary: 'Traces callers and dependents across the code graph, returning full code for direct hits and compact signatures for neighbors.',
        links: [
          { label: 'Smart Search', href: `${DOCS_URL}/how-it-works/smart-search` },
          { label: 'Context Compression', href: `${DOCS_URL}/how-it-works/compression` },
        ] as DocLink[],
      },
    },
  },

  // Chapter 2: Background MCP workflow inside the user's AI tool
  diagnosticSuite: {
    kicker: 'BACKGROUND MCP',
    headline: 'Your AI queries SourcePrep automatically over MCP.',
    lead: 'Connect once. As you work in Claude, Codex, or Cursor, your agent queries SourcePrep automatically.',
    techNote: 'Local MCP server (stdio / SSE) · never edits your source files, safe to auto-approve',
    techLinks: [
      { label: 'MCP docs', href: `${DOCS_URL}/mcp` },
    ] as DocLink[],
    calloutLabel: 'INTERFACE',
    calloutValue: 'MCP',
    calloutNote: 'Local stdio or SSE server',
    railHeader: 'TYPICAL REQUEST',
    beats: [
      {
        title: 'Ask in your AI tool',
        body: 'Ask a refactor or debugging question in Claude, Codex, or Cursor.',
      },
      {
        title: 'Agent checks blast radius & memory',
        body: 'Traces indirect callers, re-exports, and file-linked [STALE] observations before editing.',
      },
      {
        title: 'Budgeted to your client',
        body: 'Returns connected files, signatures, and constraints sized to the task and model window.',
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
    lead: 'Add repos, tune Path Weights, and check index health in the local dashboard. The file watcher handles updates.',
    techNote: 'Local/private LLMs (Ollama) or cloud/BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google) · Local code index',
    techLinks: [
      { label: 'Dashboard', href: `${DOCS_URL}/dashboard` },
      { label: 'Path Weights', href: `${DOCS_URL}/guides/path-weights` },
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
        heading: 'Concept System, Guardrails & Audit Enrichment',
        body: 'Attach testable architectural rules to code, and enrich ruff, semgrep, or CodeQL findings with blast-radius risk and SARIF output.',
      },
    ],
    deepDiveLinks: [
      { label: 'Context Scaling (1M–4M)', href: `${DOCS_URL}/how-it-works/graph-enrichment#context-scaling` },
      { label: 'Concepts & MCP docs', href: `${DOCS_URL}/mcp` },
      { label: 'Audit Enrichment docs', href: `${DOCS_URL}/guides/audit-enrichment` },
    ] as DocLink[],
    dashboardTitle: 'Dashboard UI',
    dashboardCaption: 'Multi-project index status, Path Weights, and graph enrichment in the local dashboard.',
    dashboardImage: '/images/og-image-dashboard.png',
    dashboardAlt: 'SourcePrep local dashboard showing multi-project index status, knowledge sources, and graph enrichment',
  },

  // Chapter 4: LLMs, MCP Clients & Local Install
  ecosystem: {
    kicker: 'LLMS, MCP & INSTALL',
    headline: 'Connects to any MCP-compatible editor or CLI agent.',
    lead: 'Run one local daemon on macOS or Windows (Linux planned). Connected tools share the same index.',
    techNote: 'Local SQLite storage · stdio / SSE MCP',
    techLinks: [
      { label: 'IDE & CLI setup docs', href: `${DOCS_URL}/mcp` },
    ] as DocLink[],
    calloutLabel: 'LICENSE',
    calloutValue: 'Apache 2.0',
    calloutNote: 'Open source · Local SQLite',
    railHeading: 'LLMS & MCP',
    railNote: 'Bring local models or cloud keys without giving up a local code index.',
    llmChoice: {
      badge: 'Model choice',
      title: 'Local/private or cloud/BYOK LLMs',
      summary: 'Run completely privately on local Ollama models, or bring your own API keys for Ollama Cloud, Anthropic, OpenAI, or Google. Your code index and SQLite store stay on your machine.',
    },
    mcpClients: {
      badge: 'MCP standard',
      title: 'One MCP server across your editors',
      summary: 'Connect Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code + Copilot, and any MCP-compatible tool to the same local daemon and shared index.',
      link: { label: 'MCP setup guides', href: `${DOCS_URL}/mcp` } as DocLink,
    },
    dispatchLabel: 'GET STARTED',
    dispatchNote: 'Indexes, embeddings, and observations stay in local SQLite on your machine.',
  },
};
