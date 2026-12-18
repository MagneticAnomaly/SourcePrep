import type { CliScript } from './cli-types';

// ============================================================================
// The canonical SourcePrep demo — one typical Claude Desktop interaction.
//
// A user asks Claude to fix a bug whose symptom is in the UI (spinner spins
// forever) and whose cause is in the backend (missing PUT route). Claude
// consults SourcePrep's MCP tools — which Claude Desktop renders as nothing
// more than a subtle activity pill — and answers grounded in structural
// facts: exact files, exact symbols, the one-line fix.
// ============================================================================

export const claudeDesktopDemo: CliScript = {
  title: 'claude — desktop',
  loop: true,
  loopDelayMs: 7000,
  events: [
    { type: 'pause', durationMs: 2000 },
    {
      type: 'user_input',
      text: 'The Save button on the settings page spins forever — nothing ever persists. Find the bug and fix it.',
      typingDelayMs: 26,
    },
    { type: 'agent_thinking', durationMs: 1100 },
    {
      type: 'tool_call',
      tool: 'prep',
      args: '',
      durationMs: 1500,
      statusText: 'mapping the codebase',
    },
    {
      type: 'tool_result',
      text: 'read api/settings_router.py · services/settings_service.py',
      status: 'success',
    },
    { type: 'pause', durationMs: 400 },
    {
      type: 'tool_call',
      tool: 'prep_search',
      args: 'query: "settings save flow"',
      durationMs: 1600,
      statusText: 'tracing the save flow',
    },
    {
      type: 'tool_result',
      text: 'read components/settings/save_button.tsx',
      status: 'success',
    },
    { type: 'pause', durationMs: 500 },
    {
      type: 'agent_output',
      text: "Found it. The settings page calls `PUT /api/settings`, but `settings_router.py` only registers a `POST` route — the save dies with a silent 405, so the spinner never hears back.\n\nI added the `PUT` handler next to the existing one and pointed `saveSettings()` at it. Saving now returns a clean 200 and the spinner closes.",
      typewriterDelayMs: 12,
    },
    { type: 'turn_end', duration: '9s' },
    { type: 'pause', durationMs: 5000 },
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
