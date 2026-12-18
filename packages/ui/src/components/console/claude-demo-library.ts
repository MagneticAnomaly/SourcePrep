import type { CliScript } from './cli-types';

export type ClaudeDemoPersona = 'ux-prototyper' | 'engineer';

export interface ClaudeDemoEntry {
  id: string;
  title: string;
  persona: ClaudeDemoPersona;
  personaLabel: string;
  tools: string[];
  summary: string;
  whySourcePrep: string;
  script: CliScript;
}

// ============================================================================
// UX Designer & Prototyper scenarios (plain product/UX prompts)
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

export const uxOnboardingStepMergeDemo: CliScript = {
  title: 'Merge onboarding steps',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'I want to combine Connect project and First sync into one onboarding card so setup drops from four steps to two. What else reacts to them?',
      typingDelayMs: 17,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep_impact',
      args: 'file_path: "onboarding/stepsConfig.ts", direction: "dependents", max_hops: 2',
      durationMs: 900,
      statusText: 'Tracing onboarding step dependents',
    },
    {
      type: 'tool_result',
      text: '3 UI dependents: OnboardingBar.tsx · ProductTour.tsx · WelcomeCard.tsx',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_observe',
      args: 'action: "get", file_path: "onboarding/WelcomeCard.tsx"',
      durationMs: 900,
      statusText: 'Checking recorded UI notes',
    },
    {
      type: 'tool_result',
      text: '[note] [STALE] @ onboarding/WelcomeCard.tsx (file modified): mobile layout tightened last week',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: 'Three UI surfaces depend on the 4-step sequence:\n\n1. **Top progress bar:** `OnboardingBar.tsx` hardcodes 4 segments.\n2. **Spotlight tour:** `ProductTour.tsx` waits for `"first_sync_done"`.\n3. **Welcome card `[STALE]` note:** `WelcomeCard.tsx` changed last week for mobile — recheck its compact badges.\n\nWant me to map the merged event?',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

export const uxEmptyStateCtaAuditDemo: CliScript = {
  title: 'Empty state CTA audit',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'Before launch, can you audit every empty state so new users always see a clear next-step button instead of a dead end?',
      typingDelayMs: 18,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep',
      args: 'task: "audit empty state screens across app"',
      durationMs: 900,
      statusText: 'Mapping product views',
    },
    {
      type: 'tool_result',
      text: '8 product views · shared component: components/patterns/EmptyState.tsx',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_search',
      args: 'query: "EmptyState blank screen placeholder"',
      durationMs: 900,
      statusText: 'Checking empty-state adoption',
    },
    {
      type: 'tool_result',
      text: '6 views use EmptyState · 2 bare-text views: SavedViewsList.tsx, ActivityFeed.tsx',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: 'Checked all 8 views — 6 use the shared `EmptyState` action card, and 2 render bare text:\n\n• **Saved Views** (`SavedViewsList.tsx`): Add a `"Create view"` button wired to the filter drawer.\n• **Team Activity** (`ActivityFeed.tsx`): Add an `"Invite teammates"` CTA linking to settings.\n\nWant me to update both?',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

export const uxSaveSpinnerClassicDemo: CliScript = {
  title: 'Settings save spinner',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'The Save button on the settings page spins forever and nothing ever saves. Find the bug and fix it.',
      typingDelayMs: 18,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep',
      args: '',
      durationMs: 900,
      statusText: 'Mapping frontend and API modules',
    },
    {
      type: 'tool_result',
      text: 'components/settings/save_button.tsx · api/settings_router.py',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_search',
      args: 'query: "settings save flow"',
      durationMs: 900,
      statusText: 'Tracing save request',
    },
    {
      type: 'tool_result',
      text: 'PUT /api/settings (UI) vs POST /api/settings (FastAPI router)',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: 'Found the mismatch between `save_button.tsx` and `settings_router.py`:\n\n• **Frontend:** Sends `PUT /api/settings` and waits for `200` to stop spinning.\n• **Backend:** `settings_router.py` only registers `POST`, returning a silent `405`.\n\nAdded the `PUT` handler next to `POST` — saving now returns `200` and closes the spinner.',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

// ============================================================================
// Software Engineer scenarios (graph impact, stale observations, DI, audit)
// ============================================================================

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

export const engStaleObservationClueDemo: CliScript = {
  title: 'Duplicate payouts regression',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'Duplicate payouts appeared in staging, though payout_handler.py has not changed in weeks. What broke?',
      typingDelayMs: 18,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep_search',
      args: 'query: "payout_handler ledger upsert"',
      durationMs: 900,
      statusText: 'Tracing payout write path',
    },
    {
      type: 'tool_result',
      text: 'workers/payout_handler.py -> workers/ledger_sync.py · [session-memory] 1 [STALE] note',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_observe',
      args: 'action: "get", file_path: "workers/ledger_sync.py"',
      durationMs: 900,
      statusText: 'Checking file-linked observations',
    },
    {
      type: 'tool_result',
      text: '[decision] [STALE] @ workers/ledger_sync.py (file modified): ON CONFLICT (transfer_id, attempt_seq) required for retries',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: 'The break is downstream in `workers/ledger_sync.py`.\n\nA note on `ledger_sync.py` is flagged `[STALE]` because a recent commit edited that file. It recorded an invariant: `payout_handler` retries rely on `ON CONFLICT (transfer_id, attempt_seq) DO NOTHING`.\n\nInspect the `ledger_sync.py` diff — dropping that conflict target duplicates retries.',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

export const engDiGatewayMismatchDemo: CliScript = {
  title: 'Pending checkout capture',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'Checkouts stay in pending_capture — StripeCaptureGateway has zero callers in orders/ or api/deps.py. What runs?',
      typingDelayMs: 18,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep',
      args: '',
      durationMs: 900,
      statusText: 'Mapping checkout and gateway modules',
    },
    {
      type: 'tool_result',
      text: 'orders/ · gateways/ · api/deps.py (hub) · config/settings.py',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_search',
      args: 'query: "resolve_capture_gateway GATEWAY_REGISTRY"',
      durationMs: 900,
      statusText: 'Tracing dependency injection binding',
    },
    {
      type: 'tool_result',
      text: 'api/deps.py · gateways/stripe.py (`@register_gateway("stripe")`) · config/settings.py',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: '`orders/checkout.py` takes `CaptureGateway` via `Depends(resolve_capture_gateway)`. `api/deps.py` looks up `GATEWAY_REGISTRY.get(settings.CAPTURE_BACKEND, DeferredNoopGateway)` while `gateways/stripe.py` registers `@register_gateway("stripe")`.\n\nDeploy sets `CAPTURE_DRIVER=stripe`, so it falls back to no-op. Align `settings.py`.',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

export const engPrePrHubAuditDemo: CliScript = {
  title: 'Pre-merge auth triage',
  loop: true,
  loopDelayMs: 6000,
  events: [
    { type: 'pause', durationMs: 600 },
    {
      type: 'user_input',
      text: 'Triage these 6 scanner warnings on my auth PR before I merge.',
      typingDelayMs: 20,
    },
    { type: 'agent_thinking', durationMs: 450 },
    {
      type: 'tool_call',
      tool: 'prep_audit',
      args: 'findings: [6 scanner warnings in src/auth/]',
      durationMs: 900,
      statusText: 'Enriching warnings with hub blast radius',
    },
    {
      type: 'tool_result',
      text: '6 enriched · 1 critical (hub: src/auth/session_store.py, 26 dependents) · 5 leaf nits',
      status: 'success',
    },
    { type: 'pause', durationMs: 150 },
    {
      type: 'tool_call',
      tool: 'prep_impact',
      args: 'file_path: "src/auth/session_store.py", direction: "dependents", max_hops: 1',
      durationMs: 900,
      statusText: 'Checking direct dependents on hub file',
    },
    {
      type: 'tool_result',
      text: '26 dependents · api/middleware.py, ws/auth_guard.py + 24 routes',
      status: 'success',
    },
    { type: 'pause', durationMs: 200 },
    {
      type: 'agent_output',
      text: 'One blocker before merge, plus 5 low-risk leaf items:\n\n• **Critical (`src/auth/session_store.py` — 26 dependents):** `rotate_refresh_token()` deletes the old token without the session lock, exposing `api/middleware.py`, `ws/auth_guard.py`, and 24 routes to tab logouts.\n• **Low risk (5 leaf files):** Unused imports in `schemas.py`.\n\nAcquire the per-user lock first.',
      typewriterDelayMs: 9,
    },
    { type: 'turn_end', duration: '6s' },
    { type: 'pause', durationMs: 4500 },
  ],
};

// ============================================================================
// Structured library & persona exports
// ============================================================================

export const CLAUDE_DEMO_LIBRARY: ClaudeDemoEntry[] = [
  {
    id: 'ux-invite-button-silent-click',
    title: 'Silent invite button',
    persona: 'ux-prototyper',
    personaLabel: 'UX Designer',
    tools: ['prep_search', 'prep_impact'],
    summary: 'Traces a clickable-looking Invite teammate button through a 2-hop seat-limit early exit that skips the toast and disabled check.',
    whySourcePrep: 'Connects UI button state to a 2-hop backend/service exit condition without needing symbol names in the prompt.',
    script: uxInviteButtonSilentClickDemo,
  },
  {
    id: 'ux-billing-drawer-prototype',
    title: 'Billing drawer prototype',
    persona: 'ux-prototyper',
    personaLabel: 'UX Designer',
    tools: ['prep', 'prep_concepts'],
    summary: 'Finds the existing SlideOver component and catches the anchored Overlay Form Guardrail rule before prototyping an editable drawer.',
    whySourcePrep: 'Surfaces team UI rules anchored to SlideOver so editable forms land in ModalSheet with discard confirmation.',
    script: uxBillingDrawerPrototypeDemo,
  },
  {
    id: 'ux-onboarding-step-merge',
    title: 'Merge onboarding steps',
    persona: 'ux-prototyper',
    personaLabel: 'Prototyper',
    tools: ['prep_impact', 'prep_observe'],
    summary: 'Maps three UI surfaces coupled to the 4-step onboarding sequence plus a stale mobile layout note before collapsing steps.',
    whySourcePrep: 'Reveals downstream progress bars, tour triggers, and recently modified component notes in one pass.',
    script: uxOnboardingStepMergeDemo,
  },
  {
    id: 'ux-empty-state-cta-audit',
    title: 'Empty state CTA audit',
    persona: 'ux-prototyper',
    personaLabel: 'UX Designer',
    tools: ['prep', 'prep_search'],
    summary: 'Checks all eight product views to spot the two screens still showing bare text instead of the shared EmptyState action card.',
    whySourcePrep: 'Audits pattern adoption across modules and names the exact missing CTAs.',
    script: uxEmptyStateCtaAuditDemo,
  },
  {
    id: 'ux-save-spinner-classic',
    title: 'Settings save spinner',
    persona: 'ux-prototyper',
    personaLabel: 'Prototyper',
    tools: ['prep', 'prep_search'],
    summary: 'Diagnoses an endless Save spinner caused by the frontend calling PUT while the API router only registers POST.',
    whySourcePrep: 'Crosses the UI-to-API boundary automatically from a plain symptom description.',
    script: uxSaveSpinnerClassicDemo,
  },
  {
    id: 'eng-transitive-impact-guardrail',
    title: 'Auth blast radius & rule',
    persona: 'engineer',
    personaLabel: 'Software Engineer',
    tools: ['prep_impact', 'prep_concepts'],
    summary: 'Exposes 2-hop dependents across 21 routes that never name TokenValidator, alongside the anchored Stateless Auth Hot Path rule.',
    whySourcePrep: 'Follows transitive dependency hops past middleware and surfaces architectural constraints before edits.',
    script: engTransitiveImpactGuardrailDemo,
  },
  {
    id: 'eng-stale-observation-clue',
    title: 'Duplicate payouts regression',
    persona: 'engineer',
    personaLabel: 'Software Engineer',
    tools: ['prep_search', 'prep_observe'],
    summary: 'Uses a [STALE] file-linked observation on a downstream worker to pinpoint the recent edit that broke retry idempotency.',
    whySourcePrep: 'Flags persistent invariants [STALE] when their linked file changes, pointing straight to the broken assumption.',
    script: engStaleObservationClueDemo,
  },
  {
    id: 'eng-di-gateway-mismatch',
    title: 'Pending checkout capture',
    persona: 'engineer',
    personaLabel: 'Software Engineer',
    tools: ['prep', 'prep_search'],
    summary: 'Traces a protocol-injected gateway and string registry to uncover a deploy env key mismatch silently falling back to no-op.',
    whySourcePrep: 'Resolves dependency-injected bindings and config wiring where concrete class names never appear in callers.',
    script: engDiGatewayMismatchDemo,
  },
  {
    id: 'eng-pre-pr-hub-audit',
    title: 'Pre-merge auth triage',
    persona: 'engineer',
    personaLabel: 'Software Engineer',
    tools: ['prep_audit', 'prep_impact'],
    summary: 'Ranks six static-scanner warnings by graph blast radius to isolate one 26-dependent session-lock race condition.',
    whySourcePrep: 'Enriches flat scanner findings with hub centrality and direct dependent counts.',
    script: engPrePrHubAuditDemo,
  },
];

export const UX_PROTOTYPER_DEMOS: ClaudeDemoEntry[] = CLAUDE_DEMO_LIBRARY.filter(
  (entry) => entry.persona === 'ux-prototyper',
);

export const ENGINEER_DEMOS: ClaudeDemoEntry[] = CLAUDE_DEMO_LIBRARY.filter(
  (entry) => entry.persona === 'engineer',
);

export const claudeDesktopFeaturedDemos: CliScript[] = [
  uxInviteButtonSilentClickDemo,
  uxBillingDrawerPrototypeDemo,
  engTransitiveImpactGuardrailDemo,
  engStaleObservationClueDemo,
];
