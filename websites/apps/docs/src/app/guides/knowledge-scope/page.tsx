import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoFolderTreeKnowledgeScope } from '../../../components/demos';

export const metadata = {
  title: 'Knowledge Scope',
  description: 'Curate which files and named scopes are embedded for semantic search and context assembly in SourcePrep.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          &larr; Back to Docs
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">Knowledge Scope</h1>
        <p className="mt-4 text-lg text-text-muted">
          Choose which files, folders, and named scopes are included in SourcePrep&apos;s semantic search index.
        </p>

        <div className="mt-10 prose max-w-none">
          <p>
            Include and exclude globs (under <a href="/dashboard/projects" className="text-primary hover:underline">Settings → Sources &amp; Scope</a>) define the files SourcePrep can scan, while <span className="font-semibold text-text">Knowledge Scope</span> controls which subset of those files gets embedded. <a href="/guides/path-weights" className="text-primary hover:underline">Path Weights</a> then adjusts ranking multipliers across the indexed files without triggering a rebuild.
          </p>

          <AnchorHeading id="using-the-dashboard" level="h2">Select files in the dashboard</AnchorHeading>
          <p>
            Open the <span className="font-semibold text-text">Knowledge Scope</span> view in your project workspace. Toggle individual files or whole folders to include or exclude them from semantic indexing:
          </p>

          <div className="not-prose">
            <DemoFolderTreeKnowledgeScope />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: Knowledge Scope folder tree with global selection, named scopes (for example, <code>auth-feature</code>), and inline weight controls.
            </p>
          </div>

          <ul className="mt-4 space-y-2 text-sm text-text-muted list-disc pl-5">
            <li><span className="font-semibold text-text">Select a folder:</span> Includes every file inside it and cleans up redundant child entries automatically.</li>
            <li><span className="font-semibold text-text">Deselect a folder:</span> Removes the folder and all descendants; if a parent folder was selected, sibling paths are preserved cleanly.</li>
            <li><span className="font-semibold text-text">Clear all:</span> Resets selections so the next build indexes all files matching your include/exclude globs.</li>
            <li><span className="font-semibold text-text">Named scopes:</span> Create focused scopes such as <code>auth-feature</code> using <span className="font-semibold text-text">New Scope</span>, then target them by name in <code>prep_search</code> or <code>prep_observe</code> via the <code>scope</code> parameter.</li>
          </ul>
          <p className="mt-3 text-sm text-text-muted">
            After changing scope, click <span className="font-semibold text-text">Build</span> or send <code>POST /projects/&#123;id&#125;/scope/rebuild</code> to re-embed the selection. Automatic rebuilds (<code>auto_rebuild.enabled</code>) default to <code>False</code> and are available on every tier with zero tier paywalls — toggle <span className="font-semibold text-text">Auto-run</span> in the project header if you want scope changes to trigger incremental rebuilds automatically.
          </p>

          <AnchorHeading id="api-usage" level="h2">Manage scope via REST API</AnchorHeading>
          <p>
            Read, replace, incrementally modify, or rebuild a project&apos;s Knowledge Scope over HTTP:
          </p>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 text-sm">
            <code>{`# Read current scope
curl http://localhost:8400/projects/my-project/included_paths

# Replace entire scope
curl -X PUT http://localhost:8400/projects/my-project/included_paths \\
  -H "Content-Type: application/json" \\
  -d '{ "included_paths": ["src", "docs/README.md"] }'

# Add or remove specific paths
curl -X POST http://localhost:8400/projects/my-project/scope/add \\
  -H "Content-Type: application/json" \\
  -d '{ "paths": ["tests/test_auth.py"] }'

curl -X POST http://localhost:8400/projects/my-project/scope/remove \\
  -H "Content-Type: application/json" \\
  -d '{ "paths": ["vendor"] }'

# Trigger a scope rebuild manually
curl -X POST http://localhost:8400/projects/my-project/scope/rebuild`}</code>
          </pre>

          <AnchorHeading id="api-reference" level="h2">Endpoints reference</AnchorHeading>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left">
                  <th scope="col" className="py-2 pr-4 font-semibold">Method &amp; Endpoint</th>
                  <th scope="col" className="py-2 font-semibold">Behavior</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">GET /projects/&#123;id&#125;/included_paths</td>
                  <td className="py-2 text-xs">Returns the list of paths currently in the global Knowledge Scope.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">PUT /projects/&#123;id&#125;/included_paths</td>
                  <td className="py-2 text-xs">Replaces the full scope with deduplicated, sorted paths (<code>&#123; &quot;included_paths&quot;: [...] &#125;</code>).</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">POST /projects/&#123;id&#125;/scope/add</td>
                  <td className="py-2 text-xs">Adds paths to scope (<code>&#123; &quot;paths&quot;: [...] &#125;</code>); adding a parent collapses explicit children.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">POST /projects/&#123;id&#125;/scope/remove</td>
                  <td className="py-2 text-xs">Removes paths and their descendants from scope (<code>&#123; &quot;paths&quot;: [...] &#125;</code>).</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">GET /projects/&#123;id&#125;/scope/status</td>
                  <td className="py-2 text-xs">Returns scope pipeline state, pending changes, and active <code>included_paths</code>.</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">POST /projects/&#123;id&#125;/scope/rebuild</td>
                  <td className="py-2 text-xs">Queues an immediate scope index rebuild for the selected paths (available on all tiers).</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
