import type { Metadata } from 'next';
import { AnchorHeading } from '../../../components/AnchorHeading';

export const metadata: Metadata = {
  title: 'Managing Projects',
  description:
    'Add repositories, control MCP serving and background auto-run, curate Knowledge Scope, and configure per-project include patterns and size limits.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/dashboard" className="text-sm text-text-muted hover:text-primary transition-colors">
          ← Dashboard
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">Managing Projects</h1>
        <p className="mt-4 text-xl text-text-muted">
          Register local repositories, control indexing and MCP exposure, and configure per-project
          file filters.
        </p>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="adding-projects" level="h2">Add a project</AnchorHeading>
          <p>
            From the dashboard, click <span className="font-semibold text-text">Add</span> at the
            top of the left project rail, select your repository folder, and confirm the project
            name and index mode (<code>standalone</code>, <code>embedded</code>, or{' '}
            <code>custom</code>).
          </p>
          <p className="text-sm text-text-muted">
            Via CLI: <code>prep add /path/to/repo</code> (run <code>prep build</code> afterward to
            build the embeddings index). <code>prep build</code> does not build the Code Graph. The
            pipeline&apos;s Fast Sync group builds it, and you start the pipeline with Run in the PipelineDock.
          </p>

          <AnchorHeading id="controls" level="h2">Control MCP exposure and builds</AnchorHeading>
          <p>
            Use the controls in the sticky{' '}
            <span className="font-semibold text-text">Project Header</span> and{' '}
            <span className="font-semibold text-text">Pipeline Dock</span> to manage each
            repository:
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted space-y-2">
            <li>
              <span className="font-semibold text-text">Serve over MCP:</span> turn on in the
              Project Header to expose the repository to connected editors and CLI agents. Turn off
              to pause agent access without deleting the index.
            </li>
            <li>
              <span className="font-semibold text-text">Auto-run:</span> toggle in the Pipeline
              Dock to enable or pause automatic rebuilds when the file watcher detects edits.
            </li>
            <li>
              <span className="font-semibold text-text">Run / Pause:</span> start an immediate
              pipeline run for untraced or stale files, or pause an active run.
            </li>
          </ul>
          <p className="text-sm text-text-muted">
            Watch live stage status in the Pipeline Dock (expand with <code>g p</code>) and open{' '}
            <span className="font-semibold text-text">Process Logs</span> in the Project Header for
            stage-by-stage output. For details on each stage, see{' '}
            <a href="/how-it-works/graph-enrichment" className="text-primary hover:underline">
              Graph Enrichment
            </a>
            .
          </p>

          <AnchorHeading id="file-management" level="h2">Curate Knowledge Scope</AnchorHeading>
          <p>
            Open the <span className="font-semibold text-text">Knowledge Scope</span> tab in the
            Project Header (<code>g f</code>) to inspect and steer what enters retrieval:
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted space-y-2">
            <li>
              <span className="font-semibold text-text">Include folders and set weights:</span>{' '}
              check folders in the file tree to include them in the active named scope, or adjust
              path weight multipliers. See the{' '}
              <a href="/guides/path-weights" className="text-primary hover:underline">
                Path Weights Guide
              </a>{' '}
              and{' '}
              <a href="/guides/knowledge-scope" className="text-primary hover:underline">
                Knowledge Scope Guide
              </a>
              .
            </li>
            <li>
              <span className="font-semibold text-text">Inspect Queue and exclude Patterns:</span>{' '}
              use the <span className="font-semibold text-text">Graph Scope</span> pane on the
              right to view untraced or stale files in <code>Queue</code> and review or edit
              exclusion globs in <code>Patterns</code>.
            </li>
            <li>
              <span className="font-semibold text-text">Pin context files:</span> pin key
              architecture docs or reference files from the tree so they stay prioritized during
              context assembly and appear in the <span className="font-semibold text-text">Pinned Files</span>{' '}
              tab.
            </li>
          </ul>

          <AnchorHeading id="project-settings" level="h2">Configure Sources &amp; Scope</AnchorHeading>
          <p>
            Select a project, open <span className="font-semibold text-text">Settings</span> (
            <code>g s</code>), and choose{' '}
            <span className="font-semibold text-text">Sources &amp; Scope</span> under the project
            section. Changes autosave automatically.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted space-y-2">
            <li>
              <span className="font-semibold text-text">Include Patterns:</span> glob allowlist for
              indexed files (for example <code>**/*.py</code> or <code>**/*.ts</code>). Click{' '}
              <span className="font-semibold text-text">Auto-Detect Stack</span> or pick from{' '}
              <span className="font-semibold text-text">Presets</span> to populate patterns for your
              repository&apos;s languages.
            </li>
            <li>
              <span className="font-semibold text-text">Use .gitignore &amp; Exclude Patterns:</span>{' '}
              SourcePrep excludes <code>.gitignore</code> entries by default. Add extra globs (such as{' '}
              <code>**/generated/**</code> or <code>**/*.min.js</code>) to skip files without
              modifying <code>.gitignore</code>.
            </li>
            <li>
              <span className="font-semibold text-text">Size Limits:</span>{' '}
              <code>Max File Size (Index)</code> defaults to <code>500,000</code> bytes (500 KB);
              files above this threshold are summarized rather than fully indexed.{' '}
              <code>Hard Limit (Ignore)</code> defaults to <code>100,000,000</code> bytes (100 MB);
              files above this cap are skipped completely.
            </li>
          </ul>

          <AnchorHeading id="archive-delete" level="h2">Archive or remove a project</AnchorHeading>
          <p>
            Open the <span className="font-semibold text-text">⋯</span> menu in the Project Header
            (or the row menu in the left rail) to <span className="font-semibold text-text">Archive</span>{' '}
            or <span className="font-semibold text-text">Delete</span> a project. Deleting from the
            dashboard unregisters the repository while leaving its on-disk index files intact; to
            delete index files on disk too, run <code>prep remove &lt;project_id&gt; --purge</code>.
          </p>
        </div>
      </div>
    </div>
  );
}
