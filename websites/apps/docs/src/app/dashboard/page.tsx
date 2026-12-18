import type { Metadata } from 'next';
import Link from 'next/link';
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
        <Link href="/" className="text-sm text-text-muted hover:text-primary transition-colors">
          ← Back to Docs
        </Link>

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
            across <span className="font-semibold text-text">Fast Sync</span>,{' '}
            <span className="font-semibold text-text">Deep Enrichment</span>, and{' '}
            <span className="font-semibold text-text">Finalize</span>.
          </p>

          <p className="text-sm text-text-muted italic">
            See the live SourcePrep dashboard for the full integrated workspace. The component
            previews below come from the shared UI library and show sample data. The pipeline and
            search previews use components the dashboard renders. The other previews are not part
            of the current workspace layout, and each section says so.
          </p>

          <AnchorHeading id="panel-categories" level="h2">Workspace areas</AnchorHeading>
          <p>
            Views and controls are organized into four functional areas across{' '}
            <code>WorkspaceShell</code>:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li><span className="font-semibold text-text">Overview &amp; Health:</span> The Overview tab (Graph Enrichment, Knowledge Scope, Agent Operations, and Recent Agent Calls) and the Knowledge Health tab (Codebase Audit, Opportunities, and Concepts).</li>
            <li><span className="font-semibold text-text">Knowledge Scope:</span> Directory tree, active scope selection, Path Weights, and scope rebuilds.</li>
            <li><span className="font-semibold text-text">Explore:</span> Search, Code Graph Explorer, Codebase Atlas, and Architecture.</li>
            <li><span className="font-semibold text-text">Auxiliary &amp; Ops:</span> Process Logs, Agent Operations, AI Gateway status, and Project / Global Settings.</li>
          </ul>

          <AnchorHeading id="key-panels" level="h2">Key views</AnchorHeading>
          <p className="text-sm text-text-muted">
            Switch between these views from the <code>ProjectHeader</code> tabs and right-hand auxiliary pane.
          </p>

          <AnchorHeading id="index-status" level="h3" className="text-xl font-semibold mt-8 mb-2">Knowledge Status</AnchorHeading>
          <p className="text-sm">
            This status card is not part of the current workspace layout. In the live app, the{' '}
            <span className="font-semibold text-text">Overview</span> tab shows index freshness in its
            Graph Enrichment section. The preview below shows the card with sample data.
          </p>
          <div className="not-prose">
            <DemoIndexStatusLoaded />
            <p className="text-xs text-text-subtle italic -mt-4">
              Status card preview: chunk counts for Code, Docs, Graph and Total, with a status badge.
            </p>
          </div>

          <AnchorHeading id="code-graph-coverage" level="h3" className="text-xl font-semibold mt-8 mb-2">Code-Graph Coverage</AnchorHeading>
          <p className="text-sm">
            In the live app, coverage is on the <span className="font-semibold text-text">Knowledge Scope</span> tab, in the{' '}
            <span className="font-semibold text-text">Graph Scope</span> pane. Its Queue tab lists untraced and stale files,
            and its Patterns tab lists exclude patterns. The panel previewed below is not part of the current workspace layout.
          </p>
          <div className="not-prose">
            <DemoTraceCoverage />
            <p className="text-xs text-text-subtle italic -mt-4">
              Coverage panel preview with Queue and Excluded tabs, shown with sample data.
            </p>
          </div>

          <AnchorHeading id="pipeline" level="h3" className="text-xl font-semibold mt-8 mb-2">PipelineDock</AnchorHeading>
          <p className="text-sm">
            Lives in the collapsible <span className="font-semibold text-text">PipelineDock</span> and{' '}
            <span className="font-semibold text-text">Overview</span> tab — visualizes the 15-stage enrichment pipeline
            (Fast Sync → Deep Enrichment → Finalize) with <span className="font-semibold text-text">Auto-run</span> and{' '}
            <span className="font-semibold text-text">Run / Pause</span> controls. For a full breakdown of what
            each stage does and why,
            see <a href="/how-it-works/graph-enrichment" className="text-primary hover:underline">How It Works → Graph Enrichment</a>.
          </p>
          <div className="not-prose">
            <DemoGraphEnrichmentPipelineRunning />
            <p className="text-xs text-text-subtle italic -mt-4">
              Pipeline preview with sample data. It is static, so nothing runs.
            </p>
          </div>

          <AnchorHeading id="search-context" level="h3" className="text-xl font-semibold mt-8 mb-2">Search &amp; Context</AnchorHeading>
          <p className="text-sm">
            Available on the <span className="font-semibold text-text">Explore</span> tab, under Search. It runs queries
            against the index and lists the matching chunks. <span className="font-semibold text-text">Assemble context</span> generates
            a bounded, source-cited prompt buffer, using the Chunks (k), Max Chars and inclusion options.
          </p>
          <div className="not-prose">
            <DemoSearchPanelFullDemo />
            <p className="text-xs text-text-subtle italic -mt-4">
              Search panel preview with the context options below it. No results or context are shown.
            </p>
          </div>

          <AnchorHeading id="agent-ops" level="h3" className="text-xl font-semibold mt-8 mb-2">Agent Operations</AnchorHeading>
          <p className="text-sm">
            In the live app, the <span className="font-semibold text-text">Overview</span> tab has an Agent Operations section
            that shows Served over MCP, Calls (24h), Median latency and Observations, followed by Recent Agent Calls.
            The panel previewed below is a different component and is not part of the current workspace layout.
          </p>
          <div className="not-prose">
            <DemoAgentOpsActive />
            <p className="text-xs text-text-subtle italic -mt-4">
              Agent engines panel preview: HR Agent, Researcher and Custodian rows with sample last-run data.
            </p>
          </div>

          <AnchorHeading id="roadmap" level="h3" className="text-xl font-semibold mt-8 mb-2">Roadmap</AnchorHeading>
          <p className="text-sm">
            The Roadmap panel is not part of the current workspace layout. The daemon has a roadmap API,
            and the preview below shows the panel with sample data.
          </p>
          <div className="not-prose">
            <DemoRoadmapPanel />
            <p className="text-xs text-text-subtle italic -mt-4">
              Roadmap panel preview with sample roadmap items.
            </p>
          </div>

          <AnchorHeading id="activity" level="h3" className="text-xl font-semibold mt-8 mb-2">Activity Heatmap</AnchorHeading>
          <p className="text-sm">
            This heatmap is not part of the current workspace layout. The preview below shows
            12 weeks of sample daily activity, colored by embeddings and graph volume.
          </p>
          <div className="not-prose">
            <DemoActivityHeatmapMixed />
            <p className="text-xs text-text-subtle italic -mt-4">
              Knowledge Activity preview: 12 weeks of sample daily embeddings and graph activity.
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
            An example agent chat that diagnoses a silent invite button using <code>prep_search</code> and <code>prep_impact</code>.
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
