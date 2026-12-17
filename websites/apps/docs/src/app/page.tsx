import type { Metadata } from 'next';
import Link from 'next/link';

export const metadata: Metadata = {
  description:
    'Local code intelligence, structural compression, and Model Context Protocol (MCP) tools for coding agents.',
};

export default function DocsHomePage() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="max-w-4xl mx-auto px-6 py-16">
        <div className="mb-12">
          <h1 className="text-4xl font-bold tracking-tight text-text mb-4">
            SourcePrep Documentation
          </h1>
          <p className="text-lg text-text-secondary leading-relaxed">
            Local code intelligence, structural compression, and Model Context Protocol (MCP) tools
            for coding agents.
          </p>
        </div>

        <div className="space-y-12">
          <section>
            <h2 className="text-2xl font-semibold text-text mb-4">Get Started</h2>
            <ul className="space-y-3 text-text-secondary">
              <li>
                <Link href="/getting-started" className="text-primary font-medium hover:underline">
                  Getting Started
                </Link>
                {' '}— Platform support, local-first architecture, supported MCP clients, and setup path.
              </li>
              <li>
                <Link
                  href="/getting-started/installation"
                  className="text-primary font-medium hover:underline"
                >
                  Installation
                </Link>
                {' '}— Build and install from source on macOS and Windows (Linux planned).
              </li>
              <li>
                <Link
                  href="/getting-started/quick-start"
                  className="text-primary font-medium hover:underline"
                >
                  Quick Start
                </Link>
                {' '}— Start the local daemon, index a repository, and run your first search.
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-2xl font-semibold text-text mb-4">Core Features & Dashboard</h2>
            <ul className="space-y-3 text-text-secondary">
              <li>
                <Link href="/dashboard" className="text-primary font-medium hover:underline">
                  Dashboard
                </Link>
                {' '}— Workspace architecture: project rail, project header, 15-stage pipeline dock, stage views, auxiliary inspector, and settings.
              </li>
              <li>
                <Link
                  href="/dashboard/projects"
                  className="text-primary font-medium hover:underline"
                >
                  Managing Projects
                </Link>
                {' '}— Add repositories, control MCP serving and auto-run, curate Knowledge Scope, and configure include patterns and file size limits.
              </li>
              <li>
                <Link
                  href="/guides/codebase-audit"
                  className="text-primary font-medium hover:underline"
                >
                  Codebase Auditing
                </Link>
                {' '}— Run structural audits, SARIF exports, and LLM audit enrichment.
              </li>
              <li>
                <Link href="/guides/models" className="text-primary font-medium hover:underline">
                  AI Gateway (Models)
                </Link>
                {' '}— Configure local Ollama or BYOK cloud endpoints for graph enrichment and reasoning.
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-2xl font-semibold text-text mb-4">MCP & CLI Reference</h2>
            <ul className="space-y-3 text-text-secondary">
              <li>
                <Link href="/mcp" className="text-primary font-medium hover:underline">
                  MCP Integration
                </Link>
                {' '}— Connect SourcePrep to Claude Code, OpenAI Codex, Cursor, Devin Desktop (Windsurf), Antigravity, Gemini CLI, and VS Code + GitHub Copilot.
              </li>
              <li>
                <Link href="/cli" className="text-primary font-medium hover:underline">
                  CLI Reference
                </Link>
                {' '}— Subcommands, flags, and configuration keys for the <code>prep</code> command.
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-2xl font-semibold text-text mb-4">Architecture & Guides</h2>
            <ul className="space-y-3 text-text-secondary">
              <li>
                <Link
                  href="/how-it-works/indexing"
                  className="text-primary font-medium hover:underline"
                >
                  How Indexing Works
                </Link>
                {' '}— Local Tree-sitter AST parsing across 8 languages plus Markdown, call graphs, and incremental updates.
              </li>
              <li>
                <Link
                  href="/how-it-works/embeddings"
                  className="text-primary font-medium hover:underline"
                >
                  Built-in Embeddings
                </Link>
                {' '}— Local ONNX vector search (<code>nomic-embed-text-v1.5</code>) and optional Ollama models.
              </li>
              <li>
                <Link
                  href="/how-it-works/compression"
                  className="text-primary font-medium hover:underline"
                >
                  Context Compression
                </Link>
                {' '}— Structural level-of-detail pruning (<code>LOD 0</code>–<code>LOD 5</code>) for token-efficient context.
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-2xl font-semibold text-text mb-4">Help & Support</h2>
            <ul className="space-y-3 text-text-secondary">
              <li>
                <Link href="/troubleshooting" className="text-primary font-medium hover:underline">
                  Troubleshooting
                </Link>
                {' '}— Resolve daemon startup, embedding models, search coverage, MCP connections, and file size limits.
              </li>
              <li>
                <a
                  href="https://sourceprep.io/support"
                  className="text-primary font-medium hover:underline"
                >
                  Support
                </a>
                {' '}— Community support, issue reporting, and FAQ.
              </li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
