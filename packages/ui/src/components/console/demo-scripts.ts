import type { CliScript } from './cli-types';

// ============================================================================
// Website Claude Desktop demos — 3 curated interactions across UX,
// prototyping, and engineering. Additional catalog demos live in Storybook.
// ============================================================================

export const uxInviteButtonSilentClickDemo: CliScript = {
  title: 'Silent invite button',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'Testers say the Invite teammate button looks clickable, does nothing when clicked, and shows no toast. Why is it silent?',
      typingDelayMs: 18,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep_search',
      args: 'query: "invite teammate button click toast"',
      durationMs: 900,
      statusText: 'Tracing invite click handler',
    },
    {
      type: 'tool_result',
      text: 'InviteButton.tsx · useInviteFlow.ts · sendInvite.ts',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_impact',
      args: 'file_path: "services/invites/sendInvite.ts", direction: "dependents", max_hops: 2',
      durationMs: 900,
      statusText: 'Checking upstream UI callers',
    },
    {
      type: 'tool_result',
      text: '2-hop trace: InviteButton.tsx -> useInviteFlow -> sendInvite (seat-cap early exit)',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: 'Two layers are out of sync across `InviteButton.tsx` and `sendInvite.ts`:\n\n1. **Silent early exit:** Clicking runs `useInviteFlow` into `sendInvite()`, which exits early at `seatsRemaining === 0` before `showToast()`.\n2. **Stale disabled check:** `InviteButton` only checks `isSubmitting`.\n\nDisable at the seat cap with `"All seats filled — manage plan"` helper copy.',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

export const uxBillingDrawerPrototypeDemo: CliScript = {
  title: 'Billing drawer prototype',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'I want to prototype a slide-over drawer for editing billing details so users keep their place. Do we have one I can reuse?',
      typingDelayMs: 18,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep',
      args: 'task: "prototype slide-over drawer for billing edits"',
      durationMs: 900,
      statusText: 'Mapping overlay components',
    },
    {
      type: 'tool_result',
      text: 'components/overlay/SlideOver.tsx · ModalSheet.tsx · tokens/spacing.ts',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_concepts',
      args: 'action: "get", query: "overlay form drawer"',
      durationMs: 900,
      statusText: 'Checking design guardrails',
    },
    {
      type: 'tool_result',
      text: 'Concept [constraint]: Overlay Form Guardrail (anchored to SlideOver.tsx)',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: 'Yes — `SlideOver` lives in `components/overlay/`, though a team rule blocks forms inside it:\n\n• **Anchored rule (`Overlay Form Guardrail`):** Drawers close on backdrop click and stay read-only. Forms with unsaved edits use `ModalSheet` with discard confirmation.\n\nWant me to scaffold this in `ModalSheet` with your spacing tokens?',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

export const engTransitiveImpactGuardrailDemo: CliScript = {
  title: 'Auth blast radius & rule',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'Thinking of adding a Postgres revocation check in TokenValidator.verify(). Only auth/middleware.py calls it — safe?',
      typingDelayMs: 18,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep_impact',
      args: 'file_path: "auth/jwt_validator.py", direction: "dependents", max_hops: 2',
      durationMs: 900,
      statusText: 'Tracing transitive dependents',
    },
    {
      type: 'tool_result',
      text: 'Hop 1: auth/middleware.py · Hop 2: api/deps.py + 21 routes + ws/gateway.py',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_concepts',
      args: 'action: "get", query: "auth middleware stateless"',
      durationMs: 900,
      statusText: 'Checking anchored architectural rules',
    },
    {
      type: 'tool_result',
      text: 'Concept [constraint] anchored to auth/middleware.py: Stateless Auth Hot Path',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: 'Hold off — `TokenValidator.verify()` reaches past `auth/middleware.py`:\n\n1. **Transitive callers:** `middleware.py` feeds `api/deps.py` (`require_user`) and `ws/gateway.py`, hitting **21 routes** that never mention `TokenValidator`.\n2. **Anchored rule:** `Stateless Auth Hot Path` forbids DB I/O in `middleware.py`.\n\nCheck revocations in `SessionService.refresh()` instead.',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

export const claudeDesktopFeaturedDemos: CliScript[] = [
  uxInviteButtonSilentClickDemo,
  uxBillingDrawerPrototypeDemo,
  engTransitiveImpactGuardrailDemo,
];

export const claudeDesktopDemo: CliScript = uxInviteButtonSilentClickDemo;
export const claudeCodeDemo: CliScript = claudeDesktopDemo;
export const prepDemos: CliScript[] = claudeDesktopFeaturedDemos;

// ============================================================================
// Downstream consumers (docs pages & legacy exports) mapped to the 3 website demos
// ============================================================================

export const prepSearchDemos: CliScript[] = [uxInviteButtonSilentClickDemo];
export const prepImpactDemos: CliScript[] = [engTransitiveImpactGuardrailDemo];
export const prepAuditDemos: CliScript[] = [engTransitiveImpactGuardrailDemo];
export const prepObserveDemos: CliScript[] = [uxBillingDrawerPrototypeDemo];
export const prepConceptsDemos: CliScript[] = [uxBillingDrawerPrototypeDemo];
export const ideDemos: CliScript[] = [uxInviteButtonSilentClickDemo];

export const prepOverviewDemo: CliScript = uxInviteButtonSilentClickDemo;
export const prepSearchDemo: CliScript = uxInviteButtonSilentClickDemo;
export const prepImpactDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const prepAuditDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const prepObserveDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const prepConceptsDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const ideDemoScript: CliScript = uxInviteButtonSilentClickDemo;

export const prepRateLimitingDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const prepTldrOverviewDemo: CliScript = uxInviteButtonSilentClickDemo;
export const prepBuildWebhookDemo: CliScript = uxInviteButtonSilentClickDemo;
export const searchRetryReuseDemo: CliScript = uxInviteButtonSilentClickDemo;
export const searchMaxConnectionsDemo: CliScript = uxInviteButtonSilentClickDemo;
export const searchBuildWorkerDemo: CliScript = uxInviteButtonSilentClickDemo;
export const impactDeleteUnusedDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const impactExtractServiceDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const impactAsyncMigrationDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const auditPrSanityCheckDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const auditSecurityScanDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const auditTightenTypesDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const observeCachingRecallDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const observeInvestigationRecallDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const observeSaveOwnershipDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const conceptsTransactionRuleDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const conceptsQueuePitfallsDemo: CliScript = engTransitiveImpactGuardrailDemo;
export const conceptsBuildRefundDemo: CliScript = uxBillingDrawerPrototypeDemo;
export const ideDoubleSubmitFixDemo: CliScript = uxInviteButtonSilentClickDemo;
export const ideLoadingSkeletonDemo: CliScript = uxInviteButtonSilentClickDemo;
export const ideAddCsvExportDemo: CliScript = uxInviteButtonSilentClickDemo;
