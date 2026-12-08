# Phase 150 Master Handoff & Planning Document: Claude Desktop / Google Antigravity Redesign (Plan B)

**Date:** 2026-11-26 *(updated 2026-12-08 — Phase 2B Dashboard Cutover + Phase 2C UX & Workspace Restructuring `8524d275..4227c6de`)*  
**Owner:** Eric Bintner  
**Status:** **Phase 2A + 2B + 2C Complete & Committed** (`@prep/ui` Canonical Light/Dark Design System + Project-First `WorkspaceShell` + Persistent Minified `PipelineDock` + Unified `Knowledge Scope` & `Graph Scope` + Standardized Back/Close/`Escape` + Marketing-Aligned Dark Mode Default + `GET /projects/{project_id}/agent-activity` API + `main` `b4eea67b6` merge).  
**Isolated Worktree:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/adjustable-panel-layout-ab3a77` (branch `claude/adjustable-panel-layout-ab3a77`, synced through `main` `b4eea67b6`).  
**Root Checkout Guarantee:** `/Volumes/4TB-BAD/HumanAI/CoDRAG` remains **100% untouched** (71 pre-existing WIP entries, 8 stashes).  
**Live Worktree Servers:**
- **Dashboard Vite:** `http://127.0.0.1:5274/` (`--port 5274 --strictPort`, backed by healthy daemon `http://127.0.0.1:8400`)
- **Storybook Source of Truth:** `http://127.0.0.1:6006/` (`packages/ui`, Mode: Light / Dark — all legacy A–N style pickers scrapped)

> **Companion detailed artifacts in `.handoff/phase150-claude-agy-redesign/`** (gitignored):  
> `01_panel_and_chrome_census.md` · `02_claude_antigravity_patterns.md` · `03_bluesky_and_simplification_plans.md` · `04_worktree_dev_status.md` · `05_verification_report.md`

---

## §1. Executive Summary & Strategic Shift

### Why We Replaced Both Incumbent RGL and Phase 150 D1b
1. **Incumbent (`react-grid-layout`, 30 registered panels, 35 out-of-grid chrome elements):**
   - Treats a known-domain local code-index supervisor (`PRODUCT.md`) like a Grafana/Datadog wallboard: 10 visible panels by default, **59% canvas fill** at `1600×1000`, **200px unreachable right clipping** at `1280px` (`DashboardGrid.tsx:34` `useState(1200)`), and **632–832px** lost on the left edge when `Sidebar` (`240–480px`) and `ProjectOperationsPanel` (`352px`) open together.
   - Suffers from severe visual fatigue: `packages/ui/src/tokens/index.css:25` had `--font-sans` set to `'JetBrains Mono'` and `h3` pinned to mono, with **437 sub-12px text classes** (`338` `text-[10px]`, `27` `text-[9px]`, `1` `text-[8px]`, `71` `text-[11px]`), 4 colliding `fixed top-0` banners, 3 toast systems (1 dead), unused `--z-*` tokens, and light-mode contrast failures (`1.34–2.56:1`) on the default light theme.
2. **Phase 150 D1b (7-region paned grid, 5 CSS container-query tiers `T0–T4`):**
   - Eliminated drag-and-drop and card shadows, and established the right truth rules (`stageResolver.ts`, honest MCP Agent supervision, symptom-to-evidence drawer).
   - **Still failed the Claude Desktop / Antigravity calm test:** 7 simultaneous regions (5/8 Impeccable cognitive-load failures), `188px` of remaining workspace on Tauri's default `1200×800` window when ops + incident drawer open, **`~60px` of scrolling space at 200% WCAG 1.4.10 zoom** under the 320px pinned Monitor Band floor, `Cmd/Ctrl+1–9` browser tab-switch collisions, heavy 5-tier `@container` / pinwheel / per-axis collapse machinery, and zero visual/typography relief.
3. **Approved Strategic Direction — Plan B (Antigravity 3-Zone Workspace + Claude Quiet Overview Canvas):**
   - **One collapsible Left Rail** (`240px` expanded / `64px` icon rail, auto-collapsing `<960px` with overlay expand) holding Projects + 4 top-level views (`Overview`, `Explore`, `Health`, `Scope`) + Footer (`AI Gateway` pill, **Light/Dark toggle**, `Settings`).
   - **One focused Primary Stage** with a sticky `min-h-[52px] flex-wrap` `ProjectHeader` (inline `Serve over MCP`, `Auto-run`, `Run/Pause`, `TeamSyncIndicator` with `Sync Now`, `Logs` toggle with live alert badge, and `⋯` project lifecycle menu — retiring the 352px second left sidebar!) and clean accessible sub-tabs inside `Explore` & `Health`.
   - **One contextual Right Auxiliary Pane** (`380px` flex-push `>=960px`, `fixed` overlay with backdrop `<960px` for 200% zoom) for `Pipeline`, `Logs`, `AI & Budget`, `Inspector`, and `Connect IDE`.
   - **85–95% React component & hook reuse:** Existing internals (`GraphEnrichmentPipeline` + `stageResolver.ts` + DEC-8 rollback, `FolderTreePanel`, `GraphStructurePanel`, `SearchPanel`/`SearchResultsList`/`ChunkPreview`/`ContextOptionsPanel`/`ContextOutput`, `TraceExplorer`, `AtlasLensContainer`, `ArchitectureDiagramDetail`, `SubsystemBlueprintsPanel`, `AuditPanel`, `OpportunitiesPanel`, `ConceptsPanel`/`ConceptsDetail`, `LogConsole`, `McpSnippetCard`, `SettingsOverlay`, and all core hooks) are reused intact without rewriting business logic!
   - **Storybook-first Design System & Two Canonical Modes:** Dark mode anchored on the active marketing site (`direction-m` midnight-indigo + Aurora cyan, calm Operate hairlines with zero neon panel glow) + crisp new Architectural Light Mode. All legacy `A–N` style pickers are scrapped.

---

## §2. Complete Research & Audit Synthesis

### 2.1 Complete 30-Panel Disposition Matrix (`01_panel_and_chrome_census.md`)

All 30 entries in `packages/ui/src/config/panelRegistry.ts:33-406` (+ 2 dangling `DEFAULT_LAYOUT` IDs `agent-scope`/`watch` and dynamic `pinned:<path>` panels):

| Disposition | Count | Panel IDs & Exact Target Fate |
|---|---:|---|
| **`KEEP + UI CLARITY PASS`** | **12** | `trace-pipeline` (Overview inline collapsible + Right Aux `Pipeline`), `file-tree` (`Scope`), `search` (`Explore › Search`), `trace` (`Explore › Impact`), `atlas` (`Explore › Atlas`), `architecture` (`Explore › Architecture`, direct canvas), `subsystem-blueprints` (`Explore › Blueprints` when `archeologyStatus?.enabled`), `audit` (`Health › Audit`), `opportunities` (`Health › Opportunities`), `concepts` (`Health › Concepts`), `token-budget` (Right Aux `AI & Budget` meter), `activity-heatmap` (secondary/optional footer) |
| **`MERGE INTO <target>`** | **7** | `context-options` + `results` + `context-output` → `UnifiedSearchView` (`Explore › Search`, all sharing `useSearchContext`); `graph-structure` (Coverage, Queue, Patterns, Update/Rescan) → `UnifiedScopeView` + Overview/Pipeline; `index-health` → Overview Freshness Card; `health_scanner` → `Health › Audit`; `build` → Header `Run` + First-Run CTA + Settings › Danger Zone |
| **`REPURPOSE AS <target>`** | **5** | `status` (`IndexStatusCard`) → `OverviewCanvas` Freshness Card + **App-root `GitignoreHygieneModal`** + `lastError` alert; `log-console` → Right Aux `Logs` tab (keeping `BugReportModal`); `agent-ops` → Honest MCP Supervision in `OverviewCanvas` + Paperclip/Engines split to Settings; `mcp-snippet` → Settings › Integrations + First-Run Onboarding + Right Aux `Connect`; `usage-guide` → First-Run Onboarding copy |
| **`REMOVE` (Unwire from Dashboard)** | **6** | `llm-status` (rewire `SidebarAIGateway` → Right Aux `AI & Budget` / Settings › Models), `deep-analysis` (Settings only), `spaghetti`, `goalposts`, `advisor`, `roadmap` (+ stop unconditional fetches on project switch!) |
| **Non-registry entries** | **3** | Dangling `agent-scope` & `watch` (drop from runtime layout); dynamic `pinned:<path>` → Right Aux `Inspector` tab (`PinnedTextFilesPanel` reusing `ProjectTabs`) |

### 2.2 35 Out-of-Grid Chrome Elements & Homeless Controls Resolved
- **4 stacked `fixed top-0` banners** (`UpdateBanner` `z-[90]`, project-limit `z-[95]`, stale-daemon `z-[96]`, daemon-lost `z-[100]`) → **1 in-flow `BannerStack`** above `WorkspaceShell`.
- **3 toast systems** (dashboard-local dark-only `Toast.tsx`, `packages/ui` `ToastProvider`, dead `ErrorToast.tsx`) + **3 native `window.alert`/`confirm`** → **1 portaled, light/dark WCAG AA `ToastProvider`** (`z-[120]`, above `SettingsOverlay` `z-[110]`, centered clear of side drawers) + inline accessible confirmations (`FolderTreePanel` already upgraded in Phase 2A).
- **2 left panels** (`Sidebar` 240–480px + `ProjectOperationsPanel` 352px) → **1 collapsible Left Rail** (`240px`/`64px`) + inline controls in `ProjectHeader` + `ProjectRowOverflowMenu` on locked/archived rows.
- **Homeless controls explicitly protected:**
  1. `GitignoreHygieneModal` (`useDashboardPanels.tsx:858-865`) → hoist to `App.tsx` root before dissolving `status`; route First-Run "Initialize Index" through `handleBuild`.
  2. `McpSnippetCard` + `resolveMcpConfig` (`useDashboardPanels.tsx:468-482`) → Settings › Integrations + First-Run `OverviewCanvas` + Right Aux `Connect`.
  3. `lastError` (`useDashboardPanels.tsx:845`) → `OverviewCanvas` Freshness Card + Alert / Right Aux Logs.
  4. `GraphStructurePanel` Queue/Patterns/Update (`GraphStructurePanel.tsx:385-672`) → `UnifiedScopeView`.
  5. `SyncStatusCard`'s sole `Sync Now` button → upgraded into `TeamSyncIndicator`'s keyboard-accessible click popover (done in Phase 2A!).
  6. `openDetails('llm-status')` & `openDetails('subsystem-blueprints')` → rewire to Right Aux `ai` tab / Settings › Models and `Explore › Blueprints`.

### 2.3 Reference Patterns Extracted (`02_claude_antigravity_patterns.md`)
- **Google Antigravity 2.0 (`antigravity_guide/SKILL.md`, `app.md`, `ide.md`, `sdk.md`):** Strict 3-zone spatial singularity (1 collapsible Left Rail, 1 Focused Primary Stage, 1 Contextual Right Auxiliary Pane for background tasks/terminals/artifacts/diffs), passive-vs-instructive-vs-collaborative depth split, scoped global vs. per-project overrides.
- **Claude Code / Desktop (`/Volumes/Thunderbolt/AI/OSS/open-claude-code`):** Quiet 1-line `StatusBar` restraint (semantic color only above threshold), collapsed 1-line tool execution with progressive disclosure, on-demand diagnostic views (`/mcp`, `/doctor`, `/cost`), safe-by-default permissions.
- **Impeccable (`operate.md`, `distill.md`, `critique.md`, `craft-floor.md`):** One workhorse sans-serif UI family, strict semantic monospace, 12px floor, two-tone neutral layering (`--background` rail vs `--surface` stage), zero nested cards, zero eyebrows/kickers above headings, zero emoji icons, `<=4` top-level nav items (Miller's Law).

### 2.4 Blue-Sky Redesigns, Scrutiny Matrix & Plans A/B/C (`03_bluesky_and_simplification_plans.md`)
Three blue-sky architectures were designed and scored (1–5) against Incumbent RGL and Phase 150 D1b:

| Axis | Incumbent RGL | Phase 150 D1b | Blue-Sky 1: Antigravity 3-Zone | Blue-Sky 2: Claude Quiet Canvas | Blue-Sky 3: Linear/Vercel Stream |
|---|:---:|:---:|:---:|:---:|:---:|
| **Claude / Antigravity Feel** | 1 | 2.5 | **5** | **5** | 4 |
| **Cognitive Load** *(Impeccable 8-item)* | 1 *(7/8 fail)* | 2.5 *(5/8 fail)* | **4.5 *(1/8)*** | **5 *(0/8)*** | 4 *(1/8)* |
| **R3 Speed** *(First-Run / Steady / Build / Incident / Explore)* | 1–3 | 2.5–4.5 | **4.5–5** | 2.5–5 | 3–5 |
| **1200×800 & 200% Zoom (WCAG 1.4.10)** | 1 | 2 | **5** | **5** | 4.5 |
| **Component Reuse / Low Rewrite Cost** | — | 2 | **4.5 (~90%)** | 3.5 | 2 |

- **Winning Hybrid (Approved as Plan B):** Blue-Sky 1's Antigravity 3-Zone Shell + Blue-Sky 2's Quiet `OverviewCanvas` + Blue-Sky 3's single-column scannable list/inspector inside `Health` and `Search`.
- **Altitude Options Evaluated:** Plan A (5–7d pragmatic shell keeping D1a ops panel) · **Plan B (10–14d recommended & approved: full 3-zone workspace + honest `agent-activity` API + single left rail)** · Plan C (15–20d repaired D1b paned grid).

### 2.5 Phase 150 Handoff §6 Q1–Q8 Summary
- **Q1 (Monitor/Explore):** Keep the split, express it via 1-line persistent status + focused `Overview`/`Explore`/`Health`/`Scope` views instead of a pinned 3-column mosaic. *(Challenges §3 11-06 D1b grid.)*
- **Q2 (Header/Chrome):** In-flow `BannerStack` + sticky `min-h-[52px] flex-wrap` `ProjectHeader` (folding daily ops controls out of the 352px second left panel) + single portaled `ToastProvider` + Left Rail footer Settings & Light/Dark toggle. *(Challenges §3 09-10 two left panels.)*
- **Q3 (One source for "running"):** Exported pure `pipelineHeadline()` directly from `packages/ui/src/components/trace/stageResolver.ts` over `groupRunViewsFrom` (5 stages/group, `wait_seconds`, `archeology` waves, `STALLED` threshold ≥ 3600s or `watchdog_heartbeat_stale`).
- **Q4 (Honest Agent pane):** Never claim stdio `"Connected"`/`"Offline"`. Show Serve exposure + `"Last agent call Nm ago · <Client>"` + 24h calls/latency/empty-search streak alert (`>=3`) + observations + opt-in `secret_scan._redact` 80-char query previews (default `null`).
- **Q5 (Which "fresh"):** Active/paused/failed pipeline always wins over Fresh; idle graph projects require `stale_count === 0 && untraced === 0`; trace-disabled projects explicitly state `"Code index · Fresh (Graph off)"`.
- **Q6 (Sequencing):** Wave 0 tokens/safety/a11y → Storybook Source of Truth → clean Phase 2B dashboard shell swap (not a blind D1b big-bang cutover).
- **Q7 (Missed in 11-17 review):** Tauri `1200×800` default & `SidebarPipelineQueue` missing Bearer auth (fixed!), light-mode contrast & dead C/E/I themes, idle ~44 req/min polling + dead-hook hydration, unified daemon-down UX, `prefers-reduced-motion` spinner freeze (fixed!), docs site coupling, 49 unrendered crashed runs.
- **Q8 (Type scale):** Fixed NOW in Phase 2A (`--font-sans` → sans-serif, `h3` un-pinned, 12px floor, Tailwind config parity) — single highest-ROI change for WCAG 2.2 AA and Claude/Antigravity calm.

### 2.6 Five Mandatory Repo Safety Guardrails (Verified in `05_verification_report.md`)
1. **`websites/apps/docs` `@prep/ui` export coupling:** `demos.tsx:16-77` & `dashboard/page.tsx:4-12` import **14+ symbols/types**: `SyncStatusCard`, `PanelPicker`, `RoadmapPanel`, `RoadmapNode`, `GoalpostQuestion`, `VelocityResponse`, `SprintSuggestion`, `AgentOpsPanel`, `IndexStatusCard`, `IndexStats`, `ContextOptionsPanel`, `ContextViewer`, `LLMStatusWidget`, `TraceCoveragePanel`, `DashboardLayout`, `PanelDefinition`. **Rule:** Unwire retired panels from `src/prep/dashboard` ONLY; keep all `@prep/ui` barrel exports intact until a lockstep docs PR.
2. **Phase 145 Playwright Smoke & UAT Harness DOM contracts:** `tools/playwright_smoke.py:387,2292` waits for `[data-testid="pipeline-panel"]` on initial load, `:2312,2327` click `[data-testid="pipeline-build-trace-hero"]` / `[data-testid="pipeline-run-{group}"]`, `invariants.py:161` queries `[data-testid^="pipeline-stage-row-"]`, and `data-testid="stale-daemon-banner"` is asserted. **Rule:** Mount collapsible `<GraphEnrichmentPipeline collapsible defaultCollapsedWhenIdle />` inline inside `OverviewCanvas`'s `pipelineSlot` so `[data-testid="pipeline-panel"]` stays live in DOM on load!
3. **Three existing Vitest guard tests:**
   - `RebuildRollbackConfirmation.test.tsx:77,94,105,111` asserts `role="dialog"` → kept intact; `ProjectOperationsPanel.tsx:77` & `RightAuxPane` Esc-yield tightened to `[role="dialog"][aria-modal="true"],[role="alertdialog"]`!
   - `src/prep/dashboard/src/hooks/__tests__/useDashboardPanels.pipelineSlices.test.ts:24-40` uses `readFileSync` on `useDashboardPanels.tsx` for `pipelineGroups={p.pipelineGroups}` etc. → update this source-pin test in Phase 2B if `<GraphEnrichmentPipeline>` moves to a new file.
   - `navigationExports.test.ts:60-75` asserts all 10 navigation exports on one line in `packages/ui/src/index.ts`, and `ProjectList.row.test.tsx` asserts zero `useState` and no banned prop names in `ProjectList.tsx` → both kept 100% green in Phase 2A!
4. **Browser-safe shortcuts (`prep ui` + Tauri):** Never bind `⌘L` (browser URL bar) or browser-only `⌘,` (macOS browser Settings). Use `` Ctrl+` `` / `g l` (Logs/Aux), `g s` (Settings, with `⌘,` in Tauri only), `g o` / `g e` / `g h` / `g c` (Overview / Explore / Health / Scope).
5. **Explicit WCAG 1.4.10 (`<=960px` / 200% zoom) reflow:** Left Rail auto-collapses to `64px` (overlay sheet expand), `RightAuxPane` switches from `380px` flex-push to `fixed inset-y-0 right-0 max-w-[380px]` overlay with backdrop, and `ProjectHeader` uses `min-h-[52px] flex-wrap` folding secondary chips into `⋯`.

---

## §3. Canonical Design System & Token Spec (Storybook Source of Truth)

Implemented in `packages/ui/src/tokens/index.css`, `packages/ui/src/styles/index.css`, `packages/ui/tailwind.config.js`, `src/prep/dashboard/tailwind.config.js`, and `packages/ui/.storybook/preview.tsx`.

### 3.1 Color Tokens & Measured WCAG 2.2 AA Contrast Ratios

| Token | Light Mode (`:root`, default) | Light Contrast | Dark Mode (`.dark, [data-theme="dark"]`, Marketing `direction-m` anchor) | Dark Contrast |
|---|---|---|---|---|
| `--background` *(rail/shell)* | `222 25% 97%` (`#f5f7f9`) | ground | `230 58% 8%` (`#090d20`) | ground |
| `--surface` *(stage canvas)* | `0 0% 100%` (`#ffffff`) | primary surface | `232 48% 12%` (`#10142d`) | primary surface |
| `--surface-raised` | `222 20% 94%` (`#edeef3`) | elevated control | `232 42% 17%` (`#191e3e`) | elevated control |
| `--border` / `--border-subtle` | `220 18% 86%` / `220 18% 91%` | crisp hairline | `230 30% 24%` / `232 32% 18%` | calm hairline (no neon glow) |
| `--text` / `--foreground` | `228 48% 11%` (`#0f162a`) | 18.2:1 white / 15.7:1 raised | `205 45% 95%` (`#ecf4f8`) | 16.2:1 surface / 14.5:1 raised |
| `--text-muted` | `224 20% 35%` (`#47516b`) | 7.9:1 white / 6.8:1 raised | `222 22% 72%` (`#a8b1c7`) | 8.4:1 surface / 7.5:1 raised |
| `--text-subtle` | `222 15% 43%` (`#5d677e`) | 5.7:1 white / 4.89:1 raised | `224 18% 60%` (`#868fa8`) | 5.7:1 surface / 5.10:1 raised |
| `--primary` / `-hover` | `192 92% 29%` (`#06738e`) / `24%` | 5.45:1 on white / 4.71:1 raised | `186 100% 52%` (`#0ae7ff`) / `62%` | 12.0:1 on surface |
| `--primary-foreground` | `0 0% 100%` (`#ffffff`) | 5.45:1 on primary | `230 58% 8%` (`#090d20`) | 12.74:1 on primary |
| `--success` / `-foreground` | `154 76% 27%` / `154 78% 22%` | 5.44:1 white / 6.11:1 pill | `152 68% 52%` / `152 76% 72%` | 9.76:1 surface / 9.92:1 pill |
| `--warning` / `-foreground` | `32 92% 33%` / `30 92% 26%` | 5.29:1 white / 6.64:1 pill | `38 95% 58%` / `42 96% 72%` | 9.69:1 surface / 9.81:1 pill |
| `--error` / `-foreground` | `0 72% 45%` / `0 74% 38%` | 5.83:1 white / 6.06:1 pill | `0 84% 65%` / `0 90% 78%` | 5.51:1 surface / 7.13:1 pill |
| `--info` / `-foreground` | `196 92% 31%` / `196 92% 25%` | 5.49:1 white / 6.37:1 pill | `194 92% 60%` / `194 94% 75%` | 9.54:1 surface / 9.15:1 pill |

### 3.2 Typography, Z-Index, Motion & Browser Surface Rules
- **Typography:** `--font-sans`: `'Inter', 'IBM Plex Sans', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif`; `--font-heading`: `'IBM Plex Sans', 'Inter', system-ui, sans-serif` (all `h1`–`h6`, un-pinning `h3` from mono); `--font-mono`: `'JetBrains Mono', ui-monospace, 'Cascadia Code', monospace` strictly for code, paths, branches, logs, and `tabular-nums`. Hard **12px (`text-xs`) floor**; `13–14px` body.
- **Z-Index Ladder:** `--z-base: 0`, `--z-aux: 40`, `--z-dropdown: 50`, `--z-sticky: 60`, `--z-popover: 70`, `--z-modal-backdrop: 80`, `--z-modal: 90`, `--z-settings: 110`, `--z-toast: 120`, `--z-tooltip: 130`.
- **Browser Surfaces & A11y (`modern-web-guidance`):** Explicit `color-scheme: light | dark`, `accent-color: hsl(var(--primary))`, themed `::selection`, `caret-color`, `scrollbar-color` (keeping accessible `scrollbar-width: auto`), `@media (forced-colors: active)` focus fallback, and `@media (prefers-reduced-motion: reduce)` with `animation-name: none !important` (so spinners settle cleanly instead of freezing mid-frame).
- **Style Picker Scrapped in Storybook:** `packages/ui/.storybook/preview.tsx` removed the 15-option `prepTheme` (`A..N`) toolbar selector and unconditionally removes `data-prep-theme` on `<html>`, leaving a clean **Light / Dark** toggle. (`themes/index.css` & `direction-m.css` remain untouched for `websites/apps/marketing`.)

---

## §4. Complete Inventory of Built & Committed Phase 2A Code

All code below is already implemented, typechecked (`0` errors), unit-tested (`packages/ui` **44/44 files, 604/604 tests PASS**; Python `test_project_agent_activity.py` PASS), and verified clean with `impeccable detect --json` (`[]` findings) inside `/Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/adjustable-panel-layout-ab3a77`.

### 4.1 Tokens, Tailwind Sync & Shared Primitives (`tokens-storybook`)
- `packages/ui/src/tokens/index.css` & `packages/ui/src/styles/index.css` — Canonical Light/Dark tokens, sans-serif typography, z-index ladder, reduced-motion fix, fixed dead `var(--color-*)` refs.
- `packages/ui/tailwind.config.js` & `src/prep/dashboard/tailwind.config.js` — Full parity (`font-heading`, `primary-foreground`, `secondary`, `accent`, `destructive`, `input`, `ring`, status `-foreground`, semantic `zIndex`, `animate-indeterminate`).
- `packages/ui/src/components/status/StatusBadge.tsx` (+ `StatusBadge.test.tsx`, `scripts/check-dot-contrast.mjs`) — WCAG 2.2 AA semantic token pills (`bg-*-muted text-*-foreground`, `text-xs`, `motion-safe:animate-pulse`) and verified `>=3.19:1` Light / `>=3.75:1` Dark dot fills.
- `packages/ui/src/components/primitives/Toast.tsx` — Portaled Light/Dark `ToastProvider` (`z-[120]`, centered `bottom-5`, added `'success'` variant + Lucide icons, `aria-live="polite"`).
- `packages/ui/src/components/primitives/InfoTooltip.tsx` — Raised portal `z-50` → `z-[130]` (above `SettingsOverlay`), `role="tooltip"`, keyboard focus positioning, `Escape` close.
- `packages/ui/.storybook/preview.tsx`, `manager.ts`, `stories/demos/DesignSystem.stories.tsx` (+ `.css`), `stories/VisualDirections.mdx` — Scrapped `A..N` style picker; `Workspace/` stories render fullscreen without `PanelChrome`.

### 4.2 Workspace 3-Zone Design System, `pipelineHeadline()` & Stories (`ui-architect`)
- `packages/ui/src/components/trace/stageResolver.ts` (+ `stageResolver.test.ts`, 48/48 tests):
  - Exports `pipelineHeadline(input: PipelineHeadlineInput): PipelineHeadline` (+ `PipelineHeadlineState`, `PipelineIncidentAnchor`).
- `packages/ui/src/components/workspace/` (exported from `packages/ui/src/index.ts`):
  - `types.ts` — `WorkspaceSection`, `ExploreSubTab`, `HealthSubTab`, `RightAuxTab`, `WorkspaceBanner`, `AgentActivityData`, `AgentRecentCall`, `OverviewFreshnessSummary`, `ProjectHeaderMetadata`.
  - `BannerStack.tsx` — Priority notice bar (`daemon_lost > stale_daemon > update > project_limit`, preserves `data-testid="stale-daemon-banner"`).
  - `WorkspaceShell.tsx` — 3-zone shell (`projectsSlot`, `activeSection`, `subTabs`, `header`, `banners`, `auxOpen`/`auxTab`/`auxContent`, `aiGateway`, `colorMode`/`onToggleColorMode`, `onOpenSettings`, `forceNarrow`, browser-safe shortcuts `` Ctrl+` `` & `g o/e/h/c/l/s`, `<960px` overlay reflow).
  - `ProjectHeader.tsx` — Sticky `min-h-[52px] flex-wrap` bar (`Serve`, `Auto-run`, `Run/Pause`, `TeamSyncIndicator`, compact portaled `ArcheologyFreezeBadge`, `Logs` toggle + `alertCount`, portaled `⋯` lifecycle menu with `Priority`, `PipelineMode` [`production`|`reverse_engineer`], `Archeology`, `Archive`/`Unarchive`, `Delete`).
  - `OverviewCanvas.tsx` — Calm `max-w-4xl` home (Quick Search Jump Bar, First-Run 2-step Onboarding, 2-up Index/Scope & Honest Agent Supervision cards, inline collapsible `pipelineSlot`, opt-in expandable redacted recent agent calls).
  - `UnifiedSearchView.tsx` — Composes `SearchPanel` (`bare`), collapsible `ContextOptionsPanel`, `SearchResultsList`, `ChunkPreview`, `ContextOutput`.
  - `UnifiedScopeView.tsx` — Composes `FolderTreePanel` (*Manual Scope*) + `GraphStructurePanel` (*Pipeline Coverage & Queue*).
  - `RightAuxPane.tsx` — Contextual tabs (`pipeline`, `logs`, `ai`, `inspector`, `connect`), `380px` push `>=960px` / `fixed` overlay `<960px`, Esc yielding to `[role="dialog"][aria-modal="true"],[role="alertdialog"]`.
  - `ProjectRowOverflowMenu.tsx` — Portaled `⋯` row menu for locked/archived projects in `ProjectList`.
  - Unit tests: `__tests__/BannerStack.test.tsx`, `__tests__/WorkspaceShell.test.tsx`, `__tests__/OverviewCanvas.test.tsx`.
- Navigation & Header primitives updated:
  - `ProjectList.tsx` — Stateless `compactStatusMode` (1-dot status from `projectHeadlines`) + `renderRowAction` slot + locked-row `Unarchive` button (`ProjectList.row.test.tsx` & `ProjectList.tokens.test.ts` green).
  - `ProjectOperationsPanel.tsx` (+ test) — Line 77 Esc-yield tightened to `[role="dialog"][aria-modal="true"],[role="alertdialog"]`.
  - `SidebarPipelineQueue.tsx` — Added `authToken`/`headers` support across all fetches (fixes Tauri Bearer 401s), replaced emoji badges with Lucide icons, `text-xs` floor.
  - `Sidebar.tsx` — Added `data-testid="sidebar-resize-handle"`.
  - `TeamSyncIndicator.tsx` — Keyboard-accessible button + portaled click popover with `onSyncNow` (`Sync Now`).
  - `ArcheologyFreezeBadge.tsx` — Portaled menu (`createPortal`), `Esc` close, `compact` mode, semantic Light/Dark tokens.
- Storybook Source-of-Truth Stories (`packages/ui/src/stories/Workspace/`):
  - `WorkspaceShell.stories.tsx` (7 stories incl. `SteadyState`, `ActiveBuild`, `IncidentStalled`, `FirstRunOnboarding`, `GraphOffCodeIndexOnly`, `Narrow200PercentZoom`, `WithRightAuxLogs`)
  - `ProjectHeader.stories.tsx` · `OverviewCanvas.stories.tsx` · `UnifiedSearchView.stories.tsx` · `UnifiedScopeView.stories.tsx` · `RightAuxPane.stories.tsx` · `BannerStack.stories.tsx`

### 4.3 Reused Panel Clarity & Accessibility Polish (`panel-polish`)
- `ConceptsPanel.tsx` & `ConceptsDetail.tsx` — Stripped all ~108 inline dark-hex/px styles; semantic Light/Dark tokens, `text-xs` floor, accessible `<button aria-expanded>` disclosures.
- `GraphEnrichmentPipeline.tsx` — Preserved 100% of `stageResolver.ts`, DEC-8 rollback, and all Phase 145 `data-testid`s; added non-breaking `collapsible?: boolean` & `defaultCollapsedWhenIdle?: boolean` (`[data-testid="pipeline-stages-toggle"]`, auto-expands on active/paused/rebuilding/barrier/failed/archeology); raised sub-12px labels and fixed light-mode `-400` contrast.
- `AuditPanel.tsx` & `OpportunitiesPanel.tsx` — `text-xs` floor, AA Light/Dark badge pairs, portaled `FilterDropdown` & `Export` menus to `document.body` (`z-[90]`/`z-[91]`) with capture-phase `Esc`.
- `FolderTreePanel.tsx` — Replaced `window.confirm` with inline accessible `role="alertdialog"` (safe `Cancel` auto-focused, `Esc` cancel); `text-xs` floor.
- `LogConsole.tsx` & `BugReportModal.tsx` — Semantic Light/Dark log output & AA filter chips; capture-phase `stopImmediatePropagation()` on `BugReportModal` `Esc`, focus restoration, `overscroll-contain`.

### 4.4 Read-Only Agent Supervision Backend API (`worktree-env`)
- `src/prep/api/routers/projects/agent_activity.py` (registered in `src/prep/api/routers/projects/__init__.py`) + `tests/test_project_agent_activity.py`:
  - **Endpoint:** `GET /projects/{project_id}/agent-activity?window_hours=24&recent_limit=20&include_query_previews=false`
  - Protected by Phase 154 C3 `LoopbackHostMiddleware` & `OriginGuardMiddleware` and `_srv()._require_project(project_id)` (rejects unregistered/test-polluted IDs).
  - **Response (`ok(...)` envelope):**
    ```json
    {
      "project_id": "uuid",
      "window_hours": 24,
      "activity_status": "active | inactive | locked",
      "served_over_mcp": true,
      "last_call_at": 1794929564.2,
      "last_client": "Claude Code",
      "last_tool": "prep_search",
      "calls_24h": 42,
      "clients": { "Claude Code": 30, "Antigravity": 12 },
      "by_tool": { "prep_search": 30, "prep_impact": 12 },
      "empty_calls": 3,
      "empty_rate": 0.0714,
      "error_calls": 0,
      "empty_search_streak": 0,
      "empty_search_alert": false,
      "p50_ms": 1420.5,
      "p90_ms": 6200.0,
      "unattributed_calls_in_window": 2,
      "observations": { "total": 67, "fresh": 67, "stale": 0, "by_category": {} },
      "query_previews_included": false,
      "recent_calls": [
        {
          "timestamp": 1794929564.2,
          "client": "Claude Code",
          "tool": "prep_search",
          "intent": "explain",
          "result_chars": 4722,
          "elapsed_ms": 1420.5,
          "empty": false,
          "error": null,
          "query_preview": null
        }
      ]
    }
    ```
  - **Privacy:** `query_preview` is `null` unless `include_query_previews=true`, in which case every query runs through `prep.core.secret_scan._redact` and is capped at 80 chars.

### 4.5 `main` (`b4eea67b6`) Sync — Claude Desktop Demo, Browser Folder Picker & Tier Retirement (2026-11-27)
Merged `2a341bc11..b4eea67b6` cleanly into `claude/adjustable-panel-layout-ab3a77` and aligned all Phase 2A workspace components:
- **Claude Desktop Screen Animation (`AnimatedDesktop.tsx`, `demo-scripts.ts`, `mcp-display.ts`):** Present in `packages/ui/src/components/console/` and exported from `packages/ui/src/index.ts` alongside `claudeDesktopDemo` (with `AnimatedCLI`/`AnimatedIDE` shims intact). `OverviewCanvas.tsx` now formats recent MCP tool calls through `TOOL_TITLES` from `mcp-display.ts` (e.g., `Prep: Code Search`) instead of raw wire names.
- **Browser Folder Picker (`FolderBrowser.tsx` + `GET /folders`):** Already wired into `AddProjectModal.tsx` and `PathInput.tsx` from `main` (`b4f7449de`/`412b74a49`) — preserve intact during Phase 2B.
- **Free-Tier Project Limit & Pro Upsell Retirement (`e2ab21b29`/`f45fd3c5f`/`ff71bd13e`):** One app on every tier with unlimited projects. Removed `isPro` from `ProjectList.tsx` and `ProjectHeaderMetadata` (`workspace/types.ts`), removed stale `limitReached` from `GraphEnrichmentPipeline.tsx`, and retired `BannerKind: 'project_limit'` in favor of `'notice'` (`BannerStack.tsx`, tests, stories) so `tests/test_no_tier_upsell_in_ui.py` and `tests/test_free_tier_project_limit_retired.py` pass 100%.

---

## §5. Phase 2B Dashboard Cutover (Completed 2026-11-27)

All steps below were executed and verified strictly inside `/Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/adjustable-panel-layout-ab3a77` (root checkout untouched; zero `Co-Authored-By` trailers):
- **Commit B1 (`44c1d55e4`):** Added `src/prep/dashboard/src/hooks/useAgentActivity.ts` (+ unit tests with graceful HTTP 404 fallback when live `:8400` predates restart) and replaced `Appearance.tsx`'s legacy A–N `THEME_OPTIONS` picker + `data-prep-theme` with a clean accessible `Light / Dark / System` control synced with the Left Rail footer toggle.
- **Commit B2 (`08b1230ba`):** Wired `src/prep/dashboard/src/App.tsx` and `hooks/useDashboardPanels.tsx` onto `@prep/ui`'s `<WorkspaceShell>`, `<BannerStack>`, `<ProjectHeader>`, `<OverviewCanvas>` (mounting `<GraphEnrichmentPipeline collapsible defaultCollapsedWhenIdle />` inline so `[data-testid="pipeline-panel"]` stays live in DOM), `<UnifiedSearchView>`, `<UnifiedScopeView>`, `<RightAuxPane>`, Explore sub-tabs (`search` | `impact` | `atlas` | `architecture` [direct `<ArchitectureDiagramDetail>`] | `blueprints`), and Health sub-tabs (`audit` | `opportunities` | `concepts`). Hoisted `<GitignoreHygieneModal>` to `App.tsx` root, unified toasts onto `@prep/ui`'s `ToastProvider` (deleted `ErrorToast.tsx` & local `Toast.tsx`), added `McpSnippetCard` & Paperclip `MCPConnectionCard` to `Settings › Integrations`, added `role="dialog" aria-modal="true"` + `Escape` to `AddProjectModal.tsx` (preserving `FolderBrowser`), fixed `UpdateBanner.tsx` releases URL + Tauri `shell.open` + `useUpdateBanner()`, retired dead hooks (`useSpaghettiSystem`, `useGoalpostsSystem`, `useRoadmapSystem`), deduplicated `useOpportunitiesSystem`'s 30s `/pipeline/status` poll, lazy-fetched secondary tabs, and dropped `react-grid-layout` / `react-resizable` CSS imports from `App.tsx`.
- **Verification Gate Results:** `tsc --noEmit` **PASS** (`packages/ui`, `src/prep/dashboard`, `websites/apps/marketing`, `0` new errors in `websites/apps/docs`), `packages/ui` Vitest **48/48 files (630/630 tests) PASS**, `src/prep/dashboard` Vitest **20/20 files (242 passed, 1 skipped) PASS**, `npm --workspace=src/prep/dashboard run build` **PASS**, worktree pytest (`test_no_tier_upsell_in_ui.py`, `test_free_tier_project_limit_retired.py`, `test_project_agent_activity.py`) **17/17 PASS**, and `impeccable detect --json` **`[]` (0 findings)**.

Execute all steps strictly inside `/Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/adjustable-panel-layout-ab3a77` (never touch root checkout; **zero `Co-Authored-By` trailers**).

### Step 1 — Add `src/prep/dashboard/src/hooks/useAgentActivity.ts`
- Fetch `GET /projects/${projectId}/agent-activity?window_hours=24&recent_limit=10&include_query_previews=true` via `useApiClient()` (or helper using `api.baseUrl` + Bearer token) when `selectedProjectId` changes and on a visibility-gated 30s interval.
- Map the API response into `@prep/ui`'s `AgentActivityData` shape (computing `alerts` for `!served_over_mcp` and `empty_search_alert`, mapping `recent_calls[].timestamp` → `at`).
- **Graceful 404 fallback:** If the live `:8400` daemon predates a restart and returns `404`, silently fall back to `selectedProject.activity_status` + `projectStatus.observations` with `calls24h: 0, recentCalls: []` — never toast an error!

### Step 2 — Scrap All Old Style Pickers (`Appearance.tsx` + `App.tsx`)
- Edit `src/prep/dashboard/src/components/settings/v2/pages/Appearance.tsx`:
  - Delete `THEME_OPTIONS` (`A..N`) and any theme-letter picker UI.
  - Replace with a clean **Appearance Mode (`Light` / `Dark` / `System`)** segmented control (synced to `localStorage` key `prep_ui_mode` and `prefers-color-scheme` when `'system'`).
- Edit `src/prep/dashboard/src/App.tsx`:
  - Remove `uiTheme` state, `prep_ui_theme`, and every `document.documentElement.setAttribute('data-prep-theme', ...)` call; call `document.documentElement.removeAttribute('data-prep-theme')` on boot so stale preferences from older builds cannot activate legacy themes.
  - Remove the dead `bgImage` `z-[-1]` layer and the `react-grid-layout/css/styles.css` + `react-resizable/css/styles.css` imports.

### Step 3 — Wire `App.tsx` onto `@prep/ui`'s 3-Zone `WorkspaceShell`
- Replace `<AppShell>` + `<Sidebar>` + `<ProjectOperationsPanel>` + `<SyncStatusCard>` + `<ModularDashboard>` + floating bottom-right Settings FAB with `<WorkspaceShell>`:
  - **Banners:** Build `WorkspaceBanner[]` from `isDaemonUnhealthy` (`daemon_lost`), `staleCode` (`stale_daemon`, preserving `testId: 'stale-daemon-banner'`), Tauri `UpdateBanner` state (`update`), and any general informational notice (`notice`). *(The legacy Free-tier `project_limit` banner is retired on `main` `f45fd3c5f` — do NOT re-introduce it or any `isPro`/`limitReached` check!)*
  - **Left Rail `projectsSlot`:** Mount `<ProjectList compactStatusMode projectHeadlines={...} renderRowAction={(p, { isLocked }) => <ProjectRowOverflowMenu ... />} />` (reusing existing `handleUnarchiveProject`, `handleArchiveProject`, `handleDeleteProject` via `ConfirmDialog`).
  - **Header (`ProjectHeader`):** Compute `headline = pipelineHeadline({ live: pipelineGroups, lastRuns: pipelineLastRuns, barrier, archeology: archeologyStatus, zeroOutputStages })`. Wire `onToggleServe` → `handleToggleActive`, `onToggleAutoRun` → `handleSetAutoBuild`, `onRunOrPause` → pause/resume/run, `onSyncNow` → `api.syncNow`, `onViewBlueprints` → switch to `explore` / `blueprints`, `onToggleAux` → open/close `RightAuxPane`, lifecycle actions (`Priority`, `PipelineMode`, `ArcheologyPreflight`, `Archive`, `Delete`).
  - **4 Focused Views (`activeSection`):**
    1. `overview`: `<OverviewCanvas>` with `pipelineSlot={<GraphEnrichmentPipeline collapsible defaultCollapsedWhenIdle ... />}` (keeping `[data-testid="pipeline-panel"]` & stage rows live in DOM!), `mcpSnippetSlot={<McpSnippetCard resolveConfig={resolveMcpConfig} />}`, `onInitializeIndex={() => void handleBuild()}` (runs Gate 1!), `onQuickSearch={(q) => { search.setQuery(q); search.handleSearch(q); setSection('explore'); setExploreTab('search'); }}`.
    2. `explore` (sub-tabs `search` | `impact` | `atlas` | `architecture` | optional `blueprints` when `archeologyStatus?.enabled`): `<UnifiedSearchView>`, `<TraceExplorer>`, `<AtlasLensContainer>`, `<ArchitectureDiagramDetail>` (direct canvas, skipping stub modal!), `<SubsystemBlueprintsPanel>`.
    3. `health` (sub-tabs `audit` | `opportunities` | `concepts`): `<AuditPanel>`, `<OpportunitiesPanel>`, `<ConceptsPanel>` (clicking a concept opens `<ConceptsDetail>` in `RightAuxPane` `inspector` tab!).
    4. `scope`: `<UnifiedScopeView>` (`FolderTreePanel` + `GraphStructurePanel`).
  - **Right Auxiliary Pane (`auxContent`):**
    - `pipeline`: `<SidebarPipelineQueue baseUrl={...} authToken={...} queueVersion={queueVersion} />` + active stage summary.
    - `logs`: `<LogConsole ... />` (preserves `BugReportModal` launcher!).
    - `ai`: `<SidebarAIGateway>` slot summary + `<ConcurrencyResetPanel>` (Phase 119 `POST /compute/concurrency/clear`) + `<TokenBudgetPanel>` + "Configure Models →" (`openSettingsAt('models')`).
    - `inspector`: Active `<ConceptsDetail>`, `<PinnedTextFilesPanel>`, or selected chunk/node detail.
    - `connect`: `<McpSnippetCard resolveConfig={resolveMcpConfig} />`.
  - **Footer:** `aiGateway` status pill (opens Right Aux `ai`), `colorMode` + `onToggleColorMode`, `onOpenSettings={() => openSettingsAt(selectedProjectId ? 'sources' : 'appearance')}`.

### Step 4 — Safety, Modal, Toast & Polling Cleanup
- **Hoist `<GitignoreHygieneModal />`** from `useDashboardPanels.tsx:858-865` to `App.tsx` root (beside `AddProjectModal` and `ArcheologyPreflightModal`).
- **Unify Toasts:** Replace all `showToast(...)` calls in `App.tsx` with `useToast().push(...)` from `@prep/ui`'s `ToastProvider` (already mounted in `main.tsx:33-35`). Delete `src/prep/dashboard/src/components/ErrorToast.tsx` and `src/prep/dashboard/src/components/Toast.tsx`.
- **Settings › Integrations (`src/prep/dashboard/src/components/settings/v2/pages/Integrations.tsx`):** Add `<McpSnippetCard resolveConfig={resolveMcpConfig} />` and Paperclip `<MCPConnectionCard>` (titled `"Paperclip skill"`) + move HR/Researcher/Custodian engine controls to Project Settings.
- **Modal & Banner Fixes:**
  - `packages/ui/src/components/project/AddProjectModal.tsx`: Keep `main`'s `FolderBrowser` / `PathInput` picker intact while adding `role="dialog" aria-modal="true"` and `Escape` close handler.
  - `src/prep/dashboard/src/components/UpdateBanner.tsx`: Fix release URL `MagneticAnomaly/SourcePrep-MCP/releases` → `MagneticAnomaly/SourcePrep/releases` and use Tauri `shell.open` when in Tauri.
- **Stop Idle Polling Waste:**
  - Remove/gate unconditional hydration calls for `useSpaghettiSystem`, `useGoalpostsSystem`, and `useRoadmapSystem` in `App.tsx`.
  - Deduplicate `useOpportunitiesSystem`'s redundant 30s `/pipeline/status` poll (feed from `useEnrichment`).
  - Lazy-trigger `Explore` (`atlas`, `architecture`) and `Health` (`audit`, `opportunities`, `concepts`) fetches on section activation rather than firing all on every project switch.
- **Update Source-Pin Test:** Update `src/prep/dashboard/src/hooks/__tests__/useDashboardPanels.pipelineSlices.test.ts:24` to point at the new file mounting `<GraphEnrichmentPipeline>` (and keep forwarding `pipelineGroups`, `pipelineLastRuns`, `zeroOutputStages`).
- **DO NOT touch `@prep/ui` barrel exports** needed by `websites/apps/docs` (`SyncStatusCard`, `PanelPicker`, `RoadmapPanel`, `AgentOpsPanel`, `IndexStatusCard`, `ContextOptionsPanel`, `ContextViewer`, `LLMStatusWidget`, `TraceCoveragePanel`, `DashboardLayout`, `PanelDefinition`, and the 10 navigation exports).

### Step 5 — Phase 2B Verification Gate (Run in Worktree Before Committing)
```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/adjustable-panel-layout-ab3a77

# 1. TypeScript across all 4 workspaces
cd packages/ui && npx tsc --noEmit -p tsconfig.json && cd ../..
cd src/prep/dashboard && npx tsc --noEmit -p tsconfig.json && cd ../../..
cd websites/apps/docs && npx tsc --noEmit -p tsconfig.json && cd ../../..
cd websites/apps/marketing && npx tsc --noEmit -p tsconfig.json && cd ../../..

# 2. Unit tests & production build
npm --workspace=packages/ui test -- --run
npm --workspace=src/prep/dashboard test -- --run
npm --workspace=src/prep/dashboard run build
PYTHONPATH=src /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest \
  tests/test_no_tier_upsell_in_ui.py \
  tests/test_free_tier_project_limit_retired.py \
  tests/test_project_agent_activity.py -q

# 3. Mechanical Impeccable detector
/Users/ericbintner/.gemini/config/skills/impeccable/scripts/impeccable detect --json \
  packages/ui/src/components/workspace src/prep/dashboard/src

# 4. Live visual & smoke verification
# - Storybook http://127.0.0.1:6006/ (Workspace/* stories in Light & Dark)
# - Dashboard http://127.0.0.1:5274/ (Light & Dark at 1600x1000, 1200x800, 200% zoom 800px/640px)
# - Playwright smoke: tools/playwright_smoke.py --dashboard-url http://localhost:5274
# - Verify git log has ZERO Co-Authored-By trailers and root checkout is untouched
```

---

## §6. Post-cutover UX and layout refinements (`8524d275..4227c6de`)

Following the initial Phase 2B cutover (`08b1230ba`), live walkthroughs surfaced five iterative UX, visual, and structural refinements, all committed cleanly on `claude/adjustable-panel-layout-ab3a77`:

1. **`8524d275` — Freshness visibility, queue counts, and Knowledge Scope access:** Surfaced `traceStaleCount`, `ragStaleCount`, `pendingPipelineCount` (`traceStale + untraced`), dual Structural Graph / Deep LLM Enrichment progress bars, and direct navigation to `Knowledge Scope` (`RagFileTreeView`) and `Graph Enrichment`.
2. **`7ccfba6a` — Marketing-aligned dark palette and 3-way theme setting defaulting to Dark:** Aligned `.dark, [data-theme="dark"]` in `packages/ui/src/tokens/index.css` with the `direction-m` marketing palette (`#090d20` ground, `#0ae7ff` / `185 100% 55%` Aurora cyan primary, subtle cyan card hairlines), elevated `bg-surface` cards over `bg-background`, added a `Dark / Light / Computer` selector (`rail-theme-group` / `Appearance.tsx`), and switched the default in `index.html` and `App.tsx` to `Dark`.
3. **`bd56be39` — Canonical SourcePrep label restoration:** Restored all established SourcePrep terminology (`Knowledge Scope`, `Graph Enrichment`, `Graph Scope`, `Search`, `Context Assembler`, `Retrieved Context`, `Prompt Buffer`, `Code Graph Explorer`, `Codebase Atlas`, `Subsystem Blueprints`, `Codebase Audit`, `Knowledge Health`, `Agent Operations`, `Process Logs`, `AI Gateway`, `MCP Setup Snippet`, `System`) without inventing renames, and added `ResizeObserver` compaction in `ProjectHeader.tsx`.
4. **`ea556c21` — Standardized Back, Close, and Escape dismissal:** Added a 40px `StageViewBar` to `WorkspaceShell.tsx` with `stage-view-back`, inline sub-tabs / view title, and `stage-view-close` (`×`) plus layered `Escape` handling across `WorkspaceShell`, `RightAuxPane`, `SettingsOverlay`, `AuditPanel`, `TraceExplorer`, `UnifiedSearchView`, `ConceptsDetail`, `RagFileTreeView`, and `OverviewCanvas`.
5. **`4227c6de` — Project-first left rail, persistent minified `PipelineDock`, and unified scope view:**
   - **Project-first navigation hierarchy:** `WorkspaceShell` left rail centers on `Projects` with `+ Add` (`rail-add-project` via `hideAddButton` on `ProjectList`); the 4 primary views (`Overview`, `Knowledge Scope`, `Explore`, `Knowledge Health`) live inline in `ProjectHeader` (`tabsSlot`), leaving `Serve over MCP`, `Process Logs`, and `⋯` as quiet header utilities.
   - **Persistent minified `PipelineDock` (`packages/ui/src/components/workspace/PipelineDock.tsx`):** Sits directly below `ProjectHeader` as a 44px bar showing stale/running status, `Fast Sync / Deep Enrichment / Finalize` group rollup pills, `Auto-run`, and `Run (N)` / `Pause`. Pressing `Run` auto-expands the horizontal 3-column `GraphEnrichmentPipeline` (`horizontalGroups`) drawer; minifying keeps live stage progress visible while keeping `[data-testid="pipeline-panel"]` mounted via `sr-only` for `tools/playwright_smoke.py`. Removed `pipeline` from `RightAuxPane`.
   - **Visible scope pills and co-located `Graph Scope`:** Replaced the hidden scope dropdown in `FolderTreePanel` with `scope-pill-bar` + `New Scope`, added interactive `overview-scope-pills` in `OverviewCanvas`, and co-located `Graph Scope` (`GraphStructurePanel` `Queue` & `Patterns`) alongside `FolderTreePanel` and `Pinned Files` inside `RagFileTreeView`.

**Verified at `4227c6de`:**
- `packages/ui`: `npx tsc --noEmit -p tsconfig.json` (0 errors); Vitest 7/7 targeted files (89/89 tests) passed (`PipelineDock.test.tsx`, `WorkspaceShell.test.tsx`, `OverviewCanvas.test.tsx`, `ProjectList.collapsed.test.tsx`, `ProjectList.tokens.test.ts`, `FolderTreePanel.test.tsx`, `GraphEnrichmentPipeline.behavioral.test.tsx`).
- `src/prep/dashboard`: `npx tsc --noEmit -p tsconfig.json` (0 errors); `Appearance.test.tsx` (2/2 tests) passed; `vite build` (`4779` modules) passed.
- Impeccable detector (`impeccable detect --json packages/ui/src/components/workspace src/prep/dashboard/src`): `[]`.
- Headless Playwright (`verify_v6.py`): `VERIFY_V6_SUCCESS` across `:5274` dashboard and `:6006` Storybook (`PipelineDock` stories).
