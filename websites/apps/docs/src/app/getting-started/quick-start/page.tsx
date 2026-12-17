import { AnchorHeading } from '../../../components/AnchorHeading';

export const metadata = {
  title: 'Quick Start — SourcePrep Docs',
  description: 'Start the SourcePrep daemon, index a repository, connect your AI editor over MCP, and run your first query and structural audit.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/getting-started" className="text-sm text-text-muted">
          ← Getting Started
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">Quick Start</h1>
        <p className="mt-4 text-lg text-text-muted">
          Start the SourcePrep daemon, build your first project index, and connect an AI editor or terminal agent over MCP.
        </p>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="walkthrough" level="h2">Step-by-step walkthrough</AnchorHeading>

          <div className="space-y-8 mt-6">
            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">1</span>
                Launch SourcePrep
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                Start the local background daemon from your terminal (or open the desktop app once installed). The daemon serves the dashboard UI at <code>http://localhost:8400/ui</code> and handles indexing and MCP queries.
              </p>
              <pre className="ml-8 overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 text-xs">
                <code>prep serve</code>
              </pre>
            </div>

            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">2</span>
                Add and index your repository
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                Click <span className="font-semibold text-text">+ Add</span> in the dashboard&apos;s left rail and select your repository folder, or initialize and run the initial build from the CLI:
              </p>
              <pre className="ml-8 overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 text-xs">
                <code>{`prep add /path/to/my-project --name "MyProject"
prep build`}</code>
              </pre>
              <p className="text-sm text-text-muted mt-2 ml-8">
                <code>prep build</code> builds the structural trace graph and local ONNX embeddings. Once the initial build finishes and <span className="font-semibold text-text">Auto-run</span> is enabled, the file watcher keeps the index up to date on subsequent edits automatically. For large branch switches or exclusion-rule changes, run <code>prep build</code> (or trigger a rebuild from the dashboard).
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">3</span>
                Connect MCP to your AI tool
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                Print ready-to-paste config snippets with <code>prep mcp-config</code> or follow the setup guide for your editor or terminal agent:
              </p>
              <pre className="ml-8 mb-4 overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 text-xs">
                <code>{`# Print setup snippets for supported clients
prep mcp-config --ide claude-code
prep mcp-config --ide cursor`}</code>
              </pre>
              <div className="ml-8 grid sm:grid-cols-2 gap-4 not-prose">
                <a href="/mcp/ides" className="block p-3 border border-border rounded hover:border-primary">
                  <span className="font-semibold text-text">Agentic IDEs Guide →</span>
                  <div className="text-xs text-text-muted mt-1">Cursor, Devin Desktop (Windsurf), Antigravity, VS Code + GitHub Copilot, Zed, Cline</div>
                </a>
                <a href="/mcp/terminal" className="block p-3 border border-border rounded hover:border-primary">
                  <span className="font-semibold text-text">Terminal CLI Guide →</span>
                  <div className="text-xs text-text-muted mt-1">Claude Code, OpenAI Codex, Gemini CLI</div>
                </a>
              </div>
            </div>

            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">4</span>
                Review Knowledge Scope and get ambient context
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                In the dashboard, open <span className="font-semibold text-text">Knowledge Scope</span> to verify which directories are indexed and pin critical files if needed. Then ask your connected AI agent to call <code>prep</code>:
              </p>
              <blockquote className="ml-8 border-l-2 border-primary pl-4 py-1 italic text-text-muted">
                &quot;Run prep to orient on this project, then explain how requests flow from API routes into the task scheduler.&quot;
              </blockquote>
              <pre className="ml-8 mt-3 overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 text-xs">
                <code>{`[project: MyProject]
Modules (5): api/ (routes, auth), core/ (engine, queue), services/ (pipeline), db/, cli/
Hub files:
  src/core/engine.py (24 dependents)
  src/api/routes.py (16 dependents)
Active alerts: 0 concept violations`}</code>
              </pre>
            </div>

            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">5</span>
                Run a structural audit
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                Once the agent is oriented, ask it to run a structural scan using <code>prep_audit</code> — this step does not call an LLM and queries your trace graph directly for coupling, dependency cycles, hub concentration, and concept violations:
              </p>
              <blockquote className="ml-8 border-l-2 border-primary pl-4 py-1 italic text-text-muted">
                &quot;Run prep_audit to check for circular dependencies or hub bottlenecks.&quot;
              </blockquote>
              <p className="text-sm text-text-muted mt-2 ml-8">
                To run the full set of 11 deterministic analyzers or generate markdown reports, trigger the <code>audit</code> pipeline stage from the dashboard or read prioritized findings from the CLI with <code>prep opportunities</code>. See the <a href="/guides/codebase-audit" className="text-primary hover:underline">Codebase Audit guide</a> for details.
              </p>
            </div>
          </div>

          <hr className="my-12 border-border" />

          <AnchorHeading id="cli-tips" level="h2">Useful CLI checks</AnchorHeading>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li>
              <span className="font-semibold text-text">Search from your terminal:</span> Test semantic retrieval directly with <code>prep search &quot;query&quot;</code>.
            </li>
            <li>
              <span className="font-semibold text-text">Rebuild after large branch switches:</span> Run <code>prep build</code> to sync the index when switching across major branches.
            </li>
            <li>
              <span className="font-semibold text-text">Check project health:</span> Run <code>prep status</code> to inspect index stats, build state, and trace coverage.
            </li>
          </ul>
        </div>
      </div>
    </div>
  );
}
