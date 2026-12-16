import type { CliScript } from './cli-types';

// ============================================================================
// The canonical SourcePrep demo — one typical Claude Desktop interaction.
//
// A user asks if a symbol with zero grep hits is safe to delete. Claude
// consults SourcePrep's impact graph (finding an alias re-export and two
// background callers) and persistent memory (surfacing a [STALE] rotation
// note explaining why it existed), then gives a concrete safe refactor plan.
// ============================================================================

export const claudeDesktopDemo: CliScript = {
  title: 'claude — desktop',
  loop: true,
  loopDelayMs: 4000,
  events: [
    { type: 'pause', durationMs: 1500 },
    {
      type: 'user_input',
      text: 'Grep shows zero callers for verify_webhook_token — safe to delete?',
      typingDelayMs: 24,
    },
    { type: 'agent_thinking', durationMs: 900 },
    {
      type: 'tool_call',
      tool: 'prep_impact',
      args: 'symbol: "verify_webhook_token"',
      durationMs: 2200,
      statusText: 'tracing callers across modules',
    },
    {
      type: 'tool_result',
      text: '2 indirect callers · webhooks/compat.py (alias verify_sig) -> workers/webhook_retry.py, billing/sync.py',
      status: 'success',
    },
    { type: 'pause', durationMs: 300 },
    {
      type: 'tool_call',
      tool: 'prep_observe',
      args: 'action: "get", query: "verify_webhook_token"',
      durationMs: 2100,
      statusText: 'checking recorded observations',
    },
    {
      type: 'tool_result',
      text: '1 observation [STALE] · Keep for 72h webhook retry window (webhooks/compat.py edited since)',
      status: 'success',
    },
    { type: 'pause', durationMs: 400 },
    {
      type: 'agent_output',
      text: "Not safe yet. Grep misses the alias: `webhooks/compat.py` re-exports `verify_webhook_token` as `verify_sig`, and two background jobs still call it — `workers/webhook_retry.py` and `billing/sync.py`.\n\nA recorded note also guards this path: \"Keep legacy verifier during key rotation for queued 72h retries.\" It's flagged [STALE] because `webhooks/compat.py` changed since it was saved.\n\nSafe plan: point both jobs at `verify_v2_signature` with a fallback window, let the retry queue drain, then delete `verify_webhook_token`.",
      typewriterDelayMs: 11,
    },
    { type: 'turn_end', duration: '9s' },
    { type: 'pause', durationMs: 3000 },
  ],
};

// ============================================================================
// Legacy exports — every downstream consumer (marketing page, docs pages,
// Storybook stories, dev gallery pages) imports these names. Each points at
// the canonical Claude Desktop demo so all surfaces show the same
// interaction.
// ============================================================================

export const claudeCodeDemo: CliScript = claudeDesktopDemo;

export const prepDemos: CliScript[] = [claudeDesktopDemo];
export const prepSearchDemos: CliScript[] = [claudeDesktopDemo];
export const prepImpactDemos: CliScript[] = [claudeDesktopDemo];
export const prepAuditDemos: CliScript[] = [claudeDesktopDemo];
export const prepObserveDemos: CliScript[] = [claudeDesktopDemo];
export const prepConceptsDemos: CliScript[] = [claudeDesktopDemo];
export const ideDemos: CliScript[] = [claudeDesktopDemo];

export const prepOverviewDemo: CliScript = claudeDesktopDemo;
export const prepSearchDemo: CliScript = claudeDesktopDemo;
export const prepImpactDemo: CliScript = claudeDesktopDemo;
export const prepAuditDemo: CliScript = claudeDesktopDemo;
export const prepObserveDemo: CliScript = claudeDesktopDemo;
export const prepConceptsDemo: CliScript = claudeDesktopDemo;
export const ideDemoScript: CliScript = claudeDesktopDemo;

// Named individual scripts — kept as aliases so docs pages that import a
// specific scenario name keep compiling. All show the canonical demo.
export const prepRateLimitingDemo: CliScript = claudeDesktopDemo;
export const prepTldrOverviewDemo: CliScript = claudeDesktopDemo;
export const prepBuildWebhookDemo: CliScript = claudeDesktopDemo;
export const searchRetryReuseDemo: CliScript = claudeDesktopDemo;
export const searchMaxConnectionsDemo: CliScript = claudeDesktopDemo;
export const searchBuildWorkerDemo: CliScript = claudeDesktopDemo;
export const impactDeleteUnusedDemo: CliScript = claudeDesktopDemo;
export const impactExtractServiceDemo: CliScript = claudeDesktopDemo;
export const impactAsyncMigrationDemo: CliScript = claudeDesktopDemo;
export const auditPrSanityCheckDemo: CliScript = claudeDesktopDemo;
export const auditSecurityScanDemo: CliScript = claudeDesktopDemo;
export const auditTightenTypesDemo: CliScript = claudeDesktopDemo;
export const observeCachingRecallDemo: CliScript = claudeDesktopDemo;
export const observeInvestigationRecallDemo: CliScript = claudeDesktopDemo;
export const observeSaveOwnershipDemo: CliScript = claudeDesktopDemo;
export const conceptsTransactionRuleDemo: CliScript = claudeDesktopDemo;
export const conceptsQueuePitfallsDemo: CliScript = claudeDesktopDemo;
export const conceptsBuildRefundDemo: CliScript = claudeDesktopDemo;
export const ideDoubleSubmitFixDemo: CliScript = claudeDesktopDemo;
export const ideLoadingSkeletonDemo: CliScript = claudeDesktopDemo;
export const ideAddCsvExportDemo: CliScript = claudeDesktopDemo;
