import type { Metadata } from 'next';
import { AnimatedCLI, prepTldrOverviewDemo } from '../../../components/cli-demos';
import { AnchorHeading } from '../../../components/AnchorHeading';

export const metadata: Metadata = {
  title: 'Quick Start',
  description:
    'Launch SourcePrep, build a local index, connect your MCP client, verify ambient project context, and run an architectural audit.',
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
          The fastest way to get structural context into your AI editor.
        </p>

        <div className="mt-12 prose  max-w-none">
          
          <AnchorHeading id="five-minute-guide" level="h2">The 5-Minute Guide</AnchorHeading>
          
          <div className="space-y-8 mt-6">
            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">1</span>
                Launch SourcePrep
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                Open the SourcePrep desktop app. It automatically starts the background daemon that manages the index and serves requests at <code>http://localhost:8400/ui</code>.
              </p>
              <p className="text-xs text-text-muted ml-8">
                Power users: you can also run <code>prep serve</code> in a terminal.
              </p>
              <div className="ml-8 mt-4">
                <AnimatedCLI script={prepTldrOverviewDemo} />
              </div>
            </div>

            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">2</span>
                Index Your Repo
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                Click <span className="font-semibold text-text">+ Add</span> in the left rail and select your project folder. Then click <span className="font-semibold text-text">Initialize Index</span> on the Overview tab to start the first build.
              </p>
              <p className="text-xs text-text-muted ml-8">
                Or via CLI: <code>prep add ~/my-project</code> followed by <code>prep build</code>. <code>prep build</code> builds the embeddings index only. The Code Graph is built by the pipeline&apos;s Fast Sync group, which you start with Run in the dashboard&apos;s PipelineDock.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">3</span>
                Connect MCP
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                Configure your editor (Cursor, Devin Desktop (Windsurf)) or terminal agent to use the local server, or generate config snippets with <code>prep mcp-config</code>.
              </p>
              <div className="ml-8 grid grid-cols-2 gap-4">
                <a href="/mcp/ides" className="block p-3 border border-border rounded hover:border-primary">
                  <span className="font-semibold text-text">Agentic IDEs Guide →</span>
                  <div className="text-xs text-text-muted mt-1">Cursor, Devin Desktop (Windsurf), Antigravity, VS Code + Copilot, Zed</div>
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
                Select Files &amp; Get Ambient Context
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                In the SourcePrep dashboard, use the <span className="font-semibold text-text">Knowledge Scope</span> tab to select the files and folders you want to work with. Then in your editor&apos;s AI chat, call:
              </p>
              <blockquote className="ml-8 border-l-2 border-primary pl-4 py-1 italic text-text-muted">
                &quot;prep&quot;
              </blockquote>
              <p className="text-sm text-text-muted mt-2 ml-8">
                SourcePrep will feed the AI its ambient project baseline: your hub files, module structures, and focus areas. The AI immediately understands the architecture before you ask your first prompt.
              </p>
              <div className="ml-8 mt-3 bg-surface border border-border p-4 rounded-lg text-sm space-y-3">
                <p className="text-text-muted">
                  <span className="font-semibold text-text">AI:</span> I&apos;ve analyzed the scoped context across modules <code>api/</code>, <code>core/</code>, and <code>services/</code>. The most connected central hub is <code>src/core/engine.py</code>. Ready when you are.
                </p>
              </div>
              <p className="text-sm text-text-muted mt-3 ml-8">
                Now ask your first question &mdash; the AI already knows your architectural context:
              </p>
              <blockquote className="ml-8 border-l-2 border-border pl-4 py-1 italic text-text-muted mt-2">
                &quot;How does the authentication middleware interact with the user service? Trace the calls.&quot;
              </blockquote>
            </div>
            <div>
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs">5</span>
                Audit Your Codebase
              </h3>
              <p className="text-sm text-text-muted mb-2 ml-8">
                Once orienting your agent, safely run a structural audit to find architectural issues, tech debt, and quality gaps &mdash; no LLM required:
              </p>
              <blockquote className="ml-8 border-l-2 border-primary pl-4 py-1 italic text-text-muted">
                &quot;Audit my codebase&quot;
              </blockquote>
              <p className="text-sm text-text-muted mt-2 ml-8">
                The agent calls <code>prep_audit</code>: <code>action=&quot;scan&quot;</code> checks 4 structural categories (<code>coupling</code>, <code>cycles</code>, <code>hub_concentration</code>, <code>concept_violation</code>) without calling an LLM, while 11 deterministic analyzers run in pipeline stage <code>audit</code> or with <code>prep opportunities --refresh</code>. Scan findings are tagged by severity and have no IDs. Analyzer findings from the <code>audit</code> stage have IDs such as <code>ARCH-a7b9</code>. To act on one, give the agent its ID, and it uses <code>action=&quot;refactor&quot;</code> with that ID to generate a plan. See the <a href="/guides/codebase-audit" className="text-primary hover:underline">Codebase Audit Guide</a> for details.
              </p>
            </div>
          </div>

          <hr className="my-12 border-border" />

          <AnchorHeading id="cli-tips" level="h2">Pro Tips</AnchorHeading>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li>
              <span className="font-semibold text-text">Search via CLI:</span> You can test retrieval without an editor using <code>prep search &quot;query&quot;</code>.
            </li>
            <li>
              <span className="font-semibold text-text">Force Rebuild:</span> If you switched branches massively, run <code>prep build</code> to ensure the index is fresh (though the watcher handles this mostly).
            </li>
            <li>
              <span className="font-semibold text-text">Check Status:</span> Run <code>prep status</code> to see index and Code Graph stats.
            </li>
          </ul>

        </div>
      </div>
    </div>
  );
}
