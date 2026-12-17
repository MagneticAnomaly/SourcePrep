import type { Metadata } from 'next';
import { AnimatedIDE, ideLoadingSkeletonDemo } from '../../components/cli-demos';
import { AnchorHeading } from '../../components/AnchorHeading';
import {
  DemoIndexStatusLoaded,
  DemoTraceCoverage,
  DemoGraphEnrichmentPipelineRunning,
  DemoSearchPanelFullDemo,
  DemoAgentOpsActive,
  DemoRoadmapPanel,
  DemoActivityHeatmapMixed,
} from '../../components/demos';

export const metadata: Metadata = {
  title: 'Dashboard',
  description:
    'Tour of the SourcePrep WorkspaceShell dashboard: project rail, ProjectHeader, 15-stage PipelineDock, stage views, auxiliary inspector, and settings.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted hover:text-primary transition-colors">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-4xl font-bold tracking-tight">Dashboard Guide</h1>
        <p className="mt-4 text-xl text-text-muted">
          A tour of the SourcePrep desktop dashboard — project rail, ProjectHeader,
          15-stage PipelineDock, stage views, and auxiliary inspector for monitoring
          your index, searching code, and tuning the engine.
        </p>

        <div className="mt-12 prose  max-w-none">

          <AnchorHeading id="overview" level="h2">Overview</AnchorHeading>
          <p>
            The dashboard runs inside <span className="font-semibold text-text">WorkspaceShell</span>:
            a collapsible left Project Rail with <span className="font-semibold text-text">+ Add</span>,
            a sticky <span className="font-semibold text-text">ProjectHeader</span> with{' '}
            <span className="font-semibold text-text">Serve over MCP</span>,{' '}
            <span className="font-semibold text-text">Process Logs</span>, and view tabs
            (<span className="font-semibold text-text">Overview</span>,{' '}
            <span className="font-semibold text-text">Knowledge Scope</span>,{' '}
            <span className="font-semibold text-text">Explore</span>,{' '}
            <span className="font-semibold text-text">Knowledge Health</span>),
            and a collapsible <span className="font-semibold text-text">PipelineDock</span> with{' '}
            <span className="font-semibold text-text">Auto-run</span>,{' '}
            <span className="font-semibold text-text">Run / Pause</span>, and 15 stages
            across <span className="font-semibold text-text">Sync</span>,{' '}
            <span className="font-semibold text-text">Enrich</span>, and{' '}
            <span className="font-semibold text-text">Finalize</span>.
          </p>

          <p className="text-sm text-text-muted italic">
            See the live SourcePrep dashboard for the full integrated workspace. The component
            previews below use the same UI components the desktop dashboard renders.
          </p>

          <AnchorHeading id="panel-categories" level="h2">Workspace areas</AnchorHeading>
          <p>
            Views and controls are organized into four functional areas across{' '}
            <code>WorkspaceShell</code>:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li><span className="font-semibold text-text">Overview &amp; Health:</span> Knowledge Status, PipelineDock progress, Knowledge Activity, Roadmap, and Audit.</li>
            <li><span className="font-semibold text-text">Knowledge Scope:</span> Directory tree, active scope selection, Path Weights, and scope rebuilds.</li>
            <li><span className="font-semibold text-text">Explore:</span> Semantic Search, Search Results, Context Output, Code-Graph Coverage, Concepts, and Architecture.</li>
            <li><span className="font-semibold text-text">Auxiliary &amp; Ops:</span> Process Logs, Agent Operations, AI Gateway status, and Project / Global Settings.</li>
          </ul>

          <AnchorHeading id="key-panels" level="h2">Key views</AnchorHeading>
          <p className="text-sm text-text-muted">
            Switch between these views from the <code>ProjectHeader</code> tabs and right-hand auxiliary pane.
          </p>

          <AnchorHeading id="index-status" level="h3" className="text-xl font-semibold mt-8 mb-2">Knowledge Status</AnchorHeading>
          <p className="text-sm">
            Shown on the <span className="font-semibold text-text">Overview</span> tab — file counts, coverage,
            last build, and stale-file count so you can see whether the index reflects your latest edits.
          </p>
          <div className="not-prose">
            <DemoIndexStatusLoaded />
            <p className="text-xs text-text-subtle italic -mt-4">
              Knowledge Status — chunks indexed, embedding model, last build, and freshness at a glance.
            </p>
          </div>

          <AnchorHeading id="code-graph-coverage" level="h3" className="text-xl font-semibold mt-8 mb-2">Code-Graph Coverage</AnchorHeading>
          <p className="text-sm">
            Accessible under <span className="font-semibold text-text">Overview</span> and{' '}
            <span className="font-semibold text-text">Explore</span> — inventory of which files made it into the
            structural code graph, which are queued or excluded, and which need re-tracing via the Untraced and Stale tabs.
          </p>
          <div className="not-prose">
            <DemoTraceCoverage />
            <p className="text-xs text-text-subtle italic -mt-4">
              Code-Graph Coverage — manage the inventory of indexed files.
            </p>
          </div>

          <AnchorHeading id="pipeline" level="h3" className="text-xl font-semibold mt-8 mb-2">PipelineDock</AnchorHeading>
          <p className="text-sm">
            Lives in the collapsible <span className="font-semibold text-text">PipelineDock</span> and{' '}
            <span className="font-semibold text-text">Overview</span> tab — visualizes the 15-stage enrichment pipeline
            (Sync → Enrich → Finalize) with <span className="font-semibold text-text">Auto-run</span> and{' '}
            <span className="font-semibold text-text">Run / Pause</span> controls. For a full breakdown of what
            each stage does and why,
            see <a href="/how-it-works/graph-enrichment" className="text-primary hover:underline">How It Works → Graph Enrichment</a>.
          </p>
          <div className="not-prose">
            <DemoGraphEnrichmentPipelineRunning />
            <p className="text-xs text-text-subtle italic -mt-4">
              Pipeline progress — every stage visible with live progress and provenance.
            </p>
          </div>

          <AnchorHeading id="search-context" level="h3" className="text-xl font-semibold mt-8 mb-2">Search &amp; Context</AnchorHeading>
          <p className="text-sm">
            Available in the <span className="font-semibold text-text">Explore</span> tab and Search modal — runs queries
            against the index, streams matching chunks, and previews assembled context alongside budget and trace expansion options.
          </p>
          <div className="not-prose">
            <DemoSearchPanelFullDemo />
            <p className="text-xs text-text-subtle italic -mt-4">
              Search panel — find code by meaning, with the assembled context preview alongside.
            </p>
          </div>

          <AnchorHeading id="agent-ops" level="h3" className="text-xl font-semibold mt-8 mb-2">Agent Operations</AnchorHeading>
          <p className="text-sm">
            Opened from the <span className="font-semibold text-text">Serve over MCP</span> / Agent Ops view — tracks connected
            MCP editors, active project bindings, and tool-call activity when multiple agents run concurrently.
          </p>
          <div className="not-prose">
            <DemoAgentOpsActive />
            <p className="text-xs text-text-subtle italic -mt-4">
              Agent Operations — live connections, scope, and throughput per agent.
            </p>
          </div>

          <AnchorHeading id="roadmap" level="h3" className="text-xl font-semibold mt-8 mb-2">Roadmap</AnchorHeading>
          <p className="text-sm">
            Found under <span className="font-semibold text-text">Knowledge Health</span> — LLM-synthesized roadmap derived from
            your codebase, open tickets, and recent commits with bi-directional GitHub sync.
          </p>
          <div className="not-prose">
            <DemoRoadmapPanel />
            <p className="text-xs text-text-subtle italic -mt-4">
              Roadmap — synthesized milestones, sprint suggestions, and burndown.
            </p>
          </div>

          <AnchorHeading id="activity" level="h3" className="text-xl font-semibold mt-8 mb-2">Activity Heatmap</AnchorHeading>
          <p className="text-sm">
            Displayed on the <span className="font-semibold text-text">Overview</span> tab — year-view of indexing and enrichment
            activity per day to spot dormant areas and incremental-rebuild spikes.
          </p>
          <div className="not-prose">
            <DemoActivityHeatmapMixed />
            <p className="text-xs text-text-subtle italic -mt-4">
              Activity Heatmap — daily indexing + enrichment volume across the year.
            </p>
          </div>

          <AnchorHeading id="settings" level="h2">Settings</AnchorHeading>
          <p>
            Settings is split into <span className="font-semibold text-text">Project Settings</span>{' '}
            (<span className="font-semibold text-text">Sources &amp; Scope</span>,{' '}
            <span className="font-semibold text-text">Trace &amp; Indexing</span>,{' '}
            <span className="font-semibold text-text">Deep Analysis</span>, and{' '}
            <span className="font-semibold text-text">Danger Zone</span>) and{' '}
            <span className="font-semibold text-text">Global Settings</span>{' '}
            (<span className="font-semibold text-text">AI Models</span>,{' '}
            <span className="font-semibold text-text">Appearance</span>,{' '}
            <span className="font-semibold text-text">Chunking &amp; Embeddings</span>,{' '}
            <span className="font-semibold text-text">Pipeline Defaults</span>,{' '}
            <span className="font-semibold text-text">License</span>, and{' '}
            <span className="font-semibold text-text">Integrations</span>).
          </p>

          <AnchorHeading id="agent-live" level="h2">What it looks like with an agent attached</AnchorHeading>
          <p className="text-sm">
            With the dashboard running and an MCP-aware editor connected, your agent operates
            against the same panels you see — using SourcePrep&apos;s context to navigate the
            codebase while you watch progress in real time.
          </p>
          <div className="not-prose my-6">
            <AnimatedIDE script={ideLoadingSkeletonDemo} />
          </div>
          <p className="text-xs text-text-muted text-center italic -mt-2">
            An agent live-editing UI code with SourcePrep&apos;s structural context loaded alongside the IDE.
          </p>

          <AnchorHeading id="learn-more" level="h2">Learn more</AnchorHeading>
          <ul className="list-disc pl-6 space-y-2">
            <li><a href="/dashboard/projects" className="text-primary hover:underline">Managing projects</a> — adding repos, scope control, per-project settings.</li>
            <li><a href="/how-it-works/graph-enrichment" className="text-primary hover:underline">Graph Enrichment</a> — what the 15 pipeline stages do.</li>
            <li><a href="/how-it-works/code-graph" className="text-primary hover:underline">Code Graph</a> — the structural backbone the dashboard surfaces.</li>
          </ul>

        </div>
      </div>
    </div>
  );
}
