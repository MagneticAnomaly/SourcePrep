import { AnchorHeading } from '../../../components/AnchorHeading';

export const metadata = {
  title: 'Enterprise Deployment Guide (Planned)',
  description: 'Planned enterprise deployment architecture, license validation behavior, and team_config.json governance schema.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          Enterprise Deployment
        </h1>

        <div className="mt-4 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-text-muted">
          <span className="font-semibold text-text">Planned — Not Yet Generally Available:</span>{' '}
          Headless container images and enterprise deployment templates are not published yet. This page documents the planned Enterprise architecture alongside the <code>.sourceprep/team_config.json</code> policy schema implemented in source. For shared sync CLI flags and storage configuration, see the{' '}
          <a href="/guides/team-sync" className="text-primary hover:underline">Team Sync guide</a>.
        </div>

        <p className="mt-4 text-lg text-text-muted">
          Planned deployment options for organizations running SourcePrep inside self-managed VPCs or air-gapped networks with centralized policy enforcement.
        </p>

        <hr className="my-8 border-border" />

        {/* ── Planned Topologies ──────────────────────────── */}
        <AnchorHeading id="overview" level="h2">Planned Deployment Topologies</AnchorHeading>

        <p className="mt-4 text-text-muted">
          Headless indexing will run the enrichment pipeline inside CI runners, container orchestrators, or private GPU hosts and write artifacts to S3-compatible object storage inside your network.
        </p>
        <ul className="mt-4 list-disc list-inside space-y-2 text-text-muted">
          <li><strong>CI + BYOK (CPU):</strong> Uses ONNX embeddings on CPU and calls your approved cloud LLM endpoints directly.</li>
          <li><strong>Private VPC / GPU Runner:</strong> Runs open-weight models locally through Ollama inside AWS ECS, Azure Container Apps, or on-premise GPU servers so source code stays inside your VPC.</li>
          <li><strong>Air-Gapped Environments (Enterprise on request):</strong> Packaged headless artifacts with pre-baked models and offline-signed license files once container distribution ships.</li>
        </ul>

        <p className="mt-4 text-sm text-text-muted">
          Note: <code>TeamSyncConfig.strip_source_content</code> defaults to <code>False</code>, meaning raw source <code>content</code> is included in synced index artifacts stored in your organization&apos;s object storage bucket by default.
        </p>

        <hr className="my-8 border-border" />

        {/* ── Security & Licensing ────────────────────────── */}
        <AnchorHeading id="security" level="h2">Security and License Behavior</AnchorHeading>

        <ul className="mt-4 list-disc list-inside space-y-2 text-text-muted">
          <li><strong>No usage telemetry:</strong> SourcePrep collects no usage telemetry and sends no codebase data to SourcePrep servers.</li>
          <li><strong>OSS vs. commercial license checks:</strong> Open-source Apache-2.0 builds make zero license network calls. Commercial Pro and Teams builds validate license keys against Lemon Squeezy every <strong>7 days</strong> with a <strong>30-day offline grace period</strong>.</li>
          <li><strong>Planned offline license verification:</strong> Locally verified <code>Ed25519</code>-signed license files for strictly air-gapped networks are planned for Enterprise agreements.</li>
          <li><strong>Secrets leakage detection:</strong> SourcePrep warns if credential-like keys appear in committed <code>.sourceprep/team_config.json</code> files.</li>
          <li><strong>Credential isolation:</strong> Object storage and provider keys are read from environment variables, OS keychain, or a gitignored <code>.sourceprep/.secrets</code> file — never from committed repository config.</li>
        </ul>

        <hr className="my-8 border-border" />

        {/* ── Enterprise Features ────────────────────────── */}
        <AnchorHeading id="enterprise-features" level="h2">Enterprise Feature Matrix</AnchorHeading>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm border border-border rounded-lg overflow-hidden">
            <thead className="bg-surface-raised text-text">
              <tr>
                <th scope="col" className="px-4 py-2 text-left border-b border-border">Feature</th>
                <th scope="col" className="px-4 py-2 text-left border-b border-border">Status</th>
                <th scope="col" className="px-4 py-2 text-left border-b border-border">Description</th>
              </tr>
            </thead>
            <tbody className="text-text-muted">
              <tr>
                <td className="px-4 py-2 border-b border-border font-medium">Air-gapped deployment</td>
                <td className="px-4 py-2 border-b border-border"><span className="text-warning">Enterprise on request</span></td>
                <td className="px-4 py-2 border-b border-border">Self-contained headless container with pre-baked local models (container images not yet published)</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-medium">VPC deployment</td>
                <td className="px-4 py-2 border-b border-border"><span className="text-warning">Planned</span></td>
                <td className="px-4 py-2 border-b border-border">Private container orchestrator deployment with VPC-only storage and model endpoints</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-medium">Offline Ed25519 licensing</td>
                <td className="px-4 py-2 border-b border-border"><span className="text-warning">Planned</span></td>
                <td className="px-4 py-2 border-b border-border">Signed offline license files requiring zero outbound network validation</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-medium">SSO (SAML / OIDC)</td>
                <td className="px-4 py-2 border-b border-border"><span className="text-warning">Planned</span></td>
                <td className="px-4 py-2 border-b border-border">Identity provider integration for team access</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-medium">SCIM provisioning</td>
                <td className="px-4 py-2 border-b border-border"><span className="text-warning">Planned</span></td>
                <td className="px-4 py-2 border-b border-border">Automated seat provisioning and deprovisioning</td>
              </tr>
              <tr>
                <td className="px-4 py-2 font-medium">Audit logging &amp; admin policy</td>
                <td className="px-4 py-2"><span className="text-success">Enterprise</span></td>
                <td className="px-4 py-2"><code>audit_log</code> gating and repository-committed <code>admin_policy</code> governance rules</td>
              </tr>
            </tbody>
          </table>
        </div>

        <p className="mt-4 text-sm text-text-subtle">
          Contact{' '}
          <a href="mailto:enterprise@sourceprep.io" className="text-primary hover:underline">enterprise@sourceprep.io</a>{' '}
          for Enterprise evaluation and custom deployment schedules.
        </p>

        <hr className="my-8 border-border" />

        {/* ── team_config.json Schema ────────────────────── */}
        <AnchorHeading id="team-config" level="h2">team_config.json Reference</AnchorHeading>

        <p className="mt-4 text-text-muted">
          Team and organization policies live in <code>.sourceprep/team_config.json</code>. It stores only non-secret configuration; credentials come from environment variables or a gitignored <code>.sourceprep/.secrets</code> file.
        </p>

        <AnchorHeading id="policy-config" level="h3">Example Configuration</AnchorHeading>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-surface-raised p-4 text-xs font-mono text-text border border-border">
{`{
  "format_version": 1,
  "enforcement": {
    "mode": "warn"
  },
  "policy": {
    "include_globs": ["src/**", "lib/**"],
    "exclude_globs": ["**/node_modules/**", "**/dist/**"]
  },
  "features": {
    "trace_enabled_default": true
  },
  "models": {
    "embedding_provider": "native",
    "embedding_model": "nomic-ai/nomic-embed-text-v1.5"
  },
  "sync": {
    "enabled": true,
    "s3_endpoint": "https://<account-id>.r2.cloudflarestorage.com",
    "s3_bucket": "prep-team-indexes",
    "s3_prefix": "my-repo-name",
    "poll_interval_minutes": 30,
    "strip_source_content": false
  },
  "admin_policy": {
    "enforcement_mode": "enforce",
    "provider": {
      "allow_local_providers": true,
      "allowed_providers": ["ollama", "anthropic"]
    },
    "model": {
      "require_local_models": false
    },
    "data": {
      "never_send_globs": ["**/*.pem", "**/secrets/**"],
      "index_secret_scan": "redact"
    },
    "sync": {
      "require_s3_https": true
    },
    "network": {
      "block_metadata_endpoints": true
    }
  }
}`}
        </pre>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm border border-border rounded-lg overflow-hidden">
            <thead className="bg-surface-raised text-text">
              <tr>
                <th scope="col" className="px-4 py-2 text-left border-b border-border">Field</th>
                <th scope="col" className="px-4 py-2 text-left border-b border-border">Type</th>
                <th scope="col" className="px-4 py-2 text-left border-b border-border">Description</th>
              </tr>
            </thead>
            <tbody className="text-text-muted">
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">format_version</td>
                <td className="px-4 py-2 border-b border-border">integer</td>
                <td className="px-4 py-2 border-b border-border">Schema version (<code>1</code>)</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">enforcement.mode</td>
                <td className="px-4 py-2 border-b border-border"><code>&quot;warn&quot;</code> | <code>&quot;strict&quot;</code></td>
                <td className="px-4 py-2 border-b border-border">Warn logs policy mismatches; strict blocks non-compliant runs</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">policy.include_globs / exclude_globs</td>
                <td className="px-4 py-2 border-b border-border">string[]</td>
                <td className="px-4 py-2 border-b border-border">Repository-wide file inclusion and exclusion patterns</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">features.trace_enabled_default</td>
                <td className="px-4 py-2 border-b border-border">boolean</td>
                <td className="px-4 py-2 border-b border-border">Default trace indexing behavior for new clones (default: <code>false</code>)</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">models.embedding_provider / embedding_model</td>
                <td className="px-4 py-2 border-b border-border">string</td>
                <td className="px-4 py-2 border-b border-border">Shared embedding provider and model identifier for team index compatibility</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">sync.enabled</td>
                <td className="px-4 py-2 border-b border-border">boolean</td>
                <td className="px-4 py-2 border-b border-border">Enable remote index sync using S3-compatible object storage</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">sync.s3_endpoint / s3_bucket / s3_prefix</td>
                <td className="px-4 py-2 border-b border-border">string</td>
                <td className="px-4 py-2 border-b border-border">Object storage endpoint URL, target bucket, and repository prefix</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">sync.poll_interval_minutes</td>
                <td className="px-4 py-2 border-b border-border">number</td>
                <td className="px-4 py-2 border-b border-border">Client check interval in minutes (default: 30, minimum: 5)</td>
              </tr>
              <tr>
                <td className="px-4 py-2 border-b border-border font-mono text-xs">sync.strip_source_content</td>
                <td className="px-4 py-2 border-b border-border">boolean</td>
                <td className="px-4 py-2 border-b border-border">Defaults to <code>false</code> (source text included in uploaded index artifacts)</td>
              </tr>
              <tr>
                <td className="px-4 py-2 font-mono text-xs">admin_policy.*</td>
                <td className="px-4 py-2">object</td>
                <td className="px-4 py-2">IT governance controls across <code>provider</code>, <code>model</code>, <code>data</code>, <code>sync</code>, <code>network</code>, <code>budgets</code>, and <code>enforcement_mode</code> (<code>&quot;suggest&quot;</code> | <code>&quot;enforce&quot;</code>)</td>
              </tr>
            </tbody>
          </table>
        </div>

        <hr className="my-8 border-border" />

        {/* ── Links ──────────────────────────────────────── */}
        <AnchorHeading id="resources" level="h2">Resources</AnchorHeading>

        <ul className="mt-4 list-disc list-inside space-y-2 text-text-muted">
          <li>
            <a href="/guides/team-sync" className="text-primary hover:underline">Team Sync Guide (Planned)</a>{' '}
            — Object storage setup, <code>prep sync-headless</code> CLI flags, and environment variables
          </li>
          <li>
            <a href="https://sourceprep.io/pricing" className="text-primary hover:underline" target="_blank" rel="noopener noreferrer">
              Pricing
            </a>{' '}
            — Team &amp; Enterprise plans
          </li>
          <li>
            <a href="mailto:enterprise@sourceprep.io" className="text-primary hover:underline">
              enterprise@sourceprep.io
            </a>{' '}
            — Enterprise inquiries and custom deployments
          </li>
        </ul>
      </div>
    </div>
  );
}
