import type { CliScript } from '../../components/console/cli-types';

// ============================================================================
// Storybook-only Claude Desktop demo scripts (UX/Prototyper + Engineering).
// The 3 curated website demos live in `components/console/demo-scripts.ts`.
// ============================================================================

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
