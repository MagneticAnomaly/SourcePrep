import type { Metadata } from 'next';
import { AnchorHeading } from '../../components/AnchorHeading';
import { DemoGraphEnrichmentPipelineRunning } from '../../components/demos';

export const metadata: Metadata = {
  title: 'Dashboard — SourcePrep Docs',
  description:
    'Architecture of the SourcePrep desktop dashboard: project rail, project header, 15-stage pipeline dock, stage views, auxiliary inspector, and settings.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted hover:text-primary transition-colors">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-4xl font-bold tracking-tight">Dashboard</h1>
        <p className="mt-4 text-xl text-text-muted">
          How the SourcePrep workspace surfaces index freshness, pipeline progress, scope control,
          and agent activity alongside your editor.
        </p>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="workspace-model" level="h2">Workspace model</AnchorHeading>
          <p>
            The dashboard opens as a secondary window beside your IDE or terminal, whether in a
            browser tab (<code>prep ui</code> at <code>http://localhost:8400/ui</code>) or inside
            the desktop app. Rather than an arrangeable grid of widgets, every project shares a
            fixed three-zone layout designed to answer three questions at a glance: whether the
            index is fresh, whether the pipeline is running or stuck, and what connected MCP agents
            are receiving.
          </p>

          <AnchorHeading id="left-rail" level="h2">Left project rail</AnchorHeading>
          <p>
            The left rail lists every registered repository, its local path, and an activity dot
            indicating whether it is served over MCP. Above the list sits the{' '}
            <span className="font-semibold text-text">Add</span> button for registering a new
            repository.
          </p>
          <p>
            The rail footer holds three global controls: the{' '}
            <span className="font-semibold text-text">AI Gateway</span> status pill (showing active
            model workers and opening the gateway inspector), the{' '}
            <span className="font-semibold text-text">Settings</span> trigger (<code>g s</code> in
            the browser or <code>⌘,</code> in the desktop app), and a three-way theme switch (Dark,
            Light, System).
          </p>

          <AnchorHeading id="header-and-pipeline" level="h2">
            Project header and pipeline dock
          </AnchorHeading>
          <p>
            Selecting a repository anchors a sticky{' '}
            <span className="font-semibold text-text">Project Header</span> at the top of the
            workspace. It houses navigation between the four stage views alongside the three daily
            per-project controls:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">Serve over MCP:</span> toggles whether
              connected AI clients can query this repository.
            </li>
            <li>
              <span className="font-semibold text-text">Process Logs:</span> opens or closes the
              right auxiliary pane on live daemon logs and shows the active alert count.
            </li>
            <li>
              <span className="font-semibold text-text">Overflow menu (⋯):</span> holds infrequent
              lifecycle actions including scheduling priority, pipeline mode, codebase archeology,
              archiving, and deletion.
            </li>
          </ul>
          <p>
            Directly below the header sits the collapsible{' '}
            <span className="font-semibold text-text">Pipeline Dock</span> (toggle with{' '}
            <code>g p</code>). Its minified bar shows the{' '}
            <span className="font-semibold text-text">Run / Pause</span> control, the{' '}
            <span className="font-semibold text-text">Auto-run</span> toggle for background
            rebuilds, completion counts across the three stage groups (
            <code>Fast Sync → Deep Enrichment → Finalize</code>), and the current freshness badge.
            Expanding the dock reveals all 15 pipeline stages and their provenance. For what each
            stage computes, see{' '}
            <a href="/how-it-works/graph-enrichment" className="text-primary hover:underline">
              How It Works → Graph Enrichment
            </a>
            .
          </p>

          <div className="not-prose">
            <DemoGraphEnrichmentPipelineRunning />
            <p className="text-xs text-text-subtle italic -mt-4">
              Expanded Pipeline Dock: 15 stages organized across Sync, Enrich, and Finalize.
            </p>
          </div>

          <AnchorHeading id="stage-views" level="h2">Primary stage views</AnchorHeading>
          <p>
            The header switches the main stage across four views (or press <code>g</code> followed
            by <code>o</code>, <code>f</code>, <code>e</code>, or <code>h</code>):
          </p>

          <div className="not-prose overflow-x-auto my-6">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b border-border text-left">
                  <th scope="col" className="py-2 pr-4 font-semibold text-text">View</th>
                  <th scope="col" className="py-2 pr-4 font-semibold text-text">Sub-views</th>
                  <th scope="col" className="py-2 font-semibold text-text">Purpose</th>
                </tr>
              </thead>
              <tbody className="text-text-muted divide-y divide-border/50">
                <tr>
                  <td className="py-2.5 pr-4 font-medium text-text align-top">Overview</td>
                  <td className="py-2.5 pr-4 align-top">None</td>
                  <td className="py-2.5 align-top">
                    Freshness and enrichment progress bars, pending file queue, active Knowledge
                    Scope summary, Agent Operations metrics, quick search jump bar, and recent MCP
                    calls.
                  </td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-4 font-medium text-text align-top">Knowledge Scope</td>
                  <td className="py-2.5 pr-4 align-top">Folder tree, Graph Scope, Pinned Files</td>
                  <td className="py-2.5 align-top">
                    Named scope switcher, folder inclusion checkboxes, retrieval path weights,
                    queued/excluded file inspection, and pinned context files.
                  </td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-4 font-medium text-text align-top">Explore</td>
                  <td className="py-2.5 pr-4 align-top">
                    Search, Code Graph Explorer, Codebase Atlas, Architecture, Subsystem Blueprints
                    (when archeology is enabled)
                  </td>
                  <td className="py-2.5 align-top">
                    Run semantic queries with assembled context previews, inspect caller/callee
                    graphs, read module summaries, and view architecture diagrams.
                  </td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-4 font-medium text-text align-top">Knowledge Health</td>
                  <td className="py-2.5 pr-4 align-top">Codebase Audit, Opportunities, Concepts</td>
                  <td className="py-2.5 align-top">
                    Inspect architectural findings, ranked improvement opportunities, and recorded
                    design constraints or immune-system rules.
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <AnchorHeading id="auxiliary-pane" level="h2">Right auxiliary pane</AnchorHeading>
          <p>
            The right auxiliary pane slides in beside the main stage (or as an overlay on narrow
            viewports) so diagnostics stay one click away without leaving your current view. It
            contains four tabs:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">Process Logs:</span> live stream of daemon,
              indexing, and LLM stage output (shortcut: <code>g l</code>).
            </li>
            <li>
              <span className="font-semibold text-text">AI Gateway:</span> active model slots,
              worker load, and token budget usage.
            </li>
            <li>
              <span className="font-semibold text-text">Inspector:</span> details for the currently
              selected Concept or Pinned Files list.
            </li>
            <li>
              <span className="font-semibold text-text">MCP Setup:</span> copy-ready configuration
              snippets for Claude Code, OpenAI Codex, Gemini CLI, Cursor, Devin Desktop (Windsurf),
              Antigravity, VS Code + GitHub Copilot, Zed, and Cline.
            </li>
          </ul>

          <AnchorHeading id="settings" level="h2">Settings</AnchorHeading>
          <p>
            Settings opens as a full-screen overlay divided into project-scoped configuration (for
            the currently selected repository) and daemon-wide global configuration. Most fields
            autosave as you edit them.
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">Project pages:</span>{' '}
              <code>Sources &amp; Scope</code> (include/exclude globs, stack auto-detection,{' '}
              <code>.gitignore</code> handling, file size limits), <code>Trace &amp; Indexing</code>
              , <code>Deep Analysis</code>, and <code>Danger Zone</code> (scoped rebuilds and index
              resets).
            </li>
            <li>
              <span className="font-semibold text-text">Global pages:</span> <code>AI Models</code>{' '}
              (endpoints, presets, and slot assignments), <code>Appearance</code>,{' '}
              <code>Chunking &amp; Embeddings</code>, <code>Pipeline Defaults</code>,{' '}
              <code>License</code>, and <code>Integrations</code>.
            </li>
          </ul>

          <AnchorHeading id="learn-more" level="h2">Related pages</AnchorHeading>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <a href="/dashboard/projects" className="text-primary hover:underline">
                Managing Projects
              </a>
              : adding repositories, adjusting scope, and tuning file size limits.
            </li>
            <li>
              <a href="/how-it-works/graph-enrichment" className="text-primary hover:underline">
                Graph Enrichment
              </a>
              : details on the 15 pipeline stages.
            </li>
            <li>
              <a href="/guides/knowledge-scope" className="text-primary hover:underline">
                Knowledge Scope Guide
              </a>
              : creating named scopes and assigning them to roles.
            </li>
          </ul>
        </div>
      </div>
    </div>
  );
}
