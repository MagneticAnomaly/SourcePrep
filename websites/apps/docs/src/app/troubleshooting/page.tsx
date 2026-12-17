import type { Metadata } from 'next';
import Link from 'next/link';
import { AnchorHeading } from '../../components/AnchorHeading';
import { DemoLogConsolePipeline } from '../../components/demos';

export const metadata: Metadata = {
  title: 'Troubleshooting',
  description:
    'Diagnose and fix daemon startup, local embeddings, search coverage, MCP client connections, pipeline logs, and file size limits in SourcePrep.',
};

export default function TroubleshootingPage() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="max-w-4xl mx-auto px-6 py-16">
        <div className="mb-12">
          <h1 className="text-4xl font-bold tracking-tight text-text mb-4">Troubleshooting</h1>
          <p className="text-lg text-text-secondary">
            Fixes for daemon startup, embeddings, search coverage, MCP setup, and file limits.
          </p>
        </div>

        <section className="mb-12 space-y-8">
          <AnchorHeading id="daemon">Daemon &amp; Startup</AnchorHeading>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              prep serve fails to bind port 8400
            </h3>
            <p className="text-text-secondary mb-3">
              Another process or an existing <code>prep serve</code> instance is already listening on
              port <code>8400</code>.
            </p>
            <p className="text-text-secondary mb-3">
              Inspect port <code>8400</code> and stop the conflicting process, or start the daemon on
              another port:
            </p>
            <pre className="bg-surface-elevated border border-border rounded-md p-3 text-sm font-mono text-text-secondary overflow-x-auto">
              <code>{`# macOS: check what is listening on 8400
lsof -i :8400

# Windows: check what is listening on 8400
netstat -ano | findstr :8400

# Or run the daemon on an alternate port
prep serve --port 8405`}</code>
            </pre>
            <p className="text-text-secondary mt-3">
              If you change the port, pass <code>--daemon http://127.0.0.1:8405</code> to{' '}
              <code>prep mcp</code> or regenerate your client config with{' '}
              <code>prep mcp-config</code>.
            </p>
          </div>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              Dashboard will not load at 127.0.0.1:8400/ui
            </h3>
            <p className="text-text-secondary mb-3">
              The background daemon is stopped or failed during startup.
            </p>
            <p className="text-text-secondary">
              Run <code>prep serve</code> in a terminal, check for port or database errors in the
              output, and open <code>http://127.0.0.1:8400/ui</code>.
            </p>
          </div>
        </section>

        <section className="mb-12 space-y-8">
          <AnchorHeading id="embeddings">Embeddings &amp; Models</AnchorHeading>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              Native embeddings fail or Ollama returns connection errors
            </h3>
            <p className="text-text-secondary mb-3">
              SourcePrep uses local ONNX embeddings (<code>nomic-embed-text-v1.5</code> via{' '}
              <code>NativeEmbedder</code>) by default with no Ollama server required. Connection
              errors occur when <code>llm_config.embedding.source</code> is set to{' '}
              <code>ollama</code> while the Ollama service is stopped or missing the configured
              model.
            </p>
            <ul className="list-disc pl-6 space-y-2 text-text-secondary mb-3">
              <li>
                Check your active setting with{' '}
                <code>prep config llm_config.embedding.source</code>.
              </li>
              <li>
                To switch back to the built-in ONNX embedder, run{' '}
                <code>prep config llm_config.embedding.source native</code> (or select{' '}
                <strong>Native ONNX</strong> under <strong>Settings → AI Models</strong>).
              </li>
              <li>
                If you intentionally use Ollama, verify <code>ollama serve</code> is running and
                that a supported embedding model such as <code>nomic-embed-text</code> or{' '}
                <code>manutic/nomic-embed-code</code> appears in <code>ollama list</code>.
              </li>
            </ul>
          </div>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              Initial embedding feels slow or appears stuck
            </h3>
            <p className="text-text-secondary mb-3">
              Computing initial CPU embeddings across a large codebase takes time when first
              indexing, or when running an isolated in-process session instead of the persistent
              daemon.
            </p>
            <p className="text-text-secondary">
              Keep <code>prep serve</code> running so embeddings persist incrementally in SQLite. In
              default server mode (<code>prep mcp</code>), embedding executes inside{' '}
              <code>prep serve</code> at <code>http://127.0.0.1:8400</code>, so check the daemon
              terminal output or the <strong>Process Logs</strong> tab in the Right Auxiliary Pane.
              To inspect embedder logs directly in an in-process session, run{' '}
              <code>prep mcp --mode direct --debug</code>.
            </p>
          </div>
        </section>

        <section className="mb-12 space-y-8">
          <AnchorHeading id="search">Search &amp; Coverage</AnchorHeading>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              prep search returns no results or prep coverage shows sample data
            </h3>
            <p className="text-text-secondary mb-3">
              The repository has not been indexed yet, or <code>prep coverage</code> could not reach
              the local daemon. When offline or when the coverage endpoint is unavailable,{' '}
              <code>prep coverage</code> falls back to sample data.
            </p>
            <pre className="bg-surface-elevated border border-border rounded-md p-3 text-sm font-mono text-text-secondary overflow-x-auto">
              <code>{`# Confirm the daemon is running and check index counts
prep status

# Build or refresh the local index from the repo root
prep build

# Re-check symbol coverage against the live daemon
prep coverage`}</code>
            </pre>
          </div>
        </section>

        <section className="mb-12 space-y-8">
          <AnchorHeading id="indexing">Indexing &amp; File Watching</AnchorHeading>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              Recent edits are missing from search results
            </h3>
            <p className="text-text-secondary mb-3">
              Automatic file watching runs inside <code>prep serve</code>. If the daemon is stopped
              or you run <code>prep mcp --mode direct</code> without a background server, changes on
              disk are not watched automatically.
            </p>
            <p className="text-text-secondary">
              Start <code>prep serve</code> for continuous incremental indexing, or run{' '}
              <code>prep build</code> manually from the repository root. Use{' '}
              <code>prep mcp --mode direct --debug</code> when troubleshooting direct in-process
              indexing.
            </p>
          </div>
        </section>

        <section className="mb-12 space-y-8">
          <AnchorHeading id="mcp">MCP Connections</AnchorHeading>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              AI coding tool cannot see SourcePrep tools or selects the wrong project
            </h3>
            <p className="text-text-secondary mb-3">
              In default server mode (<code>prep mcp</code>), <code>--auto</code> defaults to{' '}
              <code>True</code> and resolves the repository from the launch working directory via{' '}
              <code>http://127.0.0.1:8400</code>. If your client launches MCP servers outside the
              repository root or against a custom daemon port, auto-detection fails.
            </p>
            <p className="text-text-secondary mb-3">
              Generate a project-pinned configuration with explicit daemon and project flags, then
              restart the MCP client:
            </p>
            <pre className="bg-surface-elevated border border-border rounded-md p-3 text-sm font-mono text-text-secondary overflow-x-auto">
              <code>{`prep mcp-config --mode project --project <project_id> --daemon http://127.0.0.1:8400`}</code>
            </pre>
          </div>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              Devin Desktop (Windsurf) ignores project-local MCP JSON
            </h3>
            <p className="text-text-secondary mb-3">
              <code>Devin Desktop (Windsurf)</code> reads its MCP server configuration from the user
              config path rather than a repository-local <code>.windsurf/mcp.json</code> file.
            </p>
            <p className="text-text-secondary">
              Write the <code>mcpServers</code> block to{' '}
              <code>~/.codeium/windsurf/mcp_config.json</code> (or run <code>prep mcp-config</code>{' '}
              and copy the generated config), then reload <code>Devin Desktop (Windsurf)</code>. See{' '}
              <Link href="/mcp/ides" className="text-primary hover:underline">
                IDE Integrations
              </Link>{' '}
              for all supported clients.
            </p>
          </div>
        </section>

        <section className="mb-12 space-y-8">
          <AnchorHeading id="performance">Performance &amp; Pipeline Logs</AnchorHeading>

          <div>
            <p className="text-text-secondary mb-4">
              Inspect stage execution, model calls, and errors in the <strong>Process Logs</strong>{' '}
              tab of the dashboard Right Auxiliary Pane (shortcut <code>g l</code>, or the{' '}
              <strong>Process Logs</strong> button in the Project Header).
            </p>
            <DemoLogConsolePipeline />
          </div>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              Enrichment stalls or cloud concurrency stays low
            </h3>
            <p className="text-text-secondary mb-3">
              Adaptive AIMD concurrency discovery backed off on provider rate limits or locked onto
              an outdated ceiling.
            </p>
            <p className="text-text-secondary">
              Open <strong>AI Gateway → wrench icon → Reset</strong> in the dashboard (or call{' '}
              <code>POST /compute/concurrency/clear?node_id=cloud:default_ollama</code>) to reset
              the concurrency ceiling. See{' '}
              <Link href="/guides/concurrency-discovery" className="text-primary hover:underline">
                LLM Concurrency Discovery
              </Link>{' '}
              and{' '}
              <Link href="/dashboard" className="text-primary hover:underline">
                Dashboard Overview
              </Link>
              .
            </p>
          </div>
        </section>

        <section className="mb-12 space-y-8">
          <AnchorHeading id="files">File Size &amp; Scope Limits</AnchorHeading>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              Large source files are skipped during indexing
            </h3>
            <p className="text-text-secondary mb-3">
              Files exceeding per-project size thresholds are skipped to prevent generated bundles
              or data dumps from stalling AST parsing.
            </p>
            <p className="text-text-secondary">
              Adjust the thresholds per project in the dashboard under{' '}
              <strong>Settings → Sources &amp; Scope → Size Limits</strong> (
              <code>Max File Size (Index)</code> defaults to <code>500 KB</code>;{' '}
              <code>Hard Limit (Ignore)</code> defaults to <code>100 MB</code>). See{' '}
              <Link href="/dashboard/projects" className="text-primary hover:underline">
                Managing Projects
              </Link>
              .
            </p>
          </div>

          <div>
            <h3 className="text-lg font-semibold text-text mb-2">
              Expected files or directories are excluded
            </h3>
            <p className="text-text-secondary mb-3">
              Files match <code>.gitignore</code>, <code>.prepignore</code>, or custom{' '}
              <strong>Include Patterns</strong> / <strong>Exclude Patterns</strong>.
            </p>
            <p className="text-text-secondary">
              Review <strong>Settings → Sources &amp; Scope → Include Patterns</strong> and{' '}
              <strong>Exclude Patterns</strong> in the dashboard, or adjust active files in{' '}
              <Link href="/guides/knowledge-scope" className="text-primary hover:underline">
                Knowledge Scope
              </Link>
              .
            </p>
          </div>
        </section>

        <section className="pt-8 border-t border-border">
          <h2 className="text-2xl font-semibold text-text mb-4">More Help</h2>
          <ul className="space-y-2 text-text-secondary">
            <li>
              <a href="https://sourceprep.io/faq" className="text-primary hover:underline">
                Frequently Asked Questions
              </a>
              {' '}— Answers on privacy, licensing, and local vs. BYOK models.
            </li>
            <li>
              <a href="https://sourceprep.io/support" className="text-primary hover:underline">
                SourcePrep Support
              </a>
              {' '}— Issue tracker, troubleshooting intake, and community channels.
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
}
