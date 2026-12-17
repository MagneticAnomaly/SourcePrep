import type { Metadata } from 'next';
import Link from 'next/link';

export const metadata: Metadata = {
  title: 'Getting Started',
  description:
    'Supported platforms, local-first architecture, MCP clients, and the setup path for SourcePrep.',
};

export default function GettingStartedPage() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="max-w-4xl mx-auto px-6 py-16">
        <div className="mb-12">
          <h1 className="text-4xl font-bold tracking-tight text-text mb-4">Getting Started</h1>
          <p className="text-lg text-text-secondary leading-relaxed">
            SourcePrep builds a local code graph, vector index, and structural compression pipeline
            for your repositories, exposed to coding agents through the Model Context Protocol
            (MCP).
          </p>
        </div>

        <section className="mb-12">
          <h2 className="text-2xl font-semibold text-text mb-4">How SourcePrep Runs</h2>
          <ul className="list-disc pl-6 space-y-3 text-text-secondary leading-relaxed">
            <li>
              <strong>Local indexing and retrieval:</strong> Rust core indexing, Tree-sitter AST
              parsing (TypeScript, JavaScript, Python, Rust, Go, Java, C, C++, and Markdown),
              SQLite graph storage, and local ONNX embeddings (<code>nomic-embed-text-v1.5</code>)
              run on your machine.
            </li>
            <li>
              <strong>Optional LLM enrichment (local Ollama or BYOK cloud):</strong> The 15-stage
              graph enrichment pipeline and audit enrichment run against local Ollama or your own
              bring-your-own-key (BYOK) cloud API endpoints. Cloud requests go directly from your
              machine to your configured provider without a SourcePrep proxy.
            </li>
          </ul>
        </section>

        <section className="mb-12">
          <h2 className="text-2xl font-semibold text-text mb-4">
            Supported Platforms &amp; Prerequisites
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-sm">
              <thead>
                <tr className="border-b border-border text-text">
                  <th scope="col" className="py-2 pr-6 font-semibold">
                    Requirement
                  </th>
                  <th scope="col" className="py-2 font-semibold">
                    Status / Notes
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border text-text-secondary">
                <tr>
                  <td className="py-2.5 pr-6 font-medium text-text">macOS</td>
                  <td className="py-2.5">Supported (macOS 11+)</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-6 font-medium text-text">Windows</td>
                  <td className="py-2.5">Supported (Windows 10+)</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-6 font-medium text-text">Linux</td>
                  <td className="py-2.5">Planned</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-6 font-medium text-text">Source build toolchain</td>
                  <td className="py-2.5">
                    Python 3.11+, Node.js 20+, and Rust (<code>cargo</code>). Pre-built PyPI
                    packages are not published yet; install from source.
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section className="mb-12">
          <h2 className="text-2xl font-semibold text-text mb-4">Supported MCP Clients</h2>
          <p className="text-text-secondary mb-3">
            <code>prep mcp-config</code> generates client configurations for:
          </p>
          <ul className="list-disc pl-6 space-y-1.5 text-text-secondary">
            <li>Claude Code</li>
            <li>OpenAI Codex</li>
            <li>Cursor</li>
            <li>Devin Desktop (Windsurf)</li>
            <li>Antigravity</li>
            <li>Gemini CLI</li>
            <li>VS Code + GitHub Copilot</li>
          </ul>
        </section>

        <section className="mb-12">
          <h2 className="text-2xl font-semibold text-text mb-4">Setup Path</h2>
          <ol className="list-decimal pl-6 space-y-3 text-text-secondary leading-relaxed">
            <li>
              <Link
                href="/getting-started/installation"
                className="text-primary font-medium hover:underline"
              >
                Installation
              </Link>
              {' '}— Clone the repository, build the Rust extension and dashboard UI, and verify{' '}
              <code>prep --version</code>.
            </li>
            <li>
              <Link
                href="/getting-started/quick-start"
                className="text-primary font-medium hover:underline"
              >
                Quick Start
              </Link>
              {' '}— Start <code>prep serve</code>, index your first repository, inspect{' '}
              <code>prep status</code>, and run a semantic search.
            </li>
            <li>
              Connect your MCP client — Follow{' '}
              <Link href="/mcp/terminal" className="text-primary hover:underline">
                Terminal Agents
              </Link>{' '}
              or{' '}
              <Link href="/mcp/ides" className="text-primary hover:underline">
                IDE Integrations
              </Link>{' '}
              to wire <code>prep mcp</code> into your editor or CLI agent.
            </li>
          </ol>
        </section>

        <section>
          <h2 className="text-2xl font-semibold text-text mb-4">Where to Go Next</h2>
          <ul className="space-y-2.5 text-text-secondary">
            <li>
              <Link href="/dashboard" className="text-primary hover:underline">
                Dashboard Overview
              </Link>
              {' '}— Monitor the 15-stage pipeline, stage views, and inspector tabs.
            </li>
            <li>
              <Link href="/guides/knowledge-scope" className="text-primary hover:underline">
                Knowledge Scope
              </Link>
              {' '}— Curate active files and named scopes for targeted indexing.
            </li>
            <li>
              <Link href="/guides/path-weights" className="text-primary hover:underline">
                Path Weights
              </Link>
              {' '}— Boost or dampen directories in search and graph traversal.
            </li>
            <li>
              <Link href="/how-it-works/compression" className="text-primary hover:underline">
                Context Compression
              </Link>
              {' '}— Structural AST pruning across <code>LOD 0</code>–<code>LOD 5</code> levels of detail.
            </li>
            <li>
              <Link href="/troubleshooting" className="text-primary hover:underline">
                Troubleshooting
              </Link>
              {' '}— Resolve daemon startup, embeddings, MCP connections, and file limit issues.
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
}
