import type { CliScript } from './cli-types';
import {
  claudeDesktopFeaturedDemos,
  engDiGatewayMismatchDemo,
  engPrePrHubAuditDemo,
  engStaleObservationClueDemo,
  engTransitiveImpactGuardrailDemo,
  uxBillingDrawerPrototypeDemo,
  uxEmptyStateCtaAuditDemo,
  uxInviteButtonSilentClickDemo,
  uxOnboardingStepMergeDemo,
  uxSaveSpinnerClassicDemo,
} from './claude-demo-library';

export * from './claude-demo-library';

// ============================================================================
// Canonical SourcePrep Claude Desktop demos
// ============================================================================

export const claudeDesktopDemo: CliScript = uxInviteButtonSilentClickDemo;

// ============================================================================
// Downstream consumers (marketing page, docs pages, Storybook stories)
// ============================================================================

export const claudeCodeDemo: CliScript = claudeDesktopDemo;

export const prepDemos: CliScript[] = claudeDesktopFeaturedDemos;
export const prepSearchDemos: CliScript[] = [uxInviteButtonSilentClickDemo, uxEmptyStateCtaAuditDemo, engDiGatewayMismatchDemo];
export const prepImpactDemos: CliScript[] = [engTransitiveImpactGuardrailDemo, uxOnboardingStepMergeDemo, engPrePrHubAuditDemo];
export const prepAuditDemos: CliScript[] = [engPrePrHubAuditDemo];
export const prepObserveDemos: CliScript[] = [engStaleObservationClueDemo, uxOnboardingStepMergeDemo];
export const prepConceptsDemos: CliScript[] = [uxBillingDrawerPrototypeDemo, engTransitiveImpactGuardrailDemo];
export const ideDemos: CliScript[] = [uxSaveSpinnerClassicDemo, uxInviteButtonSilentClickDemo];

export const prepOverviewDemo: CliScript = uxEmptyStateCtaAuditDemo;
export const prepSearchDemo: CliScript = uxInviteButtonSilentClickDemo;
export const prepImpactDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const prepAuditDemo: CliScript = engPrePrHubAuditDemo;
export const prepObserveDemo: CliScript = engStaleObservationClueDemo;
export const prepConceptsDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const ideDemoScript: CliScript = uxSaveSpinnerClassicDemo;

// Named individual scripts — kept so docs pages importing a specific scenario name keep compiling.
export const prepRateLimitingDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const prepTldrOverviewDemo: CliScript = uxEmptyStateCtaAuditDemo;
export const prepBuildWebhookDemo: CliScript = uxSaveSpinnerClassicDemo;
export const searchRetryReuseDemo: CliScript = uxInviteButtonSilentClickDemo;
export const searchMaxConnectionsDemo: CliScript = engDiGatewayMismatchDemo;
export const searchBuildWorkerDemo: CliScript = uxEmptyStateCtaAuditDemo;
export const impactDeleteUnusedDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const impactExtractServiceDemo: CliScript = uxOnboardingStepMergeDemo;
export const impactAsyncMigrationDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const auditPrSanityCheckDemo: CliScript = engPrePrHubAuditDemo;
export const auditSecurityScanDemo: CliScript = engPrePrHubAuditDemo;
export const auditTightenTypesDemo: CliScript = engPrePrHubAuditDemo;
export const observeCachingRecallDemo: CliScript = engStaleObservationClueDemo;
export const observeInvestigationRecallDemo: CliScript = engStaleObservationClueDemo;
export const observeSaveOwnershipDemo: CliScript = uxOnboardingStepMergeDemo;
export const conceptsTransactionRuleDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const conceptsQueuePitfallsDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const conceptsBuildRefundDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const ideDoubleSubmitFixDemo: CliScript = uxSaveSpinnerClassicDemo;
export const ideLoadingSkeletonDemo: CliScript = uxEmptyStateCtaAuditDemo;
export const ideAddCsvExportDemo: CliScript = uxInviteButtonSilentClickDemo;
