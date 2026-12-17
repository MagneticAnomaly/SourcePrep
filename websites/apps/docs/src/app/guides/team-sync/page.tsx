import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoSyncStatusUpToDate } from '../../../components/demos';

export const metadata = {
  title: 'Team Sync Guide (Planned)',
  description: 'Planned CI/CD team context sync architecture using S3-compatible object storage and prep sync-headless.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          Syncing Team Context (BYOC)
        </h1>

        <div className="mt-4 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-text-muted">
          <span className="font-semibold text-text">Planned — Not Yet Generally Available:</span>{' '}
          Team Sync and prebuilt headless CI container images are planned for upcoming <strong>Team</strong> and <strong>Enterprise</strong> releases and are not published yet.{' '}
          The <code>TeamSyncConfig</code> schema, <code>.sourceprep/team_config.json</code> loader, and <code>prep sync-headless</code> CLI subcommand are present in source as early scaffolding.
        </div>

        <p className="mt-4 text-lg text-text-muted">
          When released on the <strong>Team</strong> and <strong>Enterprise</strong> tiers, a headless indexing job will let your CI/CD pipeline build the trace graph once on merges to <code>main</code> so developers download the shared index and only enrich local deltas.
        </p>

        <hr className="my-8 border-border" />

        {/* ── How it works ─────────────────────────────────── */}
        <AnchorHeading id="how-it-works" level="h2">How it works</AnchorHeading>

        <ol className="mt-4 list-decimal list-inside space-y-2 text-text-muted">
          <li><strong>Build once:</strong> A headless CI/CD job runs <code>prep sync-headless</code> after merges to <code>main</code>, producing the enriched trace graph, embeddings, and module clusters.</li>
          <li><strong>Store in your object storage:</strong> The index artifacts upload to your S3-compatible object storage (Cloudflare R2, AWS S3, MinIO, or Azure Blob via S3 gateway).</li>
          <li><strong>Sync locally:</strong> Developer clients check the configured endpoint on startup or poll interval and download the latest index snapshot.</li>
          <li><strong>Delta only:</strong> Local edits are enriched using the developer&apos;s local LLM or BYOK key and merged at query time over the shared baseline.</li>
        </ol>

        <div className="not-prose">
          <DemoSyncStatusUpToDate />
          <p className="text-xs text-text-subtle italic -mt-4">
            UI preview: The Sync Status Card displaying a synced team index commit hash and timestamp.
          </p>
        </div>

        <div className="mt-6 rounded-lg border border-border bg-surface p-4 text-sm text-text-muted">
          <span className="font-semibold text-text">Source content handling:</span>{' '}
          <code>TeamSyncConfig.strip_source_content</code> defaults to <code>False</code>. By default, raw source <code>content</code> in index artifacts (<code>documents.json</code>) is included in sync uploads to your team&apos;s object storage. Even when set to <code>true</code>, current headless CI upload scaffolding does not yet strip source content until client-side hydration is implemented.
        </div>

        <hr className="my-8 border-border" />

        {/* ── Setup Workflow ───────────────────────────────── */}
        <AnchorHeading id="quick-start" level="h2">Planned CI + Object Storage Setup</AnchorHeading>

        <AnchorHeading id="create-bucket" level="h3">1. Configure Object Storage</AnchorHeading>
        <p className="mt-2 text-text-muted">
          Provision an S3-compatible object storage location such as{' '}
          <a href="https://developers.cloudflare.com/r2/" className="text-primary hover:underline" target="_blank" rel="noopener noreferrer">
            Cloudflare R2
          </a>
          , AWS S3, or MinIO, and generate a read/write access key pair for CI plus read-only credentials for developers.
        </p>

        <AnchorHeading id="run-headless" level="h3">2. Run Headless Indexing in CI</AnchorHeading>
        <p className="mt-2 text-text-muted">
          In a CI environment where <code>prep</code> is installed from source (prebuilt container images are not yet published), pass storage and LLM credentials through environment variables:
        </p>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-surface-raised p-4 text-xs font-mono text-text border border-border">
{`export PREP_S3_ENDPOINT="https://<account-id>.r2.cloudflarestorage.com"
export PREP_S3_BUCKET="prep-team-indexes"
export PREP_S3_ACCESS_KEY="<ci-access-key>"
export PREP_S3_SECRET_KEY="<ci-secret-key>"
export OPENAI_API_KEY="<byok-key>"

prep sync-headless \\
  --repo-path . \\
  --branch main \\
  --model-provider openai \\
  --model-name gpt-4.1-mini \\
  --embedder native`}
        </pre>
        <p className="mt-2 text-text-muted text-sm">
          By default, <code>prep sync-headless</code> runs incrementally and only re-processes changed, added, or deleted files. Pass <code>--full</code> to force a complete rebuild.
        </p>

        <AnchorHeading id="connect-team" level="h3">3. Commit Team Configuration</AnchorHeading>
        <p className="mt-2 text-text-muted">
          Commit non-secret sync settings in <code>.sourceprep/team_config.json</code> (never commit access keys or API keys):
        </p>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-surface-raised p-4 text-xs font-mono text-text border border-border">
{`{
  "format_version": 1,
  "enforcement": {
    "mode": "warn"
  },
  "sync": {
    "enabled": true,
    "s3_endpoint": "https://<account-id>.r2.cloudflarestorage.com",
    "s3_bucket": "prep-team-indexes",
    "s3_prefix": "my-repo-name",
    "poll_interval_minutes": 30,
    "strip_source_content": false
  }
}`}
        </pre>
        <p className="mt-4 text-text-muted">
          Developers supply read credentials via environment variables (<code>PREP_S3_ACCESS_KEY</code> / <code>PREP_S3_SECRET_KEY</code>), a gitignored <code>.sourceprep/.secrets</code> file, or the OS keychain. Minimum poll interval is 5 minutes (default: 30).
        </p>

        <hr className="my-8 border-border" />

        {/* ── Local Deltas ─────────────────────────────────── */}
        <AnchorHeading id="local-deltas" level="h2">How Local Deltas Work</AnchorHeading>

        <p className="mt-4 text-text-muted">
          When a developer edits a file that already exists in the synced team index:
        </p>
        <ol className="mt-2 list-decimal list-inside space-y-1 text-text-muted">
          <li>The local file watcher detects the modification.</li>
          <li>Only that modified file is enriched locally using the developer&apos;s local LLM or BYOK key.</li>
          <li>At query time, the local delta masks the older shared entry.</li>
          <li>Once changes merge to <code>main</code> and CI updates the shared index, the local delta is discarded.</li>
        </ol>

        <hr className="my-8 border-border" />

        {/* ── Security ─────────────────────────────────────── */}
        <AnchorHeading id="security" level="h2">Security</AnchorHeading>

        <ul className="mt-4 list-disc list-inside space-y-2 text-text-muted">
          <li><strong>Keep credentials out of Git:</strong> Store keys in CI secrets, environment variables, OS keychain, or a gitignored <code>.sourceprep/.secrets</code> file.</li>
          <li><strong>Secrets leakage checks:</strong> SourcePrep warns if credential-like keys appear in <code>.sourceprep/team_config.json</code>.</li>
          <li><strong>Raw source content default:</strong> Remember that <code>strip_source_content</code> defaults to <code>False</code>, so your team&apos;s object storage stores file text alongside graph metadata.</li>
          <li><strong>SSRF endpoint checks:</strong> Custom S3-compatible endpoints are validated against SSRF rules (and <code>admin_policy.sync.require_s3_https</code> defaults to <code>true</code>).</li>
        </ul>

        <hr className="my-8 border-border" />

        {/* ── CLI Reference ────────────────────────────────── */}
        <AnchorHeading id="cli-reference" level="h2">CLI Reference (<code>prep sync-headless</code>)</AnchorHeading>

        <p className="mt-2 text-sm text-text-muted">
          <code>prep sync-headless</code> requires a <code>Team</code> or <code>Enterprise</code> tier license. Note that <code>--api-key</code>, <code>--s3-access-key</code>, and <code>--s3-secret-key</code> are <strong>deprecated</strong> and emit runtime warnings; pass secrets via environment variables instead.
        </p>

        <pre className="mt-4 overflow-x-auto rounded-lg bg-surface-raised p-4 text-xs font-mono text-text border border-border">
{`prep sync-headless \\
  --repo-path .                     # Path to a pre-cloned repository
  --repo-url https://...            # Or clone from URL (uses $GIT_TOKEN)
  --branch main                     # Branch to index (default: main)
  --model-provider local            # local | openai | anthropic | google
  --model-name <model>              # Model name for enrichment pipeline
  --embedder native                 # native (ONNX, CPU) | ollama
  --full                            # Force full rebuild (skip incremental)
  --s3-endpoint https://...         # Object storage endpoint (or PREP_S3_ENDPOINT)
  --s3-bucket my-bucket             # Object storage bucket name (or PREP_S3_BUCKET)
  --s3-prefix my-repo               # Object key prefix (or PREP_S3_PREFIX)

# Deprecated flags (prefer env vars OPENAI_API_KEY / ANTHROPIC_API_KEY / GOOGLE_API_KEY
# and PREP_S3_ACCESS_KEY / PREP_S3_SECRET_KEY):
#   --api-key, --s3-access-key, --s3-secret-key`}
        </pre>

        <div className="mt-6 overflow-x-auto">
          <table className="w-full text-sm border border-border rounded-lg overflow-hidden">
            <thead className="bg-surface-raised text-text">
              <tr>
                <th scope="col" className="px-4 py-2 text-left border-b border-border">Env var</th>
                <th scope="col" className="px-4 py-2 text-left border-b border-border">Purpose</th>
              </tr>
            </thead>
            <tbody className="text-text-muted">
              <tr>
                <td className="px-4 py-2 font-mono text-xs border-b border-border">PREP_S3_ENDPOINT</td>
                <td className="px-4 py-2 border-b border-border">S3-compatible object storage endpoint URL</td>
              </tr>
              <tr>
                <td className="px-4 py-2 font-mono text-xs border-b border-border">PREP_S3_BUCKET</td>
                <td className="px-4 py-2 border-b border-border">Target object storage bucket name</td>
              </tr>
              <tr>
                <td className="px-4 py-2 font-mono text-xs border-b border-border">PREP_S3_PREFIX</td>
                <td className="px-4 py-2 border-b border-border">Key prefix (typically repository name)</td>
              </tr>
              <tr>
                <td className="px-4 py-2 font-mono text-xs border-b border-border">PREP_S3_ACCESS_KEY</td>
                <td className="px-4 py-2 border-b border-border">Object storage access key ID</td>
              </tr>
              <tr>
                <td className="px-4 py-2 font-mono text-xs border-b border-border">PREP_S3_SECRET_KEY</td>
                <td className="px-4 py-2 border-b border-border">Object storage secret key</td>
              </tr>
              <tr>
                <td className="px-4 py-2 font-mono text-xs">OPENAI_API_KEY / ANTHROPIC_API_KEY / GOOGLE_API_KEY</td>
                <td className="px-4 py-2">BYOK provider key when <code>--model-provider</code> is cloud</td>
              </tr>
            </tbody>
          </table>
        </div>

        <hr className="my-8 border-border" />

        {/* ── See Also ─────────────────────────────────────── */}
        <AnchorHeading id="resources" level="h2">See Also</AnchorHeading>
        <ul className="mt-4 list-disc list-inside space-y-2 text-text-muted">
          <li>
            <a href="/guides/enterprise-deploy" className="text-primary hover:underline">Enterprise Deployment (Planned)</a>{' '}
            — Governance policies (<code>admin_policy</code>), licensing model, and air-gapped roadmap
          </li>
          <li>
            <a href="https://sourceprep.io/pricing" className="text-primary hover:underline" target="_blank" rel="noopener noreferrer">
              Pricing
            </a>{' '}
            — Team and Enterprise tier availability
          </li>
        </ul>
      </div>
    </div>
  );
}
