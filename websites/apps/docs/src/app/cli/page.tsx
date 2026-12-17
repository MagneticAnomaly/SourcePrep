import type { Metadata } from 'next';
import { AnchorHeading } from '../../components/AnchorHeading';

export const metadata: Metadata = {
  title: 'CLI Reference',
  description: 'Command-line interface reference for managing the SourcePrep daemon, indexes, MCP config, and project settings.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">CLI Reference</h1>
        <p className="mt-4 text-xl text-text-muted">
          Manage the SourcePrep daemon, project indexes, and MCP configuration from your terminal.
        </p>

        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          <a
            href="/cli/commands"
            className="block rounded-lg border border-border bg-surface p-6 hover:border-primary transition-colors"
          >
            <h2 className="text-xl font-semibold">Commands</h2>
            <p className="mt-2 text-sm text-text-muted">
              Reference for <code>prep serve</code>, <code>prep add</code>, <code>prep build</code>, <code>prep search</code>, and all subcommands.
            </p>
          </a>

          <a
            href="/cli/config"
            className="block rounded-lg border border-border bg-surface p-6 hover:border-primary transition-colors"
          >
            <h2 className="text-xl font-semibold">Configuration</h2>
            <p className="mt-2 text-sm text-text-muted">
              Daemon state in <code>registry.db</code>, per-project <code>repo_policy.json</code>, and environment variables.
            </p>
          </a>
        </div>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="overview" level="h2">Overview</AnchorHeading>
          <p>
            The <code>prep</code> CLI ships with the desktop app and source wheel installs. It
            communicates with the local daemon on <code>http://127.0.0.1:8400</code> by default.
          </p>

          <AnchorHeading id="common-workflows" level="h3">Common Workflows</AnchorHeading>
          <ul className="list-disc pl-5">
            <li>
              <span className="font-semibold text-text">Start the daemon:</span> <code>prep serve</code>
            </li>
            <li>
              <span className="font-semibold text-text">Register and index a repo:</span>{' '}
              <code>prep add .</code> then <code>prep build</code>
            </li>
            <li>
              <span className="font-semibold text-text">Inspect status and query:</span>{' '}
              <code>prep status</code>, <code>prep search &quot;query&quot;</code>, and <code>prep context &quot;query&quot;</code>
            </li>
          </ul>

          <pre className="overflow-x-auto text-sm mt-6"><code>{`$ prep status
Project Status: a1b2c3d4
● Embeddings Index: Ready (4,521 chunks)
● Code Graph: Ready (892 nodes, 2,341 edges)

$ prep search "authentication middleware" --limit 5
$ prep context "explain token validation" --max-chars 8000 --raw`}</code></pre>
        </div>
      </div>
    </div>
  );
}
