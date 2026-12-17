import { AnimatedCLI, prepTldrOverviewDemo } from '../../components/cli-demos';
import { AnchorHeading } from '../../components/AnchorHeading';

export const metadata = {
  title: 'MCP Integrations — SourcePrep Docs',
  description: 'Connect SourcePrep to AI IDEs and CLI coding agents over the Model Context Protocol using 7 local MCP tools.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-4xl font-bold tracking-tight">
          MCP Integrations
        </h1>
        <p className="mt-4 text-xl text-text-muted">
          Connect SourcePrep to your AI coding editors and terminal agents over the Model Context Protocol.
        </p>

        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          <a href="/mcp/ides" className="group block space-y-3 rounded-2xl border border-border bg-surface p-6 hover:border-primary transition-colors">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-semibold group-hover:text-primary">Agentic IDEs</h2>
              <span className="text-text-muted">→</span>
            </div>
            <p className="text-text-muted">
              Cursor, Devin Desktop (Windsurf), Antigravity, VS Code + GitHub Copilot, Zed, and Cline.
            </p>
          </a>

          <a href="/mcp/terminal" className="group block space-y-3 rounded-2xl border border-border bg-surface p-6 hover:border-primary transition-colors">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-semibold group-hover:text-primary">CLI Agents</h2>
              <span className="text-text-muted">→</span>
            </div>
            <p className="text-text-muted">
              Claude Code, OpenAI Codex, and Gemini CLI — connect command-line coding agents directly to your local SourcePrep index.
            </p>
          </a>

          <a href="/mcp/paperclip" className="group block space-y-3 rounded-2xl border border-primary/30 bg-primary/5 p-6 hover:border-primary transition-colors sm:col-span-2">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-semibold group-hover:text-primary">Paperclip Plugin</h2>
              <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-xs font-medium text-amber-500">Alpha</span>
            </div>
            <p className="text-text-muted">
              Experimental plugin (0.1.0) exposing 5 wrapper tools, dashboard widgets, and issue context inside Paperclip.
            </p>
          </a>
        </div>

        <div className="mt-16 prose max-w-none">
          <AnchorHeading id="what-is-mcp" level="h2">What is MCP?</AnchorHeading>
          <p>
            The <a href="https://modelcontextprotocol.io" target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">Model Context Protocol (MCP)</a> is an open standard that lets AI models query external tools and context providers.
          </p>
          <p>
            SourcePrep runs a local MCP server exposing 7 production tools over <span className="font-semibold text-text">Stdio</span> (default for local editors: <code>prep mcp</code>) and <span className="font-semibold text-text">SSE</span> (<code>prep mcp --transport sse --port 8401</code> / <code>GET /mcp/sse</code>).
            SourcePrep never edits your source files or runs shell commands; <code>prep_observe</code> and <code>prep_concepts</code> save notes to SourcePrep&apos;s own local store.
          </p>
          <p>
            When you connect Claude Code, OpenAI Codex, Cursor, or Devin Desktop (Windsurf), agents can call:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li><span className="font-semibold text-text">Ambient Context (<code>prep</code>):</span> Returns module maps, hub files, focus areas, and concept alerts at the start of a task.</li>
            <li><span className="font-semibold text-text">Semantic Search (<code>prep_search</code>):</span> Finds code by meaning and auto-classifies query intent (<code>locate</code>, <code>explain</code>, <code>rationale</code>, <code>trace</code>, <code>example</code>, <code>compare</code>, <code>discover</code>).</li>
            <li><span className="font-semibold text-text">Code Graph (<code>prep_impact</code>):</span> Computes reverse dependencies and blast radius before edits, filtering stdlib and external noise.</li>
            <li><span className="font-semibold text-text">Codebase Audit (<code>prep_audit</code>):</span> Runs structural scans (<code>coupling</code>, <code>cycles</code>, <code>hub_concentration</code>, <code>concept_violation</code>) or enriches external lint findings (ruff, eslint, semgrep, SARIF) with graph context. <a href="/guides/codebase-audit" className="text-primary hover:underline">Learn more →</a></li>
            <li><span className="font-semibold text-text">Session Notes (<code>prep_observe</code>):</span> Reads and saves cross-session notes in SourcePrep&apos;s local SQLite store, automatically flagged <code>[STALE]</code> when referenced files change.</li>
            <li><span className="font-semibold text-text">Architecture Concepts (<code>prep_concepts</code>):</span> Queries and records design decisions, rationale, and constraint rules in SourcePrep&apos;s local SQLite store.</li>
            <li><span className="font-semibold text-text">Project Discovery (<code>prep_projects</code>):</span> Lists every registered repository and whether <strong>Serve over MCP</strong> is enabled, useful when switching repos or finding a <code>project_id</code>.</li>
          </ul>

          <AnchorHeading id="tools-reference" level="h2">Tools Reference</AnchorHeading>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Tool</th>
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Access</th>
                  <th scope="col" className="py-2 text-left font-semibold">Purpose</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep</td>
                  <td className="py-2 pr-4 text-xs">Read-only</td>
                  <td className="py-2 text-xs">Ambient context — module map, hub files, focus areas, and alerts</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_search</td>
                  <td className="py-2 pr-4 text-xs">Read-only</td>
                  <td className="py-2 text-xs">Semantic search with auto-classified intent (locate / explain / rationale / trace / example / compare / discover)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_impact</td>
                  <td className="py-2 pr-4 text-xs">Read-only</td>
                  <td className="py-2 text-xs">Blast radius analysis — what depends on a file or symbol, with noise filtered</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_audit</td>
                  <td className="py-2 pr-4 text-xs">Read-only</td>
                  <td className="py-2 text-xs">Structural findings + lint enrichment (<code>action</code> = <code>scan</code>, <code>antibodies</code>, <code>refactor</code>, <code>verify</code>, <code>report</code>, <code>advise</code>, <code>roadmap</code>)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_observe</td>
                  <td className="py-2 pr-4 text-xs">Local SQLite store</td>
                  <td className="py-2 text-xs">Save and retrieve cross-session notes with automatic stale flags</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_concepts</td>
                  <td className="py-2 pr-4 text-xs">Local SQLite store</td>
                  <td className="py-2 text-xs">Record and query design decisions and constraints</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">prep_projects</td>
                  <td className="py-2 pr-4 text-xs">Read-only</td>
                  <td className="py-2 text-xs">List registered projects and whether Serve over MCP is enabled</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="not-prose my-8">
            <AnimatedCLI script={prepTldrOverviewDemo} />
          </div>
          <p className="text-sm text-text-muted -mt-4 mb-8 text-center italic">
            Example agent session using SourcePrep MCP context and semantic search tools.
          </p>
        </div>
      </div>
    </div>
  );
}
