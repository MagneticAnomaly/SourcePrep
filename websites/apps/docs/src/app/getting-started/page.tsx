import type { Metadata } from 'next';
import Link from 'next/link';
import { AnimatedCLI, prepTldrOverviewDemo, auditPrSanityCheckDemo } from '../../components/cli-demos';
import { AnchorHeading } from '../../components/AnchorHeading';
import { DemoIndexStatusLoaded } from '../../components/demos';

export const metadata: Metadata = {
  title: 'Getting Started',
  description:
    'Install SourcePrep, start the local daemon, index your repository, connect an AI editor or terminal agent over MCP, and run your first codebase audit.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <Link href="/" className="text-sm text-text-muted hover:text-primary transition-colors">
          ← Back to Docs
        </Link>

        <h1 className="mt-6 text-4xl font-bold tracking-tight">Getting Started</h1>
        <p className="mt-4 text-xl text-text-muted">
          From zero to structural code intelligence in under 10 minutes.
        </p>

        <div className="mt-12 prose  max-w-none">
          <div className="not-prose mb-12">
             <div className="flex items-start gap-4 p-4 bg-surface border border-border rounded-xl">
               <div className="p-2 bg-primary/10 rounded-lg text-primary">
                 <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-6 h-6"><path d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
               </div>
               <div>
                 <h2 className="font-bold text-text">The &quot;Trust Loop&quot;</h2>
                 <p className="text-sm text-text-muted mt-1">
                   SourcePrep runs locally. You don&apos;t need to create an account or upload code to the cloud to see it work.
                 </p>
               </div>
             </div>
          </div>

          <AnchorHeading id="install" level="h2">1. Install</AnchorHeading>
          <p>
            Desktop installers (<code>.dmg</code> and <code>.msi</code>) at <a href="https://sourceprep.io/download" className="text-primary hover:underline">sourceprep.io/download</a> are currently in closed beta, or you can build from source via <a href="https://github.com/MagneticAnomaly/SourcePrep" className="text-primary hover:underline">MagneticAnomaly/SourcePrep</a>. SourcePrep runs on macOS, Windows, and Linux.
          </p>
          <p className="text-sm text-text-muted">
            See the full <a href="/getting-started/installation" className="text-primary hover:underline">Installation Guide</a> for desktop setup and step-by-step source build instructions.
          </p>

          <AnchorHeading id="start-daemon" level="h2">2. Launch the App</AnchorHeading>
          <p>
            Open SourcePrep from your Applications folder (macOS) or Start Menu (Windows). The desktop app automatically starts the background daemon serving <code>http://localhost:8400/ui</code> and MCP requests.
          </p>
          <div className="not-prose my-6">
            <AnimatedCLI script={prepTldrOverviewDemo} />
          </div>
          <p className="text-sm text-text-muted">
            <em>Alternatively, you can run <code>prep serve</code> from a terminal to serve <code>http://localhost:8400/ui</code>.</em>
          </p>

          <AnchorHeading id="add-repo" level="h2">3. Add Your Repo</AnchorHeading>
          <p>
            In the SourcePrep dashboard, click <span className="font-semibold text-text">+ Add</span> in the left rail and select your project folder. Then click <span className="font-semibold text-text">Initialize Index</span> on the Overview tab to start the first build.
          </p>
          <p className="text-sm text-text-muted mt-2">
            Or via CLI: <code>prep add ~/my-project --name &quot;My Project&quot;</code> followed by <code>prep build</code>. <code>prep build</code> builds the embeddings index only. The Code Graph is built by the pipeline&apos;s Fast Sync group, which you start with Run in the dashboard&apos;s PipelineDock.
          </p>
          <p>
            You&apos;ll see indexing progress in the dashboard.
          </p>
          <div className="not-prose">
            <DemoIndexStatusLoaded />
            <p className="text-xs text-text-subtle italic -mt-2 mb-4">
              Preview of an index status card with chunk counts for Code, Docs, Graph and Total. This card is not part of the current workspace layout; the Overview tab shows index freshness in its Graph Enrichment section.
            </p>
          </div>

          <AnchorHeading id="connect-editor" level="h2">4. Connect Your Editor</AnchorHeading>
          <p>
            SourcePrep works best when connected to an AI code editor via MCP.
          </p>
          
          <div className="grid sm:grid-cols-2 gap-4 not-prose my-6">
            <a href="/mcp/ides" className="block p-4 border border-border rounded-lg hover:border-primary transition-colors">
              <div className="font-bold">Agentic IDEs</div>
              <div className="text-sm text-text-muted">Cursor, Devin Desktop (Windsurf), Antigravity, VS Code + Copilot, Zed</div>
            </a>
            <a href="/mcp/terminal" className="block p-4 border border-border rounded-lg hover:border-primary transition-colors">
              <div className="font-bold">Terminal CLIs</div>
              <div className="text-sm text-text-muted">Claude Code, OpenAI Codex, Gemini CLI</div>
            </a>
          </div>

          <p>
            All of these clients use <span className="font-semibold text-text">stdio</span> (recommended). The MCP config tells your editor to spawn <code>prep mcp</code> as a subprocess &mdash; no URLs to configure. The <code>prep</code> command is installed by the Python wheel.
          </p>
          <p className="text-sm text-text-muted mt-2">
            <em>Advanced: For remote/containerized setups, SourcePrep also supports SSE via the MCP HTTP server at <code>http://localhost:8401/sse</code> (start it with <code>prep mcp --transport http</code>). See the <a href="/mcp" className="text-primary hover:underline">MCP reference</a> for details.</em>
          </p>

          <AnchorHeading id="verify" level="h2">5. Verify</AnchorHeading>
          <p>
            Open your editor&apos;s AI chat (for example, Cursor Agent or Devin Desktop (Windsurf) Cascade) and call:
          </p>
          <blockquote className="border-l-4 border-primary pl-4 italic text-text-muted my-4">
            &quot;prep&quot;
          </blockquote>
          <p>
            The <code>prep</code> tool returns an ambient project baseline: module summaries, the most-connected (hub) files, and your selected focus areas. It&apos;s the best first step after connecting.
          </p>
          <p className="text-sm text-text-muted mt-2">
            Then try a deeper explicit query:
          </p>
          <blockquote className="border-l-4 border-border pl-4 italic text-text-muted my-4">
            &quot;Graph the callers of [Function X] and find where it&apos;s used.&quot;
          </blockquote>
          <p>
            You should see the agent call <code>prep_search</code> with structural tracing and return an expanded graph analysis.
          </p>
          <p className="text-sm text-text-muted mt-2 bg-surface border border-border rounded-lg p-3">
            <span className="font-semibold text-text">Note:</span> Graph expansion requires a trace build. The file watcher rebuilds the trace automatically on file changes. To trigger a manual rebuild, open the dashboard&apos;s <span className="font-semibold text-text">Knowledge Scope</span> tab.
          </p>

          <AnchorHeading id="audit" level="h2">6. Run a Codebase Audit</AnchorHeading>
          <p>
            Once your index is built, try an architectural audit:
          </p>
          <blockquote className="border-l-4 border-primary pl-4 italic text-text-muted my-4">
            &quot;Audit my codebase&quot;
          </blockquote>
          <p>
            The <code>prep_audit</code> tool runs <code>action=&quot;scan&quot;</code> across 4 structural categories (<code>coupling</code>, <code>cycles</code>, <code>hub_concentration</code>, <code>concept_violation</code>) without calling an LLM, while 11 deterministic analyzers run in pipeline stage <code>audit</code> or with <code>prep opportunities --refresh</code>. Scan results are tagged by severity and have no finding IDs. Analyzer findings from the <code>audit</code> stage have IDs such as <code>ARCH-a7b9</code> (a category prefix plus a 4-character hash) and are listed in the dashboard on the Codebase Audit tab of Knowledge Health.
          </p>
          <p className="text-sm text-text-muted mt-2">
            To fix an analyzer finding, give the agent its ID, for example <strong>&quot;fix ARCH-a7b9&quot;</strong>. The AI will call <code>prep_audit</code> with <code>action=&quot;refactor&quot;</code> and that ID to get trace context and an action plan for the affected files.
          </p>
          <p className="text-sm text-text-muted mt-2">
            See the full <a href="/guides/codebase-audit" className="text-primary hover:underline">Codebase Audit Guide</a> for details on all analyzers and the refactor workflow. The animation below is an example agent conversation that calls <code>prep_impact</code> and <code>prep_concepts</code>; it does not call <code>prep_audit</code>.
          </p>
          <div className="not-prose my-6">
            <AnimatedCLI script={auditPrSanityCheckDemo} />
          </div>

          <hr className="my-12 border-border" />

          <AnchorHeading id="next-steps" level="h3">Next Steps</AnchorHeading>
          <ul className="list-disc pl-6 space-y-2">
            <li><a href="/guides/codebase-audit" className="text-primary hover:underline">Codebase Audit Guide</a> &mdash; the 11 analyzers and the refactor workflow, in detail.</li>
            <li><a href="/guides/path-weights" className="text-primary hover:underline">Tune Path Weights</a> to focus the AI on what matters.</li>
            <li><a href="/how-it-works/compression" className="text-primary hover:underline">Context Compression</a> &mdash; structural AST code compression (<code>LOD 0</code>&ndash;<code>LOD 5</code>) built in.</li>
            <li><a href="/troubleshooting" className="text-primary hover:underline">Troubleshooting</a> if something didn&apos;t work.</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
