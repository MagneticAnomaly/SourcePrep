import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoAgentOpsActive } from '../../../components/demos';

export const metadata = {
  title: 'Paperclip Plugin (Alpha) — SourcePrep Docs',
  description: 'Install and configure the experimental SourcePrep Paperclip plugin (0.1.0) to expose 5 codebase intelligence tools inside Paperclip.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/mcp" className="text-sm text-text-muted">
          ← Back to Integrations
        </a>

        <div className="mt-6 flex flex-wrap items-center gap-3">
          <h1 className="text-4xl font-bold tracking-tight">
            Paperclip Plugin
          </h1>
          <span className="rounded-full bg-amber-500/20 px-2.5 py-1 text-xs font-medium text-amber-500">
            Alpha 0.1.0
          </span>
        </div>
        <p className="mt-4 text-xl text-text-muted">
          Give Paperclip agents codebase context — module maps, dependency graphs, semantic search, and audit findings.
        </p>

        <div className="mt-6 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-text-muted">
          <span className="font-semibold text-text">Alpha status (v0.1.0):</span>{' '}
          The Paperclip plugin is experimental and currently installed from a local SourcePrep checkout. Package names, manifest settings, and tool payloads may change before 1.0.
        </div>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="how-it-works" level="h2">How It Works</AnchorHeading>

          <div className="mt-4 rounded-xl border border-border bg-surface p-6 font-mono text-sm leading-relaxed">
            <div className="text-text-muted">{'# Three-layer architecture'}</div>
            <div className="mt-2">
              <span className="text-primary">Layer 3: Paperclip</span>
              <span className="text-text-muted"> — Manages tasks, issues, and agent schedules.</span>
            </div>
            <div className="text-text-muted ml-4">{'     ↑ pushes tasks to'}</div>
            <div>
              <span className="text-primary">Layer 2: Agent Runtime</span>
              <span className="text-text-muted"> — Executes reasoning steps (Claude, Codex, etc.).</span>
            </div>
            <div className="text-text-muted ml-4">{'     ↑ queries codebase context from'}</div>
            <div>
              <span className="text-primary">Layer 1: SourcePrep</span>
              <span className="text-text-muted"> — Local codebase index, dependency graph, and audit engine.</span>
            </div>
          </div>

          <p className="mt-4">
            The plugin registers 5 tools that proxy directly to your local SourcePrep daemon, exposing pre-indexed embeddings, structural graph dependencies, and file/symbol enrichments without rescanning the repository on every run.
          </p>

          <AnchorHeading id="installation" level="h2">Installation</AnchorHeading>

          <h3 className="text-lg font-semibold mt-6">Prerequisites</h3>
          <ol className="list-decimal pl-6 space-y-2 mt-2">
            <li>
              <span className="font-semibold text-text">SourcePrep daemon running</span> — Install or build SourcePrep per{' '}
              <a href="/getting-started/installation" className="text-primary hover:underline">Installation</a> and ensure the daemon is listening on <code>http://127.0.0.1:8400</code>.
            </li>
            <li>
              <span className="font-semibold text-text">A SourcePrep project</span> — Index your repository:{' '}
              <code>prep add /path/to/your/project</code>
            </li>
            <li>
              <span className="font-semibold text-text">A Paperclip instance</span> — Running at{' '}
              <code>localhost:3100</code> or your Paperclip server URL.
            </li>
          </ol>

          <h3 className="text-lg font-semibold mt-6">Install from Local Checkout</h3>
          <p className="mt-2 text-text-muted text-sm">
            Build and install the plugin from a SourcePrep checkout:
          </p>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 font-mono text-sm text-text">
            <code>{`pnpm paperclipai plugin install ./packages/paperclip-plugin-prep

# Or run the plugin dev server with hot reload:
npx paperclip-plugin-dev-server`}</code>
          </pre>

          <h3 className="text-lg font-semibold mt-6">Configure</h3>
          <p className="mt-2">
            In Paperclip Settings → Plugins → SourcePrep:
          </p>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Setting</th>
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Default</th>
                  <th scope="col" className="py-2 text-left font-semibold">Description</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">daemon_url</td>
                  <td className="py-2 pr-4 text-xs">http://127.0.0.1:8400</td>
                  <td className="py-2 text-xs">SourcePrep daemon base URL</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">project_id</td>
                  <td className="py-2 pr-4 text-xs">(auto-detected)</td>
                  <td className="py-2 text-xs">Default SourcePrep project ID (auto-detected if empty)</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">auto_context</td>
                  <td className="py-2 pr-4 text-xs">true</td>
                  <td className="py-2 text-xs">Automatically attach SourcePrep context to new issues</td>
                </tr>
              </tbody>
            </table>
          </div>

          <AnchorHeading id="tools" level="h2">Tools Reference</AnchorHeading>
          <p className="mt-2">
            Once installed, Paperclip agents receive 5 tools namespaced as <code>prep:*</code>:
          </p>

          <pre className="not-prose mt-4 overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 font-mono text-xs text-text">
{`// Tool call
prep:context({ role: "backend" })

// Response (from local SourcePrep daemon)
[project: my-app]
Modules (4): api/ (auth, billing), core/ (engine, queue), db/ (models), workers/
Hub files:
  src/core/engine.ts (18 dependents)
  src/api/auth.ts (12 dependents)
Active alerts: 0 concept violations`}
          </pre>

          <div className="mt-6 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Tool</th>
                  <th scope="col" className="py-2 text-left font-semibold">What it does</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep:context</td>
                  <td className="py-2 text-xs">Structural overview — modules, hub files, and atlas (supports optional <code>role</code>).</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep:search</td>
                  <td className="py-2 text-xs">Semantic code search with structural trace expansion (supports <code>role</code> and <code>k</code>).</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep:impact</td>
                  <td className="py-2 text-xs">Blast radius analysis — dependents and dependencies for a target <code>file</code>.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">prep:audit</td>
                  <td className="py-2 text-xs">Codebase health findings — tech debt, architecture issues, and opportunities.</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">prep:observe</td>
                  <td className="py-2 text-xs">Save cross-session observations in SourcePrep&apos;s local store.</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="not-prose mt-6">
            <DemoAgentOpsActive />
            <p className="text-xs text-text-subtle italic -mt-2 mb-4">
              Live preview: The three SourcePrep agents (HR, Researcher, Custodian) with managed employee badges.
            </p>
          </div>

          <AnchorHeading id="ui" level="h2">Dashboard Extensions</AnchorHeading>
          <p className="mt-2">
            The plugin registers UI extensions inside the Paperclip dashboard:
          </p>
          <ul className="list-disc pl-6 space-y-2 mt-2">
            <li>
              <span className="font-semibold text-text">Codebase Health Widget</span> — Dashboard widget
              showing readiness score, role count, research runs, and archived items at a glance.
            </li>
            <li>
              <span className="font-semibold text-text">Knowledge Scope Tab</span> — On each agent&apos;s
              detail page, shows which files SourcePrep assigned to that agent&apos;s role scope.
            </li>
            <li>
              <span className="font-semibold text-text">Issue Context Tab</span> — On each issue&apos;s
              detail page, displays SourcePrep structural context linked to audit findings.
            </li>
            <li>
              <span className="font-semibold text-text">Settings Page</span> — Connection status,
              tool reference, and plugin configuration.
            </li>
          </ul>

          <AnchorHeading id="agent-workflow" level="h2">Agent Workflow</AnchorHeading>
          <p className="mt-2">
            Standard call sequence when a Paperclip agent picks up an issue:
          </p>

          <div className="mt-4 space-y-4">
            <div className="flex gap-3">
              <div className="flex-shrink-0 w-8 h-8 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-sm">1</div>
              <div>
                <div className="font-semibold text-text">Agent calls prep:context</div>
                <div className="text-text-muted text-sm">Retrieves module boundaries, hub files, and architecture overview.</div>
              </div>
            </div>
            <div className="flex gap-3">
              <div className="flex-shrink-0 w-8 h-8 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-sm">2</div>
              <div>
                <div className="font-semibold text-text">Agent calls prep:search</div>
                <div className="text-text-muted text-sm">Finds relevant code by meaning with structural trace expansion across imports.</div>
              </div>
            </div>
            <div className="flex gap-3">
              <div className="flex-shrink-0 w-8 h-8 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-sm">3</div>
              <div>
                <div className="font-semibold text-text">Agent calls prep:impact before changes</div>
                <div className="text-text-muted text-sm">Checks reverse dependencies so downstream callers are updated together.</div>
              </div>
            </div>
            <div className="flex gap-3">
              <div className="flex-shrink-0 w-8 h-8 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-sm">4</div>
              <div>
                <div className="font-semibold text-text">Agent calls prep:observe</div>
                <div className="text-text-muted text-sm">Saves cross-session notes for subsequent runs.</div>
              </div>
            </div>
          </div>

          <AnchorHeading id="source" level="h2">Source Code</AnchorHeading>
          <p className="mt-2">
            The plugin source is at{' '}
            <a href="https://github.com/MagneticAnomaly/SourcePrep/tree/main/packages/paperclip-plugin-prep" className="text-primary hover:underline" target="_blank" rel="noopener noreferrer">
              packages/paperclip-plugin-prep
            </a>{' '}
            in the SourcePrep repository and is licensed under Apache-2.0.
          </p>
        </div>
      </div>
    </div>
  );
}
