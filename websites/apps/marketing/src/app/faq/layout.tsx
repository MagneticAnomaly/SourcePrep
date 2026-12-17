import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'FAQ',
  description:
    'Answers on how SourcePrep pairs a local Rust + Tree-sitter code graph, token-budgeted context assembly, file-linked memory, and MCP integration with AI coding tools.',
  path: '/faq',
});

const faqSchema = {
  '@context': 'https://schema.org',
  '@type': 'FAQPage',
  mainEntity: [
    {
      '@type': 'Question',
      name: 'My AI editor or CLI agent already indexes my codebase. What does SourcePrep add?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'SourcePrep complements Claude Code, Cursor, and CLI agents over MCP rather than replacing them. It layers a deterministic Rust + Tree-sitter dependency graph, blast-radius traversal (prep_impact), Structural LOD compression (3–20x), and file-linked SQLite memory on top so one shared local index works across all your tools.',
      },
    },
    {
      '@type': 'Question',
      name: "Can't I just paste my codebase into a 1M-token window, and won't SourcePrep bloat prompts?",
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'SourcePrep uses the structural graph as a map so raw graph dumps never enter the prompt. A single prep_search lookup defaults to ~1,500 tokens, and full client-adaptive context assembly stays within 5K–12.5K tokens by keeping direct hits in full source and compressing callers to signatures via Structural LOD.',
      },
    },
    {
      '@type': 'Question',
      name: 'Does the AI remember what it learned across sessions, and what happens when code changes?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'Yes. SourcePrep stores architectural decisions, edge cases, and design constraints in local SQLite, re-indexes changed symbols incrementally, and automatically flags observations as [STALE] when linked files change.',
      },
    },
    {
      '@type': 'Question',
      name: 'Why not just put everything in CLAUDE.md or AGENTS.md?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'Use both together. Human-written rules files hold conventions and standards, while SourcePrep maintains the structural call graph, cross-module impact traces, and token-budgeted context packing automatically.',
      },
    },
    {
      '@type': 'Question',
      name: 'Is my code uploaded to the cloud? Do I need a GPU or cloud API keys?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'Your code index, Rust AST graph, local ONNX embeddings, structural LOD compression, and SQLite memory stay on your machine and run on standard CPUs. For LLM enrichment, use local/private models via Ollama or cloud BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google) directly under your own key with zero proxy.',
      },
    },
    {
      '@type': 'Question',
      name: 'Is this just a wrapper around the Language Server Protocol (LSP)?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'No. SourcePrep parses code offline with a single Rust + Tree-sitter binary across 8 languages and Markdown, persists the graph in SQLite, runs in headless environments, and compresses results by relevance tier into your agent token budget.',
      },
    },
    {
      '@type': 'Question',
      name: 'Which editors, CLI agents, and file types are supported?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'SourcePrep runs as a local MCP daemon on macOS and Windows (Linux planned) for Claude Code, OpenAI Codex, Gemini CLI, Cursor, Devin Desktop (Windsurf), Antigravity, VS Code with GitHub Copilot, Zed, Cline, and Roo. AST parsing covers Python, TypeScript/TSX, JavaScript, Go, Rust, Java, C, C++, plus Markdown.',
      },
    },
    {
      '@type': 'Question',
      name: 'Why is it Apache 2.0, and what do paid plans include?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'The complete SourcePrep engine, local dashboard, and MCP tools ship free and open source under Apache 2.0 with zero capability paywalls. Paid plans add packaging convenience and hosted team infrastructure: Pro ($29 one-time, coming soon) for signed installers and auto-updates, and Teams ($9/seat/month, coming soon) for a shared repository index, SSO, and audit logs.',
      },
    },
  ],
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(faqSchema) }}
      />
      {children}
    </>
  );
}
