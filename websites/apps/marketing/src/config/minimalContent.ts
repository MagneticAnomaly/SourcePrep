import { GITHUB_REPO_URL } from '@/lib/links';
import { DOCS_URL, type DocLink } from './broadsheetContent';

/**
 * Copy for the minimalist homepage variant at `/minimal`.
 *
 * It is the same four-chapter argument as `broadsheetContent.ts`, with each
 * chapter cut to a headline, one lead, one callout and one piece of evidence.
 * A line that is unchanged from the full page is repeated here on purpose, so
 * the two variants can be edited apart during review. Whichever page is not
 * published is deleted with its config.
 *
 * Every claim keeps a reference. Each chapter's `links` and each exhibit
 * rail's `links` point at the docs page or the /research section that backs
 * the sentence next to it, so a reader who doubts a line can check it.
 */

export interface RefLinkItem extends DocLink {
  /** Leaves the site (GitHub): opens in a new tab. */
  newTab?: boolean;
}

export interface ChapterCallout {
  label: string;
  value: string;
  note: string;
  /**
   * A phone shows only the value, beside the kicker, without the label or the
   * note. Set this when the value is a bare number that needs its unit there.
   * Defaults to `value`.
   */
  mobileValue?: string;
}

export interface MinimalChapter {
  id: string;
  number: string;
  kicker: string;
  headline: string;
  lead: string;
  links: RefLinkItem[];
  callout: ChapterCallout;
}

/** The narrow column beside a chapter's exhibit: a label, one note, its references. */
export interface ExhibitRailCopy {
  kicker: string;
  note: string;
  links: RefLinkItem[];
}

export const minimalContent = {
  // 01 — the argument: a graph instead of text search, with the token chart as proof.
  codeGraph: {
    id: 'code-graph',
    number: '01',
    kicker: 'CODE GRAPH',
    headline: 'Run prep before grep.',
    lead: 'Grep matches text without following imports or callers. SourcePrep maps definitions, references, and call chains into a local graph.',
    links: [
      { label: 'Code Graph docs', href: `${DOCS_URL}/how-it-works/code-graph` },
      { label: 'Research: code structure', href: '/research#chunking' },
    ],
    callout: {
      label: 'PARSES',
      value: '8 langs',
      note: 'Rust + Tree-sitter AST, plus Markdown',
    },
  } as MinimalChapter,

  // 02 — how it reaches the reader: nothing new to learn, shown by the demo.
  backgroundMcp: {
    id: 'background-mcp',
    number: '02',
    kicker: 'BACKGROUND MCP',
    headline: 'Your AI queries the code graph while you work.',
    lead: 'Connect over MCP. Ask a question in Claude, Codex, or Cursor, and your agent pulls the relevant files and call paths.',
    links: [{ label: 'MCP docs', href: `${DOCS_URL}/mcp` }],
    callout: {
      label: 'SOURCE FILES',
      value: 'Read-only',
      note: 'SourcePrep never edits your code',
    },
  } as MinimalChapter,

  // 03 — what the human controls and what the agent remembers.
  dashboardMemory: {
    id: 'dashboard-memory',
    number: '03',
    kicker: 'DASHBOARD & MEMORY',
    headline: 'Manage multiple repositories and keep agent memory current.',
    lead: 'Add repositories, boost or mute folders in search, and check index health in the local dashboard while the file watcher syncs changes. Notes your agent saves persist across sessions and are flagged [STALE] when a linked file changes.',
    links: [
      { label: 'Dashboard docs', href: `${DOCS_URL}/dashboard` },
      { label: 'Agent memory docs', href: `${DOCS_URL}/mcp#tools-reference` },
    ],
    callout: {
      label: 'DRIFT CHECK',
      value: '[STALE]',
      note: 'Flags notes when linked files change',
    },
  } as MinimalChapter,

  // 04 — fit and trust: platform, model choice, license, then the ask.
  install: {
    id: 'llms-mcp-install',
    number: '04',
    kicker: 'LLMS, MCP & INSTALL',
    headline: 'One local daemon for your models and AI clients.',
    lead: 'Install on macOS, Windows, or Linux. Graph enrichment runs on local Ollama models or your own API keys for Ollama Cloud, Anthropic, OpenAI, or Google. Every MCP client you connect shares one index.',
    links: [
      { label: 'Model setup docs', href: `${DOCS_URL}/guides/models` },
      { label: 'Graph Enrichment docs', href: `${DOCS_URL}/how-it-works/graph-enrichment` },
    ],
    callout: {
      label: 'LICENSE',
      value: 'Apache 2.0',
      note: 'Open source · Runs locally',
    },
  } as MinimalChapter,

  // Rail beside the prompt-size chart. The note is the chart's method line.
  ledger: {
    kicker: 'PROMPT SIZE PER TASK',
    note: 'Measured on local indexes under 5K–12.5K per-query MCP budgets, excluding host system prompts.',
    links: [
      { label: 'Context Compression docs', href: `${DOCS_URL}/how-it-works/compression` },
      { label: 'Research: long context', href: '/research#retrieval' },
    ],
  } as ExhibitRailCopy,

  // Rail beside the Claude Desktop demo. Every featured demo labels its
  // SourcePrep tool calls "Using prep: <tool>" (AnimatedDesktop.tsx), which is
  // what the note points at.
  demoRail: {
    kicker: 'UNDER THE HOOD',
    note: 'Keep prompting the way you do now. The “Using prep” lines in the demo are your agent calling SourcePrep on its own.',
    links: [
      { label: 'Context Assembly docs', href: `${DOCS_URL}/how-it-works/context` },
      { label: 'Smart Search docs', href: `${DOCS_URL}/how-it-works/smart-search` },
    ],
  } as ExhibitRailCopy,

  // Rail beside the dashboard screenshot.
  dashboardRail: {
    kicker: 'IN THIS VIEW',
    note: 'This is the same index your agent reads. It shows each folder’s search weight and how many files have gone stale.',
    links: [
      { label: 'Folder & file weighting', href: `${DOCS_URL}/guides/path-weights` },
      { label: 'Indexing & file watcher', href: `${DOCS_URL}/how-it-works/indexing` },
    ],
  } as ExhibitRailCopy,

  dashboard: {
    image: '/images/og-image-dashboard.png',
    alt: 'SourcePrep local dashboard showing multi-project index status, knowledge sources, and graph enrichment',
  },

  getStarted: {
    label: 'GET STARTED',
    note: 'Code indexes, embeddings, and project memory stay in SQLite on your machine.',
    links: [
      { label: 'Security & privacy', href: '/security#local-first' },
      { label: 'Source on GitHub', href: GITHUB_REPO_URL, newTab: true },
      { label: 'Compare', href: '/compare' },
    ] as RefLinkItem[],
  },
};
