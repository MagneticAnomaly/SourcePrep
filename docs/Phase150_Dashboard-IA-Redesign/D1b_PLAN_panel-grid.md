# D1b — Implementation Plan: The Paned Panel Grid

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the react-grid-layout floating-card dashboard with the D1b Rev 2 paned panel grid: one continuous rule-divided surface (no radius/shadow/gutters), a stat rail as top chrome under a new app-header slot, a pinned monitor band with a peek allowance above a scrolling explore/insight/activity document, five container-query tiers (T0–T4, boundaries 720/1080/1440/1800), per-pane state strips built from the real pipeline enum, a situation cell, symptom-anchored incident drawer, and the Cmd/Ctrl+1–9 / F6 / Esc-layer keyboard model — with per-axis collapse, smoke-harness capabilities and nine invariants, and react-grid-layout expunged and measured.

**Architecture:** `DashboardGrid` (RGL) is replaced by `PaneGrid`, a fixed CSS Grid band composer driven by container queries on AppShell's content column. Geometry is pure data: `tier.ts` maps width→tier, band membership and canonical order are constants, and v22 persistence stores visibility + collapse only (the `{version, panels, savedAt}` envelope is unchanged so App's backend-sync trio survives). Primitives (PaneChrome, BandLabel, stubs, strips, rail) are built beside RGL and consumed by nothing until one cutover task (T10) swaps ModularDashboard's render loop — the loop changes shape from a flat children list to bands, and App.tsx's wiring cannot be split across two green states. After the cutover: focus/keyboard (the Esc-owning state machine), the incident drawer (identity already in payloads — one new log-tail endpoint is the plan's only backend change), harness capabilities, the nine invariants, RGL expunge, Storybook, docs.

**Tech Stack:** React 18, TypeScript strict (`noUnusedLocals`/`noUnusedParameters` — hard gate in both workspaces), Tailwind 3.4.19 (both configs must gain any new shared class), plain CSS in global stylesheets for container queries and the tier templates (no `@tailwindcss/container-queries` plugin — repo convention is plain CSS; **tailwindcss-animate is NOT installed** — new motion follows the hand-written `prep-drawer-slide-in` keyframes precedent at `styles/index.css:152-160`), vitest (happy-dom, `globals: false`) + `@testing-library/react`, Storybook 7.6 (CSF3, stories under `src/stories/*`), Playwright smoke harness + pytest.

**Branch:** `claude/adjustable-panel-layout-ab3a77` (carries the spec commit `c6a5d478`).
**Merge-base:** Task 0 merges **local `main` `605e9430`** (~200 commits, unpushed; includes the `useEnrichment` typecheck fix) before any edit. **Every line number in this plan is pre-merge and a parenthetical hint only; anchors win over line numbers, always** (D1a convention, carried verbatim).

**Implements:** [`D1b_SPEC_panel-grid.md`](D1b_SPEC_panel-grid.md) Rev 2 (the paned panel grid spec — every task cites its §-sections). The spec's §10.3 inventory maps to tasks: layout.ts→T1/T16, DashboardGrid→T9/T16, PanelChrome→T3, useLayoutPersistence/AutoHeightPanel/PanelPicker→T1/T10/T16, AppShell→T6/T9, RGL removals→T16, main-occupants→T6/T10, new components→T4/T5/T7/T8/T9/T11/T12, measurement→T14, harness→T13/T15, registry→T2, migration→T1/T10, Storybook→T17, a11y→T4/T7/T9/T11/T15.

**Reviews this carries:** the Rev-2 options round's refuter corrections (real-enum strips, Coverage rename, agent-branch inertness, Esc state machine, Alt-infeasibility→Cmd+number, per-axis collapse), the dual-agent critique's P1 fixes (glance contract = strips, rail truth hardening, naming from real registry titles), and the deterministic verification's factual corrections (registry devOnly state, 11-not-13, port 5274, containment caveat).

---

## Decisions locked

**Where anything below contradicts a task's prose, this section wins.** Each entry is closed; tasks cite them by number.

### §1 · Baselines — recorded in Task 0, stated as deltas thereafter

Two D1a-era baseline claims are **corrected** here because verification measured them on this branch:

1. **The worktree's `node_modules` is stale.** `packages/ui` vitest currently reports 13 test *files* failing on `Failed to resolve import "@radix-ui/react-slot"` (280 pass; the ~198 inside failing files never run). Task 0 runs `npm install` at the repo root **before** recording, or every later delta is poisoned.
2. **"Exactly 6 TS errors" was only the useEnrichment slice.** The dashboard's `tsc` type-checks `packages/ui` sources through the `@prep/ui` alias: measured totals are 245 errors, of which **28 are `src/`-scoped** (6 = the `useEnrichment.ts` TS2322 sextet at `:110/:111/:285/:286/:657/:658`), and `packages/ui`'s own tsc reports **379** (stories + components). The gate is therefore stated **per-scope**:

| Gate | Command | Pre-merge (this branch) | Task 0 re-records |
|---|---|---|---|
| ui tests | `cd packages/ui && npx vitest run` | 36 files / 280 pass / 13 files fail (stale install) | expect ~36 files / ~478 cases / 0 fail post-install |
| dashboard tests | `npm test -w code-index-dashboard` | 5 files / 30 cases | re-record (main may add cases) |
| ui typecheck | `cd packages/ui && npx tsc --noEmit -p tsconfig.json 2>&1 \| grep -c "error TS"` | 379 | re-record (expect 0 if main's install resolves the cascade) |
| dashboard typecheck (own scope only) | `cd src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 \| grep "error TS" \| grep -c "^src/"` | 28 | re-record (expect 0 — main carries the useEnrichment fix) |
| pytest harness units | `.venv/bin/pytest tests/test_phase145_invariants.py tests/test_phase145_run_session.py -q` | 63 + N | re-record |
| production bundle | `cd src/prep/dashboard && npx vite build` → record `dist` total bytes | — | the **before** number for T16's RGL measurement |

Never state an absolute suite total after T0 — every test expectation is a **delta** ("+N tests in this file"), and the dashboard typecheck expectation is always stated as the `^src/` count, never the unfiltered total.

### §2 · Execution rules (D1a conventions, carried verbatim)

1. **Anchors win over line numbers.** Every edit is anchored on quoted source text; line numbers are hints that drift as tasks land. If an anchor cannot be found, stop and re-read the file — never edit by number.
2. **Start from a clean worktree** after Task 0's merge. Every task's Step 0 runs `git status --porcelain` and expects no output.
3. **Each task ends green.** Test → red → implement → green → both per-scope typechecks (§1 commands) → commit. No task leaves the tree failing.
4. **`noUnusedLocals`/`noUnusedParameters` are hard gates in both workspaces** — removals and their call-site repairs ship in the same commit.
5. Tests import their vitest globals explicitly (`globals: false`) and call `afterEach(cleanup)`; tests live in `__tests__/` siblings. Happy-dom performs **no layout** — geometry claims are Storybook/harness assertions, and component tests assert attributes/classes, never computed layout. Container queries are not implemented in happy-dom — tier boundary logic lives in the pure `tier.ts` so it is vitest-testable; the CSS is only the render mechanism.
6. **Every new shared Tailwind class or token goes into BOTH configs** (`packages/ui/tailwind.config.js` and `src/prep/dashboard/tailwind.config.js`) — the dashboard compiles ui classes through its own config, and `packages/ui/src/components/primitives/__tests__/tailwindConfigParity.test.ts` guards the known hazard.
7. **The dashboard dev server answers on :5274** (`src/prep/dashboard/vite.config.ts:18-22`). Every smoke invocation passes `--dashboard-url http://localhost:5274`; T13 fixes the stale 5174 defaults.

### §3 · The type surface — nobody renames these

```ts
// packages/ui/src/types/layout.ts — appended in T1 (v21 block untouched until T16)
export const PANEL_LAYOUT_VERSION = 22;
export interface PaneStateConfig { id: string; visible: boolean; collapsed: boolean }
export interface DashboardPaneLayout { version: number; panels: PaneStateConfig[]; savedAt?: number }
// same envelope shape as DashboardLayout — App.tsx's module_layout trio survives unchanged.

// packages/ui/src/components/layout/tier.ts (T1, pure)
export const TIER_BOUNDARIES = [720, 1080, 1440, 1800] as const;
export type Tier = 0 | 1 | 2 | 3 | 4;
export function widthToTier(contentColumnPx: number): Tier;
export function tierColumns(t: Tier): 1 | 2 | 3 | 4 | 5;
export function monitorCapacity(t: Tier): 1 | 2 | 3;
export function relocateToOverflow(members: string[], tier: Tier): { seated: string[]; overflow: string[] };
export function seatedBandsAtTier(tier: Tier, liveMembers: string[]): Array<{ id: string; name: string }>; // F6/skip-link generator
export const BANDS: Record<'monitor'|'explore'|'insight'|'activity', string[]>;
export const CANONICAL_ORDER: string[]; // Cmd/Ctrl+1–9: trace-pipeline, file-tree, agent-ops, atlas, search, trace, architecture, audit, concepts

// packages/ui/src/types.ts (T12 — fields already in backend payloads)
PipelineGroupRun gains: journal_run_id?: string | null;   // state_machine.py to_dict()
PipelineStatus gains:    run_id?: string | null;           // orchestrator.py status():1646-1653
```

### §4 · Locked design decisions (from the Rev-2 options round + this plan's review)

1. **One cutover commit (T10).** ModularDashboard's render loop changes shape (bands, not a flat children list) and App.tsx's wiring (layoutApiRef contract, `tracePipelinePanelVisible`, module_layout trio, pinned `addPanel`) cannot be split across two green states. Primitives are incremental-green before it; nothing consumes them until it.
2. **FAB moves into the new header (T6).** Its `fixed bottom-4 right-4 z-40` is the object-grammar the spec retires, and S2 would immediately redo it. The headerRight cluster (ArcheologyFreezeBadge, branch chip, TeamSyncIndicator) **stays in ModularDashboard's header row** — S2's seam, not rebuilt here. `SyncStatusCard` deletes; `TeamSyncIndicator` already renders the same sync state — the honest minimal placement.
3. **Pinned-file panes keep** — they seat in the Explore band as dynamic members after the four fixed ones. A working persisted feature with no spec mandate to kill. `usage-guide` dies (spec §6: dissolves into onboarding) — it was the sole `resizable:false`/AutoHeightPanel consumer.
4. **`fullWidth` and `resizable` die with the grid.** No replacement per-panel flags — band membership plus the content-kind rules in the tier templates (natural height for fixed content, internal scroll for lists, `--pane-canvas-min-h` for canvases) carry the semantics.
5. **The rail's data is already in App state.** `useStatRail` composes `projectStatus`, `scopeStatus`, health, `budgetUsage` — no new endpoints, no new polling. The **polling-gate inversion** (T10): enrichment + health polling today gate on pipeline-*pane* visibility; the always-visible rail demands truth, so the gates become "a project is selected" (pane-hidden no longer stops the poll; `document.hidden` stays).
6. **Situation cell priority:** active alert > active build > freshness; the **agent branch is specified but inert** (marked insertion point) until G1/G8 endpoints exist — a placeholder may never become the chrome headline.
7. **Strips speak the real enum.** `stripConfig` quotes `state_machine.py:94-104` verbatim (IDLE, QUEUED, RUNNING, PAUSING, PAUSED, CANCELLING, CANCELLED, COMPLETED, FAILED, RECOVERING) plus client-inferred STALLED. The Scope pane's strip is **Coverage** (pipeline coverage) — never "Scope", whose denominator (manual Code/Docs counts) belongs to the rail cell alone.
8. **Esc is owned by one state machine** (`useFocusLayers`: `normal | focus | drawer | focus+drawer`), which **adopts `ProjectOperationsPanel`'s dialog-precedence query** (`document.querySelector('[role="dialog"],[role="alertdialog"]')`) — an open modal or the operations panel keeps Esc priority over the machine; the machine peels drawer → focus → inert otherwise.
9. **Keyboard is Cmd/Ctrl+1–9 + F6** (Alt+digits are infeasible on the macOS/WKWebView target — `Option+1` emits `¡`); chords move focus/scroll only, never geometry. The number badge in each pane header makes the map discoverable.
10. **Collapse is per-axis** (band: stub docks to the band's bottom-edge strip, live row re-templates wider; flow: 40px in-place accordion with content **kept mounted**). Collapse (frequent, state) ≠ hide (picker, membership) — hidden panes re-flow rows; collapsed panes never resize siblings in the flow region.
11. **`<main>` becomes `overflow-hidden` at the cutover** — PaneGrid's scroll region owns vertical scrolling; `p-6` dies (edge-to-edge).
12. **The plan's one backend change:** `GET /projects/{id}/pipeline/logs` (T12) — historical log tails for anchored drawer opens. Justified: `useEventStream`'s ring is a **client-side** 1000-entry buffer, empty at page load, and the server EventBus is subscribe-only (`core/events.py:36-60`) — an anchored open on a failure that predates the page load has nothing to read without it. Incident identity itself needs **no** backend change (`journal_run_id` is already serialized; the TS type just omits it).

---

## How to execute

Task 0 first, then strictly in order — later tasks depend on earlier ones by file ownership and API. The task table below carries dependencies; the file-ownership table names the multi-task files and their single-owner lines.

---

## Task 0 — Merge local main, install, re-record all baselines

**Goal:** Bring the branch to `main`, fix the stale install, and record every §1 baseline every later task gates against.

> **Merge status — done, 2026-11-15.** The merge landed as `5864bc6e` (branch = `main` at `411e3ffd`, which supersedes the `605e9430` this section originally cited — six more pipeline-only commits, zero dashboard/ui files touched, so every anchor in this plan survived). **What remains of Task 0: `npm install` + the six baseline recordings + the manual boot check.** Start there.

- [x] `git status --porcelain` → clean (spec/plan docs committed)
- [x] Merge main (`5864bc6e` — no conflicts)
- [ ] `npm install` at the repo root (fixes the stale `@radix-ui/react-slot` resolution)
- [ ] Record all six §1 baselines into this plan's §1 table (edit the "Task 0 re-records" column with actuals, initialled)
- [ ] `npm install` may update `package-lock.json` — commit it with the merge if changed
- [ ] Manual boot check: `npm run dev` in `src/prep/dashboard`, open `http://localhost:5274`, confirm the (still-RGL) dashboard renders

**Green gate:** merge commit lands; all six baselines recorded; manual boot renders. **Every subsequent task re-verifies its anchors against post-merge source before editing.**

---

## Task 1 — Pane schema v22 + `usePaneState` + `tier.ts` pure math

**Goal:** The entire post-RGL state model as pure data, consumed by nothing yet: v22 layout (visibility + collapse only), band membership, canonical order, tier math, relocation, the landmark generator — all unit-testable.

**Spec:** §10.1 (migration), §10.3, §2, §3.1.

- [ ] `packages/ui/src/types/layout.ts` — **append** the §3 v22 block. **Do not touch the v21 block** (`DEFAULT_LAYOUT`, `toGridLayout`, `fromGridLayout`, `computeGridCols`, `adjustLayoutForColChange`, `reflowLayout`, `BASE_COLS`, `GridLayoutItem` — T16 deletes them). `DEFAULT_PANE_LAYOUT`: all banded survivors visible + expanded; `agent-ops` visible (its designed empty state renders in T8/T10); `search`/`trace`/`architecture`/`token-budget`/`activity-heatmap` hidden by default per spec §6.
- [ ] Create `packages/ui/src/components/layout/tier.ts` (§3 signature). `relocateToOverflow` honors monitor priority Pipeline → Scope → Agent (spec §3.1); `seatedBandsAtTier` emits the F6/skip-link set *generated from seated members* (Activity vanishes at T3+).
- [ ] Create `packages/ui/src/components/layout/usePaneState.ts` — the `useLayoutPersistence` skeleton reused (sync save, `savedAt` stamping, beforeunload + visibilitychange flush; anchors: the hook's load/save/flush blocks), but: **version gate is equality** (`parsed.version === PANEL_LAYOUT_VERSION` else discard — spec §10.1 "honoring nothing"), and mutators are only `togglePanelVisibility` / `togglePanelCollapsed` / `addPanel(id)` / `removePanel(id)`. Keep `LAYOUT_STORAGE_KEY = 'prep_dashboard_layout'`.
- [ ] Create `__tests__/paneSchema.test.ts` + `__tests__/usePaneState.test.tsx` (red-first): a v21 payload is discarded; v22 round-trips; savedAt stamps; flush fires; unknown ids in the payload are dropped against `BANDS`+registry membership.
- [ ] Modify `src/prep/dashboard/package.json` — add `"typecheck": "tsc --noEmit -p tsconfig.json"` (root turbo currently silently skips this workspace's typecheck; §1's per-scope command becomes an npm script too).
- [ ] Barrels: `components/layout/index.ts`, `packages/ui/src/index.ts`.

**Green gate:** +3 test files (~25 cases); both per-scope typechecks at T0 baselines.

---

## Task 2 — Registry edits: §9 titles, devOnly flags, opportunities un-gate

**Goal:** The spec's registry-state actions — inert until v22 seats them.

**Spec:** §6 (surface map), §9 (naming table — built from the verified registry titles).

- [ ] `packages/ui/src/config/panelRegistry.ts` — titles (ids stable): `trace-pipeline` "Graph Enrichment"→**"Pipeline"**; `file-tree` "Knowledge Scope"→**"Scope"**; `agent-ops` "Agent Operations"→**"Agent"**; `trace` "Code Graph Explorer"→**"Impact"**; `audit` "Codebase Audit"→**"Audit"**; `activity-heatmap` "Knowledge Activity"→**"Activity"**. Add `devOnly: true` to `architecture` (anchor: the `id: 'architecture'` block) and `subsystem-blueprints` (anchor: its block, the `// Plan 2026-09-08 (S3)` comment). **Remove** `devOnly: true` from `opportunities` (it seats in the default insight band; un-gating is part of this build).
- [ ] Create `packages/ui/src/config/__tests__/panelRegistry.d1b.test.ts`: six titles, both flags present, opportunities un-flagged, registry count is 30.

**Green gate:** +1 file/+6 cases. The old dashboard immediately shows the new titles — honest (spec §9: they are the pane's real names now). **Do not fix** the dead `subsystem-blueprints` wiring (`App.tsx` `onViewBlueprints` → details overlay with no content) — that wiring dies in T10.

---

## Task 3 — `PanelChrome` → `PaneChrome` (de-card, badges, strip slot, mounted collapse)

**Goal:** The §7 pane chrome, evolved in place.

**Spec:** §1.1, §7.

- [ ] Rename+rewrite `packages/ui/src/components/layout/PanelChrome.tsx` → `PaneChrome.tsx` (~170 lines): root classes `bg-surface border border-border shadow-sm rounded-lg` (anchor: the `prep-panel group relative` line) → **`bg-surface` with 1px `border-subtle` edge rules** (pane dividers are drawn by PaneGrid's gap-rule technique in T9; PaneChrome carries no outer border), no `shadow-*`, no `rounded-*`; drop `.drag-handle`/`cursor-grab` (anchor: the header's drag comment) and `draggableCancel` coupling dies with RGL; props: `title`, `badge?: number` (§8), `onExpand?`, `onCollapse?`, `onClose?`, `controls?: ReactNode`, `strip?: ReactNode` (T8 fills it), `data-pane-id`; **collapse keeps content mounted** — replace the `{!collapsed && (<div …>)}` unmount (anchor: the `prep-panel-content` block) with a mounted body hidden via height/overflow, so the flow accordion (T5) and scroll preservation (T11) work.
- [ ] Modify the single call site `ModularDashboard.tsx` (anchor: the `<PanelChrome title=` render, `:278-292` region): new props; collapse now hides the mounted body — visually identical inside the old RGL card (`overflow-hidden` + collapsed `h=2`).
- [ ] Modify `packages/ui/.storybook/preview.tsx` — the `STORY_PANELS` auto-wrap switches `PanelChrome`→`PaneChrome` (import + wrap site).
- [ ] Rename `src/stories/layout/PanelChrome.stories.tsx` → `PaneChrome.stories.tsx` (existing stories keep working; strip/badge stories land T17).
- [ ] Barrels; create `__tests__/PaneChrome.test.tsx`: rule classes present, no rounded/shadow classes (source-inspection guard, D1a tokens-test pattern), badge renders, collapse keeps body in DOM.

**Green gate:** +1 file/~10 cases; the old dashboard still boots (manual check).

---

## Task 4 — `BandLabel` + `SkipLinks`

**Goal:** The band-label strip and skip-link anatomy (presentational; wired live in T11).

**Spec:** §3.4, §8.

- [ ] Create `packages/ui/src/components/layout/BandLabel.tsx` (~50): `<section role="region" aria-label={name} id={bandId}>`, ~28px uppercase strip + full-bleed rule, `data-band` attribute (harness).
- [ ] Create `packages/ui/src/components/layout/SkipLinks.tsx` (~60): focus-within-revealed anchor strip to `#bandId`s; prop `bands: Array<{id, name}>` (fed by `seatedBandsAtTier` in T11).
- [ ] `__tests__/BandLabel.test.tsx` (+SkipLinks cases: links target provided ids; strip hidden until focus within). Barrels.

**Green gate:** +1 file/~8 cases.

---

## Task 5 — `StubStrip` + `FlowStub` (per-axis collapse anatomy)

**Goal:** The two D-j collapse surfaces.

**Spec:** §7 (collapse), D-j.

- [ ] Create `packages/ui/src/components/layout/StubStrip.tsx` (~80): docked stubs in declared order — title, live alert glyph (prop), expand button; `data-pane-stub` per stub.
- [ ] Create `packages/ui/src/components/layout/FlowStub.tsx` (~60): 40px accordion header + body wrapper animating height to 0 with content **stayed mounted**.
- [ ] `__tests__/collapseStubs.test.tsx` (order preserved, expand callback fires, content mounted while collapsed). Barrels.

**Green gate:** +1 file/~8 cases.

---

## Task 6 — `AppShell` header slot; FAB moves in; `ProjectTabs` deleted

**Goal:** The chrome layer's seam: a real app-header slot (the dead `tabs` slot replaced), the floating FAB retired into it, dead code deleted.

**Spec:** §1.2, §10.3 (occupants; ProjectTabs pruned per R6/S9).

- [ ] `packages/ui/src/components/navigation/AppShell.tsx` — `tabs?: ReactNode` → `header?: ReactNode` (anchor: the `tabs` prop + the `<div className="flex-shrink-0">{tabs}</div>` block). **The `overlay` sibling contract is untouched** — ProjectOperationsPanel's content-region anchoring depends on it, in full.
- [ ] `src/prep/dashboard/src/App.tsx` — the FAB block (anchor: `className="fixed bottom-4 right-4 z-40 shadow-lg bg-surface hover:bg-surface-raised"`) becomes a plain `Button` inside `header={…}` (no `fixed`, no shadow; same `title="Settings"` + `onClick`).
- [ ] Delete `packages/ui/src/components/navigation/ProjectTabs.tsx`; remove its exports (`navigation/index.ts`, `packages/ui/src/index.ts`); repair the two story consumers in the same commit (`stories/navigation/AppShell.stories.tsx`, `stories/dashboard/FullDashboard.stories.tsx` — the ProjectTabs block only; **T17 owns the rest of FullDashboard**).
- [ ] Extend `__tests__/AppShell.test.tsx` (D1a's file) with a header-slot case.

**Green gate:** +2–3 cases; app boots with the header button; no `fixed bottom-4` remains (source guard).

---

## Task 7 — Stat rail: `StatRail` + `StatCell` + `SituationCell` + `selectSituation` + `useStatRail`

**Goal:** The full §4 chrome surface, shipped into the header slot **above the old grid** (the old `status` panel coexists until T10 removes it).

**Spec:** §4 (all), D-g, D-l.

- [ ] Create `packages/ui/src/components/rail/StatRail.tsx` (~120): the strip with its own `container-type: inline-size` (it sits above the content-column container, so the T1-and-below compression ladder needs its own), `aria-live="polite"` (BarrierIndicator precedent at `trace/BarrierIndicator.tsx:133-141` — never re-announce on a poll tick), `role="region" aria-label="Project statistics"`, one tab stop, `data-stat` per cell.
- [ ] Create `rail/StatCell.tsx` (~90): text+icon never color-alone; denominator text; last-fetch age; stale marker past threshold; failing cells become **buttons** — prop `onIncident?` created here, **inert until T12**. **Never emit `No project loaded`** (`dashboard/IndexStatusCard.tsx:145` is the forbidden string — invariant 6).
- [ ] Create `rail/selectSituation.ts` (~70, pure): `(pipelineStatus, projectStatus, budget?) => { kind: 'alert'|'build'|'freshness', headline, detail }`. Build line from the active group's `phase` + `current_stage` + `current_stage_index/total_stages` (all in `PipelineGroupRun`); calm line from `index.last_build_at`. **Agent branch: a marked inert insertion point between alert and build** (§4-6) — never evaluates until G1/G8.
- [ ] Create `rail/SituationCell.tsx` (~110), `rail/index.ts`, `packages/ui/src/index.ts` exports.
- [ ] Tests: `__tests__/selectSituation.test.ts` (~12: alert>build>freshness precedence; every enum word; stale calm state) + `__tests__/StatRail.test.tsx` (denominators render; no color-alone; compression classes at narrow container; stale marker).
- [ ] Create `src/prep/dashboard/src/hooks/useStatRail.ts` (~100) + test — composes **existing** App state only: `projectStatus` (freshness/entities), `scopeStatus` + included-paths count (Scope denominator: manual Code/Docs), health (client composite, as IndexHealthPanel does), `budgetUsage`. **No new polling** (the gate inversion is T10's).
- [ ] `App.tsx` — render `<StatRail>` as the second row of the header slot, **only when `selectedProject` exists** (the EmptyState branch shows the settings button alone). Single-owner line: the header slot's content composition belongs to this task; T10 does not touch it.

**Green gate:** +3 files/~24 cases; rail visible above the old grid on manual boot; both typechecks at baseline.

---

## Task 8 — `StateStrip` + `stripConfig` (real enum, Coverage rename, Agent empty state)

**Goal:** The D-m strip beneath every pane header.

**Amendment 2026-11-17 (Phase 145 roadmap M5):** `pipelineStrip(ps)` must not derive pipeline state from the raw status payload on its own. Build it from `groupRunViewsFrom(ps.fast_sync/deep_enrichment/finalize, ps.last_runs, …)` and `ps.zero_output_stages` (`packages/ui/src/components/trace/stageResolver.ts`), so the strip and the pipeline panel's rows read one source and cannot disagree. Define "STALLED" in `docs/Phase145_Pipeline-UI-Reliability/REFERENCE_canonical-pipeline-behavior.md` §7 before shipping it, and add a test that a strip and its panel show the same state for the same payload.

**Spec:** §7 (strip), D-m, §6.1.

- [ ] Create `packages/ui/src/components/layout/StateStrip.tsx` (~90): props `state`, `number?`, `denominator?`, `ageLabel?`, `alert?`; text+icon; degrades at T2-low width (state word + number survive, denominator truncates last); `data-strip-state` on the root (the harness's invariant-8 contract — the `data-stage-state` precedent at `GraphEnrichmentPipeline.tsx:820-826`).
- [ ] Create `layout/stripConfig.ts` (~120, pure): `pipelineStrip(ps)` (active group phase + stage n/total — **including the archeology-waves variant**: when `archeology.enabled`, the strip's state word reflects wave state, not stage phases; anchor the type at `GraphEnrichmentPipeline.tsx:166-171`), `coverageStrip(ps, projectStatus)` (pipeline coverage — **named Coverage, never Scope**), `agentStrip()` → the §6.1 designed empty state: `"Agent context — not yet available · slot reserved"`, **no fake state word** (OFFLINE from absent data is a Phase-145-class false negative), plus rollups for audit/concepts/opportunities/atlas/search/trace reusing `computeGroupRollup` patterns (`trace/pipelineRollup.ts:19`). Quote `state_machine.py:94-104` verbatim in the type; STALLED is client-inferred only — defined here, never from the API.
- [ ] Tests `__tests__/StateStrip.test.tsx` + `__tests__/stripConfig.test.ts` (~16: every enum word renders; Coverage ≠ Scope naming; agent empty-state string; degradation classes; waves variant).

**Green gate:** +2 files/~16 cases. Strips are consumed by PaneChrome renders in T10.

---

## Task 9 — `PaneGrid` + `paneGrid.css` + the container (the engine)

**Goal:** The band-composition engine and the container it measures.

**Spec:** §2 (all), §3 (all), D-h, D-i.

- [ ] `packages/ui/src/components/navigation/AppShell.tsx` — the content-region block (anchor: `flex-1 flex flex-col min-h-0 relative`) gains `prep-content-container` (`container-type: inline-size` + name; plain CSS in `styles/index.css`); `<main>`'s `p-6` → removed at T10 (this task adds the container; padding removal rides with the cutover so the old grid never renders unpadded). **The `overlay` sibling stays inside the relative wrapper, unchanged.**
- [ ] Create `layout/PaneGrid.tsx` (~260): props `tier`, `livePanes: Record<string, ReactNode>`, band membership via T1 `BANDS` + `relocateToOverflow`, per-pane configs; renders `BandLabel` sections; **monitor band** `height: clamp(320px, calc(100dvh - var(--chrome-h) - var(--peek-h)), calc(100dvh - var(--chrome-h)))` with `--peek-h` sized to label strip + pane header + one content row (a constant — never a user control); StubStrip dock at the band's bottom edge when monitor members collapse; FlowStub in flow bands; pane rules via the `gap: 1px; background: hsl(var(--border-subtle))` technique; `data-tier`/`data-band`/`data-pane-id` on every layer. **Containment caveat (§2.1, planned behavior change):** `container-type` makes the container the containing block for `position: fixed` descendants — PaneGrid itself uses no fixed positioning; T10/T11 handle the details overlay.
- [ ] Create `layout/paneGrid.css` (~180): the tier templates via `@container` — monitor 1/2/3 col; explore T1 (`Search|Impact` / `Atlas span-2` / `Architecture span-2`), **T2 pinwheel** (`grid-template-columns: 2fr 1fr` over `1.5fr 1.5fr`; rows sized to tallest member via `grid-auto-rows: minmax(min-content, auto)`; fr governs width shares only), T3/T4 4/5-up; insight T1/T2/T3 templates; Activity full-bleed T0–T2 dissolving into insight's 4th seat at T3+; `--pane-canvas-min-h` for graph-canvas rows; `--z-*` token consumption for any overlay the engine itself renders. Imported from PaneGrid.
- [ ] `__tests__/PaneGrid.test.tsx` (~14: tier→`data-tier` mapping; relocated panes land in the overflow strip; collapsed monitor pane docks and the row re-templates; no empty cells after hide; overflow backstop class) — attributes/classes only; happy-dom does not evaluate container queries (the Storybook tier ladder is the visual check).
- [ ] Create `src/stories/layout/PaneGrid.stories.tsx` — the five tiers as fixture-pane stories (the template verification).
- [ ] Barrels.

**Green gate:** +1 test file/~14 cases; the tier-ladder stories render; both typechecks.

**Risk:** the pinwheel row-height grammar is the one place CSS subtlety can bite — the story set checks it, then invariant 1 (T15).

---

## Task 10 — THE CUTOVER: ModularDashboard rewrite + App.tsx v22 + deletions

**Goal:** Swap RGL for PaneGrid in one commit. The plan's only commit where two green states cannot exist between.

**Spec:** §10.3, §6, §10.1.

- [ ] Rewrite `packages/ui/src/components/layout/ModularDashboard.tsx` (~250): `usePaneState` replaces `useLayoutPersistence`; `DashboardLayoutApi` shrinks to `{ addPanel, removePanel, togglePanelVisibility, openDetails, resetLayout }` (copy/paste/reflowLayout die — delete their handlers and the picker props that carried them); the header row keeps `headerLeft`/`headerRight` (the cluster stays — §4-2); renders `<PaneGrid>` from the `panelContent` map; collapse handlers per region axis (band→StubStrip, flow→FlowStub); the details overlay (`:315-351` block) is **temporarily relocated to render from App root** (outside the container question entirely) — T11 replaces it with focus mode.
- [ ] `src/prep/dashboard/src/App.tsx`: the module_layout trio (anchors: init reconcile `:819-839`, debounced autosave `:855-869`, beforeunload flush `:872-889`) survives — same envelope, new panel field shapes; `tracePipelinePanelVisible` (`:426-428`) re-derives from v22 panels (keep defaulting true during hydration); **`<main>` becomes `overflow-hidden`** — PaneGrid's scroll region owns vertical scrolling (§4-11); **delete the `SyncStatusCard` mount** (`:1326-1345`) + import (`:16`) — TeamSyncIndicator covers sync; **the polling-gate inversion** (§4-5): `useEnrichment`'s `enrichmentPanelVisible` and `usePipelineHealth`'s gate become "project selected" (pane visibility no longer stops polling — the always-visible rail demands truth; `document.hidden` stays); keep `key={selectedProjectId}` (cheapest correct reset).
- [ ] `src/prep/dashboard/src/hooks/useDashboardPanels.tsx`: delete `panelDetails['enterprise-admin']` (dead — no registry id) and `panelDetails['graph-structure']` (duplicate of file-tree's); delete `panelContent['usage-guide']` (spec §6 — dissolves into onboarding); keep everything else **including `pinned:` dynamic entries** (§4-3).
- [ ] Delete `packages/ui/src/components/team/SyncStatusCard.tsx` + its exports (`packages/ui/src/index.ts` team lines, `team/index.ts`); repair any story consumers in-commit.
- [ ] `layout/PanelPicker.tsx` prunes to visibility toggles (props shrink to `layout, panelDefinitions, onTogglePanel`); remove the `hidePanelPicker` prop + the `:222` gate at its consumer; repair the sidebar `extraActions` call site.
- [ ] `src/prep/dashboard/src/hooks/useFileSystem.ts`: `addPanel(panelId, {…})` calls simplify to `addPanel(panelId)`; `removePanel` unchanged.
- [ ] Tests: `__tests__/ModularDashboard.cutover.test.tsx` (~12: renders PaneGrid with fixture content; v22 toggles flow through; collapse per axis; picker toggles visibility only) + a dashboard-suite test asserting a v21 localStorage payload is discarded on load (spec §10.1).

**Green gate:** dashboard boots banded at all five tiers (manual ladder check); +2 files/~15 cases; **both per-scope typechecks do not exceed T0 baselines** (post-merge the `^src/` count is expected 0); zero `react-grid-layout` *JS* references in `src/` (source guard — the CSS imports at `App.tsx:61-62` remain until T16, harmless).

**Risks:** the one big commit; every anchor re-verified post-T0; `layoutApiRef`'s contract change touches its call sites (App settings event, sidebar arrows, freeze badge, picker).

---

## Task 11 — Focus layer + keyboard model

**Goal:** The D-k interaction model, complete.

**Spec:** §5.1, §8, D-c, D-k.

- [ ] Create `src/prep/dashboard/src/hooks/useFocusLayers.ts` (~110): the four-state machine (`normal | focus | drawer | focus+drawer`) + `focusedPaneId` + `drawerAnchor`; **one document-level Esc listener** replacing per-component arbitration; **§4-8**: the machine first checks `document.querySelector('[role="dialog"],[role="alertdialog"]')` — an open modal or the ops panel keeps priority (the machine yields, exactly as `ProjectOperationsPanel.tsx:68-85` does today); otherwise drawer peels first, then focus, then inert. Entry: pane header expand button + one documented chord (`Cmd/Ctrl+Shift+Enter` — focus the pane containing keyboard focus; record in §8 of the spec when T18 writes docs).
- [ ] Create `layout/FocusLayer.tsx` (~80): renders the focused pane's node as an `absolute inset-0` cover **below the rail, above the bands**; the pane node stays mounted in place (cover overlays — scroll position and live data preserved by construction); Esc returns; nothing persists.
- [ ] Modify `layout/PaneGrid.tsx`: suppress the focused pane's seat (FocusLayer owns it); number badges from `CANONICAL_ORDER` into PaneChrome; F6 cycles `seatedBandsAtTier` landmarks; Cmd/Ctrl+1–9 jump (focus/scroll only — never geometry); SkipLinks fed by seated bands. Single-owner lines: T9 owned structure; this task owns the interaction layer inside it.
- [ ] `App.tsx`: mount `useFocusLayers`; **`openDetails(panelId)` now enters focus mode** — the details surface unifies with focus (the llm-status/architecture/concepts/concepts detail views render as focused pane content via the existing `panelDetails`); the T10 temporary overlay dies here; wire the skip-link strip as the header slot's first tabbable element.
- [ ] Tests: `hooks/__tests__/useFocusLayers.test.tsx` (~14: four states; Esc precedence drawer→focus→inert; dialog-precedence yield; F6 cycle; Cmd+1..9 order; chord entry) + `layout/__tests__/FocusLayer.test.tsx` (cover is sibling-below-rail; node identity preserved).

**Green gate:** +2 files/~18 cases; manual: focus fills below the rail, Esc peels, F6 cycles, chords jump. **Spec §2.1 note:** the old `fixed inset-0` details overlay dies here by design — focus is content-column-anchored, which is the spec's stated intent.

---

## Task 12 — Incident drawer + the one backend addition

**Goal:** The 380px anchored drawer, identity surfaced, historical tails served.

**Spec:** §5.2, §4.3, D-n.

- [ ] `packages/ui/src/types.ts`: `PipelineGroupRun` gains `journal_run_id?: string | null`; `PipelineStatus` gains `run_id?: string | null` (§4-12 — already in payloads; `state_machine.py:477`, `orchestrator.py:1646-1653`).
- [ ] **Backend (the plan's only change):** `src/prep/api/routers/projects/pipeline_history.py` — add `GET /projects/{id}/pipeline/logs?run_id=&stage=&tail=200` reading `<index_dir>/logs/pipeline_*.log` (`PipelineFileLogger` writes `pipeline_{ts}.log`, `services/pipeline_logger.py:48`; per-run correlation via the `run_start` event's `log_file` field, `:98-103`, or timestamp window). Path-safety: plain-basename validation per the swarm-events precedent (`api/routers/system.py:226-231`). Create `tests/test_pipeline_logs_endpoint.py`: fixture index dir + fixture log; path-traversal rejection; tail bound.
- [ ] `packages/ui/src/api/client.ts` + `mock.ts`: `getPipelineRun(projectId, runId)` (existing endpoint, `pipeline_history.py:126`) and `getPipelineLogs(projectId, {runId?, stage?, tail?})`.
- [ ] Create `layout/IncidentDrawer.tsx` (~220): 380px right slide-over above the paned surface, below chrome; slide via the hand-written keyframes precedent (`styles/index.css:152-160` — **no `animate-in`**; tailwindcss-animate is not installed); sections: incident header (stage + state + age), log tail (live-follow from the SSE `logs` prop filtered `_isPipelineLog`-style — `console/LogConsole.tsx:28-36` — plus the historical backfill), stage state detail, token ledger (budget trigger). `initialAnchor?: { kind: 'stage'|'stat'|'budget', runId?, stageId? }` scrolls to the incident.
- [ ] Create `src/prep/dashboard/src/hooks/useIncident.ts` (~120) + test: fetches the historical tail on anchor (run_id from `journal_run_id`); subscribes to live logs; in-flight guard + project-switch race guard (the established hook pattern).
- [ ] Wire triggers: `StatCell.onIncident` (T7's inert prop) fires for **failing freshness/health/budget only** — Entities/Scope counts are never triggers; failing stage rows and strip states in PaneGrid/ModularDashboard get the same treatment; drawer state lives in `useFocusLayers` (T11's machine — the `drawer`/`focus+drawer` states become real). **Badge rule (§4.3):** the situation cell's alert count == live trigger count — assert in the StatRail test.
- [ ] `layout/__tests__/IncidentDrawer.test.tsx` (~10: anchored open; healthy stats render no button; Esc handled by the machine, not the drawer).

**Green gate:** +3 files/~25 cases; `.venv/bin/pytest tests/test_pipeline_logs_endpoint.py -q` green; both typechecks; mock.ts compiles.

---

## Task 13 — Harness capabilities: resize ladder, sidebar-drag testid, keyboard dispatch, port fix

**Goal:** The two verified-missing harness capabilities + the stale port default, so T14/T15 can measure and assert.

**Spec:** §10.2.

- [ ] `packages/ui/src/components/navigation/Sidebar.tsx` — `data-testid="sidebar-resize-handle"` on the bare resize div (anchor: the `onMouseDown={handleMouseDown}` block). Sole owner.
- [ ] `tools/playwright_smoke.py` — `--dashboard-url` default `5174`→**`5274`** (anchor: the argparse default); add a `ResizeLadder` helper (`page.set_viewport_size` ladder + sidebar-drag steps via the new testid — 240–480 sweep, then the 64px collapsed rail `w-16` — sidebar resize is a live tier input) and a `Keyboard` helper (`page.keyboard.press` for Cmd/Ctrl+1–9, F6, Escape sequences); **pure-function extraction** per the `_advance_scheduled_actions` precedent so pytest unit-tests the ladder/sequence logic without a daemon.
- [ ] `tools/phase145_uat/run_session.py` — the same port-default fix.
- [ ] `CLAUDE.md` + `.claude/skills/playwright-smoke/SKILL.md` — the stale 5174 references corrected to 5274 (both documents assert the wrong port today).
- [ ] Create `tests/test_smoke_capabilities.py` (~10: ladder yields the expected tier sequence for viewport/sidebar pairs — pure function; keyboard sequences well-formed; port default is 5274).

**Green gate:** +1 file/~10 cases; a daemon-free harness page fixture exercises resize + keys.

---

## Task 14 — Measurement pass + minimum-pane ledger

**Goal:** §2.3's contractual ledger. **Runs after T13** (it needs the ladder).

**Spec:** §2.3.

- [ ] Run the measurement: per-pane minimum non-truncated widths at each tier (Scope tree rows, Pipeline stage rows, Search query row, the rail's one-line minimum) via the T13 ladder, in the running dashboard. A one-off scripted pass — numbers recorded in this plan's appendix; the script is not shipped (record, don't tool).
- [ ] Append the ledger table to this document's appendix; state the verdict: **ratify 720/1080/1440/1800** or invoke the contingency (max-min > ~355px → floors rise per `n × max-min + (n−1) rules`; update `paneGrid.css` boundary constants + T15's invariant-1 thresholds in the same commit).

**Green gate:** ledger with measured numbers + verdict in the appendix; if moved, CSS + invariants updated in-commit.

---

## Task 15 — The nine smoke invariants + pytest units

**Goal:** `ALL_INVARIANTS` grows `I16–I24` — the spec §10.2 set.

**Spec:** §10.2 (1–9).

- [ ] `tools/phase145_uat/invariants.py` — nine new invariants, each `fn(page, api) -> InvariantResult` on the `_scrape_rows` single-`page.evaluate` pattern with the two-layer dedup: (1) tier transitions at every boundary incl. sidebar drag (`data-tier` + `grid-template-columns`); (2) no horizontal overflow at any tier; (3) no empty grid cells after hide/collapse (dock strips and accordion stubs are content); (4) band height = viewport − header − rail − peek, panes scroll internally, fold visible T1–T4, floor on short viewports; (5) focus fills below rail + Esc return + scroll preserved + **drawer-open Esc precedence (the combined case)**; (6) rail denominators + no `No project loaded` for a loaded project + stale marker after a simulated fetch gap; (7) drawer opens from the pill AND from a failing stat/stage, anchored; (8) **strip state == API state** at the owning endpoint (`data-strip-state` vs `/pipeline/status` phases — kills the Phase-145 desync class at the source); (9) rule-contrast floor at reduced-contrast emulation (computed style vs T14's floor number).
- [ ] `tests/test_phase145_invariants.py` — positive+negative cases per invariant via `page.set_content` mock DOM (the file's own pattern), +~18.

**Green gate:** pytest delta recorded; a live harness run against a running pipeline reports the new invariants green (or files desyncs as findings — the harness doing its job).

---

## Task 16 — RGL expunge + bundle measured

**Goal:** react-grid-layout/react-resizable gone; the bundle delta measured (R4's ~45KB was an estimate; the spec demands the number).

**Spec:** §10.3 (bundle).

- [ ] Delete `App.tsx` RGL CSS imports (anchor: `import 'react-grid-layout/css/styles.css'` + the react-resizable line); delete the same pair in `.storybook/preview.tsx:6-7`; delete the handle CSS in `styles/index.css:36-126` (anchor: the `react-grid-layout resize handle styling` comment).
- [ ] Delete `layout/DashboardGrid.tsx`, `layout/AutoHeightPanel.tsx`, `layout/useLayoutPersistence.ts`; delete the v21 block in `types/layout.ts` (`DEFAULT_LAYOUT`, `toGridLayout`, `fromGridLayout`, `computeGridCols`, `adjustLayoutForColChange`, `reflowLayout`, `BASE_COLS`, `GridLayoutItem`) — the T1 v22 block is the file.
- [ ] Remove deps from both `package.json`s (`react-grid-layout`, `@types/react-grid-layout`; `react-resizable` if declared) + the rollup external in `packages/ui/vite.config.ts:31`; `npm install` for the lockfile. Repair barrels.
- [ ] Create `layout/__tests__/noRgl.test.ts` — source guard: no `react-grid-layout`/`react-resizable` imports anywhere in `packages/ui/src` or `src/prep/dashboard/src`.

**Green gate:** +1 file/+3 cases; the guard grep is empty; **bundle before (T0) vs after recorded in the appendix**; both typechecks at baseline.

---

## Task 17 — Storybook: new components + composition

**Goal:** S8's spec-home coverage for every new component; compositions current.

**Spec:** §10.3, S8.

- [ ] Create stories: `StatRail.stories.tsx`, `StateStrip.stories.tsx`, `IncidentDrawer.stories.tsx`, `FocusLayer.stories.tsx`, `CollapsePatterns.stories.tsx` (StubStrip/FlowStub); extend `PaneGrid.stories.tsx` (T9's) and `PaneChrome.stories.tsx` (T3's — strip/badge stories). Title taxonomy: `Dashboard/Layouts/*` (fullscreen, `preview.tsx` pickLayout) for PaneGrid; `Patterns/*` (padded) for rail/strip/drawer. Add any new prefix to pickLayout if it needs a wrapper.
- [ ] Modify `stories/dashboard/FullDashboard.stories.tsx` — the banded composition, post-T10 shape (T6 touched only its ProjectTabs block; this task owns the rest).
- [ ] Verify the `STORY_PANELS` auto-wrap decorator still wraps correctly post-T16; delete `UsageGuidePanel.stories.tsx` if orphaned by T10.
- [ ] Internal-only stories → add to `internalStoryFilter` in `.storybook/main.ts` so they don't leak to the public build.

**Green gate:** both storybook builds (`npx storybook build --quiet -o /tmp/sb-private` and the `STORYBOOK_PUBLIC=true` variant) exit 0; story count delta recorded; ui typecheck at baseline (stories are in its scope).

---

## Task 18 — Docs: decision-log rows + TODO

**Goal:** The build's record.

- [ ] `README.md` decision log: rows for the v22 discard migration, rail-as-chrome landed, focus machine + keyboard model, drawer identity source (`journal_run_id`, no backend identity change) **and the log-tail endpoint's addition with its justification** (the plan's one backend change), pinned-pane disposition, the T14 boundary verdict, the measured bundle delta.
- [ ] `TODO.md`: S9 marked per this plan's completion state; next steps (S2 adoption of the rail seam; S6 remaining scope).

**Green gate:** docs read; no code.

---

## Final verification

Run after Task 18, from the worktree root. All counts are deltas against **T0's recorded** baselines, never absolutes.

- [ ] **Both suites:** `cd packages/ui && npx vitest run` then `npm test -w code-index-dashboard` — zero failures, every task's added file present.
- [ ] **Both per-scope typechecks** (§1 commands): ui at T0's number, dashboard `^src/` at T0's number.
- [ ] **Backend:** `.venv/bin/pytest tests/test_pipeline_logs_endpoint.py tests/test_phase145_invariants.py tests/test_smoke_capabilities.py -q` green.
- [ ] **Contrast gates:** `node packages/ui/scripts/check-dot-contrast.mjs && node packages/ui/scripts/check-indicator-contrast.mjs` — exit 0 (new strip/rail indicators are in their scope).
- [ ] **RGL absence:** the `noRgl.test.ts` guard passes; `grep -r "react-grid-layout" packages/ui/src src/prep/dashboard/src` → empty.
- [ ] **Both storybook builds** exit 0.
- [ ] **Live harness run** (daemon + dashboard on :5274): `.venv/bin/python -m tools.playwright_smoke --project-id <pid> --dashboard-url http://localhost:5274 --modes incremental` — invariants I16–I24 green or findings filed.
- [ ] **Run the app and look at it** (`npm run dev`) — the manual ladder, not covered by any unit test: all five tiers by resizing window *and* dragging the sidebar through 240–480 and to the 64px rail; the fold shows Explore's label + first pane header at every tier; the rail never scrolls away, never covers under focus; focus fills below the rail and Esc peels one layer per press (with the drawer open, Esc closes the drawer first); collapse docks in the band and accordions in flow, and uncollapsing restores scroll; a failing stat opens the drawer anchored; the light theme's rules are visible at arm's length; `grep` your localStorage: the v21 payload is gone without a banner.

---

## File-ownership table

Every file once per editing task, in order. **Bold = multi-task file** (single-owner lines are in the task bodies).

| File | Task(s) | Responsibility |
|---|---|---|
| `packages/ui/src/types/layout.ts` | **1, 16** | T1 appends v22 → T16 deletes v21 |
| `packages/ui/src/components/layout/tier.ts` / `usePaneState.ts` / tests | 1 | Create |
| `src/prep/dashboard/package.json` | 1 | `typecheck` script |
| `packages/ui/src/config/panelRegistry.ts` | 2 | Titles + devOnly flags |
| `packages/ui/src/components/layout/PanelChrome.tsx` → `PaneChrome.tsx` + test | **3** | Rename+rewrite |
| `packages/ui/src/components/layout/ModularDashboard.tsx` | **3 (call-site), 10 (rewrite), 12 (drawer wiring)** | Per-task single-owner lines |
| `packages/ui/.storybook/preview.tsx` | **3 (wrap), 16 (RGL imports), 17 (verify)** | |
| `packages/ui/src/stories/layout/PanelChrome.stories.tsx` → `PaneChrome.stories.tsx` | **3, 17** | Rename → extend |
| `packages/ui/src/components/layout/BandLabel.tsx` / `SkipLinks.tsx` + test | 4 | Create |
| `packages/ui/src/components/layout/StubStrip.tsx` / `FlowStub.tsx` + test | 5 | Create |
| `packages/ui/src/components/navigation/AppShell.tsx` | **6 (header slot), 9 (container)** | T6 the tabs block; T9 the content-region block; overlay contract untouched by both |
| `packages/ui/src/components/navigation/ProjectTabs.tsx` | 6 | Delete |
| `packages/ui/src/components/rail/*` (StatRail/StatCell/SituationCell/selectSituation/index + tests) | **7 (create), 12 (onIncident)** | Create → modify |
| `src/prep/dashboard/src/hooks/useStatRail.ts` + test | 7 | Create |
| `packages/ui/src/components/layout/StateStrip.tsx` / `stripConfig.ts` + tests | 8 | Create |
| `packages/ui/src/components/layout/PaneGrid.tsx` / `paneGrid.css` + test + stories | **9 (create), 11 (interaction), 12 (triggers)** | |
| `src/prep/dashboard/src/App.tsx` | **6 (FAB), 7 (rail mount), 10 (cutover + deletions + gate inversion), 11 (focus wiring), 16 (RGL imports)** | The plan's most-edited file; single-owner lines in each task |
| `src/prep/dashboard/src/hooks/useDashboardPanels.tsx` | 10 | Dead entries + usage-guide |
| `src/prep/dashboard/src/hooks/useFileSystem.ts` | 10 | `addPanel(id)` |
| `packages/ui/src/components/team/SyncStatusCard.tsx` + `team/index.ts` | 10 | Delete + repair |
| `packages/ui/src/components/layout/PanelPicker.tsx` | **10 (prune), 16 (residue)** | |
| `packages/ui/src/hooks/useFocusLayers.ts` (dashboard app) + test | 11 | Create |
| `packages/ui/src/components/layout/FocusLayer.tsx` + test | 11 | Create |
| `packages/ui/src/types.ts` | 12 | `journal_run_id` / `run_id` |
| `packages/ui/src/api/client.ts` + `mock.ts` | 12 | Two methods |
| `src/prep/api/routers/projects/pipeline_history.py` + `tests/test_pipeline_logs_endpoint.py` | 12 | The sole backend change |
| `packages/ui/src/components/layout/IncidentDrawer.tsx` + test + `hooks/useIncident.ts` + test | 12 | Create |
| `packages/ui/src/components/navigation/Sidebar.tsx` | 13 | Resize-handle testid |
| `tools/playwright_smoke.py` / `tools/phase145_uat/run_session.py` / `CLAUDE.md` / `.claude/skills/playwright-smoke/SKILL.md` | 13 | Ladder, keyboard, port ×4 |
| `tests/test_smoke_capabilities.py` | 13 | Create |
| `tools/phase145_uat/invariants.py` / `tests/test_phase145_invariants.py` | 15 | I16–I24 |
| `packages/ui/src/components/layout/DashboardGrid.tsx` / `AutoHeightPanel.tsx` / `useLayoutPersistence.ts` | 16 | Delete |
| `packages/ui/src/styles/index.css` | **9 (container class), 16 (RGL CSS)** | |
| `packages/ui/package.json` + `src/prep/dashboard/package.json` + lockfile | **1 (script), 16 (deps)** | |
| `packages/ui/vite.config.ts` | 16 | Rollup external |
| `packages/ui/src/components/layout/__tests__/noRgl.test.ts` | 16 | Create |
| `packages/ui/src/stories/*` (new component stories) | 17 | Create |
| `packages/ui/src/stories/dashboard/FullDashboard.stories.tsx` | **6 (ProjectTabs block), 17 (rest)** | |
| `docs/Phase150_Dashboard-IA-Redesign/README.md` / `TODO.md` / this file (appendix) | **14 (appendix), 18 (rows)** | |

**Not touched by any task, on purpose:** panel content components (except the strip slot at the PaneChrome layer), `GraphEnrichmentPipeline` internals (the waves variant is handled by stripConfig reading its existing status shape), `SidebarPipelineQueue`/`SidebarAIGateway`, `ProjectOperationsPanel` (its Esc arbitration is generalized, not edited), `SettingsOverlay`, the agent engines, all other backend Python.

---

## Out of scope, deliberately

- **Visual design** — tokens, 14 themes, light/dark survive (spec §10.4). The rule-contrast floor is structural (T9/T15), not a re-theme.
- **S2 (chrome redesign beyond the seam)** — the header slot exists (T6) and the rail lands in it (T7), but S2's own spec owns the header's full redesign, the activity pill, and banner composition. The rail-as-header-bottom-edge obligation is recorded for S2 in T18.
- **S3 (sidebar shape), S4 (Compact)** — S4 *may* adopt the rail/strips; not prescribed here.
- **G1/G8 agent endpoints** — the Agent pane ships its designed empty state; the situation cell's agent branch stays inert.
- **Onboarding/first-run content design** — `usage-guide` the panel dies (T10); its successor is S6/D1 territory. The no-project `EmptyState` stays as-is.
- **The three-graph-renderer question** (S6/R5) — `architecture` gets its devOnly flag (T2) and its explore-band slot is designed (T9 templates); the renderer decision is S6's.
- **Density axis** (R4 §4.3) — ships independently later if wanted.
- **Backend beyond the one log-tail endpoint** (T12). No queue client methods (the sidebar queue's raw-fetch stays), no identity payload changes (fields already exist).
- **z-index unification beyond the new layers' `--z-*` consumption** — the two competing legacy scales stay as they are.
- **Toast-system merge; action-feedback pattern unification** — R3's G3 stays open.
- **T0 polish** — the degraded tier "never breaks," nobody beautifies it (spec §3.5).

---

## Appendix — Minimum-pane-width ledger (T14 fills)

| Pane / content | Measured minimum (px) | Tier floor it governs |
|---|---|---|
| Scope tree row | — | T1 |
| Pipeline stage row | — | T1–T2 |
| Search query row | — | T1–T2 |
| Stat rail one-line | — | T0–T1 |

**Verdict:** [T14 records: ratified 720/1080/1440/1800 / floors moved to …]

**Bundle measurement:** [T0 records before: … bytes · T16 records after: … bytes · RGL delta: …]
