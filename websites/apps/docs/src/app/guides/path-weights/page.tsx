import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoFolderTreePathWeights } from '../../../components/demos';

export const metadata = {
  title: 'Path Weights',
  description: 'Adjust search ranking per file or folder with 0.0–2.0 path weights in Knowledge Scope or via REST API.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">Path Weights</h1>
        <p className="mt-4 text-lg text-text-muted">
          Boost or suppress specific files and folders in search results without rebuilding your index.
        </p>

        <div className="mt-10 prose max-w-none">
          <AnchorHeading id="what-are-path-weights" level="h2">How path weights work</AnchorHeading>
          <p>
            Path weights multiply semantic similarity scores at query time using the most-specific override configured for each path (from file path up through parent folders to the default <code>1.0</code>):
          </p>
          <pre className="rounded-lg bg-surface-raised border border-border p-4 text-sm">
            <code>{`# Specificity resolution for src/auth/login.py:
src/auth/login.py -> src/auth/ -> src/ -> default (1.0)

# Scoring formula:
final_score = base_score * role_weight * path_weight`}</code>
          </pre>
          <ul className="mt-4 space-y-2 text-sm text-text-muted list-disc pl-5">
            <li>Applied at query time — no index rebuild required.</li>
            <li>Range: <code>0.0</code> (suppresses results) to <code>2.0</code> (doubles score). Default is <code>1.0</code>.</li>
            <li>Persisted in <code>repo_policy.json</code> inside the project&apos;s index directory.</li>
          </ul>

          <AnchorHeading id="using-the-dashboard" level="h2">Set weights in the dashboard</AnchorHeading>
          <p>
            Open <span className="font-semibold text-text">Knowledge Scope</span> on the <span className="font-semibold text-text">Global</span> scope. Each row in the folder tree shows an inline <code>×N.N</code> path-weight button on the right (alongside the colored indexing status dot for <code>indexed</code>, <code>pending</code>, <code>ignored</code>, or <code>error</code>). Click any <code>×N.N</code> value to override it inline; named scopes show inherited weights read-only.
          </p>

          <div className="not-prose">
            <DemoFolderTreePathWeights />
            <p className="text-xs text-text-subtle italic -mt-4">
              Path-weight controls inside <code>FolderTreePanel</code>: <code>src/core</code> is boosted (×1.5), <code>src/utils</code> and <code>tests</code> are suppressed (×0.7 and ×0.3), and <code>docs/README.md</code> is boosted (×1.8). Inherited weights display in italic.
            </p>
          </div>

          <ul className="mt-4 space-y-2 text-sm text-text-muted list-disc pl-5">
            <li><span className="font-mono text-success bg-success/10 px-1.5 py-0.5 rounded">×1.5</span> — green tint indicates a boost (&gt; 1.0).</li>
            <li><span className="font-mono text-warning bg-warning/10 px-1.5 py-0.5 rounded">×0.5</span> — amber tint indicates suppression (&lt; 1.0).</li>
            <li><span className="font-mono text-text-subtle/40 px-1.5 py-0.5">×1.0</span> — muted text indicates the default weight (no override).</li>
            <li><em>italic</em> — weight is inherited from a parent folder rather than set on that row.</li>
          </ul>

          <AnchorHeading id="api-usage" level="h2">Set weights via REST API</AnchorHeading>
          <p>
            Read or update weights directly via <code>/projects/&#123;id&#125;/path_weights</code> (values are clamped to <code>0.0–2.0</code>):
          </p>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-surface-raised border border-border p-4 text-sm">
            <code>{`# Set path weights
curl -X PUT http://localhost:8400/projects/my-project/path_weights \\
  -H "Content-Type: application/json" \\
  -d '{
    "path_weights": {
      "src/core/": 1.5,
      "src/tests/": 0.3,
      "vendor/": 0.0,
      "README.md": 1.8
    }
  }'

# Get current weights
curl http://localhost:8400/projects/my-project/path_weights`}</code>
          </pre>

          <div className="mt-6 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left">
                  <th scope="col" className="py-2 pr-4 font-semibold">Method &amp; Endpoint</th>
                  <th scope="col" className="py-2 font-semibold">Behavior</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">PUT /projects/&#123;id&#125;/path_weights</td>
                  <td className="py-2 text-xs">Sets path weights (<code>&#123; &quot;path_weights&quot;: &#123; &quot;path&quot;: weight &#125; &#125;</code>), clamped to <code>0.0–2.0</code> and saved to <code>repo_policy.json</code>.</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">GET /projects/&#123;id&#125;/path_weights</td>
                  <td className="py-2 text-xs">Returns the current path-weight overrides for the project.</td>
                </tr>
              </tbody>
            </table>
          </div>

          <AnchorHeading id="common-patterns" level="h2">Common patterns</AnchorHeading>
          <ul className="mt-3 space-y-2 text-sm text-text-muted list-disc pl-5">
            <li><span className="font-semibold text-text">Prioritize core business logic:</span> <code>&quot;src/core/&quot;: 1.5</code>, <code>&quot;src/utils/&quot;: 0.8</code>, <code>&quot;tests/&quot;: 0.3</code></li>
            <li><span className="font-semibold text-text">Suppress vendored or generated files:</span> <code>&quot;vendor/&quot;: 0.0</code>, <code>&quot;generated/&quot;: 0.0</code></li>
            <li><span className="font-semibold text-text">Boost onboarding documentation:</span> <code>&quot;docs/&quot;: 1.8</code>, <code>&quot;README.md&quot;: 2.0</code></li>
          </ul>

          <AnchorHeading id="project-scope" level="h2">Include and exclude globs</AnchorHeading>
          <p className="text-sm text-text-muted">
            Path weights only rank files that are already indexed. To control which file extensions and directories SourcePrep walks or ignores before indexing, configure <span className="font-semibold text-text">Include Patterns</span> and <span className="font-semibold text-text">Exclude Patterns</span> under <a href="/dashboard/projects" className="text-primary hover:underline">Settings → Sources &amp; Scope</a>, or curate individual folders with <a href="/guides/knowledge-scope" className="text-primary hover:underline">Knowledge Scope</a>.
          </p>
        </div>
      </div>
    </div>
  );
}
