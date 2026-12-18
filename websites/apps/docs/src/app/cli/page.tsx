import type { Metadata } from 'next';
import Link from 'next/link';
import { AnimatedCLI, prepSearchDemo } from '../../components/cli-demos';
import { AnchorHeading } from '../../components/AnchorHeading';

export const metadata: Metadata = {
  title: 'CLI Reference',
  description:
    'Command-line reference for managing the SourcePrep daemon, building indexes, configuring MCP clients, and querying code from the terminal.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <Link href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </Link>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">CLI Reference</h1>
        <p className="mt-4 text-xl text-text-muted">
          Automate your workflow with the SourcePrep command-line interface.
        </p>

        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          <a
            href="/cli/commands"
            className="block rounded-lg border border-border bg-surface p-6 hover:border-primary transition-colors"
          >
            <h2 className="text-xl font-semibold">Commands</h2>
            <p className="mt-2 text-sm text-text-muted">
              Complete reference for <code>prep serve</code>, <code>build</code>, <code>search</code>, and more.
            </p>
          </a>

          <a
            href="/cli/config"
            className="block rounded-lg border border-border bg-surface p-6 hover:border-primary transition-colors"
          >
            <h2 className="text-xl font-semibold">Configuration</h2>
            <p className="mt-2 text-sm text-text-muted">
              Global storage (<code>registry.db</code>), per-project files (<code>repo_policy.json</code>, <code>.sourceprep/project.json</code>), and environment variables.
            </p>
          </a>
        </div>

        <div className="mt-12 prose  max-w-none">
          <AnchorHeading id="overview" level="h2">Overview</AnchorHeading>
          <p>
            The <code>prep</code> command is installed with the SourcePrep Python package and provides a command-line interface
            for managing the daemon and interacting with your local index.
          </p>
          
          <AnchorHeading id="common-workflows" level="h3">Common Workflows</AnchorHeading>
          <ul className="list-disc pl-5">
            <li>
              <span className="font-semibold text-text">Running the Server:</span> <code>prep serve</code> (Required for Dashboard & server-mode MCP)
            </li>
            <li>
              <span className="font-semibold text-text">Adding &amp; Indexing Projects:</span> <code>prep add .</code> followed by <code>prep build</code>
            </li>
            <li>
              <span className="font-semibold text-text">Querying &amp; Debugging:</span> <code>prep status</code>, <code>prep search &quot;query&quot;</code>, and <code>prep context &quot;query&quot;</code>
            </li>
          </ul>

          <div className="not-prose my-8">
            <AnimatedCLI script={prepSearchDemo} />
          </div>
        </div>
      </div>
    </div>
  );
}
