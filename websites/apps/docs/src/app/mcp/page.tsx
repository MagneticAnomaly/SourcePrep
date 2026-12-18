import Link from 'next/link';
import { AnimatedCLI, prepTldrOverviewDemo } from '../../components/cli-demos';
import { AnchorHeading } from '../../components/AnchorHeading';
import { DemoSearchPanel, DemoIndexStatusLoaded, DemoAgentOpsActive } from '../../components/demos';

export const metadata = {
  title: 'MCP Server',
  description: 'Connect SourcePrep to IDEs and terminal coding agents over the Model Context Protocol using 7 local tools.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <Link href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </Link>

        <h1 className="mt-6 text-4xl font-bold tracking-tight">
          MCP Integrations
        </h1>
        <p className="mt-4 text-xl text-text-muted">
          Connect SourcePrep to your favorite AI editors using the Model Context Protocol.
        </p>

        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          <a href="/mcp/ides" className="group block space-y-3 rounded-2xl border border-border bg-surface p-6 hover:border-primary transition-colors">
            <div className="flex items-center justify-between">
              <h3 className="text-xl font-semibold group-hover:text-primary">Agentic IDEs</h3>
              <span className="text-text-muted">→</span>
            </div>
            <p className="text-text-muted">
              Cursor, Devin Desktop (Windsurf), Antigravity, VS Code + GitHub Copilot, and Zed — plus MCP-aware VS Code extensions like Cline.
            </p>
          </a>

          <a href="/mcp/terminal" className="group block space-y-3 rounded-2xl border border-border bg-surface p-6 hover:border-primary transition-colors">
            <div className="flex items-center justify-between">
              <h3 className="text-xl font-semibold group-hover:text-primary">CLI Agents</h3>
              <span className="text-text-muted">→</span>
            </div>
            <p className="text-text-muted">
              Claude Code (primary), OpenAI Codex, and Gemini CLI — connect any MCP-aware command-line agent directly to your local SourcePrep index.
            </p>
          </a>

          <a href="/mcp/paperclip" className="group block space-y-3 rounded-2xl border border-primary/30 bg-primary/5 p-6 hover:border-primary transition-colors sm:col-span-2">
            <div className="flex items-center justify-between">
              <h3 className="text-xl font-semibold group-hover:text-primary">Paperclip Plugin (Alpha)</h3>
              <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-xs font-medium text-amber-500">Alpha</span>
            </div>
            <p className="text-text-muted">
              Give every Paperclip agent structural codebase intelligence. Search, audit, and observation tools plus dashboard widgets — installed as a native Paperclip plugin (alpha; two of its five tools do not work yet).
            </p>
          </a>
        </div>

        <div className="mt-16 prose  max-w-none">
          <AnchorHeading id="what-is-mcp" level="h2">What is MCP?</AnchorHeading>
          <p>
            The <a href="https://modelcontextprotocol.io" target="_blank" className="text-primary hover:underline">Model Context Protocol (MCP)</a> is an open standard that enables AI models to interact with external data and tools.
          </p>
          <p>
            SourcePrep runs a local MCP server that exposes your indexed codebase as 7 tools.
            It supports both <span className="font-semibold text-text">Stdio</span> (recommended for local editors; pass <code>--mode direct</code> to run standalone without the daemon) and <span className="font-semibold text-text">SSE</span> (for remote/containerized setups). Direct mode serves a subset of the tools: <code>prep_impact</code>, <code>prep_audit</code>, and <code>prep_observe</code> need the daemon.
            SourcePrep never edits your source files or runs shell commands; <code>prep_observe</code> and <code>prep_concepts</code> save notes to SourcePrep&apos;s own local store.
            When you connect a CLI agent like Claude Code or Codex, or an IDE like Cursor or Devin Desktop (Windsurf), their internal AI agents gain the ability to:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li><span className="font-semibold text-text">Get Oriented:</span> Call <code>prep</code> with no arguments for ambient context — module structures, hub files, focus areas, and immune-system alerts.</li>
            <li><span className="font-semibold text-text">Search Semantically:</span> Use <code>prep_search</code> to find code by meaning. The query intent is auto-classified (LOCATE, EXPLAIN, RATIONALE, TRACE, EXAMPLE, COMPARE, DISCOVER) so the right index gets queried.</li>
            <li><span className="font-semibold text-text">Code Graph:</span> Use <code>prep_impact</code> to see exact blast radius before editing — what depends on a file or symbol, with stdlib/external noise filtered out.</li>
            <li><span className="font-semibold text-text">Audit Codebase:</span> <code>prep_audit</code> is dual-mode — call with no args for structural findings (coupling, cycles, concept violations), or pass <code>findings</code> to enrich ruff/eslint/semgrep output with structural context. Accepts SARIF in/out. <a href="/guides/codebase-audit" className="text-primary hover:underline">Learn more →</a></li>
            <li><span className="font-semibold text-text">Persistent Memory:</span> Use <code>prep_observe</code> to save cross-session notes that get automatically flagged as <code>[STALE]</code> when the underlying files change.</li>
            <li><span className="font-semibold text-text">Business Rationale:</span> Use <code>prep_concepts</code> to record and query the "why" behind code — design decisions, constraints, and architecture rules. Constraint concepts auto-generate antibodies that surface in ambient context when violated.</li>
            <li><span className="font-semibold text-text">Project Discovery:</span> Use <code>prep_projects</code> to list registered projects with their ids and paths, and check which repositories have Serve over MCP enabled.</li>
          </ul>

          <AnchorHeading id="tools-reference" level="h2">Tools Reference</AnchorHeading>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th className="py-2 pr-4 text-left font-semibold">Tool</th>
                  <th className="py-2 text-left font-semibold">Purpose</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep</td>
                  <td className="py-2 text-xs">Ambient context — module map, hub files, focus areas, immune-system alerts</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_search</td>
                  <td className="py-2 text-xs">Semantic search with auto-classified intent (locate / explain / rationale / trace / example / compare / discover)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_impact</td>
                  <td className="py-2 text-xs">Blast radius analysis — what depends on a file or symbol, with noise filtered</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_audit</td>
                  <td className="py-2 text-xs">Structural findings + lint enrichment (action = scan, antibodies, refactor, verify, report, advise)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_observe</td>
                  <td className="py-2 text-xs">Save / retrieve cross-session notes with stale flags</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep_concepts</td>
                  <td className="py-2 text-xs">Record / query design decisions and constraints; constraint concepts auto-derive antibodies</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">prep_projects</td>
                  <td className="py-2 text-xs">List registered projects with their ids and paths, and check which repositories are served over MCP.</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="not-prose my-8">
            <AnimatedCLI script={prepTldrOverviewDemo} />
          </div>
          <p className="text-sm text-text-muted -mt-4 mb-8 text-center italic">
            Example conversation: an agent calls <code>prep_search</code> and <code>prep_impact</code> to trace a bug.
          </p>

          <AnchorHeading id="live-preview" level="h2">Live Dashboard Preview</AnchorHeading>
          <p className="mt-2 mb-4">
            These are live, interactive previews of the SourcePrep dashboard panels your agents interact with.
          </p>

          <div className="grid gap-6 mt-6 not-prose">
            <div>
              <DemoSearchPanel />
              <p className="text-xs text-text-subtle italic -mt-4">
                Semantic Search Panel — find code by meaning, not keywords.
              </p>
            </div>
            <div>
              <DemoIndexStatusLoaded />
              <p className="text-xs text-text-subtle italic -mt-4">
                Knowledge Status — real-time view of your codebase knowledge.
              </p>
            </div>
            <div>
              <DemoAgentOpsActive />
              <p className="text-xs text-text-subtle italic -mt-4">
                Agent Operations Panel — run controls and last-run status for the HR Agent, Researcher, and Custodian engines.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
