import type { Metadata } from 'next';
import { AnchorHeading } from '../../../components/AnchorHeading';

export const metadata: Metadata = {
  title: 'CLI Configuration',
  description: 'Daemon-wide SQLite state, per-project policy files, and environment variables for SourcePrep.',
};

const ENV_VARS: Array<{ name: string; defaultVal: string; purpose: string }> = [
  {
    name: 'PREP_DATA_DIR',
    defaultVal: '~/.local/share/sourceprep/',
    purpose: 'Absolute path for daemon SQLite stores, project registry, audit log, and standalone indexes.',
  },
  {
    name: 'PREP_HOST',
    defaultVal: '127.0.0.1',
    purpose: 'Host reported by the daemon security health check. It does not change the address the daemon binds to or the host CLI commands connect to (use --host for those).',
  },
  {
    name: 'PREP_DAEMON_URL',
    defaultVal: 'http://127.0.0.1:8400',
    purpose: 'Daemon base URL used by MCP setup and SSE proxy endpoints.',
  },
  {
    name: 'PREP_DAEMON_TOKEN',
    defaultVal: '(unset)',
    purpose: 'Optional bearer token required on daemon HTTP requests when set.',
  },
  {
    name: 'PREP_ALLOWED_HOSTS',
    defaultVal: '(unset)',
    purpose: 'Comma-separated extra Host header names/IPs accepted by the daemon. 127.0.0.1, localhost, and ::1 are always accepted (other hosts receive 403 HOST_NOT_ALLOWED).',
  },
  {
    name: 'PREP_DEV_ORIGINS',
    defaultVal: '(unset)',
    purpose: 'Comma-separated dev browser origins permitted for CORS reads and writes (others receive 403 ORIGIN_NOT_ALLOWED).',
  },
  {
    name: 'PREP_CORS_ALLOW_ALL',
    defaultVal: '(unset)',
    purpose: 'Permits Access-Control-Allow-Origin: * when set. Development only; unsafe on untrusted networks.',
  },
  {
    name: 'PREP_ENGINE',
    defaultVal: 'auto',
    purpose: 'Graph engine backend: auto, rust, or python.',
  },
  {
    name: 'PREP_PROJECT',
    defaultVal: '(unset)',
    purpose: 'Pins MCP project resolution by project name or ID when workspace detection is ambiguous.',
  },
  {
    name: 'PREP_WORKSPACE',
    defaultVal: '(unset)',
    purpose: 'Extra workspace path checked for a .sourceprep/project.json pointer during MCP project auto-detection, after the workspace roots sent by the editor and the working directory.',
  },
  {
    name: 'PREP_DAEMON_AUTORUN',
    defaultVal: '(unset)',
    purpose: 'Set to off, 0, or false to skip startup auto-run pipeline checks.',
  },
  {
    name: 'PREP_SELFHEAL',
    defaultVal: '1',
    purpose: 'Set to 0 to disable automatic pipeline recovery, both on daemon startup and before each pipeline run.',
  },
  {
    name: 'PREP_DAEMON_MAX_RSS_GB',
    defaultVal: '(auto)',
    purpose: 'Overrides the daemon memory guard RSS ceiling in whole gigabytes.',
  },
  {
    name: 'PREP_EMBED_LEGACY',
    defaultVal: '(unset)',
    purpose: 'Set to 1 to restore pre-hardening ONNX batch sizes and 8192 max token length.',
  },
  {
    name: 'PREP_EMBED_MAX_LEN',
    defaultVal: '1024',
    purpose: 'Overrides max token sequence length for the built-in ONNX embedder.',
  },
  {
    name: 'PREP_EMBED_MAX_BATCH',
    defaultVal: '(auto)',
    purpose: 'Overrides max texts per ONNX inference batch.',
  },
  {
    name: 'PREP_TIER',
    defaultVal: '(from license)',
    purpose: 'Overrides license tier (free, pro, monthly, perpetual, team, enterprise) when PREP_DEV_MODE=1. Core engine capabilities have zero paywalls (only team_config and audit_log are gated).',
  },
  {
    name: 'PREP_DEV_MODE',
    defaultVal: '(unset)',
    purpose: 'Set to 1 to enable dev-only PREP_TIER overrides and the prep_context MCP alias.',
  },
  {
    name: 'PREP_S3_ENDPOINT',
    defaultVal: '(unset)',
    purpose: 'S3-compatible endpoint URL for prep sync-headless and team sync.',
  },
  {
    name: 'PREP_S3_BUCKET',
    defaultVal: '(unset)',
    purpose: 'Object storage bucket name for prep sync-headless.',
  },
  {
    name: 'PREP_S3_PREFIX',
    defaultVal: '(unset)',
    purpose: 'Object key prefix for prep sync-headless.',
  },
  {
    name: 'PREP_S3_ACCESS_KEY',
    defaultVal: '(unset)',
    purpose: 'Access key for S3-compatible object storage.',
  },
  {
    name: 'PREP_S3_SECRET_KEY',
    defaultVal: '(unset)',
    purpose: 'Secret key for S3-compatible object storage.',
  },
  {
    name: 'PREP_S3_REGION',
    defaultVal: 'auto',
    purpose: 'Region passed to S3-compatible storage client.',
  },
];

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/cli" className="text-sm text-text-muted">
          ← CLI Reference
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">Configuration</h1>
        <p className="mt-4 text-lg text-text-muted">
          Daemon-wide state, project config files, and environment variables.
        </p>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="global-config" level="h2">Daemon-wide State</AnchorHeading>
          <p>
            Default location: <code>~/.local/share/sourceprep/</code> on macOS, Windows, and Linux.
            Override with <code>PREP_DATA_DIR</code> (must be an absolute path).
          </p>
          <p className="text-sm text-text-muted">
            This directory stores the daemon&apos;s SQLite databases (<code>registry.db</code> and global
            UI/LLM settings), audit log, and standalone-mode project indexes. Edit global settings via
            the dashboard or <code>prep config</code>.
          </p>

          <AnchorHeading id="project-config" level="h2">Project Config</AnchorHeading>
          <p>
            Project registrations live in <code>registry.db</code>. Per-project indexing policy
            (include/exclude globs and path weights) is written to <code>repo_policy.json</code> inside
            the project&apos;s index directory, while <code>.sourceprep/project.json</code> stores the
            repo pointer and <code>.sourceprep/team_config.json</code> holds optional shared team configuration.
          </p>

          <h3 className="text-base font-semibold mt-4">Excluding files</h3>
          <p>
            SourcePrep respects <code>.gitignore</code> automatically. Add extra patterns in Dashboard{' '}
            <strong>Settings → Sources &amp; Scope</strong> or send <code>exclude_globs</code> inside the <code>config</code> object of{' '}
            <code>PUT /projects/&#123;project_id&#125;</code>.
          </p>

          <AnchorHeading id="env-vars" level="h2" className="mt-8">Environment Variables</AnchorHeading>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left">
                  <th scope="col" className="py-2 pr-4 font-medium text-text">Env var</th>
                  <th scope="col" className="py-2 pr-4 font-medium text-text">Default</th>
                  <th scope="col" className="py-2 font-medium text-text">Purpose</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                {ENV_VARS.map((v) => (
                  <tr key={v.name} className="border-b border-border/50">
                    <td className="py-2 pr-4 font-mono text-xs whitespace-nowrap">{v.name}</td>
                    <td className="py-2 pr-4 font-mono text-xs">{v.defaultVal}</td>
                    <td className="py-2">{v.purpose}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
